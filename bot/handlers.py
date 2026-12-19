"""Telegram handlers for KaspiHelper."""

from __future__ import annotations

import html
from urllib.parse import quote_plus

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    CopyTextButton,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from services.card_generator import ProductCard, build_card

router = Router()

# Simple in-memory store for last generated card per user (MVP, single process).
LAST_CARDS: dict[int, ProductCard] = {}


class CardStates(StatesGroup):
    waiting_for_product = State()


def main_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📝 Создать карточку")],
            [KeyboardButton(text="🧩 Открыть форму"), KeyboardButton(text="ℹ️ Пример")],
            [KeyboardButton(text="❓ Помощь")],
        ],
        resize_keyboard=True,
        input_field_placeholder="Опишите товар одной или несколькими строками",
    )


def _safe(text: str) -> str:
    return html.escape(text, quote=False)


def _webapp_url(bot: Bot) -> str:
    # Stored by main.py on dispatcher startup.
    return getattr(bot, "_webapp_url", "") or ""


def _app_link(webapp_url: str, text: str) -> str | None:
    if not webapp_url:
        return None
    # Pass the raw product text so the web form opens prefilled.
    return f"{webapp_url}/?text={quote_plus(text)}"


def card_inline_keyboard(card: ProductCard, webapp_url: str = "", source_text: str = "") -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []

    # Row 1: open the Mini App / web form with prefilled data.
    app_link = _app_link(webapp_url, source_text) if source_text else None
    if app_link and webapp_url.startswith("https://"):
        rows.append([InlineKeyboardButton(text="🧩 Открыть в приложении (с данными)", web_app=WebAppInfo(url=app_link))])
        rows.append([InlineKeyboardButton(text="🔗 Открыть форму в браузере", url=app_link)])
    elif app_link and webapp_url.startswith("http://"):
        # Local/non-HTTPS URL: browser only (Telegram WebApp button requires HTTPS).
        rows.append([InlineKeyboardButton(text="🔗 Открыть форму с данными", url=app_link)])
    else:
        # No hosted URL configured yet; still offer a helpful link to Kaspi cabinet.
        rows.append([InlineKeyboardButton(text="🏪 Открыть кабинет Kaspi", url="https://kaspi.kz/merchantcabinet/")])

    # Row 2: one-tap copy for short fields (Telegram copy_text limit is 256 chars).
    title_copy = card.title[:256]
    keywords_text = ", ".join(card.keywords)
    keywords_copy = keywords_text[:256]
    rows.append(
        [
            InlineKeyboardButton(text="📋 Скопировать название", copy_text=CopyTextButton(text=title_copy)),
            InlineKeyboardButton(text="📋 Скопировать ключи", copy_text=CopyTextButton(text=keywords_copy)),
        ]
    )

    # Row 3: pull full blocks as separate messages (easy to copy on any client).
    rows.append(
        [
            InlineKeyboardButton(text="📄 Описание", callback_data="copy:desc"),
            InlineKeyboardButton(text="📑 Характеристики", callback_data="copy:chars"),
            InlineKeyboardButton(text="🧾 Всё одной", callback_data="copy:all"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


WELCOME = (
    "<b>KaspiHelper</b> — помощник для продавцов Kaspi.kz.\n\n"
    "Отправьте информацию о товаре, а я соберу готовую карточку:\n"
    "• название\n"
    "• продающее описание\n"
    "• характеристики\n"
    "• ключевые слова\n\n"
    "После генерации можно скопировать каждый блок в один тап или открыть форму с уже заполненными данными.\n\n"
    "Нажмите <b>«📝 Создать карточку»</b> или просто пришлите описание товара."
)

EXAMPLE = (
    "<b>Пример сообщения</b>\n\n"
    "Беспроводные наушники TWS Pro\n"
    "Bluetooth 5.3\n"
    "Ёмкость кейса 300 мАч\n"
    "Время работы до 5 часов\n"
    "Цвет: чёрный\n\n"
    "Можно писать и в одну строку — просто название товара."
)

HELP = (
    "<b>Как пользоваться</b>\n"
    "1. Отправьте название товара (первая строка) и характеристики (следующие строки).\n"
    "2. Бот пришлёт готовую карточку.\n"
    "3. Нажмите кнопку копирования под нужным полем или откройте форму.\n\n"
    "<b>Команды</b>\n"
    "/start — начать\n"
    "/new — создать новую карточку\n"
    "/example — показать пример\n"
    "/app — открыть форму (Mini App)\n"
    "/help — помощь\n\n"
    "Сейчас бот работает в бесплатном режиме (без AI). "
    "Версия на казахском языке и AI-улучшение будут добавлены следующим этапом."
)


def render_card_message(card: ProductCard) -> str:
    chars = "\n".join(f"• {_safe(c)}" for c in card.characteristics) or "• —"
    kws = ", ".join(_safe(k) for k in card.keywords) if card.keywords else "—"
    return (
        f"<b>Готовая карточка</b>\n\n"
        f"<b>Название</b>\n{_safe(card.title)}\n\n"
        f"<b>Описание</b>\n{_safe(card.description)}\n\n"
        f"<b>Характеристики</b>\n{chars}\n\n"
        f"<b>Ключевые слова</b>\n{kws}\n\n"
        f"<i>Скопируйте нужный блок кнопками ниже или откройте форму — там данные уже заполнены.</i>"
    )


def render_plain_card(card: ProductCard) -> str:
    chars = "\n".join(f"- {c}" for c in card.characteristics) or "- —"
    kws = ", ".join(card.keywords) if card.keywords else "—"
    return (
        f"Название:\n{card.title}\n\n"
        f"Описание:\n{card.description}\n\n"
        f"Характеристики:\n{chars}\n\n"
        f"Ключевые слова:\n{kws}"
    )


async def send_card(message: Message, user_text: str, webapp_url: str = "") -> None:
    card = build_card(user_text)
    if message.from_user:
        LAST_CARDS[message.from_user.id] = card
    await message.answer(
        render_card_message(card),
        reply_markup=card_inline_keyboard(card, webapp_url=webapp_url, source_text=user_text),
    )


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, command: CommandObject) -> None:
    await state.clear()
    # Support deep-link payload: /start <text> opens prefilled context by generating immediately.
    payload = (command.args or "").strip()
    if payload:
        webapp_url = _webapp_url(message.bot)
        await send_card(message, payload, webapp_url=webapp_url)
        return
    await message.answer(WELCOME, reply_markup=main_keyboard())


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP, reply_markup=main_keyboard())


@router.message(Command("example"))
async def cmd_example(message: Message) -> None:
    await message.answer(EXAMPLE, reply_markup=main_keyboard())


@router.message(Command("app"))
async def cmd_app(message: Message) -> None:
    webapp_url = _webapp_url(message.bot)
    if webapp_url:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🧩 Открыть форму", web_app=WebAppInfo(url=webapp_url))],
                [InlineKeyboardButton(text="🔗 Открыть в браузере", url=webapp_url)],
            ]
        )
        await message.answer(
            "Откройте форму KaspiHelper. Туда можно вставить данные товара и скопировать готовые блоки.",
            reply_markup=kb,
        )
    else:
        await message.answer(
            "Форма (Mini App) есть в проекте: <code>webapp/index.html</code>.\n\n"
            "Чтобы открыть её внутри Telegram, нужен HTTPS-адрес. "
            "Запустите локально: <code>python -m http.server 8080 --directory webapp</code> "
            "и откройте http://localhost:8080 в браузере.\n\n"
            "Для Telegram-кнопки задайте <code>WEBAPP_URL</code> в .env (например, через туннель https://...).",
            reply_markup=main_keyboard(),
        )


@router.message(Command("new"))
@router.message(F.text == "📝 Создать карточку")
async def cmd_new(message: Message, state: FSMContext) -> None:
    await state.set_state(CardStates.waiting_for_product)
    await message.answer(
        "Пришлите описание товара.\n\n"
        "Первая строка — название, остальные — характеристики (по одной в строке).",
        reply_markup=main_keyboard(),
    )


@router.message(F.text == "🧩 Открыть форму")
async def btn_app(message: Message) -> None:
    await cmd_app(message)


@router.message(F.text == "ℹ️ Пример")
async def btn_example(message: Message) -> None:
    await message.answer(EXAMPLE, reply_markup=main_keyboard())


@router.message(F.text == "❓ Помощь")
async def btn_help(message: Message) -> None:
    await message.answer(HELP, reply_markup=main_keyboard())


@router.message(CardStates.waiting_for_product, F.text)
async def process_product(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    if not text:
        await message.answer("Пожалуйста, отправьте текстовое описание товара.")
        return
    await state.clear()
    webapp_url = _webapp_url(message.bot)
    await send_card(message, text, webapp_url=webapp_url)


@router.message(F.text)
async def fallback_text(message: Message, state: FSMContext) -> None:
    """Treat any plain text as product input for low-friction UX."""
    text = (message.text or "").strip()
    if not text:
        return
    await state.clear()
    webapp_url = _webapp_url(message.bot)
    await send_card(message, text, webapp_url=webapp_url)


# --- Copy callbacks (use last generated card from memory) ---


def _get_last_card(callback: CallbackQuery) -> ProductCard | None:
    if not callback.from_user:
        return None
    return LAST_CARDS.get(callback.from_user.id)


@router.callback_query(F.data == "copy:desc")
async def cb_copy_desc(callback: CallbackQuery) -> None:
    card = _get_last_card(callback)
    if not card:
        await callback.answer("Сначала создайте карточку.", show_alert=True)
        return
    await callback.message.answer(f"<b>Описание (для копирования)</b>\n\n<code>{_safe(card.description)}</code>")
    await callback.answer("Описание отправлено ниже")


@router.callback_query(F.data == "copy:chars")
async def cb_copy_chars(callback: CallbackQuery) -> None:
    card = _get_last_card(callback)
    if not card:
        await callback.answer("Сначала создайте карточку.", show_alert=True)
        return
    chars = "\n".join(card.characteristics)
    await callback.message.answer(f"<b>Характеристики (для копирования)</b>\n\n<code>{_safe(chars)}</code>")
    await callback.answer("Характеристики отправлены ниже")


@router.callback_query(F.data == "copy:all")
async def cb_copy_all(callback: CallbackQuery) -> None:
    card = _get_last_card(callback)
    if not card:
        await callback.answer("Сначала создайте карточку.", show_alert=True)
        return
    await callback.message.answer(f"<b>Карточка (для копирования)</b>\n\n<pre>{_safe(render_plain_card(card))}</pre>")
    await callback.answer("Карточка отправлена ниже")

