"""Translate captured Postman data using the matching official zh-cht SQLite."""
from collections import Counter
import json
import sqlite3
from run_postman import ROOT

def main():
    output = ROOT / "reports/player-query"
    report = json.loads((output / "public-profile.json").read_text(encoding="utf-8"))
    meta = json.loads((ROOT / "data/inspection/manifest.json").read_text(encoding="utf-8"))
    if meta["version"] != report["manifestVersion"]:
        raise ValueError("Manifest versions differ.")
    with sqlite3.connect((ROOT/"data/inspection/world.sqlite").resolve().as_uri()+"?mode=ro",uri=True) as db:
        def get(table, hash_value):
            h = int(hash_value)
            row = db.execute(f'SELECT json FROM "{table}" WHERE id=?',(h if h<2**31 else h-2**32,)).fetchone()
            return json.loads(row[0]) if row else None
        crafts = {}
        unknown_definitions = []
        for character, component in (report.get("characterCraftables") or {}).get("data",{}).items():
            for h, state in component.get("craftables",{}).items():
                recipe = get("DestinyInventoryItemDefinition",h)
                if not recipe:
                    unknown_definitions.append(h)
                    continue
                block = recipe.get("crafting",{})
                requirement_texts = block.get("failedRequirementStrings",[])
                failed = state.get("failedRequirementIndexes")
                # A specific official zh-cht requirement is checked, not array emptiness.
                pattern_indexes = [i for i,s in enumerate(requirement_texts) if s == "尚未解鎖樣式。"]
                valid = isinstance(failed,list) and all(isinstance(i,int) and 0<=i<len(requirement_texts) for i in failed)
                unlocked = None if not valid or not pattern_indexes else not any(i in failed for i in pattern_indexes)
                if h not in crafts:
                    crafts[h]={"recipeHash":int(h),"weaponHash":block.get("outputItemHash"),
                               "name":recipe["displayProperties"]["name"],"characters":{}}
                crafts[h]["characters"][character]={"visible":state.get("visible"),
                    "patternUnlocked":unlocked,"failedRequirementIndexes":failed,
                    "failureReasons":[requirement_texts[i] for i in failed] if valid else [],
                    "allRequirementsMet":not failed if valid else None}
        for row in crafts.values():
            states=list(row["characters"].values())
            known=[x["patternUnlocked"] for x in states]
            row["patternUnlocked"]=known[0] if known and all(x==known[0] for x in known) else None
            row["visible"]=any(x["visible"] for x in states)
        # Follow the official catalyst presentation tree; do not infer slots from elements.
        catalyst_root = get("DestinyPresentationNodeDefinition", 2744330515)
        if not catalyst_root:
            raise ValueError("Official catalyst presentation root is missing.")
        catalyst_categories = []
        category_by_record = {}
        for child in catalyst_root["children"]["presentationNodes"]:
            group = get("DestinyPresentationNodeDefinition", child["presentationNodeHash"])
            if not group:
                raise ValueError("Official catalyst category is missing.")
            category = {"hash": group["hash"], "name": group["displayProperties"]["name"]}
            catalyst_categories.append(category)
            pending, visited = [group["hash"]], set()
            while pending:
                node_hash = pending.pop()
                if node_hash in visited:
                    continue
                visited.add(node_hash)
                node = get("DestinyPresentationNodeDefinition", node_hash)
                if not node:
                    raise ValueError("Official catalyst child node is missing.")
                for entry in node["children"].get("records", []):
                    record_hash = entry["recordHash"]
                    existing = category_by_record.get(record_hash)
                    if existing and existing != category:
                        raise ValueError(f"Ambiguous catalyst category: {record_hash}")
                    category_by_record[record_hash] = category
                pending.extend(n["presentationNodeHash"] for n in node["children"].get("presentationNodes", []))
        catalysts=[]
        records=(report.get("profileRecords") or {}).get("data",{}).get("records",{})
        for h,state in records.items():
            definition=get("DestinyRecordDefinition",h)
            if not definition or definition.get("recordTypeName")!="異域催化劑":
                continue
            objectives=[]
            for obj in state.get("objectives",[]):
                definition_obj=get("DestinyObjectiveDefinition",obj["objectiveHash"]) or {}
                objectives.append({**obj,"description":definition_obj.get("progressDescription","")})
            # Record completion is not a generic catalyst-acquisition flag.
            flags=state["state"]
            catalysts.append({"recordHash":int(h),"name":definition["displayProperties"]["name"],
                 "description":definition["displayProperties"].get("description",""),
                 "recordState":flags,"visible":not bool(flags&16),"obscured":bool(flags&8),
                 "recordObjectivesCompleted":not bool(flags&4),"objectives":objectives})
            category = category_by_record.get(int(h))
            if category:
                catalysts[-1]["weaponCategory"] = category["name"]
                catalysts[-1]["categoryPresentationNodeHash"] = category["hash"]
        visible=[x for x in crafts.values() if x["visible"]]
        visible_catalysts=[x for x in catalysts if x["visible"]]
        summary={"queriedAt":report["queriedAt"],"manifestVersion":meta["version"],
            "account":report["selectedProfile"],
            "counts":{"returnedRecipes":len(crafts),"visibleRecipes":len(visible),
                      "visiblePatternsUnlocked":sum(x["patternUnlocked"] is True for x in visible),
                      "visiblePatternsLocked":sum(x["patternUnlocked"] is False for x in visible),
                      "visiblePatternsUnknown":sum(x["patternUnlocked"] is None for x in visible),
                      "catalystRecordsReturned":len(catalysts),"visibleCatalystRecords":len(visible_catalysts),
                      "visibleCatalystsByCategory":dict(Counter(x.get("weaponCategory", "官方分類未對應") for x in visible_catalysts))},
            "catalystCategories":catalyst_categories,
            "crafting":list(crafts.values()),"catalystRecords":catalysts,
            "unresolvedDefinitionHashes":unknown_definitions,
            "limitations":["Counts cover this API response, not a guaranteed complete game-wide catalogue.",
                "Pattern status is derived from the official zh-cht requirement 尚未解鎖樣式。; character evidence retained.",
                "Catalyst acquisition status is not inferred from record incompletion, obscured flags, or absent data.",
                "Invisible entries remain in JSON for audit and are omitted from the readable tables."]}
    (output/"unlock-summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    lines=["# 玩家資料查詢結果","",f"查詢時間（UTC）：{summary['queriedAt']}",
        f"Manifest：{summary['manifestVersion']}","",
        "透過 Postman 執行官方 API，僅使用 API Key，未使用 OAuth。",
        "樣式解鎖由 Craftables 的官方條件對照；催化劑只列官方紀錄，不將未完成推測為未取得。","",
        "## 武器樣式（API 標示可見的項目）","",
        "| 武器 | 樣式狀態 | 武器 Hash |","|---|---|---|"]
    labels={True:"已解鎖",False:"未解鎖",None:"未確認"}
    for x in sorted(visible,key=lambda x:x["name"]):
        lines.append(f"| {x['name']} | {labels[x['patternUnlocked']]} | {x['weaponHash']} |")
    catalyst_lines = ["## 催化劑紀錄（取得狀態尚未逐項確認）", "",
                      "依官方 Manifest 的催化劑分類整理，保留原始目標進度與狀態。", ""]
    groups = [(category["hash"], category["name"]) for category in catalyst_categories]
    if any("categoryPresentationNodeHash" not in x for x in visible_catalysts):
        groups.append((None, "官方分類未對應"))
    for group_hash, group_name in groups:
        entries = [x for x in visible_catalysts if x.get("categoryPresentationNodeHash") == group_hash]
        catalyst_lines.extend([f"### {group_name}（{len(entries)} 項）", "",
                              "| 紀錄名稱 | 官方目標進度 | Record State |", "|---|---|---|"])
        for x in sorted(entries, key=lambda x: x["name"]):
            detail="；".join(f"{o['description']} {o.get('progress','?')}/{o.get('completionValue','?')}" for o in x["objectives"])
            catalyst_lines.append(f"| {x['name']} | {detail} | {x['recordState']} |")
        catalyst_lines.append("")
    lines.extend([""] + catalyst_lines)
    account = summary["account"]
    standalone = ["# 催化劑分類結果", "",
                  f"帳號：{account['bungieGlobalDisplayName']}#{account['bungieGlobalDisplayNameCode']:04d}",
                  f"資料查詢時間（UTC）：{summary['queriedAt']}",
                  f"Manifest：{summary['manifestVersion']}", ""] + catalyst_lines
    (output/"催化劑分類.md").write_text("\n".join(standalone)+"\n", encoding="utf-8")
    (output/"查詢結果.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(json.dumps(summary["counts"],ensure_ascii=False,indent=2))
    print("Crafting examples:",[(x["name"],labels[x["patternUnlocked"]]) for x in visible[:8]])
    if unknown_definitions:
        raise RuntimeError("Some recipe definitions could not be resolved.")

if __name__=="__main__":
    main()

