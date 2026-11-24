"""Manual weekly information is explicit, local and independently timestamped."""

import json
import sqlite3
import unittest
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from test_weekly import ART, populate

from destiny_bot.errors import QueryError
from destiny_bot.manual_weekly import load_manual_weekly
from destiny_bot.models import ManualWeeklyActivity
from destiny_bot.weekly import read_weekly_report

UPDATED_AT = datetime(2026, 11, 24, 7, 26, 48, tzinfo=UTC)


def manual_record(**changes) -> ManualWeeklyActivity:
    return (
        ManualWeeklyActivity(
            source="manual",
            section="manual_dungeons",
            name="人工地城甲",
            updated_at=UPDATED_AT,
            icon_path=None,
            image_path=ART,
            image_paths=[ART],
        )
        | changes
    )


def manual_data():
    return {
        "schema_version": 1,
        "sections": [
            {
                "id": "manual_dungeons",
                "updated_at": "2026-11-24T15:26:48+08:00",
                "activities": [{"name": "人工地城甲", "image_path": ART}, {"name": "人工地城乙"}],
            },
            {
                "id": "manual_grandmaster",
                "updated_at": "2026-11-23T10:00:00+08:00",
                "activities": [{"name": "人工警報甲"}],
            },
        ],
    }


class ManualWeeklyTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "assets").mkdir()
        self.path = self.root / "assets/weekly-manual.json"

    def write(self, data):
        self.path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def test_content_order_source_and_each_sections_update_time_are_preserved(self):
        self.write(manual_data())
        with patch("destiny_bot.bungie.request") as request:
            records = load_manual_weekly(self.root)
        request.assert_not_called()
        self.assertEqual(
            [row["name"] for row in records], ["人工地城甲", "人工地城乙", "人工警報甲"]
        )
        self.assertTrue(all(row["source"] == "manual" for row in records))
        self.assertEqual(records[0]["updated_at"], UPDATED_AT)
        self.assertNotEqual(records[0]["updated_at"], records[-1]["updated_at"])
        self.assertEqual(records[0]["image_paths"], [ART])
        self.assertIsNone(records[1]["image_path"])

    def test_missing_file_or_explicit_empty_sections_do_not_invent_content(self):
        self.assertEqual(load_manual_weekly(self.root), [])
        self.write({"schema_version": 1, "sections": []})
        self.assertEqual(load_manual_weekly(self.root), [])

    def test_invalid_content_has_a_safe_actionable_error(self):
        invalid = [[], {"schema_version": 2}, {"schema_version": 1, "sections": None}]
        for changes in (
            {"id": "unrecognized"},
            {"updated_at": "2026-11-24T15:26:48"},
            {"activities": "not-a-list"},
            {"activities": [{"name": ""}]},
            {"activities": [{"name": "private content", "image_path": 7}]},
        ):
            data = manual_data()
            data["sections"][0].update(changes)
            invalid.append(data)
        duplicate = manual_data()
        duplicate["sections"].append(duplicate["sections"][0])
        invalid.append(duplicate)
        for data in invalid:
            with self.subTest(data=data):
                self.write(data)
                with self.assertRaisesRegex(QueryError, "weekly-manual.json") as error:
                    load_manual_weekly(self.root)
                self.assertNotIn("private content", str(error.exception))

    def test_query_time_and_missing_public_milestones_do_not_change_manual_information(self):
        self.write(manual_data())
        inspection = self.root / "data/inspection"
        inspection.mkdir(parents=True)
        (inspection / "manifest.json").write_text('{"version":"synthetic"}', encoding="utf-8")
        with closing(sqlite3.connect(inspection / "world.sqlite")) as db:
            populate(db)
        for now in (datetime(2026, 11, 24, tzinfo=UTC), datetime(2027, 1, 1, tzinfo=UTC)):
            report = read_weekly_report({}, "synthetic", root=self.root, now=now)
            self.assertEqual(report["activities"], [])
            self.assertEqual(report["manual_activities"][0]["updated_at"], UPDATED_AT)
            self.assertEqual(report["manual_activities"][0]["name"], "人工地城甲")
