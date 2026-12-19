"""Entry point for Hugging Face Spaces (Docker).

Runs the Telegram bot (polling) plus a tiny HTTP server on $PORT so the Space
stays healthy/visible in the HF UI. Secrets come from Space variables:
  BOT_TOKEN, WEBAPP_URL
"""

from __future__ import annotations

import asyncio
import logging
import os

from aiohttp import web

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from bot.config import load_settings
from bot.handlers import router


async def health(_request: web.Request) -> web.Response:
    return web.Response(text="KaspiHelper bot is running")


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    settings = load_settings()
    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    setattr(bot, "_webapp_url", settings.webapp_url)

    dp = Dispatcher()
    dp.include_router(router)

    # HF Docker Spaces expect an HTTP server listening on $PORT (default 7860).
    port = int(os.getenv("PORT", "7860"))
    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logging.info("Health server on port %s", port)

    logging.info(
        "KaspiHelper bot started (webapp_url=%s)",
        settings.webapp_url or "<not set>",
    )
    try:
        await dp.start_polling(bot)
    finally:
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
