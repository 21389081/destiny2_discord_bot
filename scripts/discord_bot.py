"""Compatibility entry point; install first with pip install -r requirements.txt."""

from destiny_bot.discord_bot import main

if __name__ == "__main__":
    raise SystemExit(main())
