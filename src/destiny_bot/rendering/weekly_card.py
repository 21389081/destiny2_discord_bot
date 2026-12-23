"""Image-led weekly activities and public Xur merchandise."""

from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from typing import cast

from ..errors import QueryError
from ..manual_weekly import MANUAL_SECTIONS
from ..models import ManualWeeklyActivity, WeeklyActivity, WeeklyReport, XurInventory, XurItem
from ..xur import XUR_EQUIPMENT_HASH, XUR_VENDOR_HASH
from .browser import render_card_pages
from .templates import fill_template

# Fixed UTC+08:00 avoids an optional system tzdata dependency on Windows.
_TAIPEI = timezone(timedelta(hours=8), "Asia/Taipei")
_SECTION_LABELS = {
    "raid_rotation": ("本週輪換", "本週啟用每週完成挑戰的掠奪任務"),
    "event": ("限時活動", "目前公開的活動與競技內容"),
    "challenge": ("每週挑戰", "本週公開的活動目標"),
}

type WeeklyRecord = WeeklyActivity | ManualWeeklyActivity | XurItem


def split_weekly_records(records: Sequence[WeeklyRecord]) -> list[list[WeeklyRecord]]:
    featured = [
        row
        for row in records
        if row["section"] in _SECTION_LABELS or row["section"] in MANUAL_SECTIONS
    ]
    other = [row for row in records if row["section"] == "xur"]
    pages = [featured[index : index + 6] for index in range(0, len(featured), 6)]
    if other and pages and len(pages[-1]) <= 3:
        pages[-1].extend(other[:12])
        other = other[12:]
    pages.extend(other[index : index + 12] for index in range(0, len(other), 12))
    if len(pages) > 10:
        raise QueryError("本週資料過多，超過單次附件數量限制，請聯絡管理者。")
    return pages or [[]]


def _date(value: datetime | None, *, year: bool = False) -> str:
    if value is None:
        return "未提供"
    return value.astimezone(_TAIPEI).strftime("%Y.%m.%d %H:%M" if year else "%m/%d %H:%M")


def _image(row: WeeklyActivity | ManualWeeklyActivity, images: dict[str, str]) -> str:
    path = row["image_path"]
    source = images.get(path) if path else None
    if not source or not source.startswith(("data:image/png;base64,", "data:image/jpeg;base64,")):
        return '<div class="activity-art-missing" aria-label="活動圖片未提供">活動圖片未提供</div>'
    return (
        f'<img class="activity-art" src="{escape(source, quote=True)}" '
        f'data-icon-path="{escape(path, quote=True)}" alt="{escape(row["name"], quote=True)}" />'
    )


def _period(row: WeeklyActivity) -> str:
    start, end = row["start_date"], row["end_date"]
    if start is not None and end is not None:
        return f"{_date(start)} — {_date(end)}"
    if end is not None:
        return f"至 {_date(end)}"
    if start is not None:
        return f"{_date(start)} 起 · 結束時間未提供"
    return "活動時間未提供"


def _activity_markup(row: WeeklyActivity, images: dict[str, str]) -> str:
    party = f"最多 {row['max_players']} 人" if row["max_players"] is not None else ""
    metadata = " · ".join(value for value in (row["category"], party) if value)
    challenges = "".join(f"<li>{escape(value)}</li>" for value in row["challenges"])
    variants = " ／ ".join(row["variants"]) if len(row["variants"]) > 1 else ""
    return (
        '<article class="activity"><div class="artwork">'
        + _image(row, images)
        + '<div class="art-shade"></div>'
        + f'<div class="art-caption"><p>{escape(metadata)}</p><h3>{escape(row["name"])}</h3>'
        + '</div></div><div class="activity-content">'
        + f'<p class="description">{escape(row["description"] or "活動描述未提供")}</p>'
        + (f'<p class="variants">{escape(variants)}</p>' if variants else "")
        + (
            f'<div class="activity-challenge"><h4>本週目標</h4><ul>{challenges}</ul></div>'
            if challenges
            else ""
        )
        + f'<p class="period">{escape(_period(row))} <span>台灣時間</span></p></div></article>'
    )


def _xur_item_markup(item: XurItem, images: dict[str, str]) -> str:
    path = item["icon_path"]
    source = images.get(path) if path else None
    icon = '<div class="missing" aria-label="商品圖示未提供">◇</div>'
    if source and source.startswith(("data:image/png;base64,", "data:image/jpeg;base64,")):
        icon = f'<img src="{escape(source, quote=True)}" data-icon-path="{escape(path, quote=True)}" alt="" />'
    labels = [
        value
        for value in (
            "異域" if item["exotic"] is True else "",
            item["class_name"],
            item["item_type"],
        )
        if value
    ]
    quantity = f"數量 {item['quantity']}" if item["quantity"] is not None else "數量未提供"
    return (
        f'<article class="sale-item{" exotic" if item["exotic"] is True else ""}"><div class="sale-image">{icon}</div>'
        f'<div class="sale-content"><p class="sale-type">{escape(" · ".join(labels))}</p>'
        f"<h3>{escape(item['name'])}</h3>"
        f'<p class="sale-quantity">{escape(quantity)}</p></div></article>'
    )


def _manual_activity_markup(row: ManualWeeklyActivity, images: dict[str, str]) -> str:
    return (
        '<article class="activity manual-activity"><div class="artwork">'
        + _image(row, images)
        + '<div class="art-shade"></div><div class="art-caption">'
        + f"<h3>{escape(row['name'])}</h3></div></div></article>"
    )


def _shops(report: WeeklyReport) -> list[tuple[int, str, XurInventory]]:
    shops = []
    if "xur" in report:
        shops.append((XUR_VENDOR_HASH, "主商店", report["xur"]))
    if "xur_equipment" in report:
        shops.append((XUR_EQUIPMENT_HASH, "怪異裝備優惠", report["xur_equipment"]))
    return shops


def weekly_items(report: WeeklyReport) -> list[XurItem]:
    return [item for _, _, shop in _shops(report) for item in shop["items"]]


def _xur_markup(report: WeeklyReport, items: Sequence[XurItem], images: dict[str, str]) -> str:
    messages = {
        "error": "暫時無法讀取蘇爾公開商品，請稍後重試。",
        "not_provided": "本次公開資料未提供蘇爾商品。",
        "inactive": "本次公開資料標示蘇爾尚未啟用。",
        "stale": "蘇爾商品資料已超過更新時間，請稍後重新查詢。",
        "invalid_date": "蘇爾商品更新時間異常，暫不顯示商品。",
    }
    groups = []
    shops = _shops(report)
    for vendor_hash, title, shop in shops:
        rows = [item for item in items if item["vendor_hash"] == vendor_hash]
        if not rows:
            continue
        refresh = shop["next_refresh_date"]
        subtitle = (
            f"商品更新 {_date(refresh, year=True)} · 台灣時間" if refresh else "商品更新時間未提供"
        )
        groups.append(
            f'<div class="shop-heading"><strong>{title}</strong><span>{subtitle}</span></div>'
            '<div class="sale-grid">'
            + "".join(_xur_item_markup(item, images) for item in rows)
            + "</div>"
        )
    if not groups:
        statuses = {shop["status"] for _, _, shop in shops}
        message = "本次公開資料未提供可顯示的蘇爾商品。"
        if len(statuses) == 1:
            message = messages.get(statuses.pop(), "本次公開資料未列出商品。")
        groups.append(f'<p class="vendor-message">{message}</p>')
    return (
        '<section class="section xur"><div class="section-heading"><h2>蘇爾當週商品</h2>'
        f"<span>{len(items):02d}</span></div>{''.join(groups)}</section>"
    )


def build_weekly_markup(
    report: WeeklyReport,
    records: Sequence[WeeklyRecord],
    images: dict[str, str],
    *,
    show_xur: bool = True,
) -> str:
    sections = []
    for section, (title, subtitle) in _SECTION_LABELS.items():
        rows = [cast(WeeklyActivity, row) for row in records if row["section"] == section]
        if not rows:
            continue
        sections.append(
            f'<section class="section {section}"><div class="section-heading"><h2>{title}</h2>'
            f'<p>{subtitle}</p><span>{len(rows):02d}</span></div><div class="activity-grid">'
            + "".join(_activity_markup(row, images) for row in rows)
            + "</div></section>"
        )
    for section, title in MANUAL_SECTIONS.items():
        rows = [cast(ManualWeeklyActivity, row) for row in records if row["section"] == section]
        if not rows:
            continue
        stamp = _date(rows[0]["updated_at"], year=True)
        if rows[0]["source"] == "kyber":
            subtitle = f"資料來源：Kyber’s Corner｜更新時間：{stamp}（台灣時間）"
        else:
            subtitle = f"人力更新，目前更新時間為 {stamp}（台灣時間）"
        if rows[0].get("stale"):
            subtitle = "上期資料・本週待更新｜" + subtitle
        layout = "manual-grid single" if len(rows) == 1 else "manual-grid"
        sections.append(
            f'<section class="section {section}"><div class="section-heading"><h2>{escape(title)}</h2>'
            f'<p>{escape(subtitle)}</p><span>{len(rows):02d}</span></div><div class="{layout}">'
            + "".join(_manual_activity_markup(row, images) for row in rows)
            + "</div></section>"
        )
    if show_xur and _shops(report):
        items = [cast(XurItem, row) for row in records if row["section"] == "xur"]
        sections.append(_xur_markup(report, items, images))
    if report["start_date"] is not None and report["end_date"] is not None:
        period = (
            f"{_date(report['start_date'], year=True)} — {_date(report['end_date'], year=True)}"
        )
    else:
        period = "本週更新區間未提供"
    return fill_template(
        "weekly-card.html",
        {
            "period": escape(period),
            "fetched_at": escape(_date(report["fetched_at"], year=True)),
            "activity_count": str(
                sum(row["section"] in _SECTION_LABELS for row in report["activities"])
                + len(report.get("manual_activities", []))
                + len(weekly_items(report))
            ),
            "sections": "".join(sections)
            or '<div class="empty">本次 API 未提供可顯示的活動。</div>',
        },
        stylesheet="weekly-card.css",
    )


async def render_weekly_cards(report: WeeklyReport, output_dir: str | Path) -> list[Path]:
    records: list[WeeklyRecord] = [
        row for row in report["activities"] if row["section"] in _SECTION_LABELS
    ]
    records.extend(report.get("manual_activities", []))
    records.extend(weekly_items(report))
    pages = split_weekly_records(records)
    page_number = 0

    def build(_title: str, rows: Sequence[WeeklyRecord], images: dict[str, str]) -> str:
        nonlocal page_number
        page_number += 1
        return build_weekly_markup(
            report,
            rows,
            images,
            show_xur=any(row["section"] == "xur" for row in rows) or page_number == len(pages),
        )

    return await render_card_pages(
        "週報", records, pages, output_dir, build, "weekly", "週報", crop_to_card=True
    )
