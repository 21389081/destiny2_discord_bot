"""Version-checked, read-only access to the official Traditional Chinese SQLite."""

import json
import sqlite3
import unicodedata
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from .config import ROOT
from .errors import QueryError
from .models import JsonObject

DEFINITION_TABLES = frozenset(
    {
        "DestinyInventoryItemDefinition",
        "DestinyPresentationNodeDefinition",
        "DestinyRecordDefinition",
        "DestinyObjectiveDefinition",
        "DestinySeasonDefinition",
        "DestinyCollectibleDefinition",
        "DestinyPlugSetDefinition",
        "DestinyStatDefinition",
        "DestinyInventoryBucketDefinition",
        "DestinyDamageTypeDefinition",
        "DestinyMilestoneDefinition",
        "DestinyVendorDefinition",
        "DestinyActivityDefinition",
        "DestinyActivityTypeDefinition",
        "DestinyActivityModifierDefinition",
    }
)


def manifest_version(root: Path = ROOT) -> str:
    try:
        value = json.loads((root / "data/inspection/manifest.json").read_text(encoding="utf-8-sig"))
        version = value["version"]
        if not isinstance(version, str) or not version:
            raise ValueError("Missing version")
        return version
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise QueryError("本機缺少有效的 Manifest 版本，請管理者更新資料庫。") from exc


@contextmanager
def open_manifest(version: str, root: Path = ROOT) -> Iterator[sqlite3.Connection]:
    metadata = root / "data/inspection/manifest.json"
    database = root / "data/inspection/world.sqlite"
    if not metadata.exists() or not database.exists():
        raise QueryError("本機缺少繁中 Manifest 資料，請管理者先準備資料庫。")
    try:
        if manifest_version(root) != version:
            raise QueryError("本機 Manifest 版本已過期，請管理者更新繁中資料庫後重試。")
        with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            yield db
    except (OSError, sqlite3.Error, ValueError, KeyError) as exc:
        raise QueryError("本機 Manifest 資料無法讀取，請管理者檢查或更新資料庫。") from exc


def get_definition(
    db: sqlite3.Connection, table: str, hash_value: int, *, required: bool = False
) -> JsonObject:
    """Convert Bungie's uint32 hashes to the official database's signed IDs."""
    if table not in DEFINITION_TABLES:
        raise ValueError("Unsupported Manifest definition table.")
    value = int(hash_value)
    signed = value if value < 2**31 else value - 2**32
    row = db.execute(f'SELECT json FROM "{table}" WHERE id=?', (signed,)).fetchone()
    if row is None:
        if required:
            raise QueryError("本機 Manifest 缺少必要定義，請管理者更新資料庫。")
        return {}
    return json.loads(row[0])


def weapon_name_key(value: object) -> str:
    return unicodedata.normalize("NFKC", value).casefold() if isinstance(value, str) else ""


def _register_weapon_search(db: sqlite3.Connection) -> None:
    # Connection-local function only; the official schema and database stay read-only.
    db.create_function("weapon_name_key", 1, weapon_name_key, deterministic=True)


def find_weapon_definitions(
    db: sqlite3.Connection, value: str, *, limit: int = 26
) -> list[JsonObject]:
    """Search only public, equippable weapons; user text is always a SQL parameter."""
    if value.isascii() and value.isdecimal():
        item = get_definition(db, "DestinyInventoryItemDefinition", int(value))
        candidates = [item] if item else []
    else:
        _register_weapon_search(db)
        key = weapon_name_key(value)
        pattern = "%" + key.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        rows = db.execute(
            "SELECT json FROM DestinyInventoryItemDefinition "
            "WHERE json_extract(json, '$.itemType')=3 "
            "AND COALESCE(json_extract(json, '$.redacted'),0)=0 "
            "AND COALESCE(json_extract(json, '$.blacklisted'),0)=0 "
            "AND COALESCE(json_extract(json, '$.equippable'),1)=1 "
            "AND weapon_name_key(json_extract(json, '$.displayProperties.name')) LIKE ? ESCAPE '\\' "
            "ORDER BY CASE WHEN weapon_name_key(json_extract(json, '$.displayProperties.name'))=? "
            "THEN 0 ELSE 1 END, id LIMIT ?",
            (pattern, key, limit),
        )
        candidates = [json.loads(row[0]) for row in rows]
    return [
        item
        for item in candidates
        if item.get("itemType") == 3
        and not item.get("redacted")
        and not item.get("blacklisted")
        and item.get("equippable") is not False
        and item.get("displayProperties", {}).get("name")
    ]


def find_weapon_names(db: sqlite3.Connection, value: str, *, limit: int = 26) -> list[str]:
    """Limit distinct names, so many versions cannot hide another matching weapon."""
    _register_weapon_search(db)
    key = weapon_name_key(value)
    pattern = "%" + key.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    rows = db.execute(
        "SELECT DISTINCT json_extract(json, '$.displayProperties.name') AS name "
        "FROM DestinyInventoryItemDefinition "
        "WHERE json_extract(json, '$.itemType')=3 "
        "AND COALESCE(json_extract(json, '$.redacted'),0)=0 "
        "AND COALESCE(json_extract(json, '$.blacklisted'),0)=0 "
        "AND COALESCE(json_extract(json, '$.equippable'),1)=1 "
        "AND weapon_name_key(json_extract(json, '$.displayProperties.name')) LIKE ? ESCAPE '\\' "
        "ORDER BY CASE WHEN weapon_name_key(name)=? THEN 0 ELSE 1 END, name LIMIT ?",
        (pattern, key, limit),
    )
    return [row[0] for row in rows if row[0]]


def find_weapon_versions(db: sqlite3.Connection, name: str) -> list[JsonObject]:
    """Read every exact-name version independently of autocomplete's result limit."""
    _register_weapon_search(db)
    rows = db.execute(
        "SELECT json FROM DestinyInventoryItemDefinition "
        "WHERE json_extract(json, '$.itemType')=3 "
        "AND COALESCE(json_extract(json, '$.redacted'),0)=0 "
        "AND COALESCE(json_extract(json, '$.blacklisted'),0)=0 "
        "AND COALESCE(json_extract(json, '$.equippable'),1)=1 "
        "AND weapon_name_key(json_extract(json, '$.displayProperties.name'))=? ORDER BY id",
        (weapon_name_key(name),),
    )
    return [json.loads(row[0]) for row in rows]
