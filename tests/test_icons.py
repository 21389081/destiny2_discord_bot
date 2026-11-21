"""Optional cache failures, bounded downloads and atomic publication."""

import asyncio
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, Mock, patch

from destiny_bot.rendering import icons

ICON = "/common/destiny2_content/icons/abcdef.png"
PNG = bytes.fromhex("89504e470d0a1a0a") + b"fixture"


def session_for(payload, status=200):
    async def chunks(size):
        yield payload

    response = Mock(status=status, content=Mock(iter_chunked=chunks))
    context = Mock(
        __aenter__=AsyncMock(return_value=response), __aexit__=AsyncMock(return_value=False)
    )
    session = Mock(get=Mock(return_value=context))
    return Mock(
        __aenter__=AsyncMock(return_value=session), __aexit__=AsyncMock(return_value=False)
    ), session


class IconTests(unittest.IsolatedAsyncioTestCase):
    async def test_unwritable_cache_still_uses_downloaded_icon_without_credentials(self):
        with TemporaryDirectory() as directory:
            context, session = session_for(PNG)
            with (
                patch.object(icons.aiohttp, "ClientSession", return_value=context) as client,
                patch.object(Path, "mkdir", side_effect=PermissionError),
                patch.object(icons, "write_cache") as write,
            ):
                result = await icons.load_icons([{"icon_path": ICON}], Path(directory))
            self.assertTrue(result[ICON].startswith("data:image/png;base64,"))
            write.assert_not_called()
            self.assertNotIn("headers", client.call_args.kwargs)
            session.get.assert_called_once_with("https://www.bungie.net" + ICON)

    async def test_cache_write_failure_does_not_discard_valid_download(self):
        with TemporaryDirectory() as directory:
            context, _ = session_for(PNG)
            with (
                patch.object(icons.aiohttp, "ClientSession", return_value=context),
                patch.object(icons, "write_cache", side_effect=PermissionError),
            ):
                result = await icons.load_icons([{"icon_path": ICON}], Path(directory))
            self.assertIn(ICON, result)

    async def test_invalid_cache_is_replaced_by_complete_download(self):
        with TemporaryDirectory() as directory:
            cache = Path(directory)
            file = icons.cache_path(ICON, cache)
            file.write_bytes(b"invalid")
            context, _ = session_for(PNG)
            with patch.object(icons.aiohttp, "ClientSession", return_value=context):
                result = await icons.load_icons([{"icon_path": ICON}], cache)
            self.assertIn(ICON, result)
            self.assertEqual(file.read_bytes(), PNG)

    async def test_oversized_and_failed_downloads_use_placeholders(self):
        with TemporaryDirectory() as directory:
            for payload, status in ((PNG * 10, 200), (PNG, 503), (b"not an image", 200)):
                context, _ = session_for(payload, status)
                with (
                    self.subTest(status=status, size=len(payload)),
                    patch.object(icons.aiohttp, "ClientSession", return_value=context),
                    patch.object(icons, "MAX_ICON_BYTES", 30),
                ):
                    self.assertEqual(
                        await icons.load_icons([{"icon_path": ICON}], Path(directory)), {}
                    )

    async def test_unsafe_paths_never_reach_http(self):
        with (
            TemporaryDirectory() as directory,
            patch.object(icons.aiohttp, "ClientSession") as client,
        ):
            records = [
                {"icon_path": path}
                for path in (
                    "https://example.com/a.png",
                    "/common/destiny2_content/icons/../a.png",
                    None,
                )
            ]
            self.assertEqual(await icons.load_icons(records, Path(directory)), {})
            client.assert_not_called()

    async def test_weapon_screenshot_damage_and_ammo_assets_use_only_official_paths(self):
        paths = [
            "/common/destiny2_content/screenshots/123.jpg",
            "/common/destiny2_content/icons/DestinyDamageTypeDefinition_deadbeef.png",
            "/img/destiny_content/ammo_types/special.png",
        ]
        with TemporaryDirectory() as directory:
            context, session = session_for(PNG)
            with patch.object(icons.aiohttp, "ClientSession", return_value=context) as client:
                result = await icons.load_icons([{"image_paths": paths}], Path(directory))
            self.assertEqual(set(result), set(paths))
            self.assertNotIn("headers", client.call_args.kwargs)
            self.assertEqual(
                {call.args[0] for call in session.get.call_args_list},
                {"https://www.bungie.net" + path for path in paths},
            )

    async def test_untrusted_extra_images_and_ammo_paths_never_reach_http(self):
        paths = [
            "https://example.com/a.png",
            "/img/destiny_content/ammo_types/../special.png",
            "/img/destiny_content/ammo_types/special.png?key=x",
            "/common/destiny2_content/screenshots/123.svg",
        ]
        with (
            TemporaryDirectory() as directory,
            patch.object(icons.aiohttp, "ClientSession") as client,
        ):
            self.assertEqual(await icons.load_icons([{"image_paths": paths}], Path(directory)), {})
            client.assert_not_called()

    async def test_activity_art_and_milestone_icons_use_official_credential_free_downloads(self):
        paths = [
            "/img/destiny_content/pgcr/raid_beanstalk.jpg",
            "/common/destiny2_content/icons/DestinyMilestoneDefinition_abcdef.png",
        ]
        with TemporaryDirectory() as directory:
            context, session = session_for(PNG)
            with patch.object(icons.aiohttp, "ClientSession", return_value=context) as client:
                result = await icons.load_icons([{"image_paths": paths}], Path(directory))
            self.assertEqual(set(result), set(paths))
            self.assertNotIn("headers", client.call_args.kwargs)
            self.assertEqual(
                {call.args[0] for call in session.get.call_args_list},
                {"https://www.bungie.net" + path for path in paths},
            )

    async def test_activity_images_are_bounded_and_reject_untrusted_paths(self):
        path = "/img/destiny_content/pgcr/raid_beanstalk.jpg"
        with TemporaryDirectory() as directory:
            for size, expected in ((60, True), (120, False)):
                context, _ = session_for(PNG + b"x" * size)
                with (
                    patch.object(icons.aiohttp, "ClientSession", return_value=context),
                    patch.object(icons, "MAX_ICON_BYTES", 30),
                    patch.object(icons, "MAX_ACTIVITY_IMAGE_BYTES", 100),
                ):
                    result = await icons.load_icons(
                        [{"image_paths": [path]}], Path(directory) / str(size)
                    )
                self.assertEqual(path in result, expected)
            with patch.object(icons.aiohttp, "ClientSession") as client:
                bad = [
                    path + "?api_key=secret",
                    "/img/destiny_content/pgcr/../raid.jpg",
                    "https://example.com/raid.jpg",
                    "/img/destiny_content/pgcr/raid.svg",
                    "/img/destiny_content/pgcr//evil.jpg",
                ]
                self.assertEqual(
                    await icons.load_icons([{"image_paths": bad}], Path(directory)), {}
                )
            client.assert_not_called()

    async def test_screenshot_has_a_separate_bounded_size_limit(self):
        path = "/common/destiny2_content/screenshots/123.jpg"
        with TemporaryDirectory() as directory:
            for size, expected in ((60, True), (120, False)):
                context, _ = session_for(PNG + b"x" * size)
                with (
                    patch.object(icons.aiohttp, "ClientSession", return_value=context),
                    patch.object(icons, "MAX_ICON_BYTES", 30),
                    patch.object(icons, "MAX_WEAPON_IMAGE_BYTES", 100),
                ):
                    cache = Path(directory) / str(size)
                    result = await icons.load_icons([{"image_paths": [path]}], cache)
                    self.assertEqual(path in result, expected)

    async def test_concurrent_cache_writes_publish_whole_files_and_remove_staging_files(self):
        with TemporaryDirectory() as directory:
            file = icons.cache_path(ICON, Path(directory))
            payloads = [bytes([value]) * 100_000 for value in range(8)]
            results = await asyncio.gather(
                *(asyncio.to_thread(icons.write_cache, file, payload) for payload in payloads),
                return_exceptions=True,
            )
            # Windows can refuse a racing replace. load_icons already keeps the
            # downloaded image in memory in that case; every published file must
            # still be complete and staging files must be removed.
            self.assertTrue(
                all(result is None or isinstance(result, OSError) for result in results)
            )
            self.assertIn(file.read_bytes(), payloads)
            self.assertEqual(list(Path(directory).iterdir()), [file])
