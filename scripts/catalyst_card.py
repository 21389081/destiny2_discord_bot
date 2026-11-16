"""Render the approved four-column catalyst card, without shared player files."""
import asyncio
import base64
import hashlib
import html
from pathlib import Path
import re

import aiohttp

from catalyst_query import ROOT, QueryError

# Limit expensive Chromium instances without blocking Discord's event loop.
_RENDER_SLOTS = asyncio.Semaphore(2)
CATEGORIES = ("動能武器", "能量武器", "威能武器")
_ICON_PATH = re.compile(r"/common/destiny2_content/icons/[a-fA-F0-9/_.-]+[.](?:png|jpg|jpeg)")


def _escape(value):
    return html.escape(str(value), quote=True)


async def load_icons(records, cache_dir=None):
    """Only static official icons are cached; requests never contain the API key."""
    cache = Path(cache_dir) if cache_dir else ROOT / "data/card-icons"
    await asyncio.to_thread(cache.mkdir, parents=True, exist_ok=True)
    paths = {r.get("iconPath") for r in records if r.get("iconPath")}
    icons = {}
    slots = asyncio.Semaphore(8)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
        async def load(path):
            if not _ICON_PATH.fullmatch(path) or ".." in path:
                return
            async with slots:
                file = cache / hashlib.sha256(path.encode()).hexdigest()
                payload = None
                try:
                    if file.exists():
                        payload = await asyncio.to_thread(file.read_bytes)
                    else:
                        async with session.get("https://www.bungie.net" + path) as response:
                            if response.status == 200:
                                payload = await response.read()
                    # Validate bytes, including cached downloads, before embedding.
                    if not payload or len(payload) > 2_000_000:
                        return
                    mime = ("image/png" if payload.startswith(bytes.fromhex("89504e470d0a1a0a"))
                            else "image/jpeg" if payload.startswith(bytes.fromhex("ffd8ff")) else None)
                    if mime:
                        icons[path] = "data:" + mime + ";base64," + base64.b64encode(payload).decode()
                        if not file.exists():
                            await asyncio.to_thread(file.write_bytes, payload)
                except (aiohttp.ClientError, TimeoutError, OSError):
                    # An unavailable icon must not prevent the player's progress reply.
                    return
        await asyncio.gather(*(load(path) for path in paths))
    return icons


def build_html(player, records, icons=None):
    """Escape all data and keep zero progress distinct from missing progress."""
    icons = icons or {}
    categories = list(CATEGORIES)
    categories.extend(sorted({r["category"] for r in records} - set(categories)))
    sections = []
    for index, category in enumerate(categories, 1):
        cards = []
        for row in (r for r in records if r["category"] == category):
            data_uri = icons.get(row.get("iconPath"), "")
            picture = (f'<img src="{_escape(data_uri)}" alt="">'
                       if data_uri.startswith(("data:image/png;base64,", "data:image/jpeg;base64,"))
                       else '<div class="missing" aria-label="武器圖示未提供">◇</div>')
            name = _escape(row["weaponName"])
            condition = _escape(" ".join(row.get("completionDescription", "").split())
                                or "官方未提供完成條件。")
            objectives = []
            for objective in row.get("objectiveDetails", []):
                label = objective["description"]
                n, total = objective.get("progress"), objective.get("completionValue")
                known = isinstance(n, int) and not isinstance(n, bool)
                valid_total = isinstance(total, int) and not isinstance(total, bool) and total > 0
                if label == "插入催化劑":
                    # User-defined display rule: strictly greater than 1 is green.
                    color = ("green" if n > 1 else "red") if known else "unavailable"
                    value = (f'<span class="insertion-square {color}" data-progress="{n}" '
                             f'role="img" aria-label="插入催化劑原始值 {n}"></span>'
                             if known else '<b>未提供</b>')
                    objectives.append('<div class="objective insert-goal"><div class="goal-line">'
                                      f'<span>插入催化劑</span>{value}</div></div>')
                    continue
                numbers = f"{n:,}" if known else "未提供"
                if valid_total:
                    numbers += f" / {total:,}"
                track, achieved = "", ""
                if known and valid_total:
                    percentage = max(0, min(100, n * 100 / total))
                    achieved = " achieved" if n >= total else ""
                    track = f'<div class="goal-track"><i style="width:{percentage:.4f}%"></i></div>'
                objectives.append(f'<div class="objective numeric-goal{achieved}"><div class="goal-line">'
                                  f'<span>{_escape(label)}</span><b>{numbers}</b></div>{track}</div>')
            goals = "".join(objectives) or '<div class="no-objective">本次 API 未提供進度，不能視為 0。</div>'
            cards.append(f'<article class="item" data-record="{row["recordHash"]}">{picture}'
                         f'<div class="identity"><h3>{name}<span class="name-condition">｜{condition}</span></h3></div>'
                         '<div class="details"><div class="goal-heading progress-heading">目前進度</div>'
                         f'{goals}</div></article>')
        if cards:
            sections.append('<section><div class="section-title"><div>'
                            f'<span class="section-index">{index:02}</span><h2>{_escape(category)}</h2>'
                            f'</div></div><div class="weapon-grid">{"".join(cards)}</div></section>')
    template = (ROOT / "templates/catalyst-card.html").read_text(encoding="utf-8")
    # One pass prevents user text that resembles a placeholder being substituted.
    present = [category for category in categories if any(r["category"] == category for r in records)]
    replacements = {"player": _escape(player), "sections": "".join(sections),
                    "categories": _escape("　／　".join(present))}
    return re.sub(r"[{][{](player|sections|categories)[}][}]", lambda m: replacements[m[1]], template)


def split_card_records(records):
    """Keep categories together, and preserve future categories in the last card."""
    groups = [[row for row in records if row["category"] == category]
              for category in CATEGORIES]
    groups[-1].extend(row for row in records if row["category"] not in CATEGORIES)
    groups = [group for group in groups if group]
    if not groups:
        raise QueryError("本次沒有可顯示的催化劑資料。")
    return groups


async def render_catalyst_cards(player, records, output_dir):
    """Render up to three category cards in one isolated browser session."""
    return await render_card_pages(player, records, split_card_records(records),
                                   output_dir, build_html, "catalysts", "催化劑")


async def render_card_pages(player, records, groups, output_dir, build_markup, prefix, label):
    """Shared bounded rendering session for weapon card commands."""
    try:
        async with asyncio.timeout(120):
            async with _RENDER_SLOTS:
                icons = await load_icons(records)
                output_dir = Path(output_dir)
                image_paths = []
                try:
                    from playwright.async_api import async_playwright
                except ImportError as exc:
                    raise QueryError("製圖元件尚未安裝，請管理者安裝 requirements.txt 與 Playwright Chromium。") from exc
                async with async_playwright() as playwright:
                    browser = await playwright.chromium.launch()
                    try:
                        context = await browser.new_context(
                            viewport={"width": 1440, "height": 1400}, device_scale_factor=1,
                            java_script_enabled=False, service_workers="block")
                        # All assets are inline. Block every browser network request.
                        await context.route("**/*", lambda route: route.abort())
                        page = await context.new_page()
                        for index, group in enumerate(groups, 1):
                            markup = build_markup(player, group, icons)
                            html_path = output_dir / f"{prefix}-{index}.html"
                            image_path = output_dir / f"{prefix}-{index}.png"
                            await asyncio.to_thread(html_path.write_text, markup, encoding="utf-8")
                            await page.set_content(markup, wait_until="load")
                            await page.evaluate("document.fonts.ready")
                            await page.locator("img").evaluate_all(
                                "images => Promise.all(images.map(image => image.decode()))")
                            height = await page.locator(".card").evaluate("el => el.scrollHeight")
                            if height > 30000:
                                raise QueryError(f"{label}圖片過長，請聯絡管理者調整版面。")
                            await page.screenshot(path=str(image_path), full_page=True, animations="disabled")
                            image_paths.append(image_path)
                    finally:
                        await browser.close()
                return image_paths
    except QueryError:
        raise
    except TimeoutError as exc:
        raise QueryError(f"{label}製圖逾時，請稍後再試。") from exc
    except Exception as exc:
        # Do not expose browser logs, credentials, or private player data.
        raise QueryError(f"{label}製圖失敗，請確認已執行 python -m playwright install chromium。") from exc
