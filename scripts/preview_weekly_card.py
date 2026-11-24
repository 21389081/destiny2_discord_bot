"""Preview current public Bungie milestones without sending Discord messages."""

import asyncio

from destiny_bot.config import ROOT, load_api_key
from destiny_bot.errors import QueryError
from destiny_bot.rendering.weekly_card import render_weekly_cards
from destiny_bot.weekly import query_weekly


async def main() -> int:
    try:
        report = await query_weekly(load_api_key())
        output = ROOT / "output/weekly-preview"
        output.mkdir(parents=True, exist_ok=True)
        paths = await render_weekly_cards(report, output)
    except ValueError:
        print("請先設定 BUNGIE_API_KEY。")
        return 1
    except QueryError as exc:
        print(str(exc))
        return 1
    activities = sum(
        row["section"] not in {"other", "dungeon_rotation"} for row in report["activities"]
    )
    activities += len(report.get("manual_activities", []))
    items = len(report.get("xur", {}).get("items", []))
    print(f"已產生 {len(paths)} 張週報，包含 {activities} 項活動及 {items} 件蘇爾商品。")
    for path in paths:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
