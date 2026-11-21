"""Weekly HTML escaping, pagination and opt-in Chromium image checks."""

import base64
import os
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from test_weekly import ART, activity_record, report_fixture

from destiny_bot.errors import QueryError
from destiny_bot.rendering import browser, weekly_card


class WeeklyMarkupTests(unittest.TestCase):
    def test_dynamic_content_is_escaped_and_only_inline_image_data_is_used(self):
        malicious = '<script>"&{{styles}}</script>'
        row = activity_record(
            name=malicious,
            description=malicious,
            challenges=[malicious],
            modifiers=[malicious],
            variants=[malicious, malicious],
        )
        report = report_fixture([row])
        report["notices"] = [malicious]
        markup = weekly_card.build_weekly_markup(
            report, [row], {ART: 'https://example.com/image.jpg" onerror="bad'}
        )
        self.assertNotIn("<script>", markup)
        self.assertNotIn("https://example.com", markup)
        self.assertIn("&lt;script&gt;", markup)
        self.assertIn("{{styles}}", markup)
        self.assertIn("活動圖片未提供", markup)
        self.assertIn("default-src 'none'", markup)

    def test_taiwan_dates_and_missing_data_remain_distinct(self):
        report = report_fixture()
        markup = weekly_card.build_weekly_markup(report, report["activities"], {})
        self.assertIn("2026.11.18 01:00", markup)
        self.assertIn("2026.11.25 01:00", markup)
        self.assertIn("台灣時間 UTC+8", markup)
        report["start_date"] = report["end_date"] = None
        row = activity_record(start_date=None, end_date=None, max_players=None)
        markup = weekly_card.build_weekly_markup(report, [row], {})
        self.assertIn("本週更新區間未提供", markup)
        self.assertIn("活動時間未提供", markup)
        self.assertNotIn("最多 0 人", markup)

    def test_empty_categories_are_not_added_or_described_as_closed(self):
        report = report_fixture([])
        markup = weekly_card.build_weekly_markup(report, [], {})
        self.assertNotIn('<section class="section', markup)
        self.assertIn("API 未提供", markup)
        self.assertNotIn("本週未開放", markup)

    def test_pagination_preserves_every_record_exactly_once(self):
        for featured, compact in ((0, 0), (3, 13), (6, 13), (7, 27)):
            rows = [activity_record(name=f"featured {i}") for i in range(featured)] + [
                activity_record(name=f"compact {i}", section="other") for i in range(compact)
            ]
            with self.subTest(featured=featured, compact=compact):
                pages = weekly_card.split_weekly_activities(rows)
                self.assertEqual([row for page in pages for row in page], rows)
                self.assertTrue(
                    all(sum(r["section"] != "other" for r in page) <= 6 for page in pages)
                )
                self.assertTrue(
                    all(sum(r["section"] == "other" for r in page) <= 12 for page in pages)
                )
        with self.assertRaisesRegex(QueryError, "附件數量"):
            weekly_card.split_weekly_activities([activity_record() for _ in range(61)])


@unittest.skipUnless(
    os.environ.get("DESTINY_RENDER_TESTS") == "1", "set DESTINY_RENDER_TESTS=1 for Chromium"
)
class WeeklyChromiumTests(unittest.IsolatedAsyncioTestCase):
    async def test_corrupt_activity_art_matches_missing_art_and_emits_real_png(self):
        corrupt = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xfftruncated").decode()
        report = report_fixture()
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("corrupt", "missing"):
                (root / name).mkdir()
            with (
                patch.object(browser, "load_icons", new=AsyncMock(return_value={ART: corrupt})),
                patch.object(browser, "discard_icon") as discard,
            ):
                (damaged,) = await weekly_card.render_weekly_cards(report, root / "corrupt")
                discard.assert_called_once_with(ART)
            with patch.object(browser, "load_icons", new=AsyncMock(return_value={})):
                (missing,) = await weekly_card.render_weekly_cards(report, root / "missing")
            self.assertEqual(damaged.read_bytes(), missing.read_bytes())
            self.assertEqual(struct.unpack(">I", damaged.read_bytes()[16:20])[0], 1440)

    async def test_real_pages_keep_long_names_and_compact_rows_inside_canvas(self):
        from playwright.async_api import async_playwright

        rows = [activity_record(name="很長的官方副本名稱與活動調整資訊" * 4)]
        rows += [
            activity_record(name=f"里程碑 {i}", section="other", description="官方內容" * 35)
            for i in range(13)
        ]
        report = report_fixture(rows)
        with (
            TemporaryDirectory() as directory,
            patch.object(browser, "load_icons", new=AsyncMock(return_value={})),
        ):
            paths = await weekly_card.render_weekly_cards(report, directory)
            self.assertEqual(len(paths), 2)
            async with async_playwright() as playwright:
                chromium = await playwright.chromium.launch()
                try:
                    page = await chromium.new_page(viewport={"width": 1440, "height": 1400})
                    await page.route("**/*", lambda route: route.abort())
                    for index, path in enumerate(paths, 1):
                        markup = path.with_suffix(".html").read_text(encoding="utf-8")
                        self.assertIn(f'<span class="pagination">{index:02d}', markup)
                        await page.set_content(markup)
                        self.assertEqual(
                            await page.locator("body").evaluate("el => el.scrollWidth"), 1440
                        )
                        overflow = await page.locator(
                            "h3, .description, .row-description, .modifiers span"
                        ).evaluate_all(
                            "els => els.filter(el => el.scrollWidth > el.clientWidth + 1).length"
                        )
                        self.assertEqual(overflow, 0)
                finally:
                    await chromium.close()
