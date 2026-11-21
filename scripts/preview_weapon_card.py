"""Render the fixed weapon design fixture, independently of the Discord bot.

First run: python scripts/preview_weapon_card.py --download-assets
Later runs are offline: python scripts/preview_weapon_card.py
"""

import argparse
import asyncio
import base64
import hashlib
import json
import mimetypes
import re
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output/weapon-preview"
CACHE = OUTPUT / "assets"
ORIGIN = "https://www.bungie.net"
MAX_ASSET_BYTES = 5 * 1024 * 1024
OFFICIAL_UI_ASSETS = frozenset({"/img/destiny_content/ammo_types/special.png"})


def asset_paths(data):
    paths = {
        data["weapon"]["displayProperties"].get("icon"),
        data["damage_type"].get("icon"),
        data.get("ammo_icon", {}).get("icon"),
    }
    items = [data["frame"], *data["origin_traits"]]
    for column in data["perk_columns"]:
        items.extend(column["items"])
    paths.update(item["displayProperties"].get("icon") for item in items)
    return sorted(path for path in paths if path)


def cache_path(path):
    if not path.startswith("/common/destiny2_content/") and path not in OFFICIAL_UI_ASSETS:
        raise ValueError("Only official Bungie static assets are supported.")
    suffix = Path(path).suffix.lower()
    if suffix not in {".png", ".jpg", ".jpeg"}:
        raise ValueError("Unsupported asset format.")
    return CACHE / (hashlib.sha256(path.encode()).hexdigest() + suffix)


def download_assets(data):
    # No API key, cookies, player accounts, or modifications to the local Manifest.
    manifest = None
    for _ in range(3):
        try:
            with urllib.request.urlopen(
                ORIGIN + "/Platform/Destiny2/Manifest/", timeout=15
            ) as reply:
                manifest = json.load(reply)
            break
        except OSError:
            continue
    if manifest is None:
        raise ValueError("Could not verify the official Manifest version; try again later.")
    if manifest.get("Response", {}).get("version") != data["provenance"]["manifest_version"]:
        raise ValueError("Manifest version changed; review the preview fixture before refreshing.")
    CACHE.mkdir(parents=True, exist_ok=True)

    def download(path):
        target = cache_path(path)
        if target.exists():
            return
        try:
            with urllib.request.urlopen(ORIGIN + path, timeout=20) as reply:
                content = reply.read(MAX_ASSET_BYTES + 1)
            if len(content) > MAX_ASSET_BYTES:
                return
            temporary = target.with_suffix(target.suffix + ".tmp")
            temporary.write_bytes(content)
            temporary.replace(target)
        except OSError, urllib.error.URLError:
            # Images are optional. Missing or corrupt images render as placeholders.
            return

    with ThreadPoolExecutor(max_workers=4) as executor:
        list(executor.map(download, asset_paths(data)))


def inline_image(path, alt, class_name=""):
    target = cache_path(path) if path else None
    try:
        content = target.read_bytes() if target else None
    except OSError:
        content = None
    if not content:
        return '<span class="missing" aria-label="圖示未提供">◇</span>'
    encoded = base64.b64encode(content).decode("ascii")
    mime = mimetypes.guess_type(target.name)[0]
    return (
        f'<img class="{escape(class_name, quote=True)}" '
        f'src="data:{mime};base64,{encoded}" alt="{escape(alt, quote=True)}" />'
    )


def icon(item):
    display = item["displayProperties"]
    return '<span class="round-icon">' + inline_image(display.get("icon"), "") + "</span>"


def build_markup(data):
    weapon = data["weapon"]
    frame = data["frame"]["displayProperties"]
    stats = {stat["statHash"]: stat for stat in data["stats"]}
    bar_hashes = (3614673599, 2523465841, 155624089, 943549884, 4188031367, 1345609583)
    quick_hashes = (4284893193, 3871231066, 3555269338, 2715839340)
    stat_rows = []
    for stat_hash in bar_hashes:
        stat = stats.get(stat_hash)
        value = stat["value"] if stat else None
        label = stat["displayProperties"]["name"] if stat else "未提供"
        width = max(0, min(100, value)) if value is not None else 0
        stat_rows.append(
            f'<div class="stat"><span class="stat-label">{escape(label)}</span>'
            f'<span class="stat-track"><i style="width:{width}%"></i></span>'
            f'<span class="stat-value">{value if value is not None else "—"}</span></div>'
        )
    quick_rows = []
    for stat_hash in quick_hashes:
        stat = stats.get(stat_hash)
        label = stat["displayProperties"]["name"] if stat else "未提供"
        value = stat["value"] if stat else "—"
        quick_rows.append(f"<div><dt>{escape(label)}</dt><dd>{value}</dd></div>")
    columns = []
    perk_columns = [
        *data["perk_columns"],
        {"title": "本源特長", "items": data["origin_traits"]},
    ]
    for column in perk_columns:
        rows = "".join(
            '<li class="perk-row">'
            + icon(item)
            + "<span>"
            + escape(item["displayProperties"]["name"])
            + "</span></li>"
            for item in column["items"]
        )
        columns.append(
            f'<div class="perk-column"><h3>{escape(column["title"])}'
            f"<span>{len(column['items'])} 項</span></h3><ul>{rows}</ul></div>"
        )
    damage = data["damage_type"]
    ammo = {1: "主要彈藥", 2: "特殊彈藥", 3: "重型彈藥"}.get(
        weapon["equippingBlock"].get("ammoType"), "彈藥未提供"
    )
    classification = (
        f"<span>{escape(data['bucket']['name'])}</span><span>"
        + inline_image(damage.get("icon"), "", "damage-icon")
        + escape(damage["name"])
        + "</span><span>"
        + inline_image(data.get("ammo_icon", {}).get("icon"), "", "ammo-icon")
        + f"{ammo}</span>"
    )
    values = {
        "styles": (ROOT / "templates/weapon-card.css").read_text(encoding="utf-8"),
        "weapon_name": escape(weapon["displayProperties"]["name"]),
        "english_name": escape(data["english_name"]),
        "rarity": escape(weapon["inventory"]["tierTypeName"]),
        "weapon_type": escape(weapon["itemTypeDisplayName"]),
        "classification": classification,
        "weapon_icon": inline_image(
            weapon["displayProperties"].get("icon"),
            weapon["displayProperties"]["name"] + "武器圖標",
            "weapon-icon",
        ),
        "versions": "".join(
            '<div class="weapon-version'
            + (' selected" aria-current="true">' if version["hash"] == weapon["hash"] else '">')
            + f'<span class="version-label">#版本{index}</span>'
            + f'<span class="version-hash">Hash {version["hash"]}</span></div>'
            for index, version in enumerate(data.get("versions") or [{"hash": weapon["hash"]}], 1)
        ),
        "frame_icon": icon(data["frame"]),
        "frame_name": escape(frame["name"]),
        "frame_description": escape(frame["description"]),
        "flavor_text": escape(weapon.get("flavorText", "")),
        "quick_stats": "".join(quick_rows),
        "stats": "".join(stat_rows),
        "perk_columns": "".join(columns),
        "source": escape(
            (data["collectible"].get("sourceString") or "官方未提供").removeprefix("來源：")
        ),
    }
    template = (ROOT / "templates/weapon-card.html").read_text(encoding="utf-8")
    return re.sub(r"\{\{([a-z_]+)\}\}", lambda match: values[match[1]], template)


async def render(markup):
    from playwright.async_api import async_playwright

    OUTPUT.mkdir(parents=True, exist_ok=True)
    html_path = OUTPUT / "mint-retrograde.html"
    image_path = OUTPUT / "mint-retrograde.png"
    html_path.write_text(markup, encoding="utf-8")
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        try:
            context = await browser.new_context(
                viewport={"width": 1440, "height": 1100},
                device_scale_factor=1,
                java_script_enabled=False,
                service_workers="block",
            )
            await context.route("**/*", lambda route: route.abort())
            page = await context.new_page()
            await page.set_content(markup, wait_until="load")
            await page.evaluate("document.fonts.ready")
            failures = await page.locator("img").evaluate_all("""async images => {
                let failed = 0;
                for (const image of images) {
                    try { await image.decode(); }
                    catch {
                        failed++;
                        const placeholder = document.createElement('span');
                        placeholder.className = 'missing';
                        placeholder.textContent = '◇';
                        image.replaceWith(placeholder);
                    }
                }
                return failed;
            }""")
            # Keep the saved standalone HTML consistent with the rendered placeholders.
            html_path.write_text(await page.content(), encoding="utf-8")
            await page.locator(".weapon-card").screenshot(
                path=str(image_path), animations="disabled"
            )
            size = await page.locator(".weapon-card").bounding_box()
            print(
                f"Rendered {int(size['width'])} x {int(size['height'])}; missing images: {failures}"
            )
        finally:
            await browser.close()
    print(html_path)
    print(image_path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download-assets", action="store_true")
    args = parser.parse_args()
    data = json.loads((ROOT / "assets/weapon-preview.json").read_text(encoding="utf-8"))
    if args.download_assets:
        download_assets(data)
    asyncio.run(render(build_markup(data)))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit(
            "武器預覽製圖失敗，請確認範例 Manifest 版本、素材連線與 Chromium 安裝。"
        ) from None
