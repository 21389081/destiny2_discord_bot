"""Approved weapon card layout, populated only from normalized Manifest data."""

from collections.abc import Sequence
from html import escape
from pathlib import Path

from ..errors import QueryError
from ..models import WeaponPerk, WeaponRecord
from .browser import render_card_pages
from .templates import fill_template

# Bump when the weapon card renderer, templates, or styles change its PNG output.
WEAPON_CARD_LAYOUT_VERSION = 1


def _image(path: str | None, alt: str, images: dict[str, str], class_name: str = "") -> str:
    source = images.get(path) if path else None
    if not source or not source.startswith(("data:image/png;base64,", "data:image/jpeg;base64,")):
        return '<span class="missing" aria-label="圖示未提供">◇</span>'
    return (
        f'<img class="{escape(class_name, quote=True)}" src="{escape(source, quote=True)}" '
        f'data-icon-path="{escape(path, quote=True)}" alt="{escape(alt, quote=True)}" />'
    )


def _icon(perk: WeaponPerk, images: dict[str, str]) -> str:
    return '<span class="round-icon">' + _image(perk["icon_path"], "", images) + "</span>"


def build_weapon_markup(query: str, records: Sequence[WeaponRecord], images: dict[str, str]) -> str:
    if len(records) != 1:
        raise QueryError("請選擇一個明確的武器版本後再查詢。")
    weapon = records[0]
    frame = weapon["frame"]
    stats = []
    for stat in weapon["stats"]:
        value, maximum = stat["value"], stat["maximum"]
        width = max(0, min(100, value / maximum * 100)) if value is not None and maximum else 0
        stats.append(
            f'<div class="stat"><span class="stat-label">{escape(stat["name"])}</span>'
            f'<span class="stat-track"><i style="width:{width:g}%"></i></span>'
            f'<span class="stat-value">{value if value is not None else "—"}</span></div>'
        )
    quick_stats = "".join(
        f"<div><dt>{escape(stat['name'])}</dt><dd>"
        f"{stat['value'] if stat['value'] is not None else '—'}</dd></div>"
        for stat in weapon["quick_stats"]
    )
    columns = []
    for column in weapon["perk_columns"]:
        rows = "".join(
            '<li class="perk-row">'
            + _icon(perk, images)
            + "<span>"
            + escape(perk["name"])
            + "</span></li>"
            for perk in column["perks"]
        )
        count = f"{len(column['perks'])} 項" if column["known"] else "未完整提供"
        if not rows:
            rows = '<li class="perk-row unavailable">未提供</li>'
        columns.append(
            f'<div class="perk-column"><h3>{escape(column["name"])}<span>{count}</span></h3>'
            f"<ul>{rows}</ul></div>"
        )
    classification = (
        f"<span>{escape(weapon['slot'])}</span><span>"
        + _image(weapon["damage_icon_path"], "", images, "damage-icon")
        + escape(weapon["damage_type"])
        + "</span><span>"
        + _image(weapon["ammo_icon_path"], "", images, "ammo-icon")
        + escape(weapon["ammo_type"])
        + "</span>"
    )
    unavailable = '<p class="unavailable">未提供</p>'
    versions = "".join(
        '<div class="weapon-version'
        + (
            ' selected" aria-current="true">'
            if version["weapon_hash"] == weapon["weapon_hash"]
            else '">'
        )
        + f'<span class="version-label">#版本{version["version_number"]}</span>'
        + f'<span class="version-hash">Hash {version["weapon_hash"]}</span></div>'
        for version in weapon["versions"]
    )
    return fill_template(
        "weapon-card.html",
        {
            "weapon_name": escape(weapon["name"]),
            "english_name": escape(weapon["english_name"] or ""),
            "source": escape(weapon["source"].removeprefix("來源：")),
            "rarity": escape(weapon["rarity"]),
            "weapon_type": escape(weapon["weapon_type"]),
            "classification": classification,
            "weapon_icon": _image(
                weapon["icon_path"], weapon["name"] + "武器圖標", images, "weapon-icon"
            ),
            "versions": versions,
            "frame_icon": _icon(frame, images)
            if frame
            else '<span class="round-icon missing">◇</span>',
            "frame_name": escape(frame["name"]) if frame else "框架未提供",
            "frame_description": escape(frame["description"]) if frame else "",
            "flavor_text": escape(weapon["flavor_text"]),
            "quick_stats": quick_stats,
            "stats": "".join(stats) or unavailable,
            "perk_columns": "".join(columns) or unavailable,
        },
        stylesheet="weapon-card.css",
    )


async def render_weapon_cards(
    query: str, records: Sequence[WeaponRecord], output_dir: str | Path
) -> list[Path]:
    if len(records) != 1:
        raise QueryError("請選擇一個明確的武器版本後再查詢。")
    return await render_card_pages(
        query,
        records,
        [records],
        output_dir,
        build_weapon_markup,
        "weapon",
        "武器",
        crop_to_card=True,
    )
