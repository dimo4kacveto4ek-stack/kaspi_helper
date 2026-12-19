"""Render Free web service entry point (Telegram webhook mode).

No polling: Telegram sends updates to POST /telegram. This keeps outbound
traffic low, which matters on Render's free tier. GET /health is used by the
keep-alive cron job so the free service does not spin down.
"""

from __future__ import annotations

import asyncio
import logging
import os

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import Update

from bot.config import load_settings
from bot.handlers import router


async def health(_request: web.Request) -> web.Response:
    return web.Response(text="KaspiHelper bot is running")


async def telegram_webhook(request: web.Request) -> web.Response:
    bot: Bot = request.app["bot"]
    dp: Dispatcher = request.app["dp"]
    try:
        data = await request.json()
    except Exception:
        return web.Response(status=400, text="invalid json")
    try:
        update = Update.model_validate(data)
    except Exception as exc:
        logging.warning("Invalid update: %s", exc)
        return web.Response(status=400, text="invalid update")
    await dp.feed_update(bot, update)
    return web.Response(status=200, text="ok")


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

    app = web.Application()
    app["bot"] = bot
    app["dp"] = dp
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    app.router.add_post("/telegram", telegram_webhook)

    port = int(os.getenv("PORT", "10000"))
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logging.info("Webhook server on port %s (webapp_url=%s)", port, settings.webapp_url or "<not set>")

    try:
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
