"""FadeHost/default entrypoint: runs the KaspiHelper bot in polling mode."""

import asyncio

from bot.main import main


if __name__ == "__main__":
    asyncio.run(main())
