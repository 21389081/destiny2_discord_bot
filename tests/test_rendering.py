"""Rendering limits plus opt-in real Chromium checks (DESTINY_RENDER_TESTS=1)."""

import asyncio
import base64
import os
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from test_weapon_cards import weapon_record

from destiny_bot.errors import QueryError
from destiny_bot.rendering import browser, catalyst_card, pattern_card, weapon_card

ICON = "/common/destiny2_content/icons/abcdef.png"


class RenderLimitTests(unittest.IsolatedAsyncioTestCase):
    async def test_render_timeout_returns_readable_error_and_releases_slot(self):
        async def delayed(records):
            await asyncio.sleep(1)

        slots = asyncio.Semaphore(2)
        with (
            patch.object(browser, "load_icons", side_effect=delayed),
            patch.object(browser, "_RENDER_TIMEOUT", 0.01),
            patch.object(browser, "_RENDER_SLOTS", slots),
        ):
            with self.assertRaisesRegex(QueryError, "製圖逾時"):
                await browser.render_card_pages(
                    "玩家", [], [], ".", lambda *args: "", "test", "催化劑"
                )
            # Both permits can be reacquired immediately after cancellation.
            async with asyncio.timeout(0.1):
                await slots.acquire()
                await slots.acquire()

    async def test_at_most_two_render_jobs_run_at_once(self):
        active, peak = 0, 0

        async def observe(records):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.01)
            active -= 1
            raise QueryError("stop before browser launch")

        with (
            patch.object(browser, "load_icons", side_effect=observe),
            patch.object(browser, "_RENDER_SLOTS", asyncio.Semaphore(2)),
        ):
            results = await asyncio.gather(
                *(
                    browser.render_card_pages(
                        "玩家", [], [], ".", lambda *args: "", "test", "催化劑"
                    )
                    for _ in range(6)
                ),
                return_exceptions=True,
            )
        self.assertEqual(peak, 2)
        self.assertTrue(all(isinstance(result, QueryError) for result in results))


@unittest.skipUnless(
    os.environ.get("DESTINY_RENDER_TESTS") == "1", "set DESTINY_RENDER_TESTS=1 for Chromium"
)
class ChromiumTests(unittest.IsolatedAsyncioTestCase):
    async def test_damaged_icons_render_exactly_like_placeholders_for_all_commands(self):
        corrupt = (
            "data:image/png;base64,"
            + base64.b64encode(bytes.fromhex("89504e470d0a1a0a") + b"truncated").decode()
        )
        cases = [
            (weapon_card.render_weapon_cards, weapon_record()),
            (
                catalyst_card.render_catalyst_cards,
                {
                    "record_hash": 1,
                    "weapon_name": "圖示測試",
                    "icon_path": ICON,
                    "category": "動能武器",
                    "completion_description": "完成條件",
                    "objective_details": [],
                },
            ),
            (
                pattern_card.render_pattern_cards,
                {
                    "weapon_hash": 1,
                    "name": "圖示測試",
                    "icon_path": ICON,
                    "category": "測試賽季",
                    "category_order": 1,
                    "rarity": "傳說",
                    "pattern_unlocked": None,
                    "pattern_progress": [],
                },
            ),
        ]
        for render, record in cases:
            with self.subTest(render=render.__name__), TemporaryDirectory() as directory:
                output = Path(directory)
                for name in ("broken", "missing"):
                    (output / name).mkdir()
                with (
                    patch.object(
                        browser, "load_icons", new=AsyncMock(return_value={ICON: corrupt})
                    ),
                    patch.object(browser, "discard_icon") as discard,
                ):
                    (broken,) = await render("測試#1234", [record], output / "broken")
                    discard.assert_called_once_with(ICON)
                with patch.object(browser, "load_icons", new=AsyncMock(return_value={})):
                    (missing,) = await render("測試#1234", [record], output / "missing")
                self.assertEqual(broken.read_bytes(), missing.read_bytes())
                self.assertEqual(struct.unpack(">I", broken.read_bytes()[16:20])[0], 1440)

    async def test_corrupt_weapon_icon_matches_missing_icon(self):
        record = weapon_record()
        artwork = record["icon_path"]
        corrupt = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xfftruncated").decode()
        with TemporaryDirectory() as directory:
            output = Path(directory)
            for name in ("broken", "missing"):
                (output / name).mkdir()
            with (
                patch.object(browser, "load_icons", new=AsyncMock(return_value={artwork: corrupt})),
                patch.object(browser, "discard_icon") as discard,
            ):
                (broken,) = await weapon_card.render_weapon_cards(
                    "123", [record], output / "broken"
                )
                discard.assert_called_once_with(artwork)
            with patch.object(browser, "load_icons", new=AsyncMock(return_value={})):
                (missing,) = await weapon_card.render_weapon_cards(
                    "123", [record], output / "missing"
                )
            self.assertEqual(broken.read_bytes(), missing.read_bytes())
            width, height = struct.unpack(">II", missing.read_bytes()[16:24])
            self.assertEqual(width, 1440)
            self.assertLess(height, 1400)

    async def test_real_png_counts_for_three_catalyst_and_four_pattern_pages(self):
        catalysts = [
            {
                "record_hash": index,
                "weapon_name": "測試武器",
                "category": category,
                "completion_description": "完成條件",
                "objective_details": [],
            }
            for index, category in enumerate(("動能武器", "能量武器", "威能武器"))
        ]
        patterns = [
            {
                "weapon_hash": index,
                "name": f"測試 {index}",
                "category": "測試賽季",
                "category_order": 1,
                "rarity": "傳說",
                "pattern_unlocked": None,
                "pattern_progress": [],
            }
            for index in range(20)
        ]
        with (
            TemporaryDirectory() as directory,
            patch.object(browser, "load_icons", new=AsyncMock(return_value={})),
        ):
            first = await catalyst_card.render_catalyst_cards("測試#1234", catalysts, directory)
            second = await pattern_card.render_pattern_cards("測試#1234", patterns, directory)
            self.assertEqual((len(first), len(second)), (3, 4))
            for path in first + second:
                payload = path.read_bytes()
                self.assertTrue(payload.startswith(bytes.fromhex("89504e470d0a1a0a")))
                self.assertEqual(struct.unpack(">I", payload[16:20])[0], 1440)
