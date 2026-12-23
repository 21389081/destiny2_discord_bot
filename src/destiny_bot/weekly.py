"""Current public milestones, joined only to the same-version Chinese Manifest."""

import sqlite3
from collections import Counter
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

from .bungie import query_public_weekly
from .config import ROOT
from .kyber import rotations
from .manifest import get_definition, open_manifest
from .models import JsonObject, WeeklyActivity, WeeklyReport
from .xur import XUR_EQUIPMENT_HASH, build_xur_inventory

# These are official activity type/mode identifiers, not a rotation calendar.
_RAID_TYPE = 2043403989
_DUNGEON_TYPE = 608898761
_IRON_BANNER_TYPE = 2371050408
_IRON_BANNER_MODES = frozenset({19, 43, 44, 45, 68, 90, 91})
# Raids retain the distinction between their live rotator completion objective
# and other weekly objectives. Static challenge lists never imply availability.
_RAID_ROTATOR_TITLE = "每週掠奪任務挑戰"
_SECTION_ORDER = {"raid_rotation": 0, "dungeon_rotation": 1, "event": 2, "challenge": 3, "other": 4}


def _hash(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int) or (isinstance(value, str) and value.isascii() and value.isdecimal()):
        number = int(value)
        if 0 < number < 2**32:
            return number
    return None


def _date(value: object) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Invalid public milestone date")
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("Public milestone date needs a timezone")
    return parsed.astimezone(UTC)


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _display(definition: JsonObject) -> JsonObject:
    value = definition.get("displayProperties")
    return value if isinstance(value, dict) else {}


def _hashes(value: object) -> list[int]:
    if not isinstance(value, list):
        return []
    return list(dict.fromkeys(h for item in value if (h := _hash(item)) is not None))


def _category(activity: JsonObject, milestone: JsonObject, type_name: str) -> str:
    modes = _hashes(activity.get("activityModeTypes"))
    direct = _hash(activity.get("directActivityModeType"))
    if direct is not None:
        modes.append(direct)
    activity_type = activity.get("activityTypeHash")
    if activity_type == _RAID_TYPE or 4 in modes:
        return "掠奪任務"
    if activity_type == _DUNGEON_TYPE or 82 in modes:
        return "地城"
    if activity_type == _IRON_BANNER_TYPE or _IRON_BANNER_MODES.intersection(modes):
        return "鋼鐵旗幟"
    return type_name or ("限時活動" if milestone.get("milestoneType") == 5 else "公開里程碑")


def build_weekly_report(
    db: sqlite3.Connection, milestones: JsonObject, now: datetime
) -> WeeklyReport:
    """Do not consult static activity lists to invent current availability."""
    now = now.astimezone(UTC)
    activities: list[WeeklyActivity] = []
    notices: set[str] = set()
    weekly_windows: list[tuple[datetime, datetime]] = []

    @lru_cache(maxsize=2048)
    def definition(table: str, hash_value: int) -> JsonObject:
        item = get_definition(db, table, hash_value)
        return {} if item.get("redacted") or item.get("blacklisted") else item

    for key, live in milestones.items():
        milestone_hash = _hash(key)
        if (
            milestone_hash is None
            or not isinstance(live, dict)
            or _hash(live.get("milestoneHash")) != milestone_hash
        ):
            notices.add("部分里程碑格式異常，已略過。")
            continue
        try:
            start, end = _date(live.get("startDate")), _date(live.get("endDate"))
            if start is not None and end is not None and start >= end:
                raise ValueError("Invalid milestone window")
        except ValueError:
            notices.add("部分里程碑時間格式異常，已略過。")
            continue
        if (start is not None and start > now) or (end is not None and now >= end):
            continue
        milestone = definition("DestinyMilestoneDefinition", milestone_hash)
        if not milestone:
            notices.add("部分內容缺少可用的繁中定義，保留未提供狀態。")
        # A seven-day window comes from the response, never a local calendar.
        if start is not None and end is not None and end - start == timedelta(days=7):
            weekly_windows.append((start, end))
        milestone_display = _display(milestone)
        live_activities = live.get("activities", [])
        if not isinstance(live_activities, list):
            notices.add("部分活動格式異常，已略過。")
            live_activities = []
        entries: dict[tuple[str, str], WeeklyActivity] = {}
        for live_activity in live_activities:
            if not isinstance(live_activity, dict):
                notices.add("部分活動格式異常，已略過。")
                continue
            activity_hash = _hash(live_activity.get("activityHash"))
            if activity_hash is None:
                notices.add("部分活動格式異常，已略過。")
                continue
            activity = definition("DestinyActivityDefinition", activity_hash)
            if not activity:
                notices.add("部分內容缺少可用的繁中定義，保留未提供狀態。")
            display = _display(activity)
            original = activity.get("originalDisplayProperties") or {}
            name = (
                _text(original.get("name"))
                or _text(display.get("name"))
                or f"名稱未提供（活動 {activity_hash}）"
            )
            type_hash = _hash(activity.get("activityTypeHash"))
            type_name = (
                _text(_display(definition("DestinyActivityTypeDefinition", type_hash)).get("name"))
                if type_hash
                else ""
            )
            category = _category(activity, milestone, type_name)
            objective_hashes = _hashes(live_activity.get("challengeObjectiveHashes"))
            objectives = [definition("DestinyObjectiveDefinition", h) for h in objective_hashes]
            raid_rotation = category == "掠奪任務" and any(
                _display(objective).get("name") == _RAID_ROTATOR_TITLE for objective in objectives
            )
            section = (
                "raid_rotation"
                if raid_rotation
                else "dungeon_rotation"
                if objective_hashes and category == "地城"
                else "event"
                if category == "鋼鐵旗幟" or milestone.get("milestoneType") == 5
                else "challenge"
                if objectives
                else "other"
            )
            group_key = (category, name)
            if group_key not in entries:
                party = (activity.get("matchmaking") or {}).get("maxPlayers")
                image = _text(activity.get("pgcrImage")) or _text(milestone.get("image")) or None
                entries[group_key] = WeeklyActivity(
                    milestone_hash=milestone_hash,
                    activity_hashes=[],
                    name=name,
                    description=_text(display.get("description")),
                    category=category,
                    section=section,
                    variants=[],
                    challenges=[],
                    modifiers=[],
                    start_date=start,
                    end_date=end,
                    max_players=party if type(party) is int and party > 0 else None,
                    icon_path=_text(milestone_display.get("icon"))
                    or _text(display.get("icon"))
                    or None,
                    image_path=image,
                    image_paths=[image] if image else [],
                )
            entry = entries[group_key]
            if activity_hash in entry["activity_hashes"]:
                continue
            entry["activity_hashes"].append(activity_hash)
            if _SECTION_ORDER[section] < _SECTION_ORDER[entry["section"]]:
                entry["section"] = section
            variant = _text(display.get("name"))
            if variant and variant not in entry["variants"]:
                entry["variants"].append(variant)
            for objective_hash, objective in zip(objective_hashes, objectives):
                label = (
                    _text(_display(objective).get("description"))
                    or _text(_display(objective).get("name"))
                    or _text(objective.get("progressDescription"))
                    or f"挑戰內容未提供（Hash {objective_hash}）"
                )
                if label not in entry["challenges"]:
                    entry["challenges"].append(label)
            for modifier_hash in _hashes(live_activity.get("modifierHashes")):
                modifier = definition("DestinyActivityModifierDefinition", modifier_hash)
                label = (
                    _text(_display(modifier).get("name"))
                    or f"調整項目未提供（Hash {modifier_hash}）"
                )
                if label not in entry["modifiers"]:
                    entry["modifiers"].append(label)
        activities.extend(entries.values())
        if not entries:
            # Public quest-only milestones may supply a better official title.
            quests = milestone.get("quests") or {}
            active_quests = live.get("availableQuests") or []
            quest_displays = []
            for quest in active_quests if isinstance(active_quests, list) else []:
                if isinstance(quest, dict) and (quest_hash := _hash(quest.get("questItemHash"))):
                    quest_displays.append(_display(quests.get(str(quest_hash), {})))
            display = next((d for d in quest_displays if _text(d.get("name"))), milestone_display)
            image = _text(milestone.get("image")) or None
            activities.append(
                WeeklyActivity(
                    milestone_hash=milestone_hash,
                    activity_hashes=[],
                    name=_text(display.get("name")) or f"名稱未提供（里程碑 {milestone_hash}）",
                    description=_text(display.get("description")),
                    category="限時活動" if milestone.get("milestoneType") == 5 else "公開里程碑",
                    section="event" if milestone.get("milestoneType") == 5 else "other",
                    variants=[],
                    challenges=[],
                    modifiers=[],
                    start_date=start,
                    end_date=end,
                    max_players=None,
                    icon_path=_text(display.get("icon")) or None,
                    image_path=image,
                    image_paths=[image] if image else [],
                )
            )
    activities.sort(key=lambda entry: (_SECTION_ORDER[entry["section"]], entry["name"]))
    start, end = Counter(weekly_windows).most_common(1)[0][0] if weekly_windows else (None, None)
    return WeeklyReport(
        fetched_at=now,
        start_date=start,
        end_date=end,
        activities=activities,
        notices=sorted(notices),
    )


def read_weekly_report(
    milestones: JsonObject,
    version: str,
    vendors: JsonObject | None = None,
    *,
    root: Path = ROOT,
    now: datetime | None = None,
) -> WeeklyReport:
    with open_manifest(version, root) as db:
        current = now or datetime.now(UTC)
        report = build_weekly_report(db, milestones, current)
        report["xur"] = build_xur_inventory(db, vendors, current)
        report["xur_equipment"] = build_xur_inventory(
            db, vendors, current, vendor_hash=XUR_EQUIPMENT_HASH
        )
        report["manual_activities"] = rotations(root, db, current)
        return report


async def query_weekly(api_key: str) -> WeeklyReport:
    return await query_public_weekly(api_key, read_weekly_report)
