"""Inline shared CSS so Chromium never needs to request template resources."""

import re

from ..config import ROOT


def fill_template(filename: str, replacements: dict[str, str]) -> str:
    template = (ROOT / "templates" / filename).read_text(encoding="utf-8")
    values = {
        **replacements,
        "styles": (ROOT / "templates/card.css").read_text(encoding="utf-8"),
    }
    # One pass leaves user text that resembles a placeholder unchanged.
    return re.sub(
        r"[{][{](player|sections|categories|styles)[}][}]", lambda m: values[m[1]], template
    )
