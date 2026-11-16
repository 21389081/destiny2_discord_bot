"""Catalyst catalogue, public attachment delivery and rendering boundaries."""

import json
import sqlite3
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, Mock, patch

from destiny_bot import catalysts, discord_bot
from destiny_bot.catalysts import read_catalyst_records
from destiny_bot.errors import QueryError
from destiny_bot.rendering.catalyst_card import build_catalyst_html, split_catalyst_records


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "data/inspection").mkdir(parents=True)
        (self.root / "assets").mkdir()
        (self.root / "data/inspection/manifest.json").write_text('{"version":"test"}')
        (self.root / "assets/catalyst-weapons.json").write_text(
            '{"recordToWeapon":{"20":30,"21":30,"22":30}}'
        )
        db = sqlite3.connect(self.root / "data/inspection/world.sqlite")
        for table in (
            "DestinyPresentationNodeDefinition",
            "DestinyRecordDefinition",
            "DestinyObjectiveDefinition",
            "DestinyInventoryItemDefinition",
        ):
            db.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY, json BLOB)")

        def insert(table, h, data):
            db.execute(
                f"INSERT INTO {table} VALUES (?,?)",
                (h if h < 2**31 else h - 2**32, json.dumps(data)),
            )

        insert(
            "DestinyPresentationNodeDefinition",
            2744330515,
            {"hash": 2744330515, "children": {"presentationNodes": [{"presentationNodeHash": 10}]}},
        )
        insert(
            "DestinyPresentationNodeDefinition",
            10,
            {
                "hash": 10,
                "displayProperties": {"name": "動能武器"},
                "children": {"records": [{"recordHash": h} for h in (20, 21, 22)]},
            },
        )
        for h in (20, 21, 22):
            insert(
                "DestinyRecordDefinition",
                h,
                {
                    "displayProperties": {"name": "[PLACEHOLDER]", "description": "完成條件"},
                    "objectiveHashes": [40],
                },
            )
        insert(
            "DestinyInventoryItemDefinition",
            30,
            {
                "hash": 30,
                "itemType": 3,
                "inventory": {"tierType": 6},
                "displayProperties": {
                    "name": "官方武器",
                    "icon": "/common/destiny2_content/icons/a.jpg",
                },
            },
        )
        insert(
            "DestinyObjectiveDefinition",
            40,
            {"progressDescription": "已擊敗目標", "completionValue": 500},
        )
        db.commit()
        db.close()
        self.profile = {
            "profileRecords": {
                "data": {
                    "records": {
                        "20": {
                            "state": 28,
                            "objectives": [
                                {"objectiveHash": 40, "progress": 0, "completionValue": 500}
                            ],
                        },
                        "21": {
                            "state": 4,
                            "objectives": [
                                {"objectiveHash": 40, "progress": 17, "completionValue": 500}
                            ],
                        },
                    }
                }
            }
        }
        self.patch = patch.object(catalysts, "ROOT", self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_full_catalogue_keeps_hidden_and_missing_without_inventing_zero(self):
        rows = read_catalyst_records(self.profile, "test")
        self.assertEqual(len(rows), 3)
        self.assertEqual([r["weapon_name"] for r in rows], ["官方武器"] * 3)
        self.assertEqual([r["objective_details"][0]["progress"] for r in rows], [0, 17, None])
        self.assertEqual(rows[2]["objective_details"][0]["completion_value"], 500)
        self.assertEqual(rows[0]["completion_description"], "完成條件")

    def test_players_do_not_share_objective_values(self):
        first = read_catalyst_records(self.profile, "test")
        other = deepcopy(self.profile)
        other["profileRecords"]["data"]["records"]["20"]["objectives"][0]["progress"] = 99
        second = read_catalyst_records(other, "test")
        self.assertEqual(first[0]["objective_details"][0]["progress"], 0)
        self.assertEqual(second[0]["objective_details"][0]["progress"], 99)

    def test_private_records_and_manifest_mismatch_are_rejected(self):
        with self.assertRaises(QueryError):
            read_catalyst_records({"profileRecords": {"privacy": 1}}, "test")
        with self.assertRaises(QueryError):
            read_catalyst_records(self.profile, "old")


class MarkupTests(unittest.TestCase):
    def row(self, n=1):
        return {
            "record_hash": 1,
            "category": "動能武器",
            "weapon_name": "武器",
            "completion_description": "完成 <條件>",
            "objective_details": [
                {"description": "插入催化劑", "progress": n, "completion_value": 2}
            ],
        }

    def test_insertion_threshold_is_strict_and_missing_is_not_red(self):
        for n in (0, 1):
            self.assertIn("insertion-square red", build_catalyst_html("玩家", [self.row(n)]))
        for n in (2, 4):
            self.assertIn("insertion-square green", build_catalyst_html("玩家", [self.row(n)]))
        missing = build_catalyst_html("玩家", [self.row(None)])
        self.assertNotIn('class="insertion-square', missing)
        self.assertIn("<b>未提供</b>", missing)

    def test_user_text_is_escaped_and_template_markers_remain_literal(self):
        markup = build_catalyst_html("<script>alert(1)</script>{{sections}}", [self.row()])
        self.assertNotIn("<script>", markup)
        self.assertIn("&lt;script&gt;", markup)
        self.assertIn("{{sections}}", markup)
        self.assertIn("完成 &lt;條件&gt;", markup)
        self.assertEqual(markup.count('<article class="item"'), 1)
        self.assertNotIn("<footer>", markup)
        self.assertNotIn('<div class="summary">', markup)

    def test_overcompletion_keeps_raw_count_but_caps_bar(self):
        row = self.row()
        row["objective_details"] = [
            {"description": "擊敗目標", "progress": 532, "completion_value": 500}
        ]
        markup = build_catalyst_html("玩家", [row])
        self.assertIn("532 / 500", markup)
        self.assertIn("width:100.0000%", markup)

    def test_missing_goal_remains_distinct_from_zero(self):
        row = self.row()
        row["objective_details"] = [
            {"description": "擊敗目標", "progress": None, "completion_value": 500}
        ]
        markup = build_catalyst_html("玩家", [row])
        self.assertIn("未提供 / 500", markup)
        self.assertNotIn('<div class="goal-track">', markup)


class CategoryCardTests(unittest.TestCase):
    def test_three_categories_keep_all_records_once_in_official_order(self):
        rows = [
            {"record_hash": 1, "category": "威能武器"},
            {"record_hash": 2, "category": "動能武器"},
            {"record_hash": 3, "category": "能量武器"},
            {"record_hash": 4, "category": "動能武器"},
        ]
        groups = split_catalyst_records(rows)
        self.assertEqual(
            [[r["record_hash"] for r in group] for group in groups], [[2, 4], [3], [1]]
        )
        self.assertEqual(len([r for g in groups for r in g]), len(rows))

    def test_empty_categories_are_skipped_and_future_category_is_not_lost(self):
        rows = [
            {"record_hash": 1, "category": "動能武器"},
            {"record_hash": 2, "category": "未來分類"},
        ]
        self.assertEqual(split_catalyst_records(rows), [[rows[0]], [rows[1]]])
        with self.assertRaises(QueryError):
            split_catalyst_records([])

    def test_each_image_only_names_its_own_category(self):
        row = {
            "record_hash": 1,
            "category": "能量武器",
            "weapon_name": "武器",
            "completion_description": "完成條件",
            "objective_details": [],
        }
        markup = build_catalyst_html("玩家", [row])
        self.assertIn('<div class="subtitle">能量武器</div>', markup)
        self.assertNotIn("<h2>動能武器</h2>", markup)
        self.assertNotIn("<h2>威能武器</h2>", markup)


class DiscordAttachmentTests(unittest.IsolatedAsyncioTestCase):
    def interaction(self):
        return Mock(
            response=Mock(defer=AsyncMock(), send_message=AsyncMock()),
            edit_original_response=AsyncMock(),
            filesize_limit=10_000_000,
        )

    async def test_command_defers_publicly_uploads_png_and_removes_temporary_files(self):
        interaction = self.interaction()
        created = []
        png = b"\x89PNG\r\n\x1a\n-test"

        async def render(player, records, directory):
            paths = []
            for index in range(1, 4):
                path = Path(directory) / f"catalysts-{index}.png"
                path.write_bytes(png + bytes([index]))
                created.append(path)
                paths.append(path)
            return paths

        uploaded = []

        async def upload(**kwargs):
            self.assertIsNone(kwargs["view"])
            self.assertIsNone(kwargs["embed"])
            self.assertEqual(
                [f.filename for f in kwargs["attachments"]],
                ["catalysts-1.png", "catalysts-2.png", "catalysts-3.png"],
            )
            uploaded.extend(file.fp.read() for file in kwargs["attachments"])

        interaction.edit_original_response.side_effect = upload
        with (
            patch.object(discord_bot, "load_api_key", return_value="test"),
            patch.object(discord_bot, "query_catalysts", new=AsyncMock(return_value=[{}])),
            patch.object(discord_bot, "render_catalyst_cards", side_effect=render),
        ):
            await discord_bot.catalysts.callback(interaction, "玩家#1234")
        interaction.response.defer.assert_awaited_once_with(thinking=True, ephemeral=False)
        self.assertEqual(uploaded, [png + bytes([i]) for i in range(1, 4)])
        self.assertFalse(created[0].parent.exists())

    async def test_oversized_png_is_not_uploaded_and_is_cleaned_up(self):
        interaction = self.interaction()
        interaction.filesize_limit = 1
        created = []

        async def render(player, records, directory):
            small = Path(directory) / "catalysts-1.png"
            small.write_bytes(b"x")
            path = Path(directory) / "catalysts-2.png"
            path.write_bytes(b"oversized")
            created.extend([small, path])
            return [small, path]

        with (
            patch.object(discord_bot, "load_api_key", return_value="test"),
            patch.object(discord_bot, "query_catalysts", new=AsyncMock(return_value=[])),
            patch.object(discord_bot, "render_catalyst_cards", side_effect=render),
        ):
            await discord_bot.catalysts.callback(interaction, "玩家#1234")
        kwargs = interaction.edit_original_response.await_args.kwargs
        self.assertIn("附件大小限制", kwargs["content"])
        self.assertNotIn("attachments", kwargs)
        self.assertFalse(created[0].parent.exists())

    async def test_query_failure_returns_safe_message_without_rendering(self):
        interaction = self.interaction()
        with (
            patch.object(discord_bot, "load_api_key", return_value="test"),
            patch.object(
                discord_bot,
                "query_catalysts",
                new=AsyncMock(side_effect=QueryError("公開資料受限")),
            ),
            patch.object(discord_bot, "render_catalyst_cards", new=AsyncMock()) as render,
        ):
            await discord_bot.catalysts.callback(interaction, "玩家#1234")
        render.assert_not_awaited()
        interaction.edit_original_response.assert_awaited_once_with(content="公開資料受限")


if __name__ == "__main__":
    unittest.main()
