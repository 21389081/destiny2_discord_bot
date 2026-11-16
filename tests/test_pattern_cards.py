"""Pattern progress ambiguity and image delivery regressions."""

import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from destiny_bot import discord_bot
from destiny_bot.patterns import resolve_pattern_progress
from destiny_bot.rendering.pattern_card import (
    build_pattern_html,
    pattern_display_records,
    split_pattern_records,
)


class PatternProgressTests(unittest.TestCase):
    def progress(self, scopes):
        return resolve_pattern_progress(
            {"hash": 1, "objectiveHashes": [10]}, scopes, lambda h: {"completionValue": 5}
        )

    def state(self, n):
        return {"1": {"objectives": [{"objectiveHash": 10, "progress": n, "completionValue": 5}]}}

    def test_zero_is_valid_but_missing_or_conflicting_is_unknown(self):
        self.assertEqual(self.progress([self.state(0)])[0]["progress"], 0)
        self.assertEqual(self.progress([self.state(2), self.state(2)])[0]["progress"], 2)
        self.assertIsNone(self.progress([])[0]["progress"])
        self.assertIsNone(self.progress([self.state(2), self.state(3)])[0]["progress"])
        self.assertIsNone(self.progress([self.state(2), {"1": {"objectives": []}}])[0]["progress"])


class ForgingCardTests(unittest.TestCase):
    def row(self, i=1, rarity="傳說", category="賽季 A"):
        return {
            "name": f"武器{i}",
            "weapon_hash": i,
            "rarity": rarity,
            "category": category,
            "category_order": 1,
            "pattern_unlocked": False,
            "pattern_progress": [{"description": "解鎖樣式", "progress": 2, "completion_value": 5}],
        }

    def test_singleton_exotic_only_appears_in_summary_and_mixed_is_preserved(self):
        rows = [self.row(), self.row(2, "異域"), self.row(3, "異域", "DLC B")]
        shown = pattern_display_records(rows)
        self.assertEqual([r["weapon_hash"] for r in shown], [1, 2, 2, 3])
        self.assertEqual(shown[-1]["category"], "異域任務")
        self.assertEqual(rows[-1]["category"], "DLC B")

    def test_four_cards_preserve_all_pattern_display_records(self):
        rows = [self.row(i) for i in range(250)]
        groups = split_pattern_records(rows)
        self.assertEqual(len(groups), 4)
        self.assertCountEqual([r["weapon_hash"] for g in groups for r in g], list(range(250)))

    def test_balanced_boundaries_keep_small_categories_together(self):
        rows = [self.row(i, category=f"賽季 {i // 4}") for i in range(32)]
        groups = split_pattern_records(rows)
        self.assertEqual(len(groups), 4)
        for left, right in zip(groups, groups[1:]):
            self.assertNotEqual(left[-1]["category"], right[0]["category"])
        self.assertEqual(
            [r["weapon_hash"] for g in groups for r in g],
            [r["weapon_hash"] for r in pattern_display_records(rows)],
        )

    def test_markup_has_raw_progress_and_unknown_is_not_zero(self):
        row = self.row()
        markup = build_pattern_html("<玩家>", [row])
        self.assertIn("&lt;玩家&gt;", markup)
        self.assertIn("2 / 5", markup)
        self.assertIn("40.0000%", markup)
        row["pattern_progress"] = []
        markup = build_pattern_html("玩家", [row])
        self.assertIn("未提供數值進度", markup)
        self.assertNotIn("0 / 5", markup)


class ForgingDeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_public_upload_and_cleanup(self):
        interaction = Mock(
            response=Mock(defer=AsyncMock(), send_message=AsyncMock()),
            edit_original_response=AsyncMock(),
            filesize_limit=100000,
        )
        created = []

        async def render(player, records, directory):
            paths = []
            for i in (1, 2, 3, 4):
                path = Path(directory) / f"forging-{i}.png"
                path.write_bytes(bytes([i]))
                paths.append(path)
            created.extend(paths)
            return paths

        async def upload(**kwargs):
            self.assertEqual(
                [f.fp.read() for f in kwargs["attachments"]], [bytes([i]) for i in (1, 2, 3, 4)]
            )
            self.assertIsNone(kwargs["view"])

        interaction.edit_original_response.side_effect = upload
        with (
            patch.object(discord_bot, "load_api_key", return_value="test"),
            patch.object(discord_bot, "query_patterns", new=AsyncMock(return_value=[])),
            patch.object(discord_bot, "render_pattern_cards", side_effect=render),
        ):
            await discord_bot.forging.callback(interaction, "玩家#1234")
        interaction.response.defer.assert_awaited_once_with(thinking=True, ephemeral=False)
        self.assertTrue(all(not p.parent.exists() for p in created))


if __name__ == "__main__":
    unittest.main()
