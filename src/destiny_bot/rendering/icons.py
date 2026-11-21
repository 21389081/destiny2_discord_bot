"""Best-effort official card images; cache failures never block rendering."""

import asyncio
import base64
import hashlib
import os
import re
import tempfile
from collections.abc import Sequence
from pathlib import Path

import aiohttp

from ..config import AMMO_ICONS, MAX_ACTIVITY_IMAGE_BYTES, MAX_WEAPON_IMAGE_BYTES, ROOT
from ..models import CardRecord

MAX_ICON_BYTES = 2_000_000
ICON_PATH = re.compile(
    r"/common/destiny2_content/icons/"
    r"(?:[a-fA-F0-9/_.-]+|Destiny(?:DamageType|Milestone|Activity|ActivityType)Definition_[a-fA-F0-9]+)"
    r"[.](?:png|jpg|jpeg)"
)
SCREENSHOT_PATH = re.compile(r"/common/destiny2_content/screenshots/[0-9]{1,10}[.]jpg")
ACTIVITY_IMAGE_PATH = re.compile(r"/img/destiny_content/pgcr/[a-zA-Z0-9_-]+[.](?:jpg|jpeg|png)")


def is_image_path(path: object) -> bool:
    return (
        isinstance(path, str)
        and ".." not in path
        and bool(
            ICON_PATH.fullmatch(path)
            or SCREENSHOT_PATH.fullmatch(path)
            or ACTIVITY_IMAGE_PATH.fullmatch(path)
            or path in AMMO_ICONS.values()
        )
    )


def cache_path(path: str, cache_dir: Path | None = None) -> Path:
    cache = cache_dir if cache_dir is not None else ROOT / "data/card-icons"
    return cache / hashlib.sha256(path.encode()).hexdigest()


def discard_icon(path: str, cache_dir: Path | None = None) -> None:
    """Evict a damaged icon if permissions allow it."""
    try:
        cache_path(path, cache_dir).unlink(missing_ok=True)
    except OSError:
        pass


def write_cache(file: Path, payload: bytes) -> None:
    """Publish complete bytes atomically, including when two queries share an icon."""
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=file.parent, prefix=".icon-", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(payload)
        os.replace(temporary, file)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def image_mime(payload: bytes, *, max_bytes: int | None = None) -> str | None:
    """Screen formats here; Chromium handles full decoding and damaged-image fallback."""
    if not payload or len(payload) > (MAX_ICON_BYTES if max_bytes is None else max_bytes):
        return None
    if payload.startswith(bytes.fromhex("89504e470d0a1a0a")):
        return "image/png"
    if payload.startswith(bytes.fromhex("ffd8ff")):
        return "image/jpeg"
    return None


async def load_icons(
    records: Sequence[CardRecord], cache_dir: Path | None = None
) -> dict[str, str]:
    cache = cache_dir if cache_dir is not None else ROOT / "data/card-icons"
    writable = True
    try:
        await asyncio.to_thread(cache.mkdir, parents=True, exist_ok=True)
    except OSError:
        writable = False
    paths = set()
    for row in records:
        candidates = [row.get("icon_path"), *row.get("image_paths", [])]
        paths.update(path for path in candidates if is_image_path(path))
    if not paths:
        return {}
    icons = {}
    slots = asyncio.Semaphore(8)
    # This session deliberately has no Bungie API key or player headers.
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:

        async def load(path: str) -> None:
            async with slots:
                file = cache_path(path, cache)
                limit = MAX_ICON_BYTES
                if SCREENSHOT_PATH.fullmatch(path):
                    limit = MAX_WEAPON_IMAGE_BYTES
                elif ACTIVITY_IMAGE_PATH.fullmatch(path):
                    limit = MAX_ACTIVITY_IMAGE_BYTES
                try:
                    payload = await asyncio.to_thread(file.read_bytes)
                except OSError:
                    payload = b""
                mime = image_mime(payload, max_bytes=limit)
                if mime is None:
                    await asyncio.to_thread(discard_icon, path, cache)
                    try:
                        async with session.get("https://www.bungie.net" + path) as response:
                            if response.status != 200:
                                return
                            chunks, size = [], 0
                            async for chunk in response.content.iter_chunked(65536):
                                size += len(chunk)
                                if size > limit:
                                    return
                                chunks.append(chunk)
                            payload = b"".join(chunks)
                    except aiohttp.ClientError, TimeoutError, OSError:
                        return
                    mime = image_mime(payload, max_bytes=limit)
                    if mime is None:
                        return
                    if writable:
                        try:
                            await asyncio.to_thread(write_cache, file, payload)
                        except OSError:
                            pass
                icons[path] = "data:" + mime + ";base64," + base64.b64encode(payload).decode()

        await asyncio.gather(*(load(path) for path in paths))
    return icons
