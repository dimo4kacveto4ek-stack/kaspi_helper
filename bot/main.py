from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from bot.config import load_settings
from bot.handlers import router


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
    # Expose webapp URL to handlers (empty string means "not configured").
    setattr(bot, "_webapp_url", settings.webapp_url)

    dp = Dispatcher()
    dp.include_router(router)

    # Ensure polling works even if a webhook was set before (e.g. Render deploy).
    await bot.delete_webhook(drop_pending_updates=True)

    logging.info("KaspiHelper bot started (webapp_url=%s)", settings.webapp_url or "<not set>")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
