## Agent skills

### Issue tracker

Issues are tracked in GitHub Issues. See `docs/agents/issue-tracker.md`.

### Triage labels

Use the five default triage labels. See `docs/agents/triage-labels.md`.

### Domain docs

Use a single-context layout. See `docs/agents/domain.md`.

## Project status and structure

The working product is a Traditional Chinese Discord bot: Bungie name → public API → same-version Manifest → HTML → PNG attachments. `/催化` and `/鍛造` are global guild-only commands. README.md documents installation and current operation; docs/card-data-rules.md records the behavior contract.

- `src/destiny_bot/`: application package. Keep Bungie transport, local Manifest access and feature-specific rules separate.
- `src/destiny_bot/rendering/`: shared browser/icon infrastructure and feature-specific card builders.
- `scripts/`: compatibility bot entry point. Keep application logic in the package.
- `templates/`: inline-rendered HTML and shared `card.css`; preserve the approved 1440px four-column layout.
- `assets/`: reviewed static mappings. Keep their source/version metadata.
- `tests/`: synthetic offline fixtures; opt-in real Chromium rendering.

## Naming and dependencies

- Use snake_case for Python modules, functions, variables and normalized model fields; PascalCase for types and UPPER_CASE for constants.
- Preserve official field names in raw Bungie responses. Normalize only when building the typed card models in `models.py`.
- Put shared settings in `config.py`, safe user-facing failures in `errors.py`, HTTP/account logic in `bungie.py`, and read-only SQLite helpers in `manifest.py`.
- Declare runtime dependencies once in `pyproject.toml`; `requirements.txt` installs the editable repository. Use the installed package in tests instead of modifying sys.path.
- Use Ruff with the repository configuration. Prefer small shared helpers over a new command framework or layered service hierarchy.

## Required behavior

- Follow docs/card-data-rules.md. Preserve unknown vs zero, Cross Save selection, catalogue completeness, conservative name matching, classifications and the strict catalyst insertion threshold (>1).
- Never infer weapon ownership, catalyst acquisition or current drop availability from missing records or static source text.
- Keep SQLite read-only and reject mismatched Manifest versions. Do not modify the official schema.
- Give every interaction its own temporary HTML/PNG directory; close uploads before cleanup, including failure/cancellation paths. Keep rendering limited to two jobs.
- Icon downloads are optional, bounded and credential-free. Cache errors and corrupt images must degrade to a placeholder; publish cache files atomically.
- Escape dynamic HTML; keep the browser network blocked and styles/images inline.
- Do not print tokens, API keys, raw player responses or browser error details. Keep `.env`, data, reports and generated images ignored by Git.

## Validation commands

```powershell
python -m pip install -e '.[dev]'
python -m ruff check src scripts tests
python -m ruff format --check src scripts tests
python -B -X utf8 -m unittest discover -s tests -v
$env:DESTINY_RENDER_TESTS = '1'
python -B -X utf8 -m unittest discover -s tests -v
Remove-Item Env:DESTINY_RENDER_TESTS
```

Default tests must not require secrets or send external requests. Real Chromium tests need `python -m playwright install chromium`; run them for rendering/template changes and compare representative images for unintended visual differences. Add regression tests for changed data rules and failure paths. Run live API queries separately with authorized accounts and credentials; keep player data out of logs.
