"""Public weekly data rules, using synthetic offline Manifest tables."""

import json
import sqlite3
import unittest
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, Mock, patch

from destiny_bot import bungie, weekly
from destiny_bot.errors import QueryError
from destiny_bot.models import WeeklyActivity, WeeklyReport

NOW = datetime(2026, 11, 21, 12, tzinfo=UTC)
START = "2026-11-17T17:00:00Z"
END = "2026-11-24T17:00:00Z"
ART = "/img/destiny_content/pgcr/raid_synthetic.jpg"
ICON = "/common/destiny2_content/icons/DestinyMilestoneDefinition_abcdef.png"
TABLES = (
    "DestinyMilestoneDefinition",
    "DestinyActivityDefinition",
    "DestinyActivityTypeDefinition",
    "DestinyObjectiveDefinition",
    "DestinyActivityModifierDefinition",
)


def put(db, table, hash_value, **definition):
    signed = hash_value if hash_value < 2**31 else hash_value - 2**32
    db.execute(
        f"INSERT OR REPLACE INTO {table} VALUES (?,?)",
        (signed, json.dumps({"hash": hash_value, **definition}, ensure_ascii=False)),
    )


def populate(db):
    for table in TABLES:
        db.execute(f"CREATE TABLE {table}(id INTEGER PRIMARY KEY, json TEXT)")
    put(
        db,
        "DestinyMilestoneDefinition",
        4000000000,
        displayProperties={"name": "測試掠奪任務", "description": "官方描述", "icon": ICON},
        milestoneType=3,
    )
    for hash_value, variant in ((3000000000, "標準"), (3000000001, "大師")):
        put(
            db,
            "DestinyActivityDefinition",
            hash_value,
            displayProperties={"name": f"測試掠奪任務: {variant}", "description": "前往星空。"},
            originalDisplayProperties={"name": "測試掠奪任務"},
            activityTypeHash=2043403989,
            pgcrImage=ART,
            matchmaking={"maxPlayers": 6},
            challenges=[{"objectiveHash": 11}],
            modifiers=[{"activityModifierHash": 21}],
        )
    put(
        db,
        "DestinyObjectiveDefinition",
        11,
        displayProperties={"name": "每週掠奪任務挑戰", "description": "完成這項掠奪任務。"},
    )
    put(db, "DestinyObjectiveDefinition", 12, displayProperties={"description": "完成所有遭遇戰。"})
    put(db, "DestinyActivityModifierDefinition", 21, displayProperties={"name": "靜態但未啟用"})
    put(db, "DestinyActivityModifierDefinition", 22, displayProperties={"name": "本週調整項目"})
    db.commit()


def live_milestone(*, challenges=None, start=START, end=END):
    return {
        "4000000000": {
            "milestoneHash": 4000000000,
            "startDate": start,
            "endDate": end,
            "activities": [
                {
                    "activityHash": h,
                    "challengeObjectiveHashes": challenges if challenges is not None else [11],
                    "modifierHashes": [22],
                }
                for h in (3000000000, 3000000001)
            ],
        }
    }


def activity_record(**changes) -> WeeklyActivity:
    return (
        WeeklyActivity(
            milestone_hash=4000000000,
            activity_hashes=[3000000000],
            name="測試掠奪任務",
            description="前往星空，完成本週挑戰。",
            category="掠奪任務",
            section="raid_rotation",
            variants=["測試掠奪任務: 標準"],
            challenges=["完成這項掠奪任務。"],
            modifiers=["本週調整項目"],
            start_date=datetime.fromisoformat(START),
            end_date=datetime.fromisoformat(END),
            max_players=6,
            icon_path=ICON,
            image_path=ART,
            image_paths=[ART],
        )
        | changes
    )


def report_fixture(activities=None) -> WeeklyReport:
    return WeeklyReport(
        fetched_at=NOW,
        start_date=datetime.fromisoformat(START),
        end_date=datetime.fromisoformat(END),
        activities=activities if activities is not None else [activity_record()],
        notices=[],
    )


class WeeklyRulesTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        populate(self.db)

    def report(self, payload=None):
        return weekly.build_weekly_report(
            self.db, payload if payload is not None else live_milestone(), NOW
        )

    def test_rotator_requires_live_objective_and_merges_only_official_variants(self):
        report = self.report()
        (activity,) = report["activities"]
        self.assertEqual(activity["section"], "raid_rotation")
        self.assertEqual(activity["name"], "測試掠奪任務")
        self.assertEqual(activity["activity_hashes"], [3000000000, 3000000001])
        self.assertEqual(len(activity["variants"]), 2)
        self.assertEqual(activity["modifiers"], ["本週調整項目"])
        self.assertEqual(activity["challenges"], ["完成這項掠奪任務。"])
        self.assertEqual(activity["image_path"], ART)
        self.assertEqual(activity["max_players"], 6)
        for active, section in (([], "other"), ([12], "challenge"), ([98], "challenge")):
            with self.subTest(active=active):
                entry = self.report(live_milestone(challenges=active))["activities"][0]
                self.assertEqual(entry["section"], section)

    def test_dungeon_and_iron_banner_are_added_only_when_returned_live(self):
        base = self.report()
        self.assertNotIn("地城", [entry["category"] for entry in base["activities"]])
        self.assertNotIn("鋼鐵旗幟", [entry["category"] for entry in base["activities"]])
        put(self.db, "DestinyObjectiveDefinition", 13, displayProperties={"name": "每週地城挑戰"})
        for activity_type, objective, expected, section in (
            (608898761, 13, "地城", "dungeon_rotation"),
            (608898761, 12, "地城", "dungeon_rotation"),
            (2371050408, 12, "鋼鐵旗幟", "event"),
        ):
            put(
                self.db,
                "DestinyActivityDefinition",
                50,
                activityTypeHash=activity_type,
                displayProperties={"name": "活動"},
            )
            payload = live_milestone()
            payload["4000000000"]["activities"] = [
                {"activityHash": 50, "challengeObjectiveHashes": [objective]}
            ]
            entry = self.report(payload)["activities"][0]
            self.assertEqual((entry["category"], entry["section"]), (expected, section))

    def test_expired_future_invalid_and_naive_windows_are_not_current(self):
        for start, end in (
            (START, NOW.isoformat()),
            ("2026-11-22T17:00:00Z", END),
            (END, START),
            ("not-a-date", END),
            ("2026-11-17T17:00:00", END),
        ):
            with self.subTest(start=start, end=end):
                self.assertEqual(
                    self.report(live_milestone(start=start, end=end))["activities"], []
                )

    def test_missing_dates_stay_unknown_and_empty_response_does_not_invent_activities(self):
        report = self.report(live_milestone(start=None, end=None))
        self.assertIsNone(report["start_date"])
        self.assertIsNone(report["end_date"])
        self.assertIsNone(report["activities"][0]["end_date"])
        self.assertEqual(self.report({})["activities"], [])

    def test_missing_definition_and_mismatched_hash_do_not_become_rotators(self):
        payload = live_milestone()
        payload["4000000000"]["activities"] = [
            {"activityHash": 99, "challengeObjectiveHashes": [98]}
        ]
        report = self.report(payload)
        entry = report["activities"][0]
        self.assertEqual(entry["section"], "challenge")
        self.assertIn("名稱未提供", entry["name"])
        self.assertEqual(entry["challenges"], ["挑戰內容未提供（Hash 98）"])
        self.assertTrue(report["notices"])
        payload["4000000000"]["milestoneHash"] = 2
        self.assertEqual(self.report(payload)["activities"], [])

    def test_missing_or_hidden_active_modifier_definitions_keep_hash_and_unknown_label(self):
        put(
            self.db,
            "DestinyActivityModifierDefinition",
            23,
            displayProperties={"name": "隱藏內容"},
            redacted=True,
        )
        payload = live_milestone()
        for activity in payload["4000000000"]["activities"]:
            activity["modifierHashes"] = [22, 23, 99]
        entry = self.report(payload)["activities"][0]
        self.assertEqual(
            entry["modifiers"],
            [
                "本週調整項目",
                "調整項目未提供（Hash 23）",
                "調整項目未提供（Hash 99）",
            ],
        )

    def test_quest_only_event_uses_only_active_quest_display_properties(self):
        put(
            self.db,
            "DestinyMilestoneDefinition",
            40,
            milestoneType=5,
            displayProperties={"name": "活動總稱"},
            quests={
                "41": {"displayProperties": {"name": "本週活動", "description": "本週內容"}},
                "42": {"displayProperties": {"name": "尚未回傳的活動"}},
            },
        )
        report = self.report(
            {"40": {"milestoneHash": 40, "availableQuests": [{"questItemHash": 41}]}}
        )
        (entry,) = report["activities"]
        self.assertEqual(entry["name"], "本週活動")
        self.assertEqual(entry["section"], "event")
        self.assertIsNone(entry["image_path"])

    def test_manifest_version_is_checked_and_official_database_is_read_only(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            inspection = root / "data/inspection"
            inspection.mkdir(parents=True)
            (inspection / "manifest.json").write_text('{"version":"synthetic"}', encoding="utf-8")
            with closing(sqlite3.connect(inspection / "world.sqlite")) as destination:
                self.db.backup(destination)
            report = weekly.read_weekly_report(live_milestone(), "synthetic", root=root, now=NOW)
            self.assertEqual(report["activities"][0]["section"], "raid_rotation")
            with self.assertRaisesRegex(QueryError, "過期"):
                weekly.read_weekly_report(live_milestone(), "other", root=root, now=NOW)
            with weekly.open_manifest("synthetic", root) as db:
                with self.assertRaises(sqlite3.OperationalError):
                    db.execute("DELETE FROM DestinyActivityDefinition")


class WeeklyTransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_manifest_public_milestones_and_public_sales_are_requested(self):
        reader = Mock(return_value="report")
        payload = live_milestone()
        with patch.object(
            bungie, "request", new=AsyncMock(side_effect=[{"version": "synthetic"}, payload, {}])
        ) as request:
            self.assertEqual(await bungie.query_public_weekly("test-key", reader), "report")
        reader.assert_called_once_with(payload, "synthetic", {})
        self.assertEqual(
            [call.args[1:] for call in request.await_args_list],
            [
                ("GET", "Destiny2/Manifest/"),
                ("GET", "Destiny2/Milestones/"),
                ("GET", "Destiny2/Vendors/?components=400,402"),
            ],
        )

    async def test_bad_payloads_and_timeouts_are_safe_and_do_not_reach_reader(self):
        for responses in (({"version": ""}, {}), ({"version": "test"}, [])):
            reader = Mock()
            with patch.object(bungie, "request", new=AsyncMock(side_effect=responses)):
                with self.assertRaisesRegex(QueryError, "格式異常"):
                    await bungie.query_public_weekly("test-key", reader)
            reader.assert_not_called()
        with patch.object(
            bungie, "request", new=AsyncMock(side_effect=TimeoutError("secret upstream"))
        ):
            with self.assertRaisesRegex(QueryError, "逾時") as error:
                await bungie.query_public_weekly("test-key", Mock())
        self.assertNotIn("secret upstream", str(error.exception))

    async def test_vendor_failure_preserves_activities_and_does_not_expose_details(self):
        for failure in (QueryError("private detail"), TimeoutError("private detail"), []):
            reader = Mock(return_value="report")
            with (
                self.subTest(failure=type(failure).__name__),
                patch.object(
                    bungie, "request", new=AsyncMock(side_effect=[{"version": "test"}, {}, failure])
                ),
            ):
                self.assertEqual(await bungie.query_public_weekly("test-key", reader), "report")
            reader.assert_called_once_with({}, "test", None)
