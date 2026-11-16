"""Normalized card data; raw Bungie JSON retains its original field names."""

from typing import Any, NotRequired, TypedDict

type JsonObject = dict[str, Any]


class ObjectiveProgress(TypedDict):
    description: str
    progress: int | None
    completion_value: int | None
    objective_hash: NotRequired[int]


class CatalystRecord(TypedDict):
    record_hash: int
    name: str
    weapon_name: str
    weapon_hash: int | None
    icon_path: str | None
    category: str
    completion_description: str
    objective_details: list[ObjectiveProgress]


class PatternRecord(TypedDict):
    name: str
    weapon_hash: int
    recipe_hash: int
    icon_path: str | None
    category: str
    category_order: int
    rarity: str
    source: str
    release_evidence: str | None
    pattern_unlocked: bool | None
    pattern_progress: list[ObjectiveProgress]
    pattern_record_hash: int | None
    original_category: NotRequired[str]


type CardRecord = CatalystRecord | PatternRecord
