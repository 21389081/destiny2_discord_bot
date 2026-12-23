"""Normalized card data; raw Bungie JSON retains its original field names."""

from datetime import datetime
from typing import Any, Literal, NotRequired, TypedDict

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


class WeaponPerk(TypedDict):
    perk_hash: int
    name: str
    description: str
    icon_path: str | None


class WeaponPerkColumn(TypedDict):
    name: str
    perks: list[WeaponPerk]
    known: bool


class WeaponStat(TypedDict):
    stat_hash: int
    name: str
    value: int | None
    maximum: int | None


class WeaponChoice(TypedDict):
    weapon_hash: int
    name: str
    weapon_type: str
    source: str
    query: str


class WeaponVersion(TypedDict):
    version_number: int
    weapon_hash: int
    source: str


class WeaponRecord(TypedDict):
    weapon_hash: int
    name: str
    english_name: str | None
    weapon_type: str
    rarity: str
    source: str
    icon_path: str | None
    version_number: int
    versions: list[WeaponVersion]
    slot: str
    damage_type: str
    damage_icon_path: str | None
    ammo_type: str
    ammo_icon_path: str | None
    frame: WeaponPerk | None
    flavor_text: str
    stats: list[WeaponStat]
    quick_stats: list[WeaponStat]
    perk_columns: list[WeaponPerkColumn]
    image_paths: list[str]


class WeeklyActivity(TypedDict):
    milestone_hash: int
    activity_hashes: list[int]
    name: str
    description: str
    category: str
    section: str
    variants: list[str]
    challenges: list[str]
    modifiers: list[str]
    start_date: datetime | None
    end_date: datetime | None
    max_players: int | None
    icon_path: str | None
    image_path: str | None
    image_paths: list[str]


class ManualWeeklyActivity(TypedDict):
    source: Literal["manual", "kyber"]
    stale: NotRequired[bool]
    section: str
    name: str
    updated_at: datetime
    icon_path: None
    image_path: str | None
    image_paths: list[str]


class WeeklyReport(TypedDict):
    fetched_at: datetime
    start_date: datetime | None
    end_date: datetime | None
    activities: list[WeeklyActivity]
    notices: list[str]
    xur: NotRequired[XurInventory]
    xur_equipment: NotRequired[XurInventory]
    manual_activities: NotRequired[list[ManualWeeklyActivity]]


class XurCost(TypedDict):
    item_hash: int
    name: str
    quantity: int | None


class XurItem(TypedDict):
    section: str
    vendor_hash: int
    vendor_item_index: int
    item_hash: int
    name: str
    item_type: str
    class_name: str | None
    category: str
    exotic: bool | None
    quantity: int | None
    costs: list[XurCost]
    icon_path: str | None
    image_paths: list[str]


class XurInventory(TypedDict):
    status: str
    next_refresh_date: datetime | None
    items: list[XurItem]


type CardRecord = (
    CatalystRecord | PatternRecord | WeaponRecord | WeeklyActivity | XurItem | ManualWeeklyActivity
)
