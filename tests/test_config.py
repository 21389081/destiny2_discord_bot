"""One settings precedence for both the bot and its local verification tools."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from destiny_bot.config import load_api_key, load_bot_config


class SettingsTests(unittest.TestCase):
    def test_bom_comments_quotes_and_environment_precedence(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            root = Path(directory)
            (root / ".env").write_text(
                "# local fixture\nDISCORD_BOT_TOKEN='local-token'\nBUNGIE_API_KEY=\"local-key\"\n",
                encoding="utf-8-sig",
            )
            self.assertEqual(load_bot_config(root), ("local-token", None))
            self.assertEqual(load_api_key(root), "local-key")
            os.environ.update(DISCORD_BOT_TOKEN="env-token", BUNGIE_API_KEY="env-key")
            self.assertEqual(load_bot_config(root), ("env-token", None))
            self.assertEqual(load_api_key(root), "env-key")
            os.environ["BUNGIE_API_KEY"] = ""
            with self.assertRaises(ValueError):
                load_api_key(root)

    def test_invalid_guild_ids_fail_before_discord_login(self):
        with (
            TemporaryDirectory() as directory,
            patch.dict(os.environ, {"DISCORD_BOT_TOKEN": "test"}, clear=True),
        ):
            for guild in ("0", "-1", "１２３４", str(2**64), "not-an-id"):
                os.environ["DISCORD_GUILD_ID"] = guild
                with self.subTest(guild=guild), self.assertRaises(ValueError):
                    load_bot_config(Path(directory))
