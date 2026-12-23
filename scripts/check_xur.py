"""Inspect public Xur sales without querying players or publishing a report."""

import asyncio
from datetime import UTC, datetime, timedelta, timezone

import aiohttp

from destiny_bot.bungie import request
from destiny_bot.config import load_api_key
from destiny_bot.errors import QueryError
from destiny_bot.manifest import open_manifest
from destiny_bot.xur import XUR_EQUIPMENT_HASH, XUR_VENDOR_HASH, build_xur_inventory

SHOPS = {XUR_VENDOR_HASH: "主商店", XUR_EQUIPMENT_HASH: "怪異裝備優惠"}


async def check() -> int:
    async with aiohttp.ClientSession(
        headers={"X-API-Key": load_api_key()}, timeout=aiohttp.ClientTimeout(total=25)
    ) as session:
        vendors = await request(session, "GET", "Destiny2/Vendors/?components=400,402")
        manifest = await request(session, "GET", "Destiny2/Manifest/")
    if not isinstance(vendors, dict) or not isinstance(manifest, dict):
        raise QueryError("公開商店或 Manifest 回應格式異常。")
    now = datetime.now(UTC)
    complete = True
    with open_manifest(manifest.get("version")) as db:
        for vendor_hash, name in SHOPS.items():
            shop = build_xur_inventory(db, vendors, now, vendor_hash=vendor_hash)
            print(f"{name} ({vendor_hash})  {shop['status']}")
            if shop["status"] != "available":
                complete = False
                continue
            refresh = shop["next_refresh_date"]
            local = refresh.astimezone(timezone(timedelta(hours=8))) if refresh else "未提供"
            print(f"  刷新時間 {local}，解析出 {len(shop['items'])} 件商品")
            if not shop["items"]:
                complete = False
            for item in shop["items"]:
                print(
                    f"  #{item['vendor_item_index']} {item['category']}  {item['name']} ({item['item_hash']})"
                )
    return 0 if complete else 1


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(check()))
    except QueryError as exc:
        print(exc)
    except aiohttp.ClientConnectorDNSError:
        print("無法解析 Bungie 網址，尚未取得商店資料。")
    except aiohttp.ClientError, TimeoutError, OSError, ValueError, TypeError, KeyError:
        print("請檢查網路、API 設定及資料格式，未完成驗證。")
    raise SystemExit(2)
