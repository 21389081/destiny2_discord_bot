import asyncio
import json
import sqlite3
import unittest
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from test_manual_weekly import manual_data
from test_weekly import populate, put

from destiny_bot import kyber
from destiny_bot.rendering.weekly_card import build_weekly_markup
from destiny_bot.weekly import read_weekly_report

RESET = datetime(2026, 12, 22, 17, tzinfo=UTC)
PAGE = """
<div class="kwr-reset-status-panel" data-reset-end="2026-12-29T17:00:00Z"></div>
<section id="kwr-featured">
  <article data-activity-type="raid"><h4>Other</h4></article>
  <article data-activity-type="dungeon"><h4>Prophecy</h4></article>
  <article data-activity-type="dungeon"><h4>Vesper&#8217;s Host</h4></article>
</section>
<section id="kwr-alerts">
  <summary><small>GRANDMASTER</small><strong>Exodus Crash</strong></summary>
  <summary><small>CRUCIBLE</small><strong>Other</strong></summary>
</section>
"""


class KyberTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        inspection = self.root / "data/inspection"
        inspection.mkdir(parents=True)
        (inspection / "manifest.json").write_text('{"version":"synthetic"}')
        with closing(sqlite3.connect(inspection / "world.sqlite")) as db, db:
            populate(db)
            for key, name in [
                (1077850348, "預言"),
                (1915770060, "太白星之主"),
                (2459768558, "移民號墜落"),
            ]:
                put(db, "DestinyActivityDefinition", key, originalDisplayProperties={"name": name})
        (self.root / "assets").mkdir()
        self.manual = self.root / "assets/weekly-manual.json"
        self.manual.write_text(json.dumps(manual_data()))

    def test_week_boundaries_and_invalid_updates_preserve_previous_snapshot(self):
        kyber.save_page(self.root, PAGE, RESET)
        cache = self.root / kyber.CACHE
        before = cache.read_bytes()
        for page, now in [
            (PAGE, RESET - timedelta(seconds=1)),
            (PAGE, RESET + kyber.WEEK),
            (PAGE.replace("GRANDMASTER", "Other"), RESET),
            (PAGE.replace("Prophecy", "Unknown"), RESET),
            (PAGE.replace("Vesper&#8217;s Host", "Prophecy"), RESET),
            (PAGE.replace("2026-12-29T17:00:00Z", "2026-12-29T17:00:00"), RESET),
        ]:
            with self.subTest(page=page, now=now), self.assertRaises((ValueError, KeyError)):
                kyber.save_page(self.root, page, now)
            self.assertEqual(cache.read_bytes(), before)

    def test_report_uses_localized_cache_then_newer_manual_section(self):
        before = self.manual.read_bytes()
        kyber.save_page(self.root, PAGE, RESET)
        report = read_weekly_report({}, "synthetic", root=self.root, now=RESET)
        rows = report["manual_activities"]
        self.assertEqual([row["name"] for row in rows], ["預言", "太白星之主", "移民號墜落"])
        self.assertIn("Kyber’s Corner", build_weekly_markup(report, rows, {}))
        self.assertEqual(self.manual.read_bytes(), before)
        manual = manual_data()
        manual["sections"][1]["updated_at"] = "2026-12-30T01:00:00+08:00"
        self.manual.write_text(json.dumps(manual))
        report = read_weekly_report({}, "synthetic", root=self.root, now=RESET + kyber.WEEK)
        rows = report["manual_activities"]
        self.assertEqual([row["source"] for row in rows], ["kyber", "kyber", "manual"])
        self.assertEqual(rows[-1]["name"], "人工警報甲")
        self.assertEqual(build_weekly_markup(report, rows, {}).count("本週待更新"), 1)
        (self.root / kyber.CACHE).write_bytes(b"bad")
        report = read_weekly_report({}, "synthetic", root=self.root, now=RESET + kyber.WEEK)
        self.assertEqual(report["manual_activities"][0]["name"], "人工地城甲")


class WorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_startup_skip_retry_and_limit(self):
        for cached, failures in [(True, 0), (False, 1), (False, 25)]:
            with (
                self.subTest(cached=cached, failures=failures),
                patch.object(kyber, "datetime") as clock,
                patch.object(kyber, "_current", return_value=cached),
                patch.object(
                    kyber,
                    "fetch_page",
                    new=AsyncMock(side_effect=[TimeoutError()] * failures + [PAGE]),
                ) as fetch,
                patch.object(kyber, "save_page") as save,
                patch.object(kyber.logger, "warning"),
                patch.object(
                    kyber.asyncio,
                    "sleep",
                    new=AsyncMock(
                        side_effect=[None] * min(failures, 24) + [asyncio.CancelledError()]
                    ),
                ) as sleep,
            ):
                clock.now.return_value = RESET
                with self.assertRaises(asyncio.CancelledError):
                    await kyber.update_loop()
                self.assertEqual(fetch.await_count, 0 if cached else min(failures + 1, 25))
                self.assertEqual(save.call_count, int(not cached and failures < 25))
                self.assertEqual(
                    [call.args[0] for call in sleep.await_args_list],
                    [1800] * min(failures, 24) + [604800],
                )
