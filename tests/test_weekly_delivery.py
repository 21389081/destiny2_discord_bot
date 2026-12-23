"""The argument-free weekly command shares safe public attachment delivery."""

import asyncio
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from test_manual_weekly import manual_record
from test_weekly import report_fixture

from destiny_bot import discord_bot
from destiny_bot.errors import QueryError


def interaction():
    return Mock(
        response=Mock(defer=AsyncMock(), send_message=AsyncMock()),
        edit_original_response=AsyncMock(),
        filesize_limit=100000,
    )


class WeeklyDeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_no_parameters_and_public_files_are_closed_after_success(self):
        self.assertEqual(discord_bot.weekly.parameters, [])
        self.assertEqual(len(discord_bot.weekly.checks), 1)
        created, streams = [], []
        report = report_fixture()

        async def render(payload, directory):
            self.assertIs(payload, report)
            path = Path(directory) / "weekly-1.png"
            path.write_bytes(b"png")
            created.append(path)
            return [path]

        async def upload(**kwargs):
            self.assertIsNone(kwargs["content"])
            self.assertIsNone(kwargs["embed"])
            streams.extend(file.fp for file in kwargs["attachments"])
            self.assertTrue(all(not stream.closed for stream in streams))
            self.assertTrue(created[0].exists())

        event = interaction()
        event.edit_original_response.side_effect = upload
        with (
            patch.object(discord_bot, "load_api_key", return_value="test-key"),
            patch.object(discord_bot, "query_weekly", new=AsyncMock(return_value=report)) as query,
            patch.object(discord_bot, "render_weekly_cards", side_effect=render),
        ):
            await discord_bot.weekly.callback(event)
        query.assert_awaited_once_with("test-key")
        event.response.defer.assert_awaited_once_with(thinking=True, ephemeral=False)
        self.assertTrue(all(stream.closed for stream in streams))
        self.assertFalse(created[0].parent.exists())

    async def test_kyber_report_includes_source_link(self):
        event = interaction()
        report = report_fixture()
        report["manual_activities"] = [manual_record(source="kyber")]
        with (
            patch.object(discord_bot, "load_api_key", return_value="test-key"),
            patch.object(discord_bot, "query_weekly", new=AsyncMock(return_value=report)),
            patch.object(discord_bot, "render_weekly_cards", new=AsyncMock(return_value=[])),
        ):
            await discord_bot.weekly.callback(event)
        content = event.edit_original_response.await_args.kwargs["content"]
        self.assertIn("https://kyberscorner.com/destiny2/weekly-reset/", content)

    async def test_failed_or_cancelled_upload_closes_files_before_cleanup(self):
        for failure in (RuntimeError("private detail"), asyncio.CancelledError()):
            created, streams = [], []

            async def render(report, directory):
                path = Path(directory) / "weekly.png"
                path.write_bytes(b"png")
                created.append(path)
                return [path]

            async def upload(**kwargs):
                if "attachments" in kwargs:
                    streams.extend(file.fp for file in kwargs["attachments"])
                    raise failure

            event = interaction()
            event.edit_original_response.side_effect = upload
            with (
                self.subTest(failure=type(failure).__name__),
                patch.object(discord_bot, "load_api_key", return_value="test-key"),
                patch.object(
                    discord_bot, "query_weekly", new=AsyncMock(return_value=report_fixture())
                ),
                patch.object(discord_bot, "render_weekly_cards", side_effect=render),
            ):
                if isinstance(failure, asyncio.CancelledError):
                    with self.assertRaises(asyncio.CancelledError):
                        await discord_bot.weekly.callback(event)
                else:
                    with self.assertLogs(discord_bot.logger, level="ERROR") as logs:
                        await discord_bot.weekly.callback(event)
                    self.assertNotIn("private detail", " ".join(logs.output))
                    event.edit_original_response.assert_awaited_with(
                        content="查詢失敗，請稍後重試或聯絡管理者。"
                    )
            self.assertTrue(all(stream.closed for stream in streams))
            self.assertFalse(created[0].parent.exists())

    async def test_render_failure_cancellation_and_oversize_clean_temporary_files(self):
        for failure in (QueryError("週報製圖逾時"), asyncio.CancelledError(), None):
            created = []

            async def render(report, directory):
                path = Path(directory) / "partial.html"
                path.write_text("markup", encoding="utf-8")
                created.append(path)
                if failure is not None:
                    raise failure
                return [path]

            event = interaction()
            event.filesize_limit = 1
            with (
                self.subTest(failure=type(failure).__name__),
                patch.object(discord_bot, "load_api_key", return_value="test-key"),
                patch.object(
                    discord_bot, "query_weekly", new=AsyncMock(return_value=report_fixture())
                ),
                patch.object(discord_bot, "render_weekly_cards", side_effect=render),
            ):
                if isinstance(failure, asyncio.CancelledError):
                    with self.assertRaises(asyncio.CancelledError):
                        await discord_bot.weekly.callback(event)
                else:
                    await discord_bot.weekly.callback(event)
                    message = event.edit_original_response.await_args.kwargs["content"]
                    self.assertIn("逾時" if failure else "附件大小限制", message)
            self.assertFalse(created[0].parent.exists())

    async def test_missing_key_or_failed_query_has_safe_message_without_rendering(self):
        for key_error, query_error, expected in (
            (ValueError("secret"), None, "BUNGIE_API_KEY"),
            (None, QueryError("Bungie 維護中"), "維護中"),
        ):
            event = interaction()
            with (
                patch.object(
                    discord_bot, "load_api_key", side_effect=key_error, return_value="test-key"
                ),
                patch.object(discord_bot, "query_weekly", new=AsyncMock(side_effect=query_error)),
                patch.object(discord_bot, "render_weekly_cards", new=AsyncMock()) as render,
            ):
                await discord_bot.weekly.callback(event)
            render.assert_not_awaited()
            self.assertIn(expected, event.edit_original_response.await_args.kwargs["content"])
