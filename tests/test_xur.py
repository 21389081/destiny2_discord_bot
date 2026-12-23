"""Synthetic public Xur sales; no account, credentials or external requests."""

import copy
import sqlite3
import unittest
from datetime import datetime

from test_weekly import ICON, NOW, populate, put

from destiny_bot.models import XurInventory, XurItem
from destiny_bot.xur import XUR_EQUIPMENT_HASH, XUR_VENDOR_HASH, build_xur_inventory

REFRESH = "2026-11-27T09:00:00Z"


def xur_item(**changes) -> XurItem:
    return (
        XurItem(
            section="xur",
            vendor_hash=XUR_VENDOR_HASH,
            vendor_item_index=7,
            item_hash=200,
            name="測試異域防具",
            item_type="腿部防具",
            class_name="獵人",
            category="本週商品",
            exotic=True,
            quantity=1,
            costs=[{"item_hash": 201, "name": "奇異硬幣", "quantity": 41}],
            icon_path=ICON,
            image_paths=[],
        )
        | changes
    )


def xur_inventory(items=None, **changes) -> XurInventory:
    return (
        XurInventory(
            status="available",
            next_refresh_date=datetime.fromisoformat(REFRESH),
            items=items if items is not None else [xur_item()],
        )
        | changes
    )


def public_sales():
    return {
        "vendors": {
            "data": {
                str(XUR_VENDOR_HASH): {
                    "vendorHash": XUR_VENDOR_HASH,
                    "enabled": True,
                    "nextRefreshDate": REFRESH,
                }
            }
        },
        "sales": {
            "data": {
                str(XUR_VENDOR_HASH): {
                    "saleItems": {
                        "7": {
                            "vendorItemIndex": 7,
                            "itemHash": 200,
                            "quantity": 1,
                            "costs": [{"itemHash": 201, "quantity": 41}],
                        },
                        "8": {"vendorItemIndex": 8, "itemHash": 202, "quantity": 1, "costs": []},
                    }
                }
            }
        },
    }


class XurInventoryTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        populate(self.db)
        self.db.execute("CREATE TABLE DestinyVendorDefinition(id INTEGER PRIMARY KEY, json TEXT)")
        self.db.execute(
            "CREATE TABLE DestinyInventoryItemDefinition(id INTEGER PRIMARY KEY, json TEXT)"
        )
        put(
            self.db,
            "DestinyVendorDefinition",
            XUR_VENDOR_HASH,
            displayCategories=[
                {"index": 0, "identifier": "offers", "displayProperties": {"name": "本週商品"}},
                {"index": 3, "identifier": "xur_help_name"},
            ],
            itemList=[
                {"vendorItemIndex": 7, "itemHash": 200, "displayCategoryIndex": 0},
                {"vendorItemIndex": 8, "itemHash": 202, "displayCategoryIndex": 3},
                {"vendorItemIndex": 9, "itemHash": 203, "displayCategoryIndex": 0},
            ],
        )
        put(
            self.db,
            "DestinyInventoryItemDefinition",
            200,
            displayProperties={"name": "測試異域防具", "icon": ICON},
            itemType=2,
            itemTypeDisplayName="腿部防具",
            classType=1,
            inventory={"tierType": 6},
            stats={"stats": {"10": {"value": 0}}},
        )
        put(self.db, "DestinyInventoryItemDefinition", 201, displayProperties={"name": "奇異硬幣"})
        put(self.db, "DestinyInventoryItemDefinition", 202, displayProperties={"name": "說明選單"})

    def test_equipment_sales_are_isolated_from_main_shop(self):
        data = public_sales()
        key = str(XUR_EQUIPMENT_HASH)
        vendor = {"vendorHash": XUR_EQUIPMENT_HASH, "enabled": True, "nextRefreshDate": REFRESH}
        data["vendors"]["data"][key] = vendor
        data["sales"]["data"][key] = {"saleItems": {"7": {"vendorItemIndex": 7, "itemHash": 999}}}
        equipment = build_xur_inventory(self.db, data, NOW, vendor_hash=XUR_EQUIPMENT_HASH)
        (item,) = equipment["items"]
        self.assertEqual(item["vendor_hash"], XUR_EQUIPMENT_HASH)
        self.assertEqual(item["item_hash"], 999)
        vendor["enabled"] = False
        self.assertEqual(
            build_xur_inventory(self.db, data, NOW, vendor_hash=XUR_EQUIPMENT_HASH)["status"],
            "inactive",
        )
        self.assertEqual(build_xur_inventory(self.db, data, NOW)["items"], [xur_item()])

    def test_only_live_sales_are_joined_and_menu_entries_are_excluded(self):
        report = build_xur_inventory(self.db, public_sales(), NOW)
        self.assertEqual(report["status"], "available")
        (item,) = report["items"]
        self.assertEqual(item, xur_item())
        self.assertNotIn("stats", item)
        self.assertEqual(item["costs"][0]["quantity"], 41)
        self.assertNotIn(203, [row["item_hash"] for row in report["items"]])

    def test_missing_definitions_keep_live_hashes_and_unknown_prices(self):
        data = public_sales()
        sale = data["sales"]["data"][str(XUR_VENDOR_HASH)]["saleItems"]["7"]
        sale.update(itemHash=999, costs=[{"itemHash": 998}])
        item = build_xur_inventory(self.db, data, NOW)["items"][0]
        self.assertIn("999", item["name"])
        self.assertIn("998", item["costs"][0]["name"])
        self.assertIsNone(item["costs"][0]["quantity"])
        self.assertIsNone(item["exotic"])

    def test_zero_price_and_quantity_stay_known_and_duplicate_hash_offers_stay_separate(self):
        data = public_sales()
        sales = data["sales"]["data"][str(XUR_VENDOR_HASH)]["saleItems"]
        sales.pop("8")
        sales["7"]["quantity"] = 0
        sales["7"]["costs"][0]["quantity"] = 0
        sales["9"] = {**copy.deepcopy(sales["7"]), "vendorItemIndex": 9}
        items = build_xur_inventory(self.db, data, NOW)["items"]
        self.assertEqual([item["vendor_item_index"] for item in items], [7, 9])
        self.assertEqual(items[0]["quantity"], 0)
        self.assertEqual(items[0]["costs"][0]["quantity"], 0)

    def test_missing_disabled_stale_or_invalid_sales_are_not_displayed(self):
        cases = [(None, "error"), ({}, "not_provided")]
        for changes, status in (
            ({"enabled": False}, "inactive"),
            ({"nextRefreshDate": NOW.isoformat()}, "stale"),
            ({"nextRefreshDate": "2026-11-27T09:00:00"}, "invalid_date"),
            ({"vendorHash": 1}, "not_provided"),
        ):
            data = public_sales()
            data["vendors"]["data"][str(XUR_VENDOR_HASH)].update(changes)
            cases.append((data, status))
        for data, status in cases:
            with self.subTest(status=status):
                result = build_xur_inventory(self.db, data, NOW)
                self.assertEqual(result["status"], status)
                self.assertEqual(result["items"], [])

    def test_missing_refresh_and_prices_remain_unknown_without_inventing_a_schedule(self):
        data = public_sales()
        data["vendors"]["data"][str(XUR_VENDOR_HASH)].pop("nextRefreshDate")
        data["sales"]["data"][str(XUR_VENDOR_HASH)]["saleItems"]["7"].pop("costs")
        result = build_xur_inventory(self.db, data, NOW)
        self.assertIsNone(result["next_refresh_date"])
        self.assertEqual(result["items"][0]["costs"], [])

    def test_private_sales_are_unknown_even_if_a_contradictory_data_block_exists(self):
        data = public_sales()
        data["sales"]["privacy"] = 2
        result = build_xur_inventory(self.db, data, NOW)
        self.assertEqual(result["status"], "not_provided")
        self.assertEqual(result["items"], [])

    def test_disabled_components_are_unknown_even_if_data_remains_present(self):
        for component in ("vendors", "sales"):
            with self.subTest(component=component):
                data = public_sales()
                data[component]["disabled"] = True
                result = build_xur_inventory(self.db, data, NOW)
                self.assertEqual(result["status"], "not_provided")
                self.assertEqual(result["items"], [])
