"""Explicit administrator-maintained weekly activities, without API lookups."""

import json
from datetime import UTC, datetime
from pathlib import Path

from .config import ROOT
from .errors import QueryError
from .models import ManualWeeklyActivity

MANUAL_SECTIONS = {
    "manual_dungeons": "本週地城",
    "manual_grandmaster": "宗師先鋒隊警報",
}


def load_manual_weekly(root: Path = ROOT) -> list[ManualWeeklyActivity]:
    path = root / "assets/weekly-manual.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        raise QueryError("人工週報設定無法讀取，請管理者檢查 assets/weekly-manual.json。") from exc
    try:
        if not isinstance(data, dict) or data.get("schema_version") != 1:
            raise ValueError("Unsupported manual weekly format")
        sections = data.get("sections")
        if not isinstance(sections, list):
            raise ValueError("Missing manual sections")
        records: list[ManualWeeklyActivity] = []
        seen = set()
        for section in sections:
            if not isinstance(section, dict):
                raise ValueError("Invalid manual section")
            section_id = section.get("id")
            if (
                not isinstance(section_id, str)
                or section_id not in MANUAL_SECTIONS
                or section_id in seen
            ):
                raise ValueError("Invalid or duplicated manual section")
            seen.add(section_id)
            updated_at = datetime.fromisoformat(section["updated_at"])
            if updated_at.tzinfo is None or updated_at.utcoffset() is None:
                raise ValueError("Manual update time needs a timezone")
            activities = section.get("activities")
            if not isinstance(activities, list):
                raise ValueError("Missing manual activities")
            for activity in activities:
                if not isinstance(activity, dict):
                    raise ValueError("Invalid manual activity")
                name = activity.get("name")
                image_path = activity.get("image_path")
                if not isinstance(name, str) or not name.strip():
                    raise ValueError("Manual activity needs a name")
                if image_path is not None and not isinstance(image_path, str):
                    raise ValueError("Invalid manual image path")
                records.append(
                    ManualWeeklyActivity(
                        source="manual",
                        section=section_id,
                        name=name.strip(),
                        updated_at=updated_at.astimezone(UTC),
                        icon_path=None,
                        image_path=image_path or None,
                        image_paths=[image_path] if image_path else [],
                    )
                )
        return records
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        raise QueryError("人工週報設定格式異常，請管理者檢查 assets/weekly-manual.json。") from exc
