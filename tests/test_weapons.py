"""Synthetic weapon search, exact-version pools, and unknown-versus-zero semantics."""

import copy
import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, Mock, patch

from destiny_bot import bungie, weapons
from destiny_bot.errors import QueryError
from destiny_bot.manifest import DEFINITION_TABLES

WEAPON_HASH = 0xE0000001
ICON = "/common/destiny2_content/icons/abcdef.png"


class WeaponManifestTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        directory = self.root / "data/inspection"
        directory.mkdir(parents=True)
        (directory / "manifest.json").write_text('{"version":"test"}', encoding="utf-8")
        self.database = directory / "world.sqlite"
        with closing(sqlite3.connect(self.database)) as db, db:
            for table in DEFINITION_TABLES:
                db.execute(f'CREATE TABLE "{table}" (id INTEGER PRIMARY KEY, json TEXT)')
        self.weapon = {
            "hash": WEAPON_HASH,
            "itemType": 3,
            "equippable": True,
            "displayProperties": {"name": "測試脈衝", "icon": ICON},
            "itemTypeDisplayName": "脈衝步槍",
            "inventory": {"tierType": 5, "tierTypeName": "傳說", "bucketTypeHash": 300},
            "equippingBlock": {"ammoType": 2},
            "defaultDamageTypeHash": 400,
            "collectibleHash": 250,
            "screenshot": "/common/destiny2_content/screenshots/123.jpg",
            "stats": {
                "stats": {
                    "3614673599": {"value": 0, "displayMaximum": 100},
                    "2523465841": {"value": None, "displayMaximum": 100},
                    "4284893193": {"value": 200},
                }
            },
            "sockets": {
                "socketEntries": [
                    {"singleInitialItemHash": 100},
                    {"randomizedPlugSetHash": 200, "reusablePlugSetHash": 999},
                    {"reusablePlugSetHash": 201},
                    {"randomizedPlugSetHash": 202},
                    {"singleInitialItemHash": 105},
                    {"reusablePlugSetHash": 203},
                    {"reusablePlugSetHash": 204},
                ],
                "socketCategories": [
                    {"socketCategoryHash": 3956125808, "socketIndexes": [0]},
                    {"socketCategoryHash": 4241085061, "socketIndexes": [1, 2, 3, 4, 5]},
                    {"socketCategoryHash": 2048875504, "socketIndexes": [6]},
                ],
            },
        }
        self.put("DestinyInventoryItemDefinition", self.weapon)
        for hash_value, kind, name, tier in (
            (100, "intrinsics", "測試框架", 5),
            (101, "tubes", "測試發射器", 2),
            (111, "tubes", "測試發射器", 3),
            (102, "magazines", "測試彈匣", 2),
            (103, "frames", "測試特長甲", 2),
            (104, "frames", "測試特長乙", 2),
            (105, "frames", "固定特長", 2),
            (106, "origins", "測試本源", 2),
            (107, "shader", "不應出現的著色器", 5),
        ):
            self.put(
                "DestinyInventoryItemDefinition",
                {
                    "hash": hash_value,
                    "displayProperties": {"name": name, "description": "測試描述", "icon": ICON},
                    "plug": {"plugCategoryIdentifier": kind},
                    "inventory": {"tierType": tier},
                },
            )
        for pool, hashes in (
            (200, [101, 111, 101]),
            (201, [102]),
            (202, [103, 104]),
            (203, [106]),
            (204, [107]),
        ):
            self.put(
                "DestinyPlugSetDefinition",
                {
                    "hash": pool,
                    "reusablePlugItems": [{"plugItemHash": h} for h in hashes],
                },
            )
        self.put("DestinyCollectibleDefinition", {"hash": 250, "sourceString": "來源：測試活動"})
        self.put(
            "DestinyInventoryBucketDefinition",
            {"hash": 300, "displayProperties": {"name": "動能武器"}},
        )
        self.put(
            "DestinyDamageTypeDefinition",
            {"hash": 400, "displayProperties": {"name": "縈絲傷害", "icon": ICON}},
        )
        for hash_value, name in (
            (3614673599, "爆炸範圍"),
            (2523465841, "子彈速度"),
            (4284893193, "每分鐘發射量"),
        ):
            self.put(
                "DestinyStatDefinition", {"hash": hash_value, "displayProperties": {"name": name}}
            )

    def put(self, table, item):
        hash_value = item["hash"]
        signed = hash_value if hash_value < 2**31 else hash_value - 2**32
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute(f'INSERT OR REPLACE INTO "{table}" VALUES (?,?)', (signed, json.dumps(item)))

    def read(self, value=str(WEAPON_HASH)):
        return weapons.read_weapons(value, "test", self.root)[0]

    def test_signed_hash_all_pools_and_origin_preserve_one_weapon_version(self):
        record = self.read()
        self.assertEqual(record["name"], "測試脈衝")
        self.assertEqual(record["frame"]["name"], "測試框架")
        self.assertEqual(record["source"], "來源：測試活動")
        self.assertEqual(record["slot"], "動能武器")
        self.assertEqual(record["ammo_type"], "特殊彈藥")
        self.assertEqual(
            [c["name"] for c in record["perk_columns"]],
            ["發射器", "彈匣", "特長一", "特長二", "本源特長"],
        )
        self.assertEqual([len(c["perks"]) for c in record["perk_columns"]], [1, 1, 2, 1, 1])
        self.assertTrue(all(c["known"] for c in record["perk_columns"]))
        self.assertNotIn("不應出現的著色器", str(record))
        self.assertIn(record["icon_path"], record["image_paths"])
        self.assertFalse(any("/screenshots/" in path for path in record["image_paths"]))

    def test_zero_missing_and_no_source_remain_distinct(self):
        self.weapon.pop("collectibleHash")
        self.weapon.pop("screenshot")
        self.weapon["stats"]["stats"]["2523465841"]["value"] = False
        self.put("DestinyInventoryItemDefinition", self.weapon)
        record = self.read()
        self.assertEqual(record["stats"][0]["value"], 0)
        self.assertIsNone(record["stats"][1]["value"])
        self.assertNotIn("screenshot_path", record)
        self.assertEqual(record["source"], "未提供")

    def test_exact_name_wins_over_partial_name_and_sql_characters_are_literal(self):
        other = copy.deepcopy(self.weapon)
        other.update(hash=900)
        other["displayProperties"]["name"] = "測試脈衝延伸"
        self.put("DestinyInventoryItemDefinition", other)
        self.assertEqual(self.read("測試脈衝")["weapon_hash"], WEAPON_HASH)
        self.assertEqual(self.read("延伸")["weapon_hash"], 900)
        for name in ("%", "_", "' OR 1=1 --", "完全不存在"):
            with self.subTest(name=name), self.assertRaisesRegex(QueryError, "找不到"):
                self.read(name)

    def test_same_name_versions_have_a_stable_default_and_never_mix_pools(self):
        other = copy.deepcopy(self.weapon)
        other["hash"] = 900
        other["sockets"]["socketEntries"][3] = {"singleInitialItemHash": 105}
        self.put("DestinyInventoryItemDefinition", other)
        default = self.read("測試脈衝")
        self.assertEqual(default["weapon_hash"], 900)
        self.assertEqual(default["version_number"], 1)
        self.assertEqual([v["weapon_hash"] for v in default["versions"]], [900, WEAPON_HASH])
        choices = weapons.weapon_choices("測試", self.root)
        self.assertEqual(len(choices), 1)
        self.assertEqual(choices[0]["query"], "測試脈衝")
        self.assertEqual(
            [p["perk_hash"] for p in self.read("900")["perk_columns"][2]["perks"]], [105]
        )
        self.assertEqual(len(self.read()["perk_columns"][2]["perks"]), 2)
        precise = self.read(f"測試脈衝 {WEAPON_HASH}")
        self.assertEqual(precise["weapon_hash"], WEAPON_HASH)
        self.assertEqual(precise["version_number"], 2)
        self.assertEqual(precise["versions"], default["versions"])

    def test_name_only_prefers_source_over_lower_hash_and_keeps_source_less_versions(self):
        other = copy.deepcopy(self.weapon)
        other["hash"] = 900
        other.pop("collectibleHash")
        self.put("DestinyInventoryItemDefinition", other)
        default = self.read("測試脈衝")
        self.assertEqual(default["weapon_hash"], WEAPON_HASH)
        self.assertEqual([v["weapon_hash"] for v in default["versions"]], [WEAPON_HASH, 900])
        self.assertEqual(default["versions"][1]["source"], "未提供")
        precise = self.read("測試脈衝 900")
        self.assertEqual(precise["weapon_hash"], 900)
        self.assertEqual(precise["version_number"], 2)
        self.assertEqual(precise["versions"], default["versions"])

    def test_all_source_less_versions_still_have_a_repeatable_name_only_default(self):
        self.weapon.pop("collectibleHash")
        self.put("DestinyInventoryItemDefinition", self.weapon)
        other = copy.deepcopy(self.weapon)
        other["hash"] = 900
        self.put("DestinyInventoryItemDefinition", other)
        first, second = self.read("測試脈衝"), self.read("測試脈衝")
        self.assertEqual(first["weapon_hash"], 900)
        self.assertEqual(first["versions"], second["versions"])
        self.assertEqual(len(first["versions"]), 2)

    def test_combined_name_hash_accepts_quotes_and_rejects_a_mismatched_name(self):
        for value in (
            f'"測試脈衝" {WEAPON_HASH}',
            f"「測試脈衝」 {WEAPON_HASH}",
            f"測試脈衝（{WEAPON_HASH}）",
            f"測試脈衝 Hash:{WEAPON_HASH}",
        ):
            self.assertEqual(self.read(value)["weapon_hash"], WEAPON_HASH)
        with self.assertRaisesRegex(QueryError, "不相符"):
            self.read(f"另一把武器 {WEAPON_HASH}")
        for value in ("測試脈衝 0", f"測試脈衝 {2**32}"):
            with self.assertRaisesRegex(QueryError, "Hash 無效"):
                self.read(value)
        choice = weapons.weapon_choices(f"測試脈衝 {WEAPON_HASH}", self.root)[0]
        self.assertEqual(choice["query"], f"測試脈衝 {WEAPON_HASH}")

    def test_complete_weapon_name_with_trailing_digits_wins_over_hash_parsing(self):
        self.weapon["displayProperties"]["name"] = "測試武器 123"
        self.put("DestinyInventoryItemDefinition", self.weapon)
        self.assertEqual(self.read('"測試武器 123"')["weapon_hash"], WEAPON_HASH)
        self.assertEqual(
            weapons.weapon_choices("測試武器 123", self.root)[0]["query"], "測試武器 123"
        )

    def test_official_fullwidth_parentheses_match_without_changing_the_manifest(self):
        self.weapon["displayProperties"]["name"] = "測試武器（精通）"
        self.put("DestinyInventoryItemDefinition", self.weapon)
        before = self.database.read_bytes()
        for query in ("測試武器（精通）", "測試武器(精通)", f"測試武器（精通） {WEAPON_HASH}"):
            self.assertEqual(self.read(query)["weapon_hash"], WEAPON_HASH)
        self.assertEqual(
            weapons.weapon_choices("測試武器（精通）", self.root)[0]["query"], "測試武器（精通）"
        )
        self.assertEqual(self.database.read_bytes(), before)

    def test_all_versions_are_listed_beyond_the_autocomplete_limit(self):
        for hash_value in range(900, 932):
            other = copy.deepcopy(self.weapon)
            other["hash"] = hash_value
            self.put("DestinyInventoryItemDefinition", other)
        record = self.read("測試脈衝")
        self.assertEqual(len(record["versions"]), 33)
        self.assertEqual([v["version_number"] for v in record["versions"]], list(range(1, 34)))
        different = copy.deepcopy(self.weapon)
        different["hash"] = 950
        different["displayProperties"]["name"] = "測試脈衝延伸"
        self.put("DestinyInventoryItemDefinition", different)
        with self.assertRaisesRegex(QueryError, "多把不同名稱"):
            self.read("測試")

    def test_redacted_blacklisted_non_weapon_and_unequippable_are_excluded(self):
        for index, change in enumerate(
            ({"redacted": True}, {"blacklisted": True}, {"itemType": 19}, {"equippable": False}),
            901,
        ):
            other = copy.deepcopy(self.weapon)
            other.update(hash=index, **change)
            self.put("DestinyInventoryItemDefinition", other)
            with self.assertRaisesRegex(QueryError, "找不到"):
                self.read(str(index))
        self.assertEqual(len(weapons.weapon_choices("測試脈衝", self.root)), 1)

    def test_missing_random_pool_never_falls_back_to_an_initial_roll(self):
        self.weapon["sockets"]["socketEntries"][3] = {
            "randomizedPlugSetHash": 998,
            "singleInitialItemHash": 103,
        }
        self.put("DestinyInventoryItemDefinition", self.weapon)
        column = self.read()["perk_columns"][2]
        self.assertFalse(column["known"])
        self.assertEqual(column["perks"], [])

    def test_missing_plug_marks_pool_incomplete_while_retaining_known_entries(self):
        self.put(
            "DestinyPlugSetDefinition",
            {"hash": 202, "reusablePlugItems": [{"plugItemHash": 103}, {"plugItemHash": 998}]},
        )
        column = self.read()["perk_columns"][2]
        self.assertFalse(column["known"])
        self.assertEqual([p["perk_hash"] for p in column["perks"]], [103])

    def test_enhanced_only_pool_is_retained_and_different_icons_do_not_merge(self):
        self.put(
            "DestinyPlugSetDefinition", {"hash": 200, "reusablePlugItems": [{"plugItemHash": 111}]}
        )
        self.assertEqual(self.read()["perk_columns"][0]["perks"][0]["perk_hash"], 111)
        self.put(
            "DestinyInventoryItemDefinition",
            {
                "hash": 112,
                "displayProperties": {
                    "name": "測試發射器",
                    "icon": "/common/destiny2_content/icons/bb.png",
                },
                "inventory": {"tierType": 3},
                "plug": {"plugCategoryIdentifier": "tubes"},
            },
        )
        self.put(
            "DestinyPlugSetDefinition",
            {"hash": 200, "reusablePlugItems": [{"plugItemHash": 101}, {"plugItemHash": 112}]},
        )
        self.assertEqual(len(self.read()["perk_columns"][0]["perks"]), 2)

    def test_mixed_pools_exclude_empty_sockets_and_non_weapon_plugs(self):
        self.put(
            "DestinyInventoryItemDefinition",
            {
                "hash": 108,
                "displayProperties": {"name": "空的特點插槽", "icon": ICON},
                "plug": {"plugCategoryIdentifier": "crafting.recipes.empty_socket"},
            },
        )
        self.put(
            "DestinyPlugSetDefinition",
            {
                "hash": 202,
                "reusablePlugItems": [{"plugItemHash": h} for h in (103, 108, 107)],
            },
        )
        column = self.read()["perk_columns"][2]
        self.assertTrue(column["known"])
        self.assertEqual([perk["perk_hash"] for perk in column["perks"]], [103])

    def test_fixed_origin_is_retained_when_reusable_set_only_contains_placeholder(self):
        self.put(
            "DestinyInventoryItemDefinition",
            {
                "hash": 108,
                "displayProperties": {"name": "空的來源插槽", "icon": ICON},
                "plug": {"plugCategoryIdentifier": "crafting.recipes.empty_socket"},
            },
        )
        self.put(
            "DestinyPlugSetDefinition",
            {
                "hash": 203,
                "reusablePlugItems": [{"plugItemHash": 108}],
            },
        )
        self.weapon["sockets"]["socketEntries"][5]["singleInitialItemHash"] = 106
        self.put("DestinyInventoryItemDefinition", self.weapon)
        origin = self.read()["perk_columns"][-1]
        self.assertEqual(origin["name"], "本源特長")
        self.assertEqual([perk["perk_hash"] for perk in origin["perks"]], [106])

    def test_mismatched_manifest_is_rejected_before_data_is_used(self):
        with self.assertRaisesRegex(QueryError, "版本已過期"):
            weapons.read_weapons(str(WEAPON_HASH), "other", self.root)

    def test_input_validation_and_fullwidth_hash_normalization(self):
        self.assertEqual(weapons.parse_weapon_name(" １２３ "), "123")
        for name in ("", " ", "a" * 101, "武器\x00", "0", str(2**32)):
            with self.subTest(name=name), self.assertRaises(QueryError):
                weapons.parse_weapon_name(name)


class StaticQueryTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_manifest_is_requested_without_any_player_query(self):
        reader = Mock(return_value=["result"])
        with patch.object(
            bungie, "request", new=AsyncMock(return_value={"version": "test"})
        ) as request:
            self.assertEqual(
                await bungie.query_manifest("測試脈衝", "test-key", reader), ["result"]
            )
        request.assert_awaited_once()
        self.assertEqual(request.await_args.args[1:], ("GET", "Destiny2/Manifest/"))
        reader.assert_called_once_with("測試脈衝", "test")

    async def test_bad_manifest_response_does_not_reach_reader(self):
        for response in ([], {}, {"version": 123}):
            reader = Mock()
            with patch.object(bungie, "request", new=AsyncMock(return_value=response)):
                with self.assertRaises(QueryError):
                    await bungie.query_manifest("測試脈衝", "test-key", reader)
            reader.assert_not_called()
