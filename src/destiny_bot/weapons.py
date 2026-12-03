"""Static weapon search and same-version socket pools; no player ownership inference."""

import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .bungie import query_manifest
from .config import AMMO_ICONS, ROOT
from .errors import QueryError
from .manifest import (
    find_weapon_definitions,
    find_weapon_names,
    find_weapon_versions,
    get_definition,
    manifest_version,
    open_manifest,
    weapon_name_key,
)
from .models import (
    JsonObject,
    WeaponChoice,
    WeaponPerk,
    WeaponPerkColumn,
    WeaponRecord,
    WeaponStat,
    WeaponVersion,
)

_WEAPON_PERKS = 4241085061
_COLUMN_NAMES = {
    "barrels": "槍管",
    "tubes": "發射器",
    "magazines": "彈匣",
    "magazines_gl": "彈匣",
    "batteries": "電池",
    "scopes": "瞄準鏡",
    "stocks": "槍托",
    "grips": "握把",
    "bowstrings": "弓弦",
    "arrows": "箭矢",
    "blades": "刀刃",
    "guards": "格擋",
    "origins": "本源特長",
}
_BAR_STATS = (
    3614673599,
    2523465841,
    4043523819,
    1240592695,
    155624089,
    943549884,
    4188031367,
    1345609583,
    2714457168,
    1931675084,
)
_QUICK_STATS = (4284893193, 2961396640, 447667954, 3871231066, 3555269338, 2715839340)


def parse_weapon_name(value: str) -> str:
    name = _unquote(unicodedata.normalize("NFKC", value).strip())
    if not name or len(name) > 100 or any(ord(character) < 32 for character in name):
        raise QueryError("請輸入 1–100 字的武器名稱，或從自動完成清單選擇武器版本。")
    if name.isascii() and name.isdecimal() and not 0 < int(name) < 2**32:
        raise QueryError("武器 Hash 無效，請重新選擇武器。")
    return name


def _unquote(value: str) -> str:
    pairs = {'"': '"', "'": "'", "「": "」", "『": "』", "“": "”"}
    if len(value) >= 2 and pairs.get(value[0]) == value[-1]:
        return value[1:-1].strip()
    return value


def _split_query(value: str) -> tuple[str, int | None]:
    if value.isascii() and value.isdecimal():
        return "", int(value)
    match = re.fullmatch(
        r"(.+?)(?:\s+|\s*[|｜]\s*)(?:hash\s*[:=]?\s*|#)?([0-9]+)", value, re.I
    ) or re.fullmatch(r"(.+?)\s*\((?:hash\s*[:=]?\s*)?([0-9]+)\)", value, re.I)
    if match:
        name, hash_text = _unquote(match[1].strip()), match[2]
        if not name or not 0 < int(hash_text) < 2**32:
            raise QueryError("武器 Hash 無效，請輸入「武器名稱 Hash」進行精確查詢。")
        return name, int(hash_text)
    return value, None


def _text(value, default: str = "") -> str:
    return value if isinstance(value, str) and value else default


def _hash(value) -> int | None:
    return value if type(value) is int and 0 < value < 2**32 else None


def _source(db: sqlite3.Connection, item: JsonObject) -> str:
    collectible = _hash(item.get("collectibleHash"))
    definition = (
        get_definition(db, "DestinyCollectibleDefinition", collectible) if collectible else {}
    )
    source = _text(definition.get("sourceString"))
    return source if source.strip().removeprefix("來源：").strip() else "未提供"


def _source_rank(source: str) -> int:
    return int(source.strip().removeprefix("來源：").strip() in {"", "未提供"})


def weapon_choices(value: str, root: Path = ROOT) -> list[WeaponChoice]:
    name = parse_weapon_name(value)
    with open_manifest(manifest_version(root), root) as db:
        # Prefer an actual complete name, even when that name ends in digits.
        matches = find_weapon_definitions(db, name, limit=250)
        exact = [
            item
            for item in matches
            if weapon_name_key(item["displayProperties"]["name"]) == weapon_name_key(name)
        ]
        query_name, explicit_hash = (name, None) if exact else _split_query(name)
        if explicit_hash is not None:
            matches = find_weapon_definitions(db, str(explicit_hash))
            matches = [
                item
                for item in matches
                if not query_name
                or weapon_name_key(item["displayProperties"]["name"]) == weapon_name_key(query_name)
            ]
        choices = [
            WeaponChoice(
                weapon_hash=item["hash"],
                name=item["displayProperties"]["name"],
                weapon_type=_text(item.get("itemTypeDisplayName"), "武器"),
                source=_source(db, item),
                query=(
                    f"{item['displayProperties']['name']} {explicit_hash}"
                    if explicit_hash is not None
                    else item["displayProperties"]["name"]
                ),
            )
            for item in matches
        ]
        choices.sort(
            key=lambda choice: (
                weapon_name_key(choice["name"]) != weapon_name_key(name),
                choice["name"],
                _source_rank(choice["source"]),
                choice["weapon_hash"],
            )
        )
        unique = {}
        for choice in choices:
            if len(choice["query"]) <= 100:
                unique.setdefault(weapon_name_key(choice["name"]), choice)
        return list(unique.values())[:25]


def _plug_definitions(db: sqlite3.Connection, socket: JsonObject) -> tuple[list[JsonObject], bool]:
    pool_hash = _hash(socket.get("randomizedPlugSetHash")) or _hash(
        socket.get("reusablePlugSetHash")
    )
    if pool_hash:
        pool = get_definition(db, "DestinyPlugSetDefinition", pool_hash)
        entries = pool.get("reusablePlugItems")
        if not isinstance(entries, list):
            return [], False
    else:
        entries = socket.get("reusablePlugItems")
        if not entries:
            initial = _hash(socket.get("singleInitialItemHash"))
            entries = [{"plugItemHash": initial}] if initial else None
        if not isinstance(entries, list):
            return [], False
    result, known = [], True
    for entry in entries:
        plug_hash = _hash(entry.get("plugItemHash")) if isinstance(entry, dict) else None
        plug = get_definition(db, "DestinyInventoryItemDefinition", plug_hash) if plug_hash else {}
        if not plug or not _text(plug.get("displayProperties", {}).get("name")):
            known = False
        else:
            result.append(plug)
    return result, known


def _perk(item: JsonObject) -> WeaponPerk:
    display = item.get("displayProperties", {})
    return WeaponPerk(
        perk_hash=item["hash"],
        name=_text(display.get("name"), "未提供"),
        description=_text(display.get("description")),
        icon_path=_text(display.get("icon")) or None,
    )


def _pool_perks(items: list[JsonObject]) -> list[WeaponPerk]:
    items = [
        item
        for item in items
        if item.get("plug", {}).get("plugCategoryIdentifier") in (_COLUMN_NAMES.keys() | {"frames"})
        and not item.get("redacted")
        and not item.get("blacklisted")
    ]
    # Only collapse normal/enhanced pairs *inside this exact socket pool* when
    # both official name and icon match. Different weapon versions never merge.
    normal = {
        (
            _text(item.get("displayProperties", {}).get("name")),
            _text(item.get("displayProperties", {}).get("icon")),
        )
        for item in items
        if item.get("inventory", {}).get("tierType") == 2
    }
    result, seen = [], set()
    for item in items:
        display = item.get("displayProperties", {})
        identity = (_text(display.get("name")), _text(display.get("icon")))
        if item.get("inventory", {}).get("tierType") == 3 and identity in normal:
            continue
        if item["hash"] not in seen:
            seen.add(item["hash"])
            result.append(_perk(item))
    return result


def _socket_data(
    db: sqlite3.Connection, item: JsonObject
) -> tuple[WeaponPerk | None, list[WeaponPerkColumn]]:
    sockets = item.get("sockets") or {}
    entries = sockets.get("socketEntries") or []
    categories = sockets.get("socketCategories") or []
    perk_indexes = {
        index
        for category in categories
        if category.get("socketCategoryHash") == _WEAPON_PERKS
        for index in category.get("socketIndexes", [])
        if type(index) is int
    }
    frame, columns, trait_count = None, [], 0
    for index, socket in enumerate(entries):
        if not isinstance(socket, dict):
            continue
        initial_hash = _hash(socket.get("singleInitialItemHash"))
        initial = (
            get_definition(db, "DestinyInventoryItemDefinition", initial_hash)
            if initial_hash
            else {}
        )
        if initial.get("plug", {}).get("plugCategoryIdentifier") == "intrinsics":
            if frame is None:
                frame = _perk(initial)
            continue
        if categories and index not in perk_indexes:
            continue
        plugs, known = _plug_definitions(db, socket)
        # Fixed origins can coexist with a reusable set containing only crafting
        # placeholders. Retain this socket's explicit origin, without using an
        # initial roll to fill an unknown randomized pool.
        if (
            not _hash(socket.get("randomizedPlugSetHash"))
            and initial.get("plug", {}).get("plugCategoryIdentifier") == "origins"
        ):
            plugs = [*plugs, initial]
        kinds = {_text(plug.get("plug", {}).get("plugCategoryIdentifier")) for plug in plugs}
        if "intrinsics" in kinds:
            if frame is None:
                frame = _perk(
                    next(
                        plug
                        for plug in plugs
                        if plug.get("plug", {}).get("plugCategoryIdentifier") == "intrinsics"
                    )
                )
            continue
        supported = kinds & (_COLUMN_NAMES.keys() | {"frames"})
        if kinds and not supported:
            continue
        if not supported and not perk_indexes:
            continue
        if "frames" in kinds:
            trait_count += 1
            title = {1: "特長一", 2: "特長二"}.get(trait_count, f"特長 {trait_count}")
        elif supported:
            titles = {_COLUMN_NAMES[kind] for kind in supported}
            title = next(iter(titles)) if len(titles) == 1 else f"特長欄 {index + 1}"
        else:
            title = f"特長欄 {index + 1}"
        columns.append(WeaponPerkColumn(name=title, perks=_pool_perks(plugs), known=known))
    if frame is None:
        for socket in sockets.get("intrinsicSockets", []):
            plug_hash = _hash(socket.get("plugItemHash"))
            plug = (
                get_definition(db, "DestinyInventoryItemDefinition", plug_hash) if plug_hash else {}
            )
            if plug.get("plug", {}).get("plugCategoryIdentifier") == "intrinsics":
                frame = _perk(plug)
                break
    columns.sort(key=lambda column: column["name"] == "本源特長")
    return frame, columns


def _stats(db: sqlite3.Connection, item: JsonObject, hashes: tuple[int, ...]) -> list[WeaponStat]:
    result = []
    for stat_hash in hashes:
        raw = (item.get("stats") or {}).get("stats", {}).get(str(stat_hash))
        if not isinstance(raw, dict):
            continue
        definition = get_definition(db, "DestinyStatDefinition", stat_hash)
        name = _text(definition.get("displayProperties", {}).get("name"))
        if not name:
            continue
        value, maximum = raw.get("value"), raw.get("displayMaximum")
        result.append(
            WeaponStat(
                stat_hash=stat_hash,
                name=name,
                value=value if type(value) is int else None,
                maximum=maximum if type(maximum) is int and maximum > 0 else None,
            )
        )
    return result


def build_weapon_record(db: sqlite3.Connection, item: JsonObject) -> WeaponRecord:
    frame, columns = _socket_data(db, item)
    inventory, equipping = item.get("inventory") or {}, item.get("equippingBlock") or {}
    bucket_hash = _hash(inventory.get("bucketTypeHash"))
    damage_hash = _hash(item.get("defaultDamageTypeHash"))
    bucket = (
        get_definition(db, "DestinyInventoryBucketDefinition", bucket_hash) if bucket_hash else {}
    )
    damage = get_definition(db, "DestinyDamageTypeDefinition", damage_hash) if damage_hash else {}
    damage_display = damage.get("displayProperties", {})
    ammo_type = equipping.get("ammoType")
    record = WeaponRecord(
        weapon_hash=item["hash"],
        name=item["displayProperties"]["name"],
        english_name=None,
        weapon_type=_text(item.get("itemTypeDisplayName"), "未提供"),
        rarity=_text(inventory.get("tierTypeName"), "未提供"),
        source=_source(db, item),
        icon_path=_text(item["displayProperties"].get("icon")) or None,
        version_number=1,
        versions=[
            WeaponVersion(version_number=1, weapon_hash=item["hash"], source=_source(db, item))
        ],
        slot=_text(bucket.get("displayProperties", {}).get("name"), "欄位未提供"),
        damage_type=_text(damage_display.get("name"), "傷害類型未提供"),
        damage_icon_path=_text(damage_display.get("icon")) or None,
        ammo_type={1: "主要彈藥", 2: "特殊彈藥", 3: "重型彈藥"}.get(ammo_type, "彈藥未提供"),
        ammo_icon_path=AMMO_ICONS.get(ammo_type),
        frame=frame,
        flavor_text=_text(item.get("flavorText")),
        stats=_stats(db, item, _BAR_STATS)[:6],
        quick_stats=_stats(db, item, _QUICK_STATS)[:4],
        perk_columns=columns,
        image_paths=[],
    )
    image_paths = [record["icon_path"], record["damage_icon_path"], record["ammo_icon_path"]]
    image_paths.extend(perk["icon_path"] for column in columns for perk in column["perks"])
    if frame:
        image_paths.append(frame["icon_path"])
    record["image_paths"] = sorted({path for path in image_paths if path})
    return record


def read_weapons(value: str, version: str, root: Path = ROOT) -> list[WeaponRecord]:
    query = parse_weapon_name(value)
    with open_manifest(version, root) as db:
        names = [] if query.isascii() and query.isdecimal() else find_weapon_names(db, query)
        exact = [name for name in names if weapon_name_key(name) == weapon_name_key(query)]
        name, selected_hash = (exact[0], None) if exact else _split_query(query)
        if selected_hash is not None:
            selected = find_weapon_definitions(db, str(selected_hash))
            if not selected:
                raise QueryError("找不到這個武器 Hash，請確認版本資訊。")
            actual_name = selected[0]["displayProperties"]["name"]
            if name and weapon_name_key(actual_name) != weapon_name_key(name):
                raise QueryError("武器名稱與 Hash 不相符，請使用圖片列出的名稱與 Hash。")
            name = actual_name
        elif not exact:
            if not names:
                raise QueryError("找不到這把武器，請使用官方繁中名稱，或從自動完成清單選擇。")
            if len(names) > 1:
                raise QueryError(
                    "找到多把不同名稱的武器，請輸入更完整的名稱：" + "、".join(names[:5]) + "。"
                )
            name = names[0]
        matches = find_weapon_versions(db, name)
        ranked = sorted(
            ((item, _source(db, item)) for item in matches),
            key=lambda entry: (_source_rank(entry[1]), entry[0]["hash"]),
        )
        if not ranked:
            raise QueryError("找不到這把武器的有效版本，請確認名稱與 Hash。")
        versions = [
            WeaponVersion(version_number=number, weapon_hash=item["hash"], source=source)
            for number, (item, source) in enumerate(ranked, 1)
        ]
        item = (
            ranked[0][0]
            if selected_hash is None
            else next((item for item, _ in ranked if item["hash"] == selected_hash), None)
        )
        if item is None:
            raise QueryError("武器名稱與 Hash 不相符，請重新選擇版本。")
        record = build_weapon_record(db, item)
        record["versions"] = versions
        record["version_number"] = next(
            v["version_number"] for v in versions if v["weapon_hash"] == item["hash"]
        )
        return [record]


@dataclass(frozen=True)
class WeaponQuery:
    weapon: WeaponRecord
    manifest_version: str


async def query_weapons(value: str, api_key: str) -> WeaponQuery:
    def read_selected(name: str, version: str) -> WeaponQuery:
        (weapon,) = read_weapons(name, version)
        return WeaponQuery(weapon, version)

    return await query_manifest(parse_weapon_name(value), api_key, read_selected)
