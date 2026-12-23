"""Current public Xur sales; never substitute the static vendor catalogue."""

import sqlite3
from datetime import UTC, datetime

from .manifest import get_definition
from .models import JsonObject, XurCost, XurInventory, XurItem

XUR_VENDOR_HASH = 2190858386
XUR_EQUIPMENT_HASH = 3751514131
_CLASSES = {0: "泰坦", 1: "獵人", 2: "術士"}
# Official display-category identifiers describe navigation, rewards or quests,
# rather than this week's purchasable wares. Unknown categories stay visible.
_NON_SALE_CATEGORIES = frozenset(
    {
        "category_xur_offer_strange",
        "xur_help_name",
        "intro_step0_name",
        "category.rank_rewards_seasonal",
        "generic_quest_resume_display_category",
        "xur_vendor_category",
    }
)


def _object(value: object) -> JsonObject:
    return value if isinstance(value, dict) else {}


def _number(value: object) -> int | None:
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        return int(value)
    return None


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _public_data(value: object) -> JsonObject:
    component = _object(value)
    if component.get("disabled") or component.get("privacy") == 2:
        return {}
    return _object(component.get("data"))


def build_xur_inventory(
    db: sqlite3.Connection,
    response: JsonObject | None,
    now: datetime,
    *,
    vendor_hash: int = XUR_VENDOR_HASH,
) -> XurInventory:
    result = XurInventory(
        status="error" if response is None else "not_provided", next_refresh_date=None, items=[]
    )
    if response is None:
        return result
    vendors = _public_data(response.get("vendors"))
    vendor = _object(vendors.get(str(vendor_hash)))
    if vendor.get("vendorHash") != vendor_hash:
        return result
    if vendor.get("enabled") is False:
        result["status"] = "inactive"
        return result
    if vendor.get("enabled") is not True:
        return result
    if vendor.get("nextRefreshDate") is not None:
        try:
            refresh = datetime.fromisoformat(vendor["nextRefreshDate"])
            if refresh.tzinfo is None or refresh.utcoffset() is None:
                raise ValueError("Missing vendor timezone")
            refresh = refresh.astimezone(UTC)
        except ValueError, TypeError, OverflowError:
            result["status"] = "invalid_date"
            return result
        if refresh <= now:
            result["status"] = "stale"
            return result
        result["next_refresh_date"] = refresh
    sales_by_vendor = _public_data(response.get("sales"))
    sales = _object(sales_by_vendor.get(str(vendor_hash))).get("saleItems")
    if not isinstance(sales, dict):
        return result

    def definition(table: str, hash_value: int) -> JsonObject:
        value = get_definition(db, table, hash_value)
        return {} if value.get("redacted") or value.get("blacklisted") else value

    vendor_definition = definition("DestinyVendorDefinition", vendor_hash)
    categories = {
        category["index"]: category
        for category in vendor_definition.get("displayCategories", [])
        if isinstance(category, dict) and type(category.get("index")) is int
    }
    item_definitions = {
        item["vendorItemIndex"]: item
        for item in vendor_definition.get("itemList", [])
        if isinstance(item, dict) and type(item.get("vendorItemIndex")) is int
    }
    items: list[XurItem] = []
    for key, sale in sales.items():
        index = _number(key)
        if index is None or not isinstance(sale, dict) or sale.get("vendorItemIndex") != index:
            continue
        item_hash = _number(sale.get("itemHash"))
        if item_hash is None or not 0 < item_hash < 2**32:
            continue
        static_sale = item_definitions.get(index, {})
        category = (
            categories.get(static_sale.get("displayCategoryIndex"), {})
            if static_sale.get("itemHash") == item_hash
            else {}
        )
        if category.get("identifier") in _NON_SALE_CATEGORIES:
            continue
        item = definition("DestinyInventoryItemDefinition", item_hash)
        display = _object(item.get("displayProperties"))
        tier = _object(item.get("inventory")).get("tierType")
        costs: list[XurCost] = []
        for cost in sale.get("costs", []) if isinstance(sale.get("costs"), list) else []:
            if not isinstance(cost, dict):
                continue
            cost_hash = _number(cost.get("itemHash"))
            if cost_hash is None or not 0 < cost_hash < 2**32:
                continue
            currency = definition("DestinyInventoryItemDefinition", cost_hash)
            costs.append(
                XurCost(
                    item_hash=cost_hash,
                    name=_text(_object(currency.get("displayProperties")).get("name"))
                    or f"貨幣未提供（Hash {cost_hash}）",
                    quantity=_number(cost.get("quantity")),
                )
            )
        items.append(
            XurItem(
                section="xur",
                vendor_hash=vendor_hash,
                vendor_item_index=index,
                item_hash=item_hash,
                name=_text(display.get("name")) or f"名稱未提供（Hash {item_hash}）",
                item_type=_text(item.get("itemTypeDisplayName")) or "類型未提供",
                class_name=_CLASSES.get(item.get("classType")),
                category=_text(_object(category.get("displayProperties")).get("name"))
                or "公開商品",
                exotic=tier == 6 if type(tier) is int and 1 <= tier <= 6 else None,
                quantity=_number(sale.get("quantity")),
                costs=costs,
                icon_path=_text(display.get("icon")) or None,
                image_paths=[],
            )
        )
    result["status"] = "available"
    result["items"] = sorted(items, key=lambda item: item["vendor_item_index"])
    return result
