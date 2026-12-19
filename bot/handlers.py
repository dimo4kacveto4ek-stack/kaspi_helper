"""Telegram handlers for KaspiHelper."""

from __future__ import annotations

import html
import re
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

MAX_MESSAGE = 3800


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
        input_field_placeholder="Название товара, затем характеристики по строкам",
    )


def _safe(text: str) -> str:
    return html.escape(str(text), quote=False)


def _trim(text: str, limit: int = 1600) -> str:
    text = text or ""
    if limit <= 0:
        return ""
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _chunks(text: str, size: int = 3400) -> list[str]:
    text = text or ""
    return [text[i : i + size] for i in range(0, len(text), size)] or ["—"]


def _webapp_url(bot: Bot) -> str:
    # Stored by the entrypoint on startup.
    return getattr(bot, "_webapp_url", "") or ""


def _app_link(webapp_url: str, text: str) -> str | None:
    if not webapp_url:
        return None
    return f"{webapp_url.rstrip('/')}/?text={quote_plus(text)}"


def card_inline_keyboard(card: ProductCard, webapp_url: str = "", source_text: str = "") -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []

    app_link = _app_link(webapp_url, source_text) if source_text else None
    if app_link and webapp_url.startswith("https://"):
        rows.append([InlineKeyboardButton(text="🧩 Открыть в приложении (с данными)", web_app=WebAppInfo(url=app_link))])
        rows.append([InlineKeyboardButton(text="🔗 Открыть форму в браузере", url=app_link)])
    elif app_link and webapp_url.startswith("http://"):
        rows.append([InlineKeyboardButton(text="🔗 Открыть форму с данными", url=app_link)])
    else:
        rows.append([InlineKeyboardButton(text="🏪 Открыть кабинет Kaspi", url="https://kaspi.kz/merchantcabinet/")])

    # One-tap copy for short fields (Telegram copy_text limit is 256 chars).
    rows.append(
        [
            InlineKeyboardButton(text="📋 Название", copy_text=CopyTextButton(text=card.title[:256])),
            InlineKeyboardButton(text="📋 Ключи", copy_text=CopyTextButton(text=", ".join(card.keywords)[:256])),
        ]
    )

    # Longer blocks are sent as separate messages so they are easy to copy.
    rows.append(
        [
            InlineKeyboardButton(text="📋 Основное", callback_data="copy:main"),
            InlineKeyboardButton(text="📄 Описание", callback_data="copy:desc"),
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(text="📑 Характеристики", callback_data="copy:chars"),
            InlineKeyboardButton(text="➕ Доп. поля", callback_data="copy:add"),
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(text="✅ Проверка", callback_data="copy:checks"),
            InlineKeyboardButton(text="🧾 Всё одной", callback_data="copy:all"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


WELCOME = (
    "<b>KaspiHelper</b> — помощник для продавцов Kaspi.kz.\n\n"
    "Я превращаю сырые данные товара в готовую карточку для Kaspi:\n"
    "• категория, бренд и модель\n"
    "• название и описание\n"
    "• основные и дополнительные характеристики\n"
    "• комплектация, страна, гарантия\n"
    "• ключевые слова и проверка карточки\n\n"
    "<b>Важно:</b> я не придумываю характеристики, которых вы не указали. "
    "Неизвестные поля попадают в список уточнений.\n\n"
    "Первой строкой напишите название, дальше — характеристики по одной в строке. "
    "Можно добавить «Бренд:», «Модель:», «Комплектация:», «Страна:», «Гарантия:». "
    "Фотографии и ссылки тоже можно отправить — я дам рекомендации по ним.\n\n"
    "Нажмите <b>«📝 Создать карточку»</b> или просто пришлите описание товара."
)

EXAMPLE = (
    "<b>Пример сообщения</b>\n\n"
    "Беспроводные наушники TWS Pro\n"
    "Бренд: Soundcore\n"
    "Модель: TWS Pro\n"
    "Bluetooth 5.3\n"
    "Ёмкость кейса 300 мАч\n"
    "Время работы до 5 часов\n"
    "Цвет: чёрный\n"
    "Комплектация: наушники, кейс, кабель\n"
    "Страна производства: Китай\n"
    "Гарантия: 12 месяцев\n\n"
    "Можно писать и в одну строку — просто название товара."
)

HELP = (
    "<b>Как пользоваться</b>\n"
    "1. Первая строка — название товара, остальные — характеристики (по одной в строке).\n"
    "2. Добавьте известные поля: <code>Бренд:</code>, <code>Модель:</code>, "
    "<code>Категория:</code>, <code>Комплектация:</code>, <code>Страна:</code>, "
    "<code>Гарантия:</code>, <code>Материал:</code>, <code>Размеры:</code>, <code>Вес:</code>.\n"
    "3. Можно отправить фото товара/коробки и ссылку на источник — бот даст рекомендации.\n"
    "4. Бот вернёт карточки с кнопками копирования каждого блока и форму с заполненными данными.\n\n"
    "<b>Команды</b>\n"
    "/start — начать\n"
    "/new — создать новую карточку\n"
    "/example — показать пример\n"
    "/app — открыть форму (Mini App)\n"
    "/help — помощь\n\n"
    "Бот не выдумывает характеристики: всё, что вы не указали, попадает в уточнения. "
    "AI и казахская версия будут добавлены следующим этапом."
)


def render_card_message(card: ProductCard) -> str:
    def build(desc_limit: int) -> str:
        main = "\n".join(
            [
                f"Категория: {_safe(_trim(card.category, 150))}",
                f"Бренд: {_safe(_trim(card.brand_display, 150))}",
                f"Модель: {_safe(_trim(card.model_display, 150))}",
                f"Название: {_safe(_trim(card.title, 150))}",
            ]
        )
        table = (
            "\n".join(
                f"{_safe(_trim(k, 60))}: {_safe(_trim(v, 150))}"
                for k, v in card.main_characteristics[:10]
            )
            or "—"
        )
        additional = (
            "\n".join(f"• {_safe(_trim(x, 120))}" for x in card.additional_characteristics[:8])
            or "• —"
        )
        kws = ", ".join(_safe(_trim(k, 80)) for k in card.keywords[:15]) or "—"
        checks = (
            "\n".join(f"• {_safe(_trim(c, 150))}" for c in card.checks[:8])
            or "• Замечаний нет"
        )

        text = (
            "<b>Карточка готова!</b>\n\n"
            f"<b>Основная информация</b>\n{main}\n\n"
            f"<b>Описание</b>\n{_safe(_trim(card.description, desc_limit))}\n\n"
            f"<b>Основные характеристики</b>\n{table}\n\n"
            f"<b>Дополнительные характеристики (уточнить)</b>\n{additional}\n\n"
            f"<b>Ключевые слова</b>\n{kws}\n\n"
            f"<b>Проверка карточки</b>\n{checks}"
        )
        if card.photo_note or card.video_note or card.source_note:
            notes = [x for x in (card.photo_note, card.video_note, card.source_note) if x]
            text += "\n\n<b>Медиа и источники</b>\n" + "\n".join(
                f"• {_safe(_trim(x, 200))}" for x in notes
            )
        text += "\n\n<i>Кнопками ниже можно скопировать каждый блок или открыть форму с данными.</i>"
        return text

    # Never cut HTML in the middle of a tag: shorten the description first.
    for limit in (1600, 1000, 600, 300, 100, 0):
        text = build(limit)
        if len(text) <= MAX_MESSAGE:
            return text
    # Extremely long input: drop formatting rather than break Telegram HTML parsing.
    return re.sub(r"<[^>]*>", "", build(0))[:MAX_MESSAGE]


def render_plain_card(card: ProductCard) -> str:
    return card.copy_all_text()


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
    payload = (command.args or "").strip()
    if payload:
        await send_card(message, payload, webapp_url=_webapp_url(message.bot))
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
            "Откройте форму KaspiHelper: вставьте данные товара и скопируйте готовые блоки.",
            reply_markup=kb,
        )
    else:
        await message.answer(
            "Форма (Mini App) есть в проекте: <code>webapp/index.html</code>.\n\n"
            "Локально: <code>python -m http.server 8080 --directory webapp</code>, "
            "затем http://localhost:8080 в браузере.\n\n"
            "Для кнопки внутри Telegram нужен HTTPS-адрес в <code>WEBAPP_URL</code>.",
            reply_markup=main_keyboard(),
        )


@router.message(Command("new"))
@router.message(F.text == "📝 Создать карточку")
async def cmd_new(message: Message, state: FSMContext) -> None:
    await state.set_state(CardStates.waiting_for_product)
    await message.answer(
        "Пришлите данные товара.\n\n"
        "Первая строка — название, дальше — характеристики.\n"
        "Можно добавить: Бренд:, Модель:, Категория:, Комплектация:, Страна:, Гарантия:, Материал:, Размеры:, Вес:",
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
    await send_card(message, text, webapp_url=_webapp_url(message.bot))


@router.message(F.text)
async def fallback_text(message: Message, state: FSMContext) -> None:
    """Treat any plain text as product input for low-friction UX."""
    text = (message.text or "").strip()
    if not text:
        return
    await state.clear()
    await send_card(message, text, webapp_url=_webapp_url(message.bot))


@router.message(F.photo | F.document)
async def media_input(message: Message) -> None:
    """Photos/documents are accepted: we give safe recommendations, not invented specs."""
    caption = (message.caption or "").strip()
    if caption:
        await send_card(message, caption, webapp_url=_webapp_url(message.bot))
        return
    await message.answer(
        "Фото или файл получено.\n\n"
        "Рекомендации по фото: покажите товар со всех сторон, коробку/этикетку и шильдик с моделью — "
        "по ним можно точнее заполнить бренд, модель и характеристики.\n\n"
        "Напишите текстом название товара и известные характеристики — соберу карточку. "
        "Я не придумываю параметры, которых нет в данных.",
        reply_markup=main_keyboard(),
    )


# --- Copy callbacks (use last generated card from memory) ---


def _get_last_card(callback: CallbackQuery) -> ProductCard | None:
    if not callback.from_user:
        return None
    return LAST_CARDS.get(callback.from_user.id)


async def _send_copy_block(callback: CallbackQuery, title: str, body: str, pre: bool = True) -> None:
    if not callback.message:
        await callback.answer("Сообщение недоступно", show_alert=True)
        return
    tag = "pre" if pre else "code"
    for chunk in _chunks(body):
        await callback.message.answer(f"<b>{_safe(title)}</b>\n\n<{tag}>{_safe(chunk)}</{tag}>")
    await callback.answer("Отправил ниже — копируйте удобным способом")


@router.callback_query(F.data == "copy:main")
async def cb_copy_main(callback: CallbackQuery) -> None:
    card = _get_last_card(callback)
    if not card:
        await callback.answer("Сначала создайте карточку.", show_alert=True)
        return
    await _send_copy_block(callback, "Основная информация (для копирования)", card.copy_main_text(), pre=False)


@router.callback_query(F.data == "copy:desc")
async def cb_copy_desc(callback: CallbackQuery) -> None:
    card = _get_last_card(callback)
    if not card:
        await callback.answer("Сначала создайте карточку.", show_alert=True)
        return
    await _send_copy_block(callback, "Описание (для копирования)", card.description, pre=False)


@router.callback_query(F.data == "copy:chars")
async def cb_copy_chars(callback: CallbackQuery) -> None:
    card = _get_last_card(callback)
    if not card:
        await callback.answer("Сначала создайте карточку.", show_alert=True)
        return
    await _send_copy_block(callback, "Характеристики (для копирования)", card.copy_characteristics_text())


@router.callback_query(F.data == "copy:add")
async def cb_copy_add(callback: CallbackQuery) -> None:
    card = _get_last_card(callback)
    if not card:
        await callback.answer("Сначала создайте карточку.", show_alert=True)
        return
    body = "\n".join(card.additional_characteristics) or "—"
    await _send_copy_block(callback, "Дополнительные поля (уточнить)", body)


@router.callback_query(F.data == "copy:checks")
async def cb_copy_checks(callback: CallbackQuery) -> None:
    card = _get_last_card(callback)
    if not card:
        await callback.answer("Сначала создайте карточку.", show_alert=True)
        return
    body = card.checks_text() + "\n\nВопросы:\n" + card.questions_text()
    await _send_copy_block(callback, "Проверка карточки и вопросы", body)


@router.callback_query(F.data == "copy:all")
async def cb_copy_all(callback: CallbackQuery) -> None:
    card = _get_last_card(callback)
    if not card:
        await callback.answer("Сначала создайте карточку.", show_alert=True)
        return
    await _send_copy_block(callback, "Карточка (для копирования)", render_plain_card(card))
