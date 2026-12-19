"""Card generation logic for KaspiHelper (free, no paid APIs)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(slots=True)
class ProductCard:
    title: str
    description: str
    characteristics: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)

    def render(self) -> str:
        chars = "\n".join(f"• {c}" for c in self.characteristics) or "• —"
        kws = ", ".join(self.keywords) if self.keywords else "—"
        return (
            f"<b>Название</b>\n{self.title}\n\n"
            f"<b>Описание</b>\n{self.description}\n\n"
            f"<b>Характеристики</b>\n{chars}\n\n"
            f"<b>Ключевые слова</b>\n{kws}"
        )


_STOPWORDS = {
    "и",
    "в",
    "во",
    "на",
    "с",
    "со",
    "для",
    "по",
    "из",
    "к",
    "от",
    "до",
    "не",
    "но",
    "а",
    "или",
    "как",
    "при",
    "без",
    "под",
    "над",
    "за",
    "о",
    "об",
    "это",
    "этот",
    "эта",
    "эти",
    "товар",
    "очень",
    "просто",
}

# Simple category hints to make the description feel less generic.
_CATEGORY_HINTS: list[tuple[tuple[str, ...], str]] = [
    (("наушник", "гарнитур", "airpods", "tws"), "Отличный звук и комфортная посадка для музыки, звонков и работы."),
    (("чехол", "case", "бампер"), "Надёжно защищает устройство от царапин, пыли и ударов при повседневном использовании."),
    (("заряд", "кабел", "адаптер", "power", "блок"), "Стабильная и безопасная зарядка, удобен для дома, офиса и поездок."),
    (("часы", "watch", "смарт"), "Помогает следить за активностью и оставаться на связи в течение дня."),
    (("кухн", "сковород", "кастрюл", "нож", "блендер"), "Практичный помощник на кухне: удобно использовать и легко ухаживать."),
    (("детск", "игруш", "малыш"), "Безопасный и понятный в использовании, подходит для повседневных игр."),
    (("одежд", "футбол", "куртк", "плать", "брюк", "худи"), "Комфортная посадка и аккуратный внешний вид для повседневной носки."),
    (("обув", "кроссов", "ботин", "туфл"), "Удобная пара на каждый день: комфорт при ходьбе и аккуратный вид."),
]


def _normalize(text: str) -> str:
    return " ".join(text.strip().split())


def _extract_keywords(text: str, *, limit: int = 10) -> list[str]:
    words = re.findall(r"[A-Za-zА-Яа-яЁё0-9\-]+", text.lower())
    seen: set[str] = set()
    result: list[str] = []
    for w in words:
        if len(w) < 3 or w in _STOPWORDS or w.isdigit():
            continue
        if w not in seen:
            seen.add(w)
            result.append(w)
        if len(result) >= limit:
            break
    return result


def _category_sentence(text: str) -> str:
    lowered = text.lower()
    for triggers, sentence in _CATEGORY_HINTS:
        if any(t in lowered for t in triggers):
            return sentence
    return "Практичный товар для повседневного использования, сочетающий удобство и надёжность."


def _split_lines(text: str) -> list[str]:
    # Accept newlines, semicolons, or bullet-like separators from the user.
    raw = re.split(r"[\n;]+|[•\-]\s+", text)
    return [_normalize(x) for x in raw if _normalize(x)]


def parse_product_input(text: str) -> tuple[str, list[str], str]:
    """Parse free-form user message into (name, characteristics, extra).

    Supported formats:
    - Single line: treated as product name.
    - Multiple lines: first line is name, rest are characteristics/details.
    - "Название: ... / Характеристики: ..." loose markers are also handled.
    """
    lines = _split_lines(text)
    if not lines:
        return "", [], ""

    name = lines[0]
    rest = lines[1:]

    # Handle "key: value" on the first line.
    m = re.match(r"(?i)^(название|товар|name)\s*[:\-]\s*(.+)$", name)
    if m:
        name = m.group(2).strip()

    characteristics: list[str] = []
    extra_parts: list[str] = []
    for line in rest:
        m = re.match(r"(?i)^(характеристики|описание|детали|details?)\s*[:\-]\s*(.+)$", line)
        if m:
            # Split the value further by commas/semicolons.
            value = m.group(2)
            characteristics.extend([_normalize(p) for p in re.split(r"[,;]", value) if _normalize(p)])
        elif ":" in line:
            # Keep "key: value" lines as characteristics.
            characteristics.append(line)
        elif len(line) <= 60 and len(line.split()) <= 8:
            characteristics.append(line)
        else:
            extra_parts.append(line)

    # De-duplicate while preserving order.
    seen: set[str] = set()
    deduped: list[str] = []
    for c in characteristics:
        key = c.lower()
        if key not in seen:
            seen.add(key)
            deduped.append(c)

    return _normalize(name), deduped[:8], " ".join(extra_parts)


def build_card(user_text: str) -> ProductCard:
    name, characteristics, extra = parse_product_input(user_text)
    if not name:
        name = "Товар"

    title = name if len(name) <= 80 else name[:77].rstrip() + "..."

    category_sentence = _category_sentence(" ".join([name, extra, " ".join(characteristics)]))
    description_parts = [
        f"{title} — удачный выбор для тех, кто ценит качество и практичность.",
        category_sentence,
    ]
    if extra:
        description_parts.append(extra if extra.endswith(".") else extra + ".")
    if characteristics:
        # Weave a couple of characteristics into the description naturally.
        highlight = ", ".join(characteristics[:3])
        description_parts.append(f"Ключевые особенности: {highlight}.")
    description_parts.append("Подходит для личного использования и в подарок.")
    description = " ".join(description_parts)

    # Ensure we always return a few characteristics.
    final_chars = list(characteristics)
    if not final_chars:
        final_chars = [
            "Состояние: новое",
            "Назначение: повседневное использование",
            "Формат: уточняйте комплектацию у продавца",
        ]

    keywords = _extract_keywords(" ".join([name, extra, " ".join(characteristics)]))
    # Always include a generic marketplace keyword.
    for kw in ("kaspi", "казахстан", "новый"):
        if kw not in keywords:
            keywords.append(kw)

    return ProductCard(
        title=title,
        description=description,
        characteristics=final_chars,
        keywords=keywords[:12],
    )
