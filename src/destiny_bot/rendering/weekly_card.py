"""Image-led weekly briefing, with compact rows for other live milestones."""

from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

from ..errors import QueryError
from ..models import WeeklyActivity, WeeklyReport
from .browser import render_card_pages
from .templates import fill_template

# Fixed UTC+08:00 avoids an optional system tzdata dependency on Windows.
_TAIPEI = timezone(timedelta(hours=8), "Asia/Taipei")
_SECTION_LABELS = {
    "rotation": ("本週輪換", "本週啟用每週完成挑戰的副本"),
    "event": ("限時活動", "目前公開的活動與競技內容"),
    "challenge": ("每週挑戰", "本週公開的活動目標"),
    "other": ("其他公開里程碑", "同時出現在 Bungie 公開清單中的內容"),
}


def split_weekly_activities(activities: Sequence[WeeklyActivity]) -> list[list[WeeklyActivity]]:
    featured = [row for row in activities if row["section"] != "other"]
    other = [row for row in activities if row["section"] == "other"]
    pages = [featured[index : index + 6] for index in range(0, len(featured), 6)]
    if other and pages and len(pages[-1]) <= 3:
        pages[-1].extend(other[:12])
        other = other[12:]
    pages.extend(other[index : index + 12] for index in range(0, len(other), 12))
    if len(pages) > 10:
        raise QueryError("本週里程碑過多，超過單次附件數量限制，請聯絡管理者。")
    return pages or [[]]


def _date(value: datetime | None, *, year: bool = False) -> str:
    if value is None:
        return "未提供"
    return value.astimezone(_TAIPEI).strftime("%Y.%m.%d %H:%M" if year else "%m/%d %H:%M")


def _image(row: WeeklyActivity, images: dict[str, str], *, compact: bool = False) -> str:
    path = row["image_path"] or (row["icon_path"] if compact else None)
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
    compact = row["section"] == "other"
    party = f"最多 {row['max_players']} 人" if row["max_players"] is not None else ""
    metadata = " · ".join(value for value in (row["category"], party) if value)
    challenges = "".join(f"<li>{escape(value)}</li>" for value in row["challenges"])
    modifiers = "".join(f"<span>{escape(value)}</span>" for value in row["modifiers"])
    if compact:
        return (
            '<article class="milestone-row"><div class="row-art">'
            + _image(row, images, compact=True)
            + f'</div><div class="row-content"><p class="category">{escape(metadata)}</p>'
            + f'<h3>{escape(row["name"])}</h3><p class="row-description">'
            + escape(row["description"] or "內容未提供")
            + f'</p><p class="period">{escape(_period(row))}</p></div></article>'
        )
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
        + (
            '<div class="modifiers"><h4>活動調整項目'
            + ("（依版本適用）" if len(row["variants"]) > 1 else "")
            + f"</h4><div>{modifiers}</div></div>"
            if modifiers
            else ""
        )
        + f'<p class="period">{escape(_period(row))} <span>台灣時間</span></p></div></article>'
    )


def build_weekly_markup(
    report: WeeklyReport,
    activities: Sequence[WeeklyActivity],
    images: dict[str, str],
    *,
    page: int = 1,
    page_count: int = 1,
) -> str:
    sections = []
    for section, (title, subtitle) in _SECTION_LABELS.items():
        rows = [row for row in activities if row["section"] == section]
        if not rows:
            continue
        layout = "milestone-grid" if section == "other" else "activity-grid"
        sections.append(
            f'<section class="section {section}"><div class="section-heading"><h2>{title}</h2>'
            f'<p>{subtitle}</p><span>{len(rows):02d}</span></div><div class="{layout}">'
            + "".join(_activity_markup(row, images) for row in rows)
            + "</div></section>"
        )
    if report["start_date"] is not None and report["end_date"] is not None:
        period = (
            f"{_date(report['start_date'], year=True)} — {_date(report['end_date'], year=True)}"
        )
    else:
        period = "本週更新區間未提供"
    notices = "".join(f"<p>{escape(value)}</p>" for value in report["notices"])
    return fill_template(
        "weekly-card.html",
        {
            "period": escape(period),
            "fetched_at": escape(_date(report["fetched_at"], year=True)),
            "page_number": f"{page:02d}",
            "page_count": f"{page_count:02d}",
            "activity_count": str(len(report["activities"])),
            "sections": "".join(sections)
            or '<div class="empty">本次 API 未提供可顯示的公開里程碑。</div>',
            "notices": notices,
        },
        stylesheet="weekly-card.css",
    )


async def render_weekly_cards(report: WeeklyReport, output_dir: str | Path) -> list[Path]:
    pages = split_weekly_activities(report["activities"])
    page_number = 0

    def build(_title: str, rows: Sequence[WeeklyActivity], images: dict[str, str]) -> str:
        nonlocal page_number
        page_number += 1
        return build_weekly_markup(report, rows, images, page=page_number, page_count=len(pages))

    return await render_card_pages(
        "週報", report["activities"], pages, output_dir, build, "weekly", "週報"
    )
