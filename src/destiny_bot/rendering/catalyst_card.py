"""Approved four-column catalyst HTML and category pagination."""

import html
from collections.abc import Sequence
from pathlib import Path

from ..errors import QueryError
from ..models import CatalystRecord
from .browser import render_card_pages
from .templates import fill_template

CATEGORIES = ("動能武器", "能量武器", "威能武器")


def _escape(value: object) -> str:
    return html.escape(str(value), quote=True)


def build_catalyst_html(
    player: str, records: Sequence[CatalystRecord], icons: dict[str, str] | None = None
) -> str:
    """Escape all data and keep zero progress distinct from missing progress."""
    icons = icons or {}
    categories = list(CATEGORIES)
    categories.extend(sorted({r["category"] for r in records} - set(categories)))
    sections = []
    for index, category in enumerate(categories, 1):
        cards = []
        for row in (r for r in records if r["category"] == category):
            data_uri = icons.get(row.get("icon_path"), "")
            picture = (
                f'<img src="{_escape(data_uri)}" data-icon-path="{_escape(row.get("icon_path", ""))}" alt="">'
                if data_uri.startswith(("data:image/png;base64,", "data:image/jpeg;base64,"))
                else '<div class="missing" aria-label="武器圖示未提供">◇</div>'
            )
            name = _escape(row["weapon_name"])
            condition = _escape(
                " ".join(row.get("completion_description", "").split()) or "官方未提供完成條件。"
            )
            objectives = []
            for objective in row.get("objective_details", []):
                label = objective["description"]
                n, total = objective.get("progress"), objective.get("completion_value")
                known = isinstance(n, int) and not isinstance(n, bool)
                valid_total = isinstance(total, int) and not isinstance(total, bool) and total > 0
                if label == "插入催化劑":
                    # User-defined display rule: strictly greater than 1 is green.
                    color = ("green" if n > 1 else "red") if known else "unavailable"
                    value = (
                        f'<span class="insertion-square {color}" data-progress="{n}" '
                        f'role="img" aria-label="插入催化劑原始值 {n}"></span>'
                        if known
                        else "<b>未提供</b>"
                    )
                    objectives.append(
                        '<div class="objective insert-goal"><div class="goal-line">'
                        f"<span>插入催化劑</span>{value}</div></div>"
                    )
                    continue
                numbers = f"{n:,}" if known else "未提供"
                if valid_total:
                    numbers += f" / {total:,}"
                track, achieved = "", ""
                if known and valid_total:
                    percentage = max(0, min(100, n * 100 / total))
                    achieved = " achieved" if n >= total else ""
                    track = f'<div class="goal-track"><i style="width:{percentage:.4f}%"></i></div>'
                objectives.append(
                    f'<div class="objective numeric-goal{achieved}"><div class="goal-line">'
                    f"<span>{_escape(label)}</span><b>{numbers}</b></div>{track}</div>"
                )
            goals = (
                "".join(objectives)
                or '<div class="no-objective">本次 API 未提供進度，不能視為 0。</div>'
            )
            cards.append(
                f'<article class="item" data-record="{row["record_hash"]}">{picture}'
                f'<div class="identity"><h3>{name}<span class="name-condition">｜{condition}</span></h3></div>'
                '<div class="details"><div class="goal-heading progress-heading">目前進度</div>'
                f"{goals}</div></article>"
            )
        if cards:
            sections.append(
                '<section><div class="section-title"><div>'
                f'<span class="section-index">{index:02}</span><h2>{_escape(category)}</h2>'
                f'</div></div><div class="weapon-grid">{"".join(cards)}</div></section>'
            )
    # One pass prevents user text that resembles a placeholder being substituted.
    present = [
        category for category in categories if any(r["category"] == category for r in records)
    ]
    replacements = {
        "player": _escape(player),
        "sections": "".join(sections),
        "categories": _escape("　／　".join(present)),
    }
    return fill_template("catalyst-card.html", replacements)


def split_catalyst_records(records: Sequence[CatalystRecord]) -> list[list[CatalystRecord]]:
    """Keep categories together, and preserve future categories in the last card."""
    groups = [[row for row in records if row["category"] == category] for category in CATEGORIES]
    groups[-1].extend(row for row in records if row["category"] not in CATEGORIES)
    groups = [group for group in groups if group]
    if not groups:
        raise QueryError("本次沒有可顯示的催化劑資料。")
    return groups


async def render_catalyst_cards(
    player: str, records: Sequence[CatalystRecord], output_dir: str | Path
) -> list[Path]:
    """Render up to three category cards in one isolated browser session."""
    return await render_card_pages(
        player,
        records,
        split_catalyst_records(records),
        output_dir,
        build_catalyst_html,
        "catalysts",
        "催化劑",
    )
