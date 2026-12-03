"""Process-wide reuse of complete weapon card PNG sets."""

import asyncio
import os
import re
from collections.abc import Awaitable, Callable
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from threading import Lock
from time import time
from zipfile import ZIP_STORED, BadZipFile, ZipFile

from ..errors import QueryError

_RETENTION = timedelta(days=7).total_seconds()
_CLEANUP_INTERVAL = timedelta(hours=1).total_seconds()
_CACHE_FILE = re.compile(r"[0-9a-f]{64}(?:-[a-z0-9_]+\.weapon-card\.tmp|\.weapon-card\.zip)")
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

type WeaponCardKey = tuple[int, str, int]  # Weapon Hash, verified Manifest, card layout.
type Images = tuple[tuple[str, bytes], ...]


class WeaponCardCache:
    def __init__(self, directory: Path, clock: Callable[[], float] = time):
        self.directory = directory
        self.clock = clock
        self._disk_queue = asyncio.Lock()
        self._disk_lock = Lock()
        self._in_flight: dict[WeaponCardKey, asyncio.Task[Images]] = {}
        self._cleanup_task: asyncio.Task[None] | None = None

    def start(self) -> None:
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())

    async def close(self) -> None:
        tasks: list[asyncio.Task[Images | None]] = list(self._in_flight.values())
        if self._cleanup_task is not None:
            tasks.append(self._cleanup_task)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def copy_cards(
        self,
        key: WeaponCardKey,
        render: Callable[[str], Awaitable[list[Path]]],
        directory: str,
    ) -> list[Path]:
        task = self._in_flight.get(key)
        if task is None:
            task = asyncio.create_task(self._load_or_render(key, render))
            self._in_flight[key] = task
            task.add_done_callback(lambda done: self._finish(key, done))

        # Cancelling an interaction must leave its shared render available to other waiters.
        images = await asyncio.shield(task)
        # Write independent copies. The synchronous writes finish before this interaction
        # can be cancelled and its TemporaryDirectory removed.
        paths = []
        for name, data in images:
            path = Path(directory) / name
            path.write_bytes(data)
            paths.append(path)
        return paths

    def _finish(self, key: WeaponCardKey, task: asyncio.Task[Images]) -> None:
        del self._in_flight[key]
        if not task.cancelled():
            task.exception()  # Observe failures even if every waiter has cancelled.

    async def _load_or_render(
        self, key: WeaponCardKey, render: Callable[[str], Awaitable[list[Path]]]
    ) -> Images:
        digest = sha256(repr(key).encode()).hexdigest()
        entry = self.directory / f"{digest}.weapon-card.zip"
        if (images := await self._on_disk(self._read, entry)) is not None:
            return images
        with TemporaryDirectory(prefix="destiny-weapon-render-") as directory:
            paths = await render(directory)
            completed = self.clock()
            images = tuple((path.name, path.read_bytes()) for path in paths)
        if not images:
            raise QueryError("武器製圖失敗，請稍後再試。")
        await self._on_disk(self._publish, entry, images, completed)
        return images

    async def _on_disk[**Args, Result](
        self, operation: Callable[Args, Result], *args: Args.args, **kwargs: Args.kwargs
    ) -> Result:
        def run() -> Result:
            # A cancelled await can release the queue while its thread is still working.
            with self._disk_lock:
                return operation(*args, **kwargs)

        # Wait for our turn before taking a thread from the default executor.
        async with self._disk_queue:
            return await asyncio.to_thread(run)

    def _read(self, entry: Path) -> Images | None:
        try:
            expires = entry.stat().st_mtime + _RETENTION
            if self.clock() >= expires:
                return None
            with ZipFile(entry) as archive:
                pages = archive.infolist()
                names = {page.filename for page in pages}
                if (
                    not pages
                    or archive.comment != str(len(pages)).encode("ascii")
                    or len(names) != len(pages)
                    or any(Path(name).name != name or not name.endswith(".png") for name in names)
                    or any(page.compress_type != ZIP_STORED for page in pages)
                ):
                    return None
                # Reading each member verifies the ZIP CRC before sharing any page.
                images = tuple((page.filename, archive.read(page)) for page in pages)
            if self.clock() < expires and all(
                data.startswith(_PNG_SIGNATURE) for _, data in images
            ):
                return images
        except OSError, BadZipFile, EOFError, ValueError, RuntimeError:
            pass
        return None

    def _publish(self, entry: Path, images: Images, completed: float) -> None:
        staging = None
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            try:
                with NamedTemporaryFile(
                    dir=self.directory,
                    prefix=f"{entry.name.removesuffix('.weapon-card.zip')}-",
                    suffix=".weapon-card.tmp",
                    delete=False,
                ) as output:
                    staging = Path(output.name)
                    with ZipFile(output, "w", compression=ZIP_STORED) as archive:
                        archive.comment = str(len(images)).encode("ascii")
                        for name, data in images:
                            archive.writestr(name, data)
                os.utime(staging, (completed, completed))
                staging.replace(entry)
            finally:
                if staging is not None:
                    staging.unlink(missing_ok=True)
        except OSError, ValueError:
            # The rendered PNGs still belong to all waiting interactions.
            pass

    async def _cleanup_loop(self) -> None:
        while True:
            await self._on_disk(self._remove_expired)
            await asyncio.sleep(_CLEANUP_INTERVAL)

    def _remove_expired(self) -> None:
        try:
            entries = list(self.directory.iterdir())
        except OSError, ValueError:
            return
        now = self.clock()
        for entry in entries:
            if _CACHE_FILE.fullmatch(entry.name):
                try:
                    if now - entry.stat().st_mtime >= _RETENTION:
                        entry.unlink()
                except OSError, ValueError:
                    continue
