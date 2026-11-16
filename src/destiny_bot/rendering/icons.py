"""Best-effort official icon downloads; cache failures never block player cards."""

import asyncio
import base64
import hashlib
import os
import re
import tempfile
from collections.abc import Sequence
from pathlib import Path

import aiohttp

from ..config import ROOT
from ..models import CardRecord

MAX_ICON_BYTES = 2_000_000
ICON_PATH = re.compile(r"/common/destiny2_content/icons/[a-fA-F0-9/_.-]+[.](?:png|jpg|jpeg)")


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


def image_mime(payload: bytes) -> str | None:
    """Screen formats here; Chromium handles full decoding and damaged-image fallback."""
    if not payload or len(payload) > MAX_ICON_BYTES:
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
    paths = {
        row["icon_path"]
        for row in records
        if isinstance(row.get("icon_path"), str)
        and ICON_PATH.fullmatch(row["icon_path"])
        and ".." not in row["icon_path"]
    }
    if not paths:
        return {}
    icons = {}
    slots = asyncio.Semaphore(8)
    # This session deliberately has no Bungie API key or player headers.
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:

        async def load(path: str) -> None:
            async with slots:
                file = cache_path(path, cache)
                try:
                    payload = await asyncio.to_thread(file.read_bytes)
                except OSError:
                    payload = b""
                mime = image_mime(payload)
                if mime is None:
                    await asyncio.to_thread(discard_icon, path, cache)
                    try:
                        async with session.get("https://www.bungie.net" + path) as response:
                            if response.status != 200:
                                return
                            chunks, size = [], 0
                            async for chunk in response.content.iter_chunked(65536):
                                size += len(chunk)
                                if size > MAX_ICON_BYTES:
                                    return
                                chunks.append(chunk)
                            payload = b"".join(chunks)
                    except aiohttp.ClientError, TimeoutError, OSError:
                        return
                    mime = image_mime(payload)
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
