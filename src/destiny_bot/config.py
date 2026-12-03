"""Repository paths and local settings shared by the bot and validation tools."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAX_WEAPON_IMAGE_BYTES = 5_000_000
MAX_ACTIVITY_IMAGE_BYTES = 5_000_000
AMMO_ICONS = {
    1: "/img/destiny_content/ammo_types/primary.png",
    2: "/img/destiny_content/ammo_types/special.png",
    3: "/img/destiny_content/ammo_types/heavy.png",
}


def read_settings(root: Path = ROOT) -> dict[str, str]:
    """Read simple KEY=value lines, then overlay process environment variables."""
    settings = {}
    path = root / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            name, separator, value = line.partition("=")
            if separator:
                settings[name.strip()] = value.strip().strip("\"'")
    settings.update(os.environ)
    return settings


def load_weapon_cache_dir(root: Path = ROOT) -> Path:
    configured = read_settings(root).get("DESTINY_WEAPON_CACHE_DIR", "").strip()
    return root / (configured or "data/weapon-cards")


def load_api_key(root: Path = ROOT) -> str:
    key = read_settings(root).get("BUNGIE_API_KEY", "").strip()
    if not key or key.startswith("<"):
        raise ValueError("Set BUNGIE_API_KEY in the project .env or environment.")
    return key


def load_bot_config(root: Path = ROOT) -> tuple[str, int | None]:
    settings = read_settings(root)
    token = settings.get("DISCORD_BOT_TOKEN", "").strip()
    guild = settings.get("DISCORD_GUILD_ID", "").strip()
    if not token or token.startswith("<"):
        raise ValueError("請在專案 .env 設定 DISCORD_BOT_TOKEN。")
    if guild and (not guild.isascii() or not guild.isdecimal() or not 0 < int(guild) < 2**64):
        raise ValueError("DISCORD_GUILD_ID 若有設定，需為有效的舊測試伺服器 ID。")
    return token, int(guild) if guild else None
