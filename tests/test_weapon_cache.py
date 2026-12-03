"""Offline acceptance tests for the weapon command's PNG cache."""

import asyncio
import json
import os
import sqlite3
import unittest
from base64 import b64decode
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
from unittest.mock import AsyncMock, Mock, patch

from destiny_bot import bungie, discord_bot, weapons
from destiny_bot.errors import QueryError
from destiny_bot.manifest import DEFINITION_TABLES

PNG = b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jv1sAAAAASUVORK5CYII="
)


class WeaponCacheTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.cache_dir = root / "cards"
        self.now = time()
        manifest_dir = root / "data/inspection"
        manifest_dir.mkdir(parents=True)
        self.metadata = manifest_dir / "manifest.json"
        self.metadata.write_text('{"version":"test"}', encoding="utf-8")
        with closing(sqlite3.connect(manifest_dir / "world.sqlite")) as db, db:
            for table in DEFINITION_TABLES:
                db.execute(f'CREATE TABLE "{table}" (id INTEGER PRIMARY KEY, json TEXT)')
            for weapon_hash in (123, 456):
                item = {
                    "hash": weapon_hash,
                    "itemType": 3,
                    "equippable": True,
                    "displayProperties": {"name": "測試武器"},
                }
                db.execute(
                    'INSERT INTO "DestinyInventoryItemDefinition" VALUES (?, ?)',
                    (weapon_hash, json.dumps(item)),
                )
        reader = weapons.read_weapons
        self.enterContext(
            patch.object(weapons, "read_weapons", side_effect=lambda name, v: reader(name, v, root))
        )
        self.request = self.enterContext(
            patch.object(bungie, "request", new=AsyncMock(return_value={"version": "test"}))
        )
        self.enterContext(patch.object(discord_bot, "load_api_key", return_value="test-key"))
        self.render = self.enterContext(
            patch.object(discord_bot, "render_weapon_cards", side_effect=self.render_png)
        )

    async def render_png(self, query, records, directory):
        path = Path(directory) / f"weapon-{records[0]['weapon_hash']}.png"
        path.write_bytes(PNG)
        return [path]

    def make_bot(self):
        bot = discord_bot.DestinyBot(weapon_cache_dir=self.cache_dir)
        bot.weapon_cache.clock = lambda: self.now
        return bot

    async def invoke(self, bot, query, guild_id=1, filesize_limit=100000, upload=None):
        received = []

        async def record_upload(**kwargs):
            for attachment in kwargs.get("attachments", []):
                received.append((attachment.filename, attachment.fp.read()))

        interaction = Mock(
            client=bot,
            guild_id=guild_id,
            response=Mock(defer=AsyncMock(), send_message=AsyncMock()),
            edit_original_response=AsyncMock(side_effect=upload or record_upload),
            filesize_limit=filesize_limit,
        )
        await discord_bot.weapons.callback(interaction, query)
        interaction.response.defer.assert_awaited_once_with(thinking=True, ephemeral=False)
        return interaction, received

    async def test_name_and_hash_across_guilds_reuse_the_selected_version(self):
        async with self.make_bot() as bot:
            _, by_name = await self.invoke(bot, "測試武器")
            _, by_hash = await self.invoke(bot, "123", guild_id=2)
        self.assertEqual(by_name, [("weapon-123.png", PNG)])
        self.assertEqual(by_name, by_hash)
        self.assertEqual(self.render.await_count, 1)
        self.assertEqual(self.request.await_count, 2)

    async def test_cache_hit_still_validates_manifest_and_name_hash_pair(self):
        async with self.make_bot() as bot:
            await self.invoke(bot, "123")
            mismatch, _ = await self.invoke(bot, "其他武器 123")
            self.request.return_value = {"version": "new"}
            outdated, _ = await self.invoke(bot, "123")
        self.assertIn(
            "名稱與 Hash 不相符", mismatch.edit_original_response.await_args.kwargs["content"]
        )
        self.assertIn("版本已過期", outdated.edit_original_response.await_args.kwargs["content"])
        self.assertEqual(self.render.await_count, 1)

    async def test_other_hash_manifest_and_layout_each_render_separately(self):
        async with self.make_bot() as bot:
            await self.invoke(bot, "123")
            _, other = await self.invoke(bot, "測試武器 456")
            self.assertEqual(other, [("weapon-456.png", PNG)])
            self.request.return_value = {"version": "new"}
            self.metadata.write_text('{"version":"new"}', encoding="utf-8")
            await self.invoke(bot, "123")
            with patch.object(discord_bot, "WEAPON_CARD_LAYOUT_VERSION", 12345):
                await self.invoke(bot, "123")
            _, cached = await self.invoke(bot, "123")
        self.assertEqual(cached, [("weapon-123.png", PNG)])
        self.assertEqual(self.render.await_count, 4)

    async def test_restart_and_hits_do_not_extend_retention_from_render_completion(self):
        async def slow_render(*args):
            self.now += 300
            return await self.render_png(*args)

        async with self.make_bot() as bot:
            self.render.side_effect = slow_render
            await self.invoke(bot, "123")
        self.render.side_effect = self.render_png
        async with self.make_bot() as restarted:
            self.now += timedelta(days=7).total_seconds() - 1
            _, hit = await self.invoke(restarted, "123")
            self.assertEqual(hit, [("weapon-123.png", PNG)])
            self.assertEqual(self.render.await_count, 1)
            self.now += 1
            await self.invoke(restarted, "123")
        self.assertEqual(self.render.await_count, 2)

    async def test_cleanup_removes_expired_entry_during_an_active_upload(self):
        started, release = asyncio.Event(), asyncio.Event()
        streams = []

        async def upload(**kwargs):
            streams.extend(attachment.fp for attachment in kwargs["attachments"])
            started.set()
            await release.wait()
            self.assertEqual(streams[0].read(), PNG)

        async with self.make_bot() as bot:
            upload_task = asyncio.create_task(self.invoke(bot, "123", upload=upload))
            try:
                async with asyncio.timeout(5):
                    await started.wait()
                    self.now += timedelta(days=7).total_seconds()
                    with patch.object(bot.tree, "sync", new=AsyncMock(return_value=[])):
                        await bot.setup_hook()
                    while list(self.cache_dir.iterdir()):
                        await asyncio.sleep(0.01)
            finally:
                release.set()
                await upload_task
        self.assertTrue(streams[0].closed)
        self.assertFalse(Path(streams[0].name).parent.exists())

    async def test_missing_or_corrupt_cache_renders_the_complete_set_again(self):
        async def render_two(*args):
            paths = await self.render_png(*args)
            other = paths[0].with_name("weapon-extra.png")
            other.write_bytes(PNG)
            return [*paths, other]

        self.render.side_effect = render_two
        async with self.make_bot() as bot:
            _, first = await self.invoke(bot, "123")
            self.assertEqual(len(first), 2)
            for damage in ("missing", "corrupt"):
                with self.subTest(damage=damage):
                    (entry,) = self.cache_dir.iterdir()
                    if damage == "missing":
                        entry.unlink()
                    else:
                        data = entry.read_bytes()
                        corrupted = PNG[:-1] + bytes([PNG[-1] ^ 1])
                        entry.write_bytes(data.replace(PNG, corrupted, 1))
                        # Keep the entry within its retention period after changing the bytes.
                        os.utime(entry, (self.now, self.now))
                    _, recovered = await self.invoke(bot, "123")
                    self.assertEqual(recovered, first)
        self.assertEqual(self.render.await_count, 3)

    async def test_invalid_cache_path_still_uploads(self):
        self.cache_dir = self.cache_dir / ("invalid" + chr(0))
        async with self.make_bot() as bot:
            _, images = await self.invoke(bot, "123")
        self.assertEqual(images, [("weapon-123.png", PNG)])
        self.assertEqual(self.render.await_count, 1)

    async def test_waiters_share_the_render_when_cache_publication_fails(self):
        self.cache_dir.write_text("cache path is unavailable as a directory", encoding="utf-8")
        started, second_validated, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        query = discord_bot.query_weapons

        async def signal_validated(value, api_key):
            result = await query(value, api_key)
            if value == "測試武器":
                second_validated.set()
            return result

        async def wait_to_render(*args):
            started.set()
            await release.wait()
            return await self.render_png(*args)

        self.render.side_effect = wait_to_render
        with patch.object(discord_bot, "query_weapons", side_effect=signal_validated):
            async with self.make_bot() as bot:
                async with asyncio.timeout(5), asyncio.TaskGroup() as tasks:
                    first = tasks.create_task(self.invoke(bot, "123"))
                    try:
                        await started.wait()
                        second = tasks.create_task(self.invoke(bot, "測試武器", guild_id=2))
                        await second_validated.wait()
                    finally:
                        release.set()
        self.assertEqual(first.result()[1], [("weapon-123.png", PNG)])
        self.assertEqual(first.result()[1], second.result()[1])
        self.assertEqual(self.render.await_count, 1)

    async def test_partial_render_failure_cleans_up_and_allows_retry(self):
        partial = []

        async def broken_render(query, records, directory):
            partial.extend(await self.render_png(query, records, directory))
            raise QueryError("武器製圖逾時")

        self.render.side_effect = broken_render
        async with self.make_bot() as bot:
            failed, _ = await self.invoke(bot, "123")
            failed.edit_original_response.assert_awaited_once_with(content="武器製圖逾時")
            self.assertFalse(partial[0].parent.exists())
            self.assertFalse(list(self.cache_dir.glob("*")))
            self.render.side_effect = self.render_png
            _, retry = await self.invoke(bot, "123")
        self.assertEqual(retry, [("weapon-123.png", PNG)])

    async def test_cancelled_waiter_does_not_restart_render_or_block_other_hash(self):
        started, release = asyncio.Event(), asyncio.Event()

        async def render(query, records, directory):
            if records[0]["weapon_hash"] == 123:
                started.set()
                await release.wait()
            return await self.render_png(query, records, directory)

        self.render.side_effect = render
        async with self.make_bot() as bot:
            cancelled = asyncio.create_task(self.invoke(bot, "123"))
            async with asyncio.timeout(5):
                await started.wait()
                survivor = asyncio.create_task(self.invoke(bot, "測試武器", guild_id=2))
                try:
                    _, other = await self.invoke(bot, "456")
                    self.assertEqual(other, [("weapon-456.png", PNG)])
                    cancelled.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await cancelled
                finally:
                    release.set()
                _, received = await survivor
        self.assertEqual(received, [("weapon-123.png", PNG)])
        self.assertEqual(self.render.await_count, 2)

    async def test_shared_render_gives_each_upload_its_own_files_and_size_limit(self):
        entered, release = asyncio.Event(), asyncio.Event()
        streams = []

        both_uploading = asyncio.Event()

        async def cancel_upload(**kwargs):
            streams.append(kwargs["attachments"][0].fp)
            entered.set()
            await release.wait()

        async def finish_upload(**kwargs):
            await entered.wait()
            streams.append(kwargs["attachments"][0].fp)
            both_uploading.set()
            await release.wait()
            self.assertEqual(streams[1].read(), PNG)

        async with self.make_bot() as bot:
            first = asyncio.create_task(self.invoke(bot, "123", upload=cancel_upload))
            second = asyncio.create_task(self.invoke(bot, "123", guild_id=2, upload=finish_upload))
            try:
                async with asyncio.timeout(5):
                    await both_uploading.wait()
                    rejected, _ = await self.invoke(bot, "123", guild_id=3, filesize_limit=1)
                    self.assertIn(
                        "附件大小限制", rejected.edit_original_response.await_args.kwargs["content"]
                    )
                    self.assertNotEqual(streams[0].name, streams[1].name)
                    first.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await first
                    self.assertTrue(streams[0].closed)
                    self.assertFalse(streams[1].closed)
            finally:
                release.set()
                await asyncio.gather(first, second, return_exceptions=True)
            second.result()
        self.assertEqual(self.render.await_count, 1)
        self.assertTrue(all(stream.closed for stream in streams))
        self.assertTrue(all(not Path(stream.name).parent.exists() for stream in streams))
