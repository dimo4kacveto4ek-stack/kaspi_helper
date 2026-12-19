"""KaspiHelper bot configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(slots=True)
class Settings:
    bot_token: str
    webapp_url: str  # optional: HTTPS URL of the Mini App (for Telegram WebApp button)


def load_settings() -> Settings:
    load_dotenv()
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token or token == "your_telegram_bot_token_here":
        raise RuntimeError(
            "BOT_TOKEN is not set. Create a .env file (see .env.example) and set BOT_TOKEN."
        )
    webapp_url = os.getenv("WEBAPP_URL", "").strip().rstrip("/")
    return Settings(bot_token=token, webapp_url=webapp_url)
