"""Weekly HTML escaping, pagination and opt-in Chromium image checks."""

import base64
import os
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from test_manual_weekly import manual_record
from test_weekly import ART, activity_record, report_fixture
from test_xur import ICON, xur_inventory, xur_item

from destiny_bot.errors import QueryError
from destiny_bot.rendering import browser, weekly_card
from destiny_bot.xur import XUR_EQUIPMENT_HASH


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

    def test_other_milestones_are_hidden_and_xur_items_and_refresh_are_shown(self):
        row = activity_record(name="不應列出的里程碑", section="other")
        item = xur_item()
        report = report_fixture([row])
        report["xur"] = xur_inventory([item])
        markup = weekly_card.build_weekly_markup(report, [row, item], {})
        self.assertNotIn("不應列出的里程碑", markup)
        self.assertNotIn("其他公開里程碑", markup)
        self.assertIn("蘇爾當週商品", markup)
        self.assertIn(item["name"], markup)
        self.assertNotIn("41 奇異硬幣", markup)
        self.assertIn("2026.11.27 17:00", markup)
        self.assertNotIn("裝備數值", markup)
        self.assertNotIn("活動調整項目", markup)
        self.assertNotIn("本週，前往何處", markup)
        self.assertNotIn("<footer", markup)

    def test_shop_titles_and_dates_follow_only_the_items_on_this_page(self):
        report = report_fixture([])
        main = xur_item(name="主店防具")
        gear = xur_item(name="裝備店武器", vendor_hash=XUR_EQUIPMENT_HASH)
        report["xur"] = xur_inventory([main])
        report["xur_equipment"] = xur_inventory([gear], next_refresh_date=None)
        items = weekly_card.weekly_items(report)
        self.assertEqual(items, [main, gear])
        html = weekly_card.build_weekly_markup(report, items, {})
        self.assertLess(html.index("主商店"), html.index(main["name"]))
        self.assertLess(html.index(main["name"]), html.index("怪異裝備優惠"))
        self.assertLess(html.index("怪異裝備優惠"), html.index(gear["name"]))
        self.assertNotIn("更多怪異優惠", html)
        for row, hidden, date in [
            (main, "怪異裝備優惠", "2026.11.27 17:00"),
            (gear, "主商店", "商品更新時間未提供"),
        ]:
            html = weekly_card.build_weekly_markup(report, [row], {})
            self.assertNotIn(hidden, html)
            self.assertIn(date, html)

    def test_raid_and_dungeon_objectives_have_separate_sections(self):
        rows = [
            activity_record(),
            activity_record(name="測試地城", section="dungeon_rotation", category="地城"),
        ]
        manual = manual_record()
        report = report_fixture(rows)
        report["manual_activities"] = [manual]
        markup = weekly_card.build_weekly_markup(report, [*rows, manual], {})
        self.assertIn("本週輪換</h2>", markup)
        self.assertIn("本週地城</h2>", markup)
        self.assertNotIn("本週輪換地城", markup)
        self.assertNotIn("測試地城", markup)
        self.assertIn("人力更新，目前更新時間為 2026.11.24 15:26", markup)
        self.assertIn("人工地城甲", markup)

    def test_manual_text_is_escaped_and_kept_on_every_continuation_page(self):
        records = [manual_record(name=f'人工 {i}<script>"&') for i in range(7)]
        records.append(manual_record(section="manual_grandmaster", name="警報甲"))
        report = report_fixture([])
        report["manual_activities"] = records
        pages = weekly_card.split_weekly_records(records)
        self.assertEqual([row for page in pages for row in page], records)
        for page in pages:
            markup = weekly_card.build_weekly_markup(report, page, {})
            self.assertIn("人力更新，目前更新時間為 2026.11.24 15:26", markup)
            self.assertIn("&lt;script&gt;", markup)
            self.assertNotIn("<script>", markup)
            self.assertNotIn("<footer", markup)
        self.assertIn("宗師先鋒隊警報", markup)

    def test_xur_dynamic_text_is_escaped_and_unknown_quantity_is_preserved(self):
        item = xur_item(name='<script>"&{{styles}}</script>', costs=[], quantity=None)
        report = report_fixture([])
        report["xur"] = xur_inventory([item])
        markup = weekly_card.build_weekly_markup(report, [item], {})
        self.assertNotIn("<script>", markup)
        self.assertIn("&lt;script&gt;", markup)
        self.assertNotIn("價格未提供", markup)
        self.assertIn("數量未提供", markup)
        self.assertNotIn("免費", markup)

    def test_pagination_preserves_every_record_exactly_once(self):
        for featured, compact in ((0, 0), (3, 13), (6, 13), (7, 27)):
            rows = [activity_record(name=f"featured {i}") for i in range(featured)] + [
                xur_item(name=f"商品 {i}", vendor_item_index=i) for i in range(compact)
            ]
            with self.subTest(featured=featured, compact=compact):
                pages = weekly_card.split_weekly_records(rows)
                self.assertEqual([row for page in pages for row in page], rows)
                self.assertTrue(
                    all(sum(r["section"] != "xur" for r in page) <= 6 for page in pages)
                )
                self.assertTrue(
                    all(sum(r["section"] == "xur" for r in page) <= 12 for page in pages)
                )
        with self.assertRaisesRegex(QueryError, "附件數量"):
            weekly_card.split_weekly_records([activity_record() for _ in range(61)])
        self.assertEqual(weekly_card.split_weekly_records([activity_record(section="other")]), [[]])


@unittest.skipUnless(
    os.environ.get("DESTINY_RENDER_TESTS") == "1", "set DESTINY_RENDER_TESTS=1 for Chromium"
)
class WeeklyChromiumTests(unittest.IsolatedAsyncioTestCase):
    async def test_corrupt_xur_icon_matches_missing_icon(self):
        report = report_fixture([])
        report["xur"] = xur_inventory()
        corrupt = (
            "data:image/png;base64,"
            + base64.b64encode(bytes.fromhex("89504e470d0a1a0a") + b"truncated").decode()
        )
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("corrupt", "missing"):
                (root / name).mkdir()
            with (
                patch.object(browser, "load_icons", new=AsyncMock(return_value={ICON: corrupt})),
                patch.object(browser, "discard_icon") as discard,
            ):
                (damaged,) = await weekly_card.render_weekly_cards(report, root / "corrupt")
            discard.assert_called_once_with(ICON)
            with patch.object(browser, "load_icons", new=AsyncMock(return_value={})):
                (missing,) = await weekly_card.render_weekly_cards(report, root / "missing")
            self.assertEqual(damaged.read_bytes(), missing.read_bytes())
            self.assertLess(struct.unpack(">I", missing.read_bytes()[20:24])[0], 1400)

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

    async def test_real_pages_keep_long_names_and_xur_items_inside_canvas(self):
        from playwright.async_api import async_playwright

        rows = [activity_record(name="很長的官方副本名稱與活動調整資訊" * 4)]
        items = [
            xur_item(name=f"商品 {i}" + "很長的異域裝備名稱" * 5, vendor_item_index=i)
            for i in range(13)
        ]
        report = report_fixture(rows)
        report["manual_activities"] = [
            manual_record(name="很長的人工地城名稱" * 4),
            manual_record(
                section="manual_grandmaster", name="宗師活動", source="kyber", stale=True
            ),
        ]
        for item in items[8:]:
            item["vendor_hash"] = XUR_EQUIPMENT_HASH
        report["xur"] = xur_inventory(items[:8])
        report["xur_equipment"] = xur_inventory(items[8:])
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
                    for path in paths:
                        markup = path.with_suffix(".html").read_text(encoding="utf-8")
                        self.assertEqual("主商店" in markup, path == paths[0])
                        self.assertIn("怪異裝備優惠", markup)
                        await page.set_content(markup)
                        self.assertEqual(
                            await page.locator("body").evaluate("el => el.scrollWidth"), 1440
                        )
                        overflow = await page.locator(
                            "h3, .description, .sale-quantity, .section-heading p"
                        ).evaluate_all(
                            "els => els.filter(el => el.scrollWidth > el.clientWidth + 1).length"
                        )
                        self.assertEqual(overflow, 0)
                finally:
                    await chromium.close()
