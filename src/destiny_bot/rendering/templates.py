"""Inline shared CSS so Chromium never needs to request template resources."""

import re

from ..config import ROOT


def fill_template(
    filename: str, replacements: dict[str, str], *, stylesheet: str = "card.css"
) -> str:
    template = (ROOT / "templates" / filename).read_text(encoding="utf-8")
    values = {
        **replacements,
        "styles": (ROOT / "templates" / stylesheet).read_text(encoding="utf-8"),
    }
    # One pass leaves user text that resembles a placeholder unchanged.
    return re.sub(r"[{][{]([a-z_]+)[}][}]", lambda m: values[m[1]], template)
