"""Version-checked, read-only access to the official Traditional Chinese SQLite."""

import json
import sqlite3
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
    }
)


@contextmanager
def open_manifest(version: str, root: Path = ROOT) -> Iterator[sqlite3.Connection]:
    metadata = root / "data/inspection/manifest.json"
    database = root / "data/inspection/world.sqlite"
    if not metadata.exists() or not database.exists():
        raise QueryError("本機缺少繁中 Manifest 資料，請管理者先準備資料庫。")
    try:
        if json.loads(metadata.read_text(encoding="utf-8-sig"))["version"] != version:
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
