"""Global registration and safe migration from the old test guild."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import discord
import discord_bot


class ConfigTests(unittest.TestCase):
    def test_no_guild_is_required_and_existing_id_is_only_optional_migration(self):
        with TemporaryDirectory() as directory:
            with patch.object(discord_bot,"ROOT",Path(directory)), patch.dict(os.environ,{},clear=True):
                os.environ["DISCORD_BOT_TOKEN"]="test-token"
                self.assertEqual(discord_bot.load_config(),("test-token",None))
                os.environ["DISCORD_GUILD_ID"]="1234"
                self.assertEqual(discord_bot.load_config(),("test-token",1234))
                os.environ["DISCORD_GUILD_ID"]="invalid"
                with self.assertRaises(ValueError):
                    discord_bot.load_config()


class GlobalCommandTests(unittest.IsolatedAsyncioTestCase):
    async def test_registration_is_global_and_server_only(self):
        bot=discord_bot.DestinyBot(1234)
        try:
            self.assertEqual({c.name for c in bot.tree.get_commands()},{"ping","催化","鍛造"})
            self.assertEqual(bot.tree.get_commands(guild=discord.Object(id=1234)),[])
            self.assertEqual(bot.tree.allowed_contexts.to_array(),[0])
            self.assertEqual(bot.tree.allowed_installs.to_array(),[0])
        finally:
            await bot.close()

    async def test_without_legacy_guild_only_global_sync_is_called(self):
        bot=discord_bot.DestinyBot()
        try:
            with patch.object(bot.tree,"sync",new=AsyncMock(return_value=[])) as sync, \
                 patch.object(bot.tree,"fetch_commands",new=AsyncMock()) as fetch:
                await bot.setup_hook()
            sync.assert_awaited_once_with()
            fetch.assert_not_awaited()
        finally:
            await bot.close()

    async def test_global_sync_precedes_targeted_legacy_deletion(self):
        bot=discord_bot.DestinyBot(1234)
        legacy=[Mock(name="legacy") for _ in range(3)]
        for cmd,name in zip(legacy,["ping","催化","鍛造"]):
            cmd.name=name; cmd.type=discord.AppCommandType.chat_input; cmd.delete=AsyncMock()
        other=Mock()
        other.name="other"; other.type=discord.AppCommandType.chat_input; other.delete=AsyncMock()
        menu=Mock()
        menu.name="催化"; menu.type=discord.AppCommandType.user; menu.delete=AsyncMock()
        async def fetch(**kwargs):
            sync.assert_awaited_once_with()
            return legacy+[other,menu]
        try:
            with patch.object(bot.tree,"sync",new=AsyncMock(return_value=[])) as sync, \
                 patch.object(bot.tree,"fetch_commands",new=AsyncMock(side_effect=fetch)) as fetch_mock:
                await bot.setup_hook()
            fetch_mock.assert_awaited_once_with(guild=bot.legacy_guild)
            for cmd in legacy: cmd.delete.assert_awaited_once_with()
            other.delete.assert_not_awaited()
            menu.delete.assert_not_awaited()
        finally:
            await bot.close()

    async def test_inaccessible_legacy_guild_does_not_prevent_global_startup(self):
        bot=discord_bot.DestinyBot(1234)
        error=discord.Forbidden(Mock(status=403,reason="Forbidden"),"Missing access")
        try:
            with patch.object(bot.tree,"sync",new=AsyncMock(return_value=[])) as sync,                  patch.object(bot.tree,"fetch_commands",new=AsyncMock(side_effect=error)):
                with self.assertLogs(discord_bot.logger,level="WARNING"):
                    await bot.setup_hook()
            sync.assert_awaited_once_with()
        finally:
            await bot.close()

    async def test_failed_global_sync_does_not_delete_legacy_commands(self):
        bot=discord_bot.DestinyBot(1234)
        try:
            with patch.object(bot.tree,"sync",new=AsyncMock(side_effect=RuntimeError("offline"))), \
                 patch.object(bot.tree,"fetch_commands",new=AsyncMock()) as fetch:
                with self.assertRaises(RuntimeError):
                    await bot.setup_hook()
            fetch.assert_not_awaited()
        finally:
            await bot.close()


if __name__=="__main__":
    unittest.main()
