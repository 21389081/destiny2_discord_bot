"""Weekly Kyber's Corner snapshot. Only the background worker accesses the site."""

import asyncio
import json
import logging
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

import aiohttp
from bs4 import BeautifulSoup

from .config import ROOT
from .manifest import get_definition, manifest_version, open_manifest
from .manual_weekly import MANUAL_SECTIONS, load_manual_weekly
from .models import ManualWeeklyActivity

URL = "https://kyberscorner.com/destiny2/weekly-reset/"
CACHE = Path("data/kyber-weekly.json")
WEEK = timedelta(days=7)
logger = logging.getLogger(__name__)

# English activity names -> reviewed DestinyActivityDefinition IDs, not a schedule.
DUNGEONS = {
    "the shattered throne": 2032534090,
    "shattered throne": 2032534090,
    "pit of heresy": 2582501063,
    "prophecy": 1077850348,
    "grasp of avarice": 4078656646,
    "duality": 2823159265,
    "spire of the watcher": 1262462921,
    "ghosts of the deep": 313828469,
    "warlord's ruin": 2004855007,
    "vesper's host": 1915770060,
    "sundered doctrine": 3834447244,
}
ALERTS = {
    "the arms dealer": 2378719024,
    "arms dealer": 2378719024,
    "warden of nothing": 2320403638,
    "birthplace of the vile": 2241536682,
    "defiant battleground: edz": 3225381482,
    "defiant battlegrounds: edz": 3225381482,
    "the sunless cell": 3416179771,
    "sunless cell": 3416179771,
    "exodus crash": 2459768558,
}


def week_start(now: datetime) -> datetime:
    utc = now.astimezone(UTC)
    reset = utc.replace(hour=17, minute=0, second=0, microsecond=0)
    reset -= timedelta(days=(utc.weekday() - 1) % 7)
    return reset if utc >= reset else reset - WEEK


def parse_page(html: str, now: datetime) -> list[int]:
    page = BeautifulSoup(html, "html.parser")
    panels = page.select(".kwr-reset-status-panel[data-reset-end]")
    if (
        len(panels) != 1
        or datetime.fromisoformat(str(panels[0]["data-reset-end"])) != week_start(now) + WEEK
    ):
        raise ValueError("Unexpected reset date")
    cards = page.select('#kwr-featured article[data-activity-type="dungeon"]')
    alerts = [
        label.find_next_sibling("strong")
        for label in page.select("#kwr-alerts summary small")
        if label.get_text(strip=True).casefold() == "grandmaster"
    ]
    if len(cards) != 2 or len(alerts) != 1:
        raise ValueError("Incomplete rotation")
    titles = [card.find("h4") for card in cards] + alerts
    if any(title is None for title in titles):
        raise ValueError("Missing activity title")
    names = [
        " ".join(title.get_text(" ", strip=True).split()).replace("’", "'").casefold()
        for title in titles
    ]
    hashes = [DUNGEONS[names[0]], DUNGEONS[names[1]], ALERTS[names[2]]]
    if hashes[0] == hashes[1]:
        raise ValueError("Duplicate dungeon")
    return hashes


def _activities(
    db: sqlite3.Connection, hashes: list[int], stamp: datetime, now: datetime
) -> list[ManualWeeklyActivity]:
    if (
        not isinstance(hashes, list)
        or len(hashes) != 3
        or any(type(h) is not int for h in hashes)
        or hashes[0] == hashes[1]
        or not all(h in DUNGEONS.values() for h in hashes[:2])
        or hashes[2] not in ALERTS.values()
        or stamp.tzinfo is None
        or stamp > now
    ):
        raise ValueError("Invalid weekly snapshot")
    rows = []
    for index, key in enumerate(hashes):
        activity = get_definition(db, "DestinyActivityDefinition", key)
        display = (
            activity.get("originalDisplayProperties") or activity.get("displayProperties") or {}
        )
        name = display.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Missing localized activity")
        image = activity.get("pgcrImage")
        rows.append(
            ManualWeeklyActivity(
                source="kyber",
                section="manual_dungeons" if index < 2 else "manual_grandmaster",
                name=name,
                updated_at=stamp,
                stale=stamp < week_start(now),
                icon_path=None,
                image_path=image,
                image_paths=[image] if image else [],
            )
        )
    return rows


def _cached(root: Path, db: sqlite3.Connection, now: datetime) -> list[ManualWeeklyActivity]:
    try:
        data = json.loads((root / CACHE).read_bytes())
        stamp = datetime.fromisoformat(data["updated_at"])
        if stamp.tzinfo is None or data["reset"] != week_start(stamp).isoformat():
            return []
        return _activities(db, data["hashes"], stamp, now)
    except OSError, KeyError, ValueError, TypeError, OverflowError:
        return []


def rotations(root: Path, db: sqlite3.Connection, now: datetime) -> list[ManualWeeklyActivity]:
    cached = _cached(root, db, now)
    if cached and not cached[0]["stale"]:
        return cached
    manual = load_manual_weekly(root)
    result = []
    for section in MANUAL_SECTIONS:
        saved = [r for r in manual if r["section"] == section]
        previous = [r for r in cached if r["section"] == section]
        if previous and (not saved or previous[0]["updated_at"] >= saved[0]["updated_at"]):
            result.extend(previous)
        else:
            for row in saved:
                row["stale"] = row["updated_at"] < week_start(now)
            result.extend(saved)
    return result


def _current(root: Path, now: datetime) -> bool:
    with open_manifest(manifest_version(root), root) as db:
        rows = _cached(root, db, now)
        return bool(rows and not rows[0]["stale"])


def save_page(root: Path, html: str, now: datetime) -> None:
    hashes = parse_page(html, now)
    with open_manifest(manifest_version(root), root) as db:
        _activities(db, hashes, now, now)
    payload = {
        "reset": week_start(now).isoformat(),
        "updated_at": now.isoformat(),
        "hashes": hashes,
    }
    target = root / CACHE
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = NamedTemporaryFile(dir=target.parent, delete=False)
    try:
        with temp:
            temp.write(json.dumps(payload).encode())
        Path(temp.name).replace(target)
    finally:
        Path(temp.name).unlink(missing_ok=True)


async def fetch_page() -> str:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25)) as session:
        async with session.get(URL, allow_redirects=False) as response:
            if response.status != 200 or response.content_type != "text/html":
                raise ValueError("Unexpected weekly response")
            body = bytearray()
            async for chunk in response.content.iter_chunked(65536):
                body.extend(chunk)
                if len(body) > 3_000_000:
                    raise ValueError("Weekly page too large")
            return body.decode("utf-8")


async def update_loop(root: Path = ROOT) -> None:
    while True:
        reset = week_start(datetime.now(UTC))
        for attempt in range(25):
            now = datetime.now(UTC)
            if week_start(now) != reset:
                break
            try:
                if not await asyncio.to_thread(_current, root, now):
                    html = await fetch_page()
                    await asyncio.to_thread(save_page, root, html, datetime.now(UTC))
                    logger.info("已更新 Kyber's Corner 週報")
                break
            except Exception as exc:
                logger.warning("週報更新失敗（%d/25）：%s", attempt + 1, type(exc).__name__)
            if attempt < 24:
                await asyncio.sleep(
                    max(0, min(1800, (reset + WEEK - datetime.now(UTC)).total_seconds()))
                )
        await asyncio.sleep(max(0, (reset + WEEK - datetime.now(UTC)).total_seconds()))
