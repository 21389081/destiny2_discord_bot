## Agent skills

### Issue tracker

Issues are tracked in GitHub Issues. See `docs/agents/issue-tracker.md`.

### Triage labels

Use the five default triage labels. See `docs/agents/triage-labels.md`.

### Domain docs

Use a single-context layout. See `docs/agents/domain.md`.

## Project status and structure

The working product is a Traditional Chinese Discord bot: player/weapon/weekly query → public API or explicit manual weekly data → same-version Manifest → HTML → PNG attachments. `/催化`, `/鍛造`, `/武器` and `/週報` are global guild-only commands. `/週報` has no parameters and displays public activity objectives, Xur merchandise and administrator-maintained dungeon/Grandmaster Alert lists. README.md documents installation and current operation; docs/card-data-rules.md records the behavior contract.

- `src/destiny_bot/`: application package. Keep Bungie transport, local Manifest access and feature-specific rules separate.
- `src/destiny_bot/rendering/`: shared browser/icon infrastructure and feature-specific card builders.
- `weapons.py`: exact-name/Hash lookup, conservative version selection and per-version socket pools. `weekly.py`: public milestone normalization and report composition; `manual_weekly.py`: administrator content and saved update times; `xur.py`: current public vendor sales and refresh-state normalization.
- `scripts/`: compatibility bot entry point and explicit preview tools. Keep application logic in the package; preview fixtures must not become production query data.
- `templates/`: inline-rendered HTML; preserve the approved 1440px four-column progress cards and the separate five-column weapon-detail layout in `weapon-card.css`.
- `assets/`: reviewed static mappings and production `weekly-manual.json`. Keep source/version metadata. Manual weekly data is an administrator source, distinct from design preview fixtures.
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
- Weapon queries do not access player profiles. Preserve the full same-name version list; default to a source-bearing version, then uint32 Hash order. This is not release chronology. Explicit name/Hash pairs must match, and pools must never merge across weapon versions.
- Filter empty crafting sockets and non-weapon plugs from perk lists. Preserve explicit fixed origin traits from the same socket, but never use an initial roll to disguise a missing randomized pool.
- Weekly public queries have no parameters and call only Manifest/public Milestones/public Vendors, without player OAuth. Never infer missing activities or sales from static catalogues or historical schedules. Use only live challenge/modifier hashes for API sections; retain unknown definition hashes in normalized data. Raids with the live official weekly raid completion objective go under weekly rotation; other raid objectives stay under weekly challenges. Dungeon and Grandmaster Alert sections use only explicit administrator content in `assets/weekly-manual.json`, marked as manually updated with each section's saved Taiwan update time; never replace that time with query time or supplement these lists from APIs. Omit other public milestones. Xur merchandise has no displayed prices or random equipment stats. Weekly cards omit activity modifiers, the title's tagline and the footer.
- Display weekly dates in Taiwan UTC+8. Exclude expired, future and invalid intervals; preserve unknown dates. Keep all selected activities and sales across pages, or return an explicit attachment-limit error. Weekly cards use their own 1440px image-led layout.
- Load manual content on each report. Preserve item order within each section and independently saved timestamps; an empty or absent manual section must not fall back to API data. Previews, tests and queries must not rewrite manual content or update times.
- Keep vendor failures local to Xur so valid activities/manual data can still render. Missing, private, disabled or stale public vendor data must not be treated as a known empty sale catalogue; retain sale indexes and distinguish unknown quantities from zero.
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
