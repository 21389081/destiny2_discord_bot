"""Public Bungie catalyst queries; each request keeps player data in memory."""
import asyncio
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import aiohttp

ROOT = Path(__file__).resolve().parents[1]


class QueryError(Exception):
    """A query failure safe to show to a Discord user."""


def parse_name(value):
    name, separator, code = value.strip().rpartition("#")
    if not separator or not name.strip() or len(code) != 4 or not code.isascii() or not code.isdecimal():
        raise QueryError("請輸入完整 Bungie 名稱，例如：守護者#1234。")
    return name.strip(), int(code)


def select_profile(profiles):
    active = {(p['membershipType'], p['membershipId']): p for p in profiles
              if not p.get('crossSaveOverride') or p['membershipType'] == p['crossSaveOverride']}
    if not active:
        raise QueryError("找不到這位玩家的有效 Destiny 2 帳號，請檢查名稱與四位數字。")
    if len(active) != 1:
        raise QueryError("此玩家有多個未啟用 Cross Save 的平台帳號，目前無法唯一選定查詢帳號。")
    return next(iter(active.values()))


async def request(session, method, path, **kwargs):
    async with session.request(method, 'https://www.bungie.net/Platform/' + path, **kwargs) as response:
        if response.status == 429:
            raise QueryError("Bungie 查詢過於頻繁，請稍後重試。")
        if response.status != 200:
            raise QueryError(f"Bungie 暫時無法提供資料（HTTP {response.status}）。")
        body = await response.json()
        if body.get('ErrorCode') != 1:
            raise QueryError("Bungie 無法完成查詢，可能正在維護或資料不允許公開讀取。")
        return body['Response']


def read_definitions(profile, version):
    """Join the entire official catalyst tree with this player's public goals."""
    metadata_path = ROOT / 'data/inspection/manifest.json'
    db_path = ROOT / 'data/inspection/world.sqlite'
    if not metadata_path.exists() or not db_path.exists():
        raise QueryError("本機缺少繁中 Manifest 資料，請管理者先準備資料庫。")
    if json.loads(metadata_path.read_text(encoding='utf-8-sig'))['version'] != version:
        raise QueryError("本機 Manifest 版本已過期，請管理者更新繁中資料庫後重試。")
    component = profile.get('profileRecords') or {}
    data = component.get('data')
    if component.get('disabled') or not isinstance(data, dict) or not isinstance(data.get('records'), dict):
        raise QueryError("無法讀取此玩家的公開催化劑紀錄，可能受隱私設定限制。")
    records = data['records']
    mapping = json.loads((ROOT / 'assets/catalyst-weapons.json').read_text(encoding='utf-8'))['recordToWeapon']
    result, seen_records = [], set()
    with closing(sqlite3.connect(db_path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        def get(table, value):
            h = int(value)
            row = db.execute(f'SELECT json FROM {table} WHERE id=?', (h if h < 2**31 else h - 2**32,)).fetchone()
            if row is None:
                raise QueryError("本機 Manifest 缺少必要定義，請管理者更新資料庫。")
            return json.loads(row[0])

        weapons, by_name = {}, {}
        for raw, in db.execute('SELECT json FROM DestinyInventoryItemDefinition'):
            item = json.loads(raw)
            if (item.get('itemType') != 3 or item.get('inventory', {}).get('tierType') != 6
                    or item.get('redacted') or item.get('blacklisted')):
                continue
            weapons[item['hash']] = item
            key = item.get('displayProperties', {}).get('name', '').strip('「」')
            by_name.setdefault(key, []).append(item)
        root = get('DestinyPresentationNodeDefinition', 2744330515)
        for child in root['children']['presentationNodes']:
            category = get('DestinyPresentationNodeDefinition', child['presentationNodeHash'])
            pending, visited = [category['hash']], set()
            while pending:
                node_hash = pending.pop()
                if node_hash in visited:
                    continue
                visited.add(node_hash)
                node = get('DestinyPresentationNodeDefinition', node_hash)
                pending.extend(n['presentationNodeHash'] for n in reversed(node['children'].get('presentationNodes', [])))
                for entry in node['children'].get('records', []):
                    record_hash = entry['recordHash']
                    if record_hash in seen_records:
                        continue
                    seen_records.add(record_hash)
                    definition = get('DestinyRecordDefinition', record_hash)
                    if definition.get('redacted') or definition.get('blacklisted'):
                        continue
                    props = definition['displayProperties']
                    name = props.get('name', '')
                    weapon = weapons.get(mapping.get(str(record_hash)))
                    if weapon is None:
                        candidates = by_name.get(name.removesuffix('催化劑').strip('「」'), [])
                        # Name fallback is only decorative, and only used if all
                        # candidate versions have the same official name and icon.
                        signatures = {(w['displayProperties']['name'], w['displayProperties'].get('icon'))
                                      for w in candidates}
                        if len(signatures) == 1:
                            weapon = min(candidates, key=lambda w: w['hash'])
                    state = records.get(str(record_hash)) or {}
                    goals = {o['objectiveHash']: o for o in state.get('objectives', [])}
                    objective_hashes = list(dict.fromkeys(definition.get('objectiveHashes', []) + list(goals)))
                    details, readable = [], []
                    for objective_hash in objective_hashes:
                        detail = get('DestinyObjectiveDefinition', objective_hash)
                        goal = goals.get(objective_hash, {})
                        label = detail.get('progressDescription') or '目標（官方未提供名稱）'
                        progress = goal.get('progress')
                        total = goal.get('completionValue', detail.get('completionValue'))
                        details.append({'objectiveHash': objective_hash, 'description': label,
                                        'progress': progress, 'completionValue': total})
                        readable.append(f"{label}：{progress if progress is not None else '未提供'}/{total}")
                    fallback = (name if name and 'PLACEHOLDER' not in name
                                else f"未提供武器名稱（紀錄 {record_hash}）")
                    weapon_props = weapon['displayProperties'] if weapon else {}
                    result.append({'recordHash': record_hash, 'name': name,
                                   'weaponName': weapon_props.get('name') or fallback,
                                   'weaponHash': weapon['hash'] if weapon else None,
                                   'iconPath': weapon_props.get('icon'),
                                   'category': category['displayProperties']['name'],
                                   'completionDescription': props.get('description', ''),
                                   'objectiveDetails': details, 'objectives': readable})
    if not result:
        raise QueryError("本次未取得可顯示的催化劑定義；這不代表玩家沒有催化劑。")
    return result


async def query_catalysts(value, api_key):
    name, code = parse_name(value)
    try:
        async with asyncio.timeout(90):
            async with aiohttp.ClientSession(headers={'X-API-Key': api_key},
                    timeout=aiohttp.ClientTimeout(total=25)) as session:
                manifest = await request(session, 'GET', 'Destiny2/Manifest/')
                matches = await request(session, 'POST', 'Destiny2/SearchDestinyPlayerByBungieName/-1/',
                                        json={'displayName': name, 'displayNameCode': code})
                selected = select_profile(matches)
                profile = await request(session, 'GET',
                    f"Destiny2/{selected['membershipType']}/Profile/{selected['membershipId']}/?components=100,900")
                identity = (profile.get('profile', {}).get('data') or {}).get('userInfo', {})
                if identity.get('membershipId') != selected['membershipId']:
                    raise QueryError("無法確認回傳資料的帳號，請稍後重試。")
                return await asyncio.to_thread(read_definitions, profile, manifest['version'])
    except (aiohttp.ClientError, TimeoutError, ValueError) as exc:
        raise QueryError("查詢逾時或 Bungie 回應異常，請稍後重試。") from exc
