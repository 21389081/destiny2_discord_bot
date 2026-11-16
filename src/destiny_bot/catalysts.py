"""Official catalyst catalogue joined to public player progress."""

import json

from .bungie import query_records
from .config import ROOT
from .errors import QueryError
from .manifest import get_definition, open_manifest
from .models import CatalystRecord, JsonObject


def read_catalyst_records(profile: JsonObject, version: str) -> list[CatalystRecord]:
    """Join the entire official catalyst tree with this player's public goals."""
    component = profile.get("profileRecords") or {}
    data = component.get("data")
    if (
        component.get("disabled")
        or not isinstance(data, dict)
        or not isinstance(data.get("records"), dict)
    ):
        raise QueryError("無法讀取此玩家的公開催化劑紀錄，可能受隱私設定限制。")
    records = data["records"]
    result, seen_records = [], set()
    with open_manifest(version, ROOT) as db:
        mapping = json.loads((ROOT / "assets/catalyst-weapons.json").read_text(encoding="utf-8"))[
            "recordToWeapon"
        ]

        def get(table: str, value: int) -> JsonObject:
            return get_definition(db, table, value, required=True)

        weapons, by_name = {}, {}
        for (raw,) in db.execute("SELECT json FROM DestinyInventoryItemDefinition"):
            item = json.loads(raw)
            if (
                item.get("itemType") != 3
                or item.get("inventory", {}).get("tierType") != 6
                or item.get("redacted")
                or item.get("blacklisted")
            ):
                continue
            weapons[item["hash"]] = item
            key = item.get("displayProperties", {}).get("name", "").strip("「」")
            by_name.setdefault(key, []).append(item)
        root = get("DestinyPresentationNodeDefinition", 2744330515)
        for child in root["children"]["presentationNodes"]:
            category = get("DestinyPresentationNodeDefinition", child["presentationNodeHash"])
            pending, visited = [category["hash"]], set()
            while pending:
                node_hash = pending.pop()
                if node_hash in visited:
                    continue
                visited.add(node_hash)
                node = get("DestinyPresentationNodeDefinition", node_hash)
                pending.extend(
                    n["presentationNodeHash"]
                    for n in reversed(node["children"].get("presentationNodes", []))
                )
                for entry in node["children"].get("records", []):
                    record_hash = entry["recordHash"]
                    if record_hash in seen_records:
                        continue
                    seen_records.add(record_hash)
                    definition = get("DestinyRecordDefinition", record_hash)
                    if definition.get("redacted") or definition.get("blacklisted"):
                        continue
                    props = definition["displayProperties"]
                    name = props.get("name", "")
                    weapon = weapons.get(mapping.get(str(record_hash)))
                    if weapon is None:
                        candidates = by_name.get(name.removesuffix("催化劑").strip("「」"), [])
                        # Name fallback is only decorative, and only used if all
                        # candidate versions have the same official name and icon.
                        signatures = {
                            (w["displayProperties"]["name"], w["displayProperties"].get("icon"))
                            for w in candidates
                        }
                        if len(signatures) == 1:
                            weapon = min(candidates, key=lambda w: w["hash"])
                    state = records.get(str(record_hash)) or {}
                    goals = {o["objectiveHash"]: o for o in state.get("objectives", [])}
                    objective_hashes = list(
                        dict.fromkeys(definition.get("objectiveHashes", []) + list(goals))
                    )
                    details = []
                    for objective_hash in objective_hashes:
                        detail = get("DestinyObjectiveDefinition", objective_hash)
                        goal = goals.get(objective_hash, {})
                        label = detail.get("progressDescription") or "目標（官方未提供名稱）"
                        progress = goal.get("progress")
                        total = goal.get("completionValue", detail.get("completionValue"))
                        details.append(
                            {
                                "objective_hash": objective_hash,
                                "description": label,
                                "progress": progress,
                                "completion_value": total,
                            }
                        )
                    fallback = (
                        name
                        if name and "PLACEHOLDER" not in name
                        else f"未提供武器名稱（紀錄 {record_hash}）"
                    )
                    weapon_props = weapon["displayProperties"] if weapon else {}
                    result.append(
                        {
                            "record_hash": record_hash,
                            "name": name,
                            "weapon_name": weapon_props.get("name") or fallback,
                            "weapon_hash": weapon["hash"] if weapon else None,
                            "icon_path": weapon_props.get("icon"),
                            "category": category["displayProperties"]["name"],
                            "completion_description": props.get("description", ""),
                            "objective_details": details,
                        }
                    )
    if not result:
        raise QueryError("本次未取得可顯示的催化劑定義；這不代表玩家沒有催化劑。")
    return result


async def query_catalysts(value: str, api_key: str) -> list[CatalystRecord]:
    return await query_records(value, api_key, (100, 900), read_catalyst_records)
