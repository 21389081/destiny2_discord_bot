"""Craftable weapon catalogue and account pattern unlock state."""
import asyncio
from collections import Counter
from contextlib import closing
import json
import re
import sqlite3

import aiohttp

from catalyst_query import ROOT, QueryError, parse_name, request, select_profile



# Interpret release traits explicitly; these codes are not API season numbers.
# Unknown future release codes are deliberately left unclassified.
RELEASE_SEASONS = {
    'releases.v420.season': 6, 'releases.v510.season': 13,
    'releases.v600.season': 16, 'releases.v610.season': 17,
    'releases.v620.season': 18, 'releases.v630.season': 19,
    'releases.v700.season': 20, 'releases.v710.season': 21,
    'releases.v720.season': 22, 'releases.v730.season': 23,
    'releases.v800.season': 24, 'releases.v810.season': 25,
    'releases.v820.season': 26,
}
RELEASE_DLCS = {
    'releases.v320.season': ('戰爭智能', 30),
    'releases.v500.annual': ('光能之上', 120),
    'releases.v540.season': ('Bungie 30週年紀念組合包', 155),
    'releases.v600.annual': ('黑針巫后', 160),
    'releases.v700.annual': ('光殞年代', 200),
    'releases.v800.annual': ('最終形態', 240),
    'releases.v900.core': ('命運邊緣', 270),
}


def classify_release(weapon, seasons):
    """Return category, chronological order and the evidence used to classify."""
    by_hash = {season['hash']: season for season in seasons.values()}
    direct = by_hash.get(weapon.get('seasonHash'))
    if direct and direct.get('displayProperties', {}).get('name'):
        name = direct['displayProperties']['name']
        return f"賽季｜{name}", direct['seasonNumber'] * 10 + 1, 'seasonHash'
    traits = weapon.get('traitIds', [])
    releases = [trait for trait in traits if trait.startswith('releases.')]
    # Conflicting release tags must not select a category arbitrarily.
    if len(releases) == 1:
        release = releases[0]
        if release in RELEASE_DLCS:
            name, order = RELEASE_DLCS[release]
            return f"DLC｜{name}", order, release
        season = seasons.get(RELEASE_SEASONS.get(release))
        if season and season.get('displayProperties', {}).get('name'):
            name = season['displayProperties']['name']
            return f"賽季｜{name}", season['seasonNumber'] * 10 + 1, release
    exotic = weapon.get('inventory', {}).get('tierType') == 6
    return ('其他異域武器' if exotic else '其他傳說武器', 10001 if exotic else 10000, None)



# Reviewed reprised Last Wish output hashes. These versions lack collectibleHash;
# do not guess a relationship to older items merely from a matching name.
LAST_WISH_WEAPONS = {
    2884596447, 3591141932, 501329015, 3885259140,
    3388655311, 70083888, 1851777734, 424291879,
}


def classify_series(weapon, seasons, source):
    if weapon.get('hash') in LAST_WISH_WEAPONS:
        return '掠奪任務｜最後遺願', -1000, 'reviewed:last-wish-output-hash'
    # Support both official source formats: 「名稱」掠奪任務 / 掠奪任務「名稱」。
    match = re.search(r'「([^」]+)」掠奪任務|掠奪任務「([^」]+)」', source)
    if match:
        name = match.group(1) or match.group(2)
        return f'掠奪任務｜{name}', -999, 'collectibleHash:sourceString'
    return classify_release(weapon, seasons)


def pattern_state(requirements, states):
    """Only the explicit pattern requirement determines pattern ownership."""
    indexes = {i for i, text in enumerate(requirements) if text == '尚未解鎖樣式。'}
    if not indexes or not states:
        return None
    results = []
    for state in states:
        failed = state.get('failedRequirementIndexes')
        if not isinstance(failed, list) or any(type(i) is not int or not 0 <= i < len(requirements) for i in failed):
            return None
        results.append(not indexes.intersection(failed))
    return results[0] if all(value == results[0] for value in results) else None



def exotic_summary(records):
    """Create a display-only summary; keep every weapon's original category."""
    return [{**row, 'originalCategory': row['category'], 'category': '異域任務'}
            for row in records if row['rarity'] == '異域']



def resolve_pattern_progress(definition, scopes, get_objective):
    """Read matching objective values; missing/conflicting scopes stay unknown."""
    states = [scope[str(definition['hash'])] for scope in scopes
              if str(definition['hash']) in scope]
    result = []
    for h in definition.get('objectiveHashes', []):
        detail = get_objective(h)
        samples = []
        for state in states:
            goal = next((g for g in state.get('objectives', []) if g['objectiveHash'] == h), None)
            if goal and type(goal.get('progress')) is int and type(goal.get('completionValue')) is int:
                samples.append((goal['progress'], goal['completionValue']))
            else:
                samples.append(None)
        known = bool(samples) and samples[0] is not None and all(v == samples[0] for v in samples)
        result.append({'description': detail.get('progressDescription') or '樣式解鎖進度',
                       'progress': samples[0][0] if known else None,
                       'completionValue': samples[0][1] if known else detail.get('completionValue')})
    return result


def read_patterns(profile, version):
    metadata = ROOT / 'data/inspection/manifest.json'
    path = ROOT / 'data/inspection/world.sqlite'
    if not metadata.exists() or not path.exists():
        raise QueryError('本機缺少繁中 Manifest，請管理者準備資料庫。')
    if json.loads(metadata.read_text(encoding='utf-8-sig'))['version'] != version:
        raise QueryError('本機 Manifest 版本已過期，請管理者更新資料庫後重試。')
    component = profile.get('characterCraftables') or {}
    characters = {} if component.get('disabled') else component.get('data') or {}
    result = []
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        def get(table, h):
            row = db.execute(f'SELECT json FROM {table} WHERE id=?', (h if h < 2**31 else h - 2**32,)).fetchone()
            return json.loads(row[0]) if row else {}
        # The catalogue is independent of player visibility or component availability.
        recipes = db.execute("SELECT json FROM DestinyInventoryItemDefinition WHERE json_extract(json,'$.crafting.outputItemHash') IS NOT NULL").fetchall()
        seasons = {}
        for season_row in db.execute('SELECT json FROM DestinySeasonDefinition'):
            season = json.loads(season_row[0])
            if not season.get('redacted') and not season.get('blacklisted'):
                seasons[season['seasonNumber']] = season
        seen = set()
        for row in recipes:
            recipe = json.loads(row[0])
            crafting = recipe['crafting']
            weapon_hash = crafting['outputItemHash']
            weapon = get('DestinyInventoryItemDefinition', weapon_hash)
            if (not weapon or weapon.get('itemType') != 3 or weapon.get('isAdept')
                    or any(d.get('redacted') or d.get('blacklisted') for d in (recipe, weapon))
                    or weapon.get('inventory', {}).get('recipeItemHash') != recipe['hash']):
                continue
            if weapon_hash in seen:
                continue
            seen.add(weapon_hash)
            states = [c.get('craftables', {}).get(str(recipe['hash'])) for c in characters.values()]
            states = [state for state in states if state is not None]
            unlocked = pattern_state(crafting.get('failedRequirementStrings', []), states)
            collectible = get('DestinyCollectibleDefinition', weapon.get('collectibleHash', 0))
            source = collectible.get('sourceString', '').strip()
            series, category_order, release = classify_series(weapon, seasons, source)
            rarity = '異域' if weapon.get('inventory', {}).get('tierType') == 6 else '傳說'
            label = {True: '✅ 已取得樣式', False: '❌ 未取得樣式', None: '❔ 無法確認'}[unlocked]
            result.append({'name': weapon['displayProperties']['name'], 'category': series,
                           'objectives': [label], 'patternUnlocked': unlocked,
                           'weaponHash': weapon_hash, 'recipeHash': recipe['hash'], 'source': source,
                           'rarity': rarity, 'categoryOrder': category_order, 'releaseEvidence': release,
                           'iconPath': weapon['displayProperties'].get('icon')})
        pattern_defs = {}
        for raw, in db.execute("SELECT json FROM DestinyRecordDefinition WHERE json_extract(json,'$.completionInfo.toastStyle')=8"):
            definition = json.loads(raw)
            if not definition.get('redacted') and not definition.get('blacklisted'):
                pattern_defs.setdefault(definition['displayProperties']['name'], []).append(definition)
        name_counts = Counter(row['name'] for row in result)
        for row in result:
            candidates = pattern_defs.get(row['name'], [])
            row['patternProgress'] = []
            row['patternRecordHash'] = None
            if name_counts[row['name']] != 1 or len(candidates) != 1:
                continue
            definition = candidates[0]
            row['patternRecordHash'] = definition['hash']
            scopes = []
            component = profile.get('profileRecords') or {}
            if not component.get('disabled'):
                scopes.append((component.get('data') or {}).get('records', {}))
            component = profile.get('characterRecords') or {}
            if not component.get('disabled'):
                scopes.extend(c.get('records', {}) for c in (component.get('data') or {}).values())
            row['patternProgress'] = resolve_pattern_progress(
                definition, scopes, lambda h: get('DestinyObjectiveDefinition', h))
    if not result:
        raise QueryError('Manifest 中沒有可顯示的鍛造武器，請管理者確認資料庫。')
    return result


async def query_patterns(value, api_key):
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
                    f"Destiny2/{selected['membershipType']}/Profile/{selected['membershipId']}/?components=100,200,900,1300")
                identity = ((profile.get('profile') or {}).get('data') or {}).get('userInfo', {})
                if identity.get('membershipId') != selected['membershipId']:
                    raise QueryError('無法確認回傳資料的帳號，請稍後重試。')
                return await asyncio.to_thread(read_patterns, profile, manifest['version'])
    except (aiohttp.ClientError, TimeoutError, ValueError) as exc:
        raise QueryError('查詢逾時或 Bungie 回應異常，請稍後重試。') from exc
