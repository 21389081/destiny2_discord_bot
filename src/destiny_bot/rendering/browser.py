"""Bounded, isolated Chromium rendering shared by all card commands."""

import asyncio
from collections.abc import Callable, Sequence
from pathlib import Path

from ..errors import QueryError
from ..models import CardRecord
from .icons import discard_icon, load_icons

_RENDER_SLOTS = asyncio.Semaphore(2)
_RENDER_TIMEOUT = 120
_DECODE_IMAGES = """images => Promise.all(images.map(async image => {
    try {
        await image.decode();
        return null;
    } catch {
        const path = image.dataset.iconPath;
        const placeholder = document.createElement('div');
        const artwork = image.classList.contains('weapon-art');
        const activity = image.classList.contains('activity-art');
        placeholder.className = artwork ? 'art-missing' : activity ? 'activity-art-missing' : 'missing';
        placeholder.textContent = artwork ? '武器全圖未提供' : activity ? '活動圖片未提供' : '◇';
        placeholder.setAttribute('aria-label', artwork ? '武器全圖未提供' : activity ? '活動圖片未提供' : '圖示未提供');
        image.replaceWith(placeholder);
        return path;
    }
}))"""


async def render_card_pages[Record: CardRecord](
    player: str,
    records: Sequence[Record],
    groups: Sequence[Sequence[Record]],
    output_dir: str | Path,
    build_markup: Callable[[str, Sequence[Record], dict[str, str]], str],
    prefix: str,
    label: str,
    *,
    crop_to_card: bool = False,
) -> list[Path]:
    try:
        async with asyncio.timeout(_RENDER_TIMEOUT):
            async with _RENDER_SLOTS:
                icons = await load_icons(records)
                output_dir = Path(output_dir)
                image_paths = []
                try:
                    from playwright.async_api import async_playwright
                except ImportError as exc:
                    raise QueryError(
                        "製圖元件尚未安裝，請管理者安裝 requirements.txt 與 Playwright Chromium。"
                    ) from exc
                async with async_playwright() as playwright:
                    browser = await playwright.chromium.launch()
                    try:
                        context = await browser.new_context(
                            viewport={"width": 1440, "height": 1400},
                            device_scale_factor=1,
                            java_script_enabled=False,
                            service_workers="block",
                        )
                        await context.route("**/*", lambda route: route.abort())
                        page = await context.new_page()
                        for index, group in enumerate(groups, 1):
                            markup = build_markup(player, group, icons)
                            html_path = output_dir / f"{prefix}-{index}.html"
                            image_path = output_dir / f"{prefix}-{index}.png"
                            await asyncio.to_thread(html_path.write_text, markup, encoding="utf-8")
                            await page.set_content(markup, wait_until="load")
                            await page.evaluate("document.fonts.ready")
                            failed = await page.locator("img").evaluate_all(_DECODE_IMAGES)
                            for path in set(failed) - {None}:
                                icons.pop(path, None)
                                await asyncio.to_thread(discard_icon, path)
                            height = await page.locator(".card").evaluate("el => el.scrollHeight")
                            if height > 30000:
                                raise QueryError(f"{label}圖片過長，請聯絡管理者調整版面。")
                            if crop_to_card:
                                await page.locator(".card").screenshot(
                                    path=str(image_path), animations="disabled"
                                )
                            else:
                                await page.screenshot(
                                    path=str(image_path), full_page=True, animations="disabled"
                                )
                            image_paths.append(image_path)
                    finally:
                        await browser.close()
                return image_paths
    except QueryError:
        raise
    except TimeoutError as exc:
        raise QueryError(f"{label}製圖逾時，請稍後再試。") from exc
    except Exception as exc:
        raise QueryError(
            f"{label}製圖失敗，請確認已執行 python -m playwright install chromium。"
        ) from exc
