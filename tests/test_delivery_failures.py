"""Both public commands own temporary files until upload, including failures."""

import asyncio
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, Mock, patch

from test_weapon_cards import weapon_record

from destiny_bot import discord_bot
from destiny_bot.errors import QueryError


class DeliveryFailureTests(unittest.IsolatedAsyncioTestCase):
    def interaction(self):
        return Mock(
            response=Mock(defer=AsyncMock(), send_message=AsyncMock()),
            edit_original_response=AsyncMock(),
            filesize_limit=100000,
        )

    async def test_invalid_name_returns_ephemeral_error_before_query(self):
        interaction = self.interaction()
        query, render = AsyncMock(), AsyncMock()
        await discord_bot.deliver_cards(interaction, "invalid", query, render, "test", "鍛造")
        interaction.response.send_message.assert_awaited_once()
        self.assertTrue(interaction.response.send_message.await_args.kwargs["ephemeral"])
        interaction.response.defer.assert_not_awaited()
        query.assert_not_awaited()
        render.assert_not_awaited()

    async def test_partial_render_failure_and_cancellation_remove_player_files(self):
        for error in (QueryError("製圖逾時"), asyncio.CancelledError()):
            created = []

            async def render(player, records, directory):
                path = Path(directory) / "partial.html"
                path.write_text("player data", encoding="utf-8")
                created.append(path)
                raise error

            interaction = self.interaction()
            with (
                self.subTest(error=type(error).__name__),
                patch.object(discord_bot, "load_api_key", return_value="test"),
            ):
                if isinstance(error, asyncio.CancelledError):
                    with self.assertRaises(asyncio.CancelledError):
                        await discord_bot.deliver_cards(
                            interaction,
                            "玩家#1234",
                            AsyncMock(return_value=[]),
                            render,
                            "test",
                            "鍛造",
                        )
                else:
                    await discord_bot.deliver_cards(
                        interaction, "玩家#1234", AsyncMock(return_value=[]), render, "test", "鍛造"
                    )
                    interaction.edit_original_response.assert_awaited_once_with(content="製圖逾時")
            self.assertFalse(created[0].parent.exists())

    async def test_failed_upload_closes_files_and_cleans_each_commands_directory(self):
        directory = self.enterContext(TemporaryDirectory())
        bot = await self.enterAsyncContext(discord_bot.DestinyBot(weapon_cache_dir=Path(directory)))
        for command, query_name, render_name, result in (
            (discord_bot.catalysts, "query_catalysts", "render_catalyst_cards", []),
            (discord_bot.forging, "query_patterns", "render_pattern_cards", []),
            (
                discord_bot.weapons,
                "query_weapons",
                "render_weapon_cards",
                discord_bot.WeaponQuery(weapon_record(), "test"),
            ),
        ):
            created, streams = [], []

            async def render(player, records, directory):
                path = Path(directory) / "card.png"
                path.write_bytes(b"png")
                created.append(path)
                return [path]

            async def upload(**kwargs):
                if "attachments" in kwargs:
                    streams.extend(file.fp for file in kwargs["attachments"])
                    raise RuntimeError("private details must not be shown")

            interaction = self.interaction()
            interaction.client = bot
            interaction.edit_original_response.side_effect = upload
            with (
                self.subTest(command=command.name),
                patch.object(discord_bot, "load_api_key", return_value="test"),
                patch.object(discord_bot, query_name, new=AsyncMock(return_value=result)),
                patch.object(discord_bot, render_name, side_effect=render),
                self.assertLogs(discord_bot.logger, level="ERROR") as logs,
            ):
                await command.callback(interaction, "玩家#1234")
            self.assertFalse(created[0].parent.exists())
            self.assertTrue(streams)
            self.assertTrue(all(stream.closed for stream in streams))
            self.assertTrue(all(not Path(stream.name).parent.exists() for stream in streams))
            self.assertNotIn("private details", " ".join(logs.output))
            interaction.edit_original_response.assert_awaited_with(
                content="查詢失敗，請稍後重試或聯絡管理者。"
            )
