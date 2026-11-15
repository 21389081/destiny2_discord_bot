"""Run the live Postman collection with a local Bungie key; never print the key."""
import base64
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def load_key():
    key = os.environ.get("BUNGIE_API_KEY", "").strip()
    env_file = ROOT / ".env"
    if not key and env_file.exists():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            name, sep, value = line.strip().partition("=")
            if sep and name.strip() == "BUNGIE_API_KEY":
                key = value.strip().strip("\"'")
    if not key or key.startswith("<"):
        raise ValueError("Set BUNGIE_API_KEY in the project .env or environment.")
    return key


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    key = load_key()
    cli = shutil.which("postman")
    if not cli:
        raise ValueError("Postman CLI is missing. Install with npm install -g postman-cli.")
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    # A temporary environment avoids placing the secret in command arguments.
    # Do not use --output: execution YAML includes request headers.
    with tempfile.TemporaryDirectory(prefix=".postman-run-", dir=reports) as temp:
        environment = Path(temp) / "environment.json"
        environment.write_text(json.dumps({"name": "Local temporary credentials", "values": [
            {"key": "BUNGIE_API_KEY", "value": key, "enabled": True, "type": "secret"}
        ]}), encoding="utf-8")
        command = [cli, "collection", "run",
                   str(ROOT / "postman/destiny-validation.postman_collection.json"),
                   "-e", str(environment), "--no-report-events", "--bail", "failure",
                   "--timeout-request", "120000", "--timeout-script", "120000"]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=900)
    output = (result.stdout + result.stderr).replace(key, "[REDACTED]")
    output = re.sub(r"\x1b\[[0-9;]*m", "", output)
    (reports / "postman-run.log").write_text(output, encoding="utf-8")
    # Console wraps long strings at terminal width. Reassemble bounded base64 chunks.
    console = "".join(re.sub(r"^\s*[|│]\s?", "", line)
                      for line in output.splitlines() if re.match(r"^\s*[|│]", line))
    chunks = re.findall(r"D2REPORT:(\d+):([A-Za-z0-9+/=]+):END", console)
    report = None
    if chunks and [int(i) for i, _ in chunks] == list(range(len(chunks))):
        try:
            report = json.loads(base64.b64decode("".join(data for _, data in chunks), validate=True))
        except (ValueError, json.JSONDecodeError):
            pass
    if result.returncode == 0 and report is None:
        print("Postman finished, but no validation JSON was captured. See reports/postman-run.log.")
        return 2
    if result.returncode == 0:
        (reports / "weapon-validation.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("Validated Manifest:", report["manifestVersion"])
        for weapon in report["weapons"]:
            print(weapon["hash"], weapon["name"], weapon.get("officialSource", ""))
        print("JSON: reports/weapon-validation.json")
    print("\n".join(output.splitlines()[-22:]))
    print("Postman exit code:", result.returncode)
    return result.returncode


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        # Error details never contain the key because it is not a command argument.
        print("Validation failed:", error, file=sys.stderr)
        raise SystemExit(1)

