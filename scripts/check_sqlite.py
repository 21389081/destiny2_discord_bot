"""Cross-check the Postman report against the previously downloaded official SQLite."""
import json
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]


def main():
    report = json.loads((ROOT / "reports/weapon-validation.json").read_text(encoding="utf-8"))
    metadata = json.loads((ROOT / "data/inspection/manifest.json").read_text(encoding="utf-8"))
    if report["manifestVersion"] != metadata["version"]:
        raise ValueError("SQLite snapshot and Postman Manifest versions differ; download matching SQLite first.")
    checks = 0
    def check(condition, message):
        nonlocal checks
        if not condition:
            raise AssertionError(message)
        checks += 1

    path = ROOT / "data/inspection/world.sqlite"
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        check(db.execute("pragma quick_check").fetchone()[0] == "ok", "SQLite integrity")
        def definition(table, hash_value):
            # Official SQL IDs store uint32 hashes as signed 32-bit integers.
            signed = hash_value if hash_value < 2**31 else hash_value - 2**32
            row = db.execute(f'SELECT json FROM "{table}" WHERE id = ?', (signed,)).fetchone()
            return json.loads(row[0]) if row else None
        samples = []
        for w in report["weapons"]:
            raw = definition("DestinyInventoryItemDefinition", w["hash"])
            check(raw is not None and raw["hash"] == w["hash"], f'{w["hash"]}: hash lookup')
            check(raw["displayProperties"]["name"] == w["name"], "Weapon name")
            check(raw["itemTypeDisplayName"] == w["type"], "Weapon type")
            check("https://www.bungie.net" + raw["displayProperties"]["icon"] == w["icon"], "Weapon icon")
            source = definition("DestinyCollectibleDefinition", raw["collectibleHash"]) if raw.get("collectibleHash") else None
            check((source.get("sourceString", "").strip() if source else "") == w.get("officialSource", ""), "Source text")
            for socket in w["sockets"]:
                raw_socket = raw["sockets"]["socketEntries"][socket["index"]]
                check(raw_socket["socketTypeHash"] == socket["socketTypeHash"], "Socket type")
                for field in ("randomizedPlugSetHash", "reusablePlugSetHash"):
                    check((raw_socket.get(field) or None) == socket[field], "Socket set hash")
                for option in socket["options"]:
                    plug = definition("DestinyInventoryItemDefinition", option["hash"])
                    check(plug["displayProperties"]["name"] == option["name"], "Perk name")
                    check(plug["displayProperties"]["description"] == option["description"], "Perk description")
                    check(plug["plug"]["plugCategoryIdentifier"] == option["plugCategory"], "Perk category")
                    for e in option["evidence"]:
                        if e["plugSetHash"]:
                            group = definition("DestinyPlugSetDefinition", e["plugSetHash"])
                            check(any(p["plugItemHash"] == option["hash"]
                                      and p.get("currentlyCanRoll") == e["currentlyCanRoll"]
                                      and (p.get("craftingRequirements") or None) == e["craftingRequirements"]
                                      for p in group["reusablePlugItems"]), "Plug Set evidence")
                # Coverage: every source-set entry is included or explicitly excluded.
                observed = {p["hash"] for p in socket["options"] + socket["excludedOptions"]}
                for field in ("randomizedPlugSetHash", "reusablePlugSetHash"):
                    if socket[field]:
                        group = definition("DestinyPlugSetDefinition", socket[field])
                        check({p["plugItemHash"] for p in group["reusablePlugItems"]} <= observed, "Perk pool coverage")
            samples.append({"hash": w["hash"], "signedSqliteId": w["hash"] if w["hash"] < 2**31 else w["hash"] - 2**32, "name": w["name"], "socketCount": len(w["sockets"])})
        result = {"manifestVersion": metadata["version"], "integrity": "ok", "checksPassed": checks, "samples": samples}
    (ROOT / "reports/sqlite-cross-check.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

