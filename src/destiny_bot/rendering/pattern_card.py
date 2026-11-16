"""Four-column pattern HTML and balanced display pagination."""

import html
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from ..errors import QueryError
from ..models import PatternRecord
from ..patterns import exotic_summary
from .browser import render_card_pages
from .templates import fill_template


def pattern_display_records(records: Sequence[PatternRecord]) -> list[PatternRecord]:
    counts = Counter(r["category"] for r in records)
    regular = [r for r in records if not (counts[r["category"]] == 1 and r["rarity"] == "異域")]
    regular.sort(key=lambda r: (r["category_order"], r["category"], r["name"]))
    return regular + exotic_summary(sorted(records, key=lambda r: r["name"]))


def split_pattern_records(records: Sequence[PatternRecord]) -> list[list[PatternRecord]]:
    rows = pattern_display_records(records)
    if not rows:
        raise QueryError("本次沒有可顯示的鍛造樣式。")
    # Balance actual layout units (category headings and four-card rows), rather
    # than weapon count alone. Keep chronological ordering and whole weapon cards.
    n, pages = len(rows), min(4, len(rows))
    heights = [[0] * (n + 1) for _ in range(n)]
    for begin in range(n):
        height, previous, count = 180, None, 0
        for end in range(begin, n):
            row = rows[end]
            if row["category"] != previous:
                height += 78
                previous, count = row["category"], 0
            if count % 4 == 0:
                height += 156 if row.get("original_category") else 130
            count += 1
            heights[begin][end + 1] = height
    # Prefer fewer category splits when estimated maximum heights are equal.
    best = {(0, 0): (0, 0, ())}
    for page in range(1, pages + 1):
        for end in range(page, n + 1):
            candidates = []
            for begin in range(page - 1, end):
                prior = best.get((page - 1, begin))
                if prior is None:
                    continue
                split = int(begin > 0 and rows[begin - 1]["category"] == rows[begin]["category"])
                candidates.append(
                    (max(prior[0], heights[begin][end]), prior[1] + split, prior[2] + (end,))
                )
            if candidates:
                best[page, end] = min(candidates)
    boundaries = (0,) + best[pages, n][2]
    return [rows[a:b] for a, b in zip(boundaries, boundaries[1:])]


def build_pattern_html(
    player: str, records: Sequence[PatternRecord], icons: dict[str, str] | None = None
) -> str:
    icons = icons or {}
    escape = html.escape
    categories = list(dict.fromkeys(r["category"] for r in records))
    sections = []
    for category in categories:
        cards = []
        for row in (r for r in records if r["category"] == category):
            uri = icons.get(row.get("icon_path"), "")
            pic = (
                f'<img src="{escape(uri, quote=True)}" data-icon-path="{escape(row.get("icon_path") or "", quote=True)}" alt="">'
                if uri.startswith(("data:image/png;base64,", "data:image/jpeg;base64,"))
                else '<div class="missing">◇</div>'
            )
            label = {True: "樣式已解鎖", False: "樣式尚未解鎖", None: "樣式狀態未提供"}[
                row["pattern_unlocked"]
            ]
            goals = []
            for goal in row.get("pattern_progress", []):
                n, total = goal.get("progress"), goal.get("completion_value")
                text = str(n) if type(n) is int else "未提供"
                text += f" / {total}" if type(total) is int and total > 0 else ""
                bar = ""
                if type(n) is int and type(total) is int and total > 0:
                    pct = max(0, min(100, n * 100 / total))
                    bar = f'<div class="goal-track"><i style="width:{pct:.4f}%"></i></div>'
                goals.append(
                    '<div class="objective"><div class="goal-line">'
                    f"<span>{escape(goal['description'])}</span><b>{text}</b></div>{bar}</div>"
                )
            progress = "".join(goals) or '<div class="no-objective">未提供數值進度</div>'
            original = row.get("original_category")
            origin = f'<span class="name-condition">｜{escape(original)}</span>' if original else ""
            cards.append(
                f'<article class="item" data-weapon="{row["weapon_hash"]}">{pic}'
                f'<div class="identity"><h3>{escape(row["name"])}</h3>'
                f'<span class="pattern-label">{escape(row["rarity"])} · {label}</span>{origin}</div>'
                f'<div class="details">{progress}</div></article>'
            )
        sections.append(
            '<section><div class="section-title"><div>'
            f'<h2>{escape(category)}</h2></div></div><div class="weapon-grid">'
            + "".join(cards)
            + "</div></section>"
        )
    replacements = {"player": escape(player), "sections": "".join(sections), "categories": ""}
    return fill_template("forging-card.html", replacements)


async def render_pattern_cards(
    player: str, records: Sequence[PatternRecord], output_dir: str | Path
) -> list[Path]:
    return await render_card_pages(
        player,
        records,
        split_pattern_records(records),
        output_dir,
        build_pattern_html,
        "forging",
        "鍛造樣式",
    )
