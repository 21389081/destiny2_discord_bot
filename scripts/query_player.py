"""Query a public Destiny profile with Postman, using local secrets only."""
import argparse
import base64
import json
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tempfile
from run_postman import ROOT, load_key


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bungie_name")
    parser.add_argument("--platform", type=int, default=3)
    args = parser.parse_args()
    name, code = args.bungie_name.rsplit("#", 1)
    if not code.isdigit() or len(code) != 4:
        raise ValueError("Bungie Name must end with # and four digits.")
    key = load_key()
    cli = shutil.which("postman")
    if not cli:
        raise RuntimeError("Postman CLI not installed.")
    db_path = ROOT / "data/inspection/world.sqlite"
    metadata = json.loads((ROOT / "data/inspection/manifest.json").read_text(encoding="utf-8"))
    with sqlite3.connect(db_path.resolve().as_uri()+"?mode=ro", uri=True) as db:
        # Only relevant records are exported from the API response.
        record_hashes = [json.loads(row[0])["hash"] for row in db.execute(
            "SELECT json FROM DestinyRecordDefinition WHERE json_extract(json,'$.recordTypeName') IN (?,?)",
            ("武器樣式", "異域催化劑"))]
    values = {"BUNGIE_API_KEY":key,"display_name":name,"display_code":int(code),
              "platform":args.platform,"sqlite_version":metadata["version"],
              "record_hashes":json.dumps(record_hashes)}
    reports = ROOT / "reports/player-query"
    reports.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="credentials-",dir=reports) as temp:
        env = Path(temp) / "environment.json"
        env.write_text(json.dumps({"name":"Local player query","values":[
            {"key":k,"value":str(v),"enabled":True,"type":"secret" if k=="BUNGIE_API_KEY" else "default"}
            for k,v in values.items()]}),encoding="utf-8")
        run = subprocess.run([cli,"collection","run",str(ROOT/"postman/player-query.postman_collection.json"),
                              "-e",str(env),"--no-report-events","--bail","failure",
                              "--timeout-request","60000","--timeout-script","60000"],
                             cwd=ROOT,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=300)
    log = re.sub(r"\x1b\[[0-9;]*m","",(run.stdout+run.stderr).replace(key,"[REDACTED]"))
    (reports/"postman-run.log").write_text(log,encoding="utf-8")
    print("\n".join(log.splitlines()[-24:]))
    if run.returncode:
        return run.returncode
    console = "".join(re.sub(r"^\s*[|│]\s?","",line) for line in log.splitlines() if re.match(r"^\s*[|│]",line))
    chunks = re.findall(r"D2REPORT:(\d+):([A-Za-z0-9+/=]+):END",console)
    if not chunks or [int(i) for i,_ in chunks] != list(range(len(chunks))):
        raise RuntimeError("No complete Postman export captured.")
    result = json.loads(base64.b64decode("".join(v for _,v in chunks),validate=True))
    assert result["manifestVersion"] == metadata["version"]
    (reports/"public-profile.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:result[k] for k in ["queriedAt","selectedProfile","componentAvailability"]},ensure_ascii=False,indent=2))
    print("Postman exit code:",run.returncode)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

