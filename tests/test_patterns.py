"""Full pattern joins against a small official-shaped SQLite fixture."""

import json
import sqlite3
import unittest
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from destiny_bot import patterns
from destiny_bot.errors import QueryError
from destiny_bot.manifest import DEFINITION_TABLES, get_definition, open_manifest


class PatternCatalogueTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        folder = self.root / "data/inspection"
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_text('{"version":"test"}', encoding="utf-8")
        self.database = folder / "world.sqlite"
        with closing(sqlite3.connect(self.database)) as db, db:
            for table in DEFINITION_TABLES:
                db.execute(f'CREATE TABLE "{table}" (id INTEGER PRIMARY KEY, json BLOB)')
            definitions = [
                (
                    "DestinyInventoryItemDefinition",
                    101,
                    {
                        "hash": 101,
                        "crafting": {
                            "outputItemHash": 3000000001,
                            "failedRequirementStrings": ["尚未解鎖樣式。", "需要 DLC"],
                        },
                    },
                ),
                (
                    "DestinyInventoryItemDefinition",
                    3000000001,
                    {
                        "hash": 3000000001,
                        "itemType": 3,
                        "inventory": {"tierType": 5, "recipeItemHash": 101},
                        "displayProperties": {"name": "測試武器"},
                        "collectibleHash": 201,
                        "traitIds": ["releases.v630.season"],
                    },
                ),
                ("DestinyCollectibleDefinition", 201, {"sourceString": "官方來源原文"}),
                (
                    "DestinySeasonDefinition",
                    601,
                    {"hash": 601, "seasonNumber": 19, "displayProperties": {"name": "測試賽季"}},
                ),
                (
                    "DestinyRecordDefinition",
                    401,
                    {
                        "hash": 401,
                        "displayProperties": {"name": "測試武器"},
                        "completionInfo": {"toastStyle": 8},
                        "objectiveHashes": [501],
                    },
                ),
                (
                    "DestinyObjectiveDefinition",
                    501,
                    {"progressDescription": "解鎖樣式", "completionValue": 5},
                ),
            ]
            for table, value, definition in definitions:
                db.execute(
                    f'INSERT INTO "{table}" VALUES (?,?)',
                    (value if value < 2**31 else value - 2**32, json.dumps(definition)),
                )
        self.profile = {
            "characterCraftables": {
                "data": {"character": {"craftables": {"101": {"failedRequirementIndexes": [1]}}}}
            },
            "profileRecords": {
                "data": {
                    "records": {
                        "401": {
                            "objectives": [
                                {"objectiveHash": 501, "progress": 2, "completionValue": 5}
                            ]
                        }
                    }
                }
            },
        }
        replacement = patch.object(patterns, "ROOT", self.root)
        replacement.start()
        self.addCleanup(replacement.stop)

    def test_signed_hash_lookup_and_full_record_join(self):
        (row,) = patterns.read_pattern_records(self.profile, "test")
        self.assertEqual(row["weapon_hash"], 3000000001)
        self.assertTrue(row["pattern_unlocked"])
        self.assertEqual(row["category"], "賽季｜測試賽季")
        self.assertEqual(row["source"], "官方來源原文")
        self.assertEqual(row["pattern_progress"][0]["progress"], 2)

    def test_disabled_craftables_keep_catalogue_and_unknown_state(self):
        profile = deepcopy(self.profile)
        profile["characterCraftables"]["disabled"] = True
        (row,) = patterns.read_pattern_records(profile, "test")
        self.assertIsNone(row["pattern_unlocked"])
        self.assertEqual(row["pattern_progress"][0]["progress"], 2)

    def test_conflicting_characters_and_invalid_indexes_are_unknown(self):
        for failed in ([0], [True], [9], None):
            profile = deepcopy(self.profile)
            profile["characterCraftables"]["data"]["other"] = {
                "craftables": {"101": {"failedRequirementIndexes": failed}}
            }
            with self.subTest(failed=failed):
                self.assertIsNone(
                    patterns.read_pattern_records(profile, "test")[0]["pattern_unlocked"]
                )

    def test_ambiguous_record_names_do_not_invent_progress(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute(
                "INSERT INTO DestinyRecordDefinition SELECT 402,json FROM DestinyRecordDefinition WHERE id=401"
            )
        (row,) = patterns.read_pattern_records(self.profile, "test")
        self.assertIsNone(row["pattern_record_hash"])
        self.assertEqual(row["pattern_progress"], [])

    def test_private_record_scopes_keep_missing_distinct_from_zero(self):
        profile = deepcopy(self.profile)
        profile["profileRecords"]["disabled"] = True
        (row,) = patterns.read_pattern_records(profile, "test")
        self.assertIsNone(row["pattern_progress"][0]["progress"])
        self.assertEqual(row["pattern_progress"][0]["completion_value"], 5)

    def test_manifest_version_is_checked_and_connection_is_read_only(self):
        with self.assertRaisesRegex(QueryError, "版本"):
            patterns.read_pattern_records(self.profile, "wrong")
        with open_manifest("test", self.root) as db:
            self.assertEqual(
                get_definition(db, "DestinyInventoryItemDefinition", 3000000001)["hash"], 3000000001
            )
        with self.assertRaisesRegex(QueryError, "無法讀取"):
            with open_manifest("test", self.root) as db:
                db.execute("DELETE FROM DestinyInventoryItemDefinition")
