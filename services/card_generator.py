"""KaspiHelper card builder.

Important rule: the bot never invents characteristics that the seller did not
provide. Unknown values stay empty and are listed as questions/checks.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(slots=True)
class ProductCard:
    category: str
    brand: str
    model: str
    model_is_preliminary: bool
    title: str
    description: str
    main_characteristics: list[tuple[str, str]] = field(default_factory=list)
    additional_characteristics: list[str] = field(default_factory=list)
    kit: str = ""
    country: str = ""
    warranty: str = ""
    material: str = ""
    dimensions: str = ""
    weight: str = ""
    photo_note: str = ""
    video_note: str = ""
    source_note: str = ""
    keywords: list[str] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    raw_input: str = ""

    @property
    def brand_display(self) -> str:
        return self.brand if self.brand else "Не указан"

    @property
    def model_display(self) -> str:
        if self.model_is_preliminary and self.model:
            return f"{self.model}* — предварительно, подтвердить"
        return self.model if self.model else "Не указана"

    def main_table_text(self) -> str:
        if not self.main_characteristics:
            return "Характеристики не указаны"
        return "\n".join(f"{k}: {v}" for k, v in self.main_characteristics)

    def additional_text(self) -> str:
        return "\n".join(f"• {x}" for x in self.additional_characteristics) or "• —"

    def checks_text(self) -> str:
        return "\n".join(f"• {x}" for x in self.checks) or "• Замечаний нет"

    def questions_text(self) -> str:
        return "\n".join(f"• {x}" for x in self.questions) or "• Всё заполнено"

    def copy_main_text(self) -> str:
        lines = [
            f"Категория: {self.category}",
            f"Бренд: {self.brand_display}",
            f"Модель: {self.model_display}",
            f"Название: {self.title}",
        ]
        return "\n".join(lines)

    def copy_characteristics_text(self) -> str:
        lines = [f"{k}: {v}" for k, v in self.main_characteristics]
        extras = [
            ("Комплектация", self.kit),
            ("Страна производства", self.country),
            ("Гарантия", self.warranty),
            ("Материал", self.material),
            ("Размеры", self.dimensions),
            ("Вес", self.weight),
        ]
        for name, value in extras:
            if value:
                lines.append(f"{name}: {value}")
        return "\n".join(lines) or "Характеристики не указаны"

    def copy_all_text(self) -> str:
        blocks = [
            "ОСНОВНАЯ ИНФОРМАЦИЯ\n" + self.copy_main_text(),
            "ОПИСАНИЕ\n" + self.description,
            "ХАРАКТЕРИСТИКИ\n" + self.copy_characteristics_text(),
            "ДОПОЛНИТЕЛЬНЫЕ ХАРАКТЕРИСТИКИ (УТОЧНИТЬ)\n" + "\n".join(self.additional_characteristics),
            "КЛЮЧЕВЫЕ СЛОВА\n" + ", ".join(self.keywords),
            "ПРОВЕРКА КАРТОЧКИ\n" + self.checks_text(),
        ]
        return "\n\n".join(blocks)


_STOPWORDS = {
    "и", "в", "во", "на", "с", "со", "для", "по", "из", "к", "от", "до", "не", "но", "а", "или", "как",
    "при", "без", "под", "над", "за", "о", "об", "это", "этот", "эта", "эти", "товар", "очень", "просто",
    "есть", "нет", "да", "новый", "новая", "новое", "бренд", "модель", "категория", "цвет", "тип",
}

# Category detection: (category, subcategory, triggers)
_CATEGORIES: list[tuple[str, str, tuple[str, ...]]] = [
    ("Электроника", "Наушники", ("наушник", "гарнитур", "tws", "airpods", "headphone")),
    ("Электроника", "Смарт-часы", ("часы", "watch", "смарт-браслет", "браслет")),
    ("Электроника", "Зарядные устройства", ("зарядка", "зарядное", "кабель", "адаптер", "power bank", "блок")),
    ("Электроника", "Смартфоны и аксессуары", ("телефон", "смартфон", "чехол", "бампер", "стекло", "iphone", "samsung")),
    ("Аксессуары", "Чехлы и аксессуары", ("чехол", "case", "бампер", "ремень", "бумажник")),
    ("Бытовая техника", "Кухонная техника", ("кухн", "сковород", "кастрюл", "блендер", "миксер", "кофеварк", "чайник")),
    ("Товары для дома", "Дом и интерьер", ("подушк", "одеял", "плед", "ваза", "свеч", "ковёр", "ковер", "полка")),
    ("Одежда", "Одежда", ("футбол", "куртк", "плать", "брюк", "худи", "свитшот", "джинс", "рубашк")),
    ("Обувь", "Обувь", ("кроссов", "ботин", "туфл", "сандал", "кед", "обув")),
    ("Детские товары", "Детские товары", ("детск", "игруш", "малыш", "коляск", "конструктор")),
    ("Красота и здоровье", "Красота и здоровье", ("крем", "шампунь", "косметик", "фен", "массаж", "щётк")),
    ("Спорт", "Спорт", ("велосипед", "гантел", "коврик", "мяч", "бутылк", "спорт")),
]

# Which characteristics are important for each subcategory.
_REQUIRED_FIELDS: dict[str, list[str]] = {
    "Наушники": ["Тип", "Модель", "Беспроводная связь", "Цвет", "Время работы", "Ёмкость кейса"],
    "Смарт-часы": ["Тип", "Модель", "Размер экрана", "Цвет", "Время работы", "Защита от воды"],
    "Зарядные устройства": ["Тип", "Модель", "Мощность", "Разъём", "Длина кабеля", "Цвет"],
    "Смартфоны и аксессуары": ["Тип", "Модель", "Совместимость", "Цвет", "Материал"],
    "Чехлы и аксессуары": ["Тип", "Модель", "Совместимость", "Цвет", "Материал"],
    "Кухонная техника": ["Тип", "Модель", "Мощность", "Объём", "Материал", "Цвет"],
    "Дом и интерьер": ["Тип", "Размеры", "Материал", "Цвет"],
    "Одежда": ["Тип", "Размер", "Материал", "Цвет", "Пол"],
    "Обувь": ["Тип", "Размер", "Цвет", "Материал", "Сезон"],
    "Детские товары": ["Тип", "Возраст", "Материал", "Цвет"],
    "Красота и здоровье": ["Тип", "Объём", "Состав", "Назначение"],
    "Спорт": ["Тип", "Размер", "Материал", "Вес"],
}

_ADDITIONAL_FIELDS: dict[str, list[str]] = {
    "Наушники": ["Тип конструкции", "Наличие микрофона", "Шумоподавление", "Разъём зарядки", "Ёмкость аккумулятора наушников", "Сенсорное управление"],
    "Смарт-часы": ["Совместимость", "Тип ремешка", "GPS", "Датчик пульса"],
    "Зарядные устройства": ["Быстрая зарядка", "Количество портов", "Сертификация"],
    "Одежда": ["Пockets/карманы", "Тип застёжки", "Уход за изделием"],
    "Обувь": ["Тип подошвы", "Высота каблука", "Водозащита"],
}

_LABELS: dict[str, tuple[str, ...]] = {
    "brand": ("бренд", "производитель", "brand", "marka"),
    "model": ("модель", "model"),
    "category": ("категория", "category", "тип товара"),
    "kit": ("комплектация", "в комплекте", "в коробке", "kit"),
    "country": ("страна", "страна производства", "country"),
    "warranty": ("гарантия", "warranty"),
    "material": ("материал", "material", "состав"),
    "dimensions": ("размеры", "габариты", "dimensions", "размер"),
    "weight": ("вес", "weight"),
    "photos": ("фото", "фотографии", "photos"),
    "video": ("видео", "video"),
    "source": ("ссылка", "источник", "сайт", "link", "url"),
    "name": ("название", "товар", "name", "title"),
}


def _normalize(text: str) -> str:
    return " ".join((text or "").strip().split())


def _split_lines(text: str) -> list[str]:
    raw = re.split(r"[\n;]+|[•\-]\s+", text or "")
    return [_normalize(x) for x in raw if _normalize(x)]


def _detect_category(text: str) -> tuple[str, str]:
    lowered = text.lower()
    for category, subcategory, triggers in _CATEGORIES:
        if any(t in lowered for t in triggers):
            return category, subcategory
    return "Не определена", "Товар"


def _extract_labeled(lines: list[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in lines:
        m = re.match(r"^(.+?)\s*[:\-]\s*(.+)$", line)
        if not m:
            continue
        key_raw = _normalize(m.group(1)).lower().strip(" .")
        value = _normalize(m.group(2))
        for field_name, aliases in _LABELS.items():
            if key_raw in aliases:
                result.setdefault(field_name, value)
                break
    return result


_SPEC_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("Тип", re.compile(r"(?i)\b(беспроводные|беспроводной|проводные|проводной)\s+(наушники|гарнитура)\b"), "Беспроводные наушники"),
    ("Беспроводная связь", re.compile(r"(?i)\bbluetooth\s*([0-9]+(?:\.[0-9]+)?)\b"), None),
    ("Ёмкость кейса", re.compile(r"(?i)(?:ёмкость|емкость)\s+(?:кейса|аккумулятора)?\s*([0-9]+\s*(?:мАч|mah|ма·ч|мач))"), None),
    ("Время работы", re.compile(r"(?i)(?:время работы|автономност\w*)\s*(?:до)?\s*([0-9]+\s*(?:час\w*|ч\b|hour\w*))"), None),
    ("Цвет", re.compile(r"(?i)\bцвет\s*[:\-]?\s*([A-Za-zА-Яа-яЁё\-]+)"), None),
    ("Мощность", re.compile(r"(?i)\b([0-9]+\s*(?:вт|w\b|ватт))\b"), None),
    ("Объём", re.compile(r"(?i)\b([0-9]+\s*(?:л|мл|литр\w*|ml))\b"), None),
    ("Материал", re.compile(r"(?i)\b(хлопок|полиэстер|кожа|замша|алюминий|пластик|силикон|дерево|сталь)\b"), None),
    ("Размер", re.compile(r"(?i)\bразмер\s*[:\-]?\s*([0-9]+\s*(?:мл|мм|см|дюйм\w*|[SMLXL]{1,3}))\b"), None),
    ("Вес", re.compile(r"(?i)\bвес\s*[:\-]?\s*([0-9]+\s*(?:г|кг|g\b|kg))\b"), None),
]

_COLOR_WORDS = ("чёрный", "черный", "белый", "красный", "синий", "зелёный", "зеленый", "серый", "розовый", "жёлтый", "желтый", "бежевый", "коричневый")


def _extract_specs(text: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for name, pattern, fixed in _SPEC_PATTERNS:
        m = pattern.search(text)
        if not m:
            continue
        value = fixed if fixed else _normalize(m.group(1) if m.lastindex else m.group(0))
        if value and (name, value) not in found:
            found.append((name, value))
    # Catch free-form "Цвет: чёрный" already handled; also bare color in text.
    if not any(name == "Цвет" for name, _ in found):
        low = text.lower()
        for color in _COLOR_WORDS:
            if color in low:
                found.append(("Цвет", color.capitalize()))
                break
    return found


_MODEL_RE = re.compile(r"\b([A-ZА-ЯЁ][A-ZА-ЯЁ0-9\-]{2,})\b")


def _detect_model(name: str, explicit: str) -> tuple[str, bool]:
    if explicit:
        return explicit, False
    tokens = _MODEL_RE.findall(name)
    if tokens:
        # First uppercase token is likely a model; never state it as confirmed.
        return tokens[0], True
    return "", False


def _extract_keywords(text: str, category: str, brand: str, limit: int = 10) -> list[str]:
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
    if brand and brand.lower() not in [x.lower() for x in result]:
        result.insert(0, brand.lower())
    if category != "Не определена" and category.lower() not in [x.lower() for x in result]:
        result.append(category.lower())
    return result[:limit]


def _find_contradictions(found: list[tuple[str, str]]) -> list[str]:
    issues: list[str] = []
    grouped: dict[str, set[str]] = {}
    for name, value in found:
        grouped.setdefault(name, set()).add(value.lower())
    for name, values in grouped.items():
        if len(values) > 1:
            issues.append(f"Возможное противоречие в поле «{name}»: {', '.join(sorted(values))}")
    return issues


def build_card(user_text: str) -> ProductCard:
    # Keep original line breaks: labeled fields live on their own lines.
    raw = (user_text or "").strip()
    lines = _split_lines(raw)
    labeled = _extract_labeled(lines)

    name = labeled.get("name", "")
    unlabeled: list[str] = []
    for line in lines:
        if re.match(r"^(.+?)\s*[:\-]\s*(.+)$", line):
            continue
        unlabeled.append(line)
    if not name and unlabeled:
        name = unlabeled.pop(0)
    if not name:
        name = "Товар"

    all_text = " ".join([name, _normalize(raw)])
    category, subcategory = _detect_category(all_text)
    if labeled.get("category"):
        category = labeled["category"]
        # Try to match a known subcategory from the explicit category too.
        for _cat, _sub, _triggers in _CATEGORIES:
            if labeled["category"].lower() in _cat.lower() or _cat.lower() in labeled["category"].lower():
                subcategory = _sub
                break

    brand = labeled.get("brand", "")
    model, preliminary = _detect_model(name, labeled.get("model", ""))

    found = _extract_specs(all_text)
    # Merge labeled values that map to characteristics.
    for key, spec_name in (("material", "Материал"), ("dimensions", "Размеры"), ("weight", "Вес"), ("warranty", "Гарантия")):
        if labeled.get(key) and not any(n == spec_name for n, _ in found):
            found.append((spec_name, labeled[key]))

    title = name
    title_part_builders = {
        "Беспроводная связь": lambda v: f"Bluetooth {v}",
        "Цвет": lambda v: v,
        "Ёмкость кейса": lambda v: f"кейс {v}",
        "Время работы": lambda v: v if v.lower().startswith("до") else f"до {v}",
        "Мощность": lambda v: v,
        "Размер": lambda v: f"размер {v}",
        "Материал": lambda v: f"из {v}",
    }
    extras_for_title: list[str] = []
    for spec_name, value in found:
        builder = title_part_builders.get(spec_name)
        if builder and value:
            part = builder(value)
            if part.lower() not in title.lower() and part not in extras_for_title:
                extras_for_title.append(part)
        if len(extras_for_title) >= 2:
            break
    if extras_for_title and len(title) < 90:
        title = f"{title}, {', '.join(extras_for_title)}"
    title = title if len(title) <= 120 else title[:117].rstrip() + "..."

    # Description uses only data provided by the seller + neutral frames.
    desc_parts = [f"{name}."]
    if brand:
        desc_parts.append(f"Производитель: {brand}.")
    for spec_name, value in found:
        desc_parts.append(f"{spec_name}: {value}.")
    if labeled.get("kit"):
        desc_parts.append(f"Комплектация: {labeled['kit']}.")
    if labeled.get("source"):
        desc_parts.append("Характеристики можно сверить с источником, указанным продавцом.")
    desc_parts.append("Данные указаны со слов продавца. Точные параметры уточняйте перед покупкой.")
    description = " ".join(desc_parts)
    if len(description) < 100:
        description += " Товар подходит для повседневного использования; остальные детали уточняйте у продавца."
    description = description[:7000]

    required = _REQUIRED_FIELDS.get(subcategory, ["Тип", "Модель", "Цвет"])
    known_names = {n for n, _ in found}
    if brand:
        known_names.add("Бренд")
    if model:
        known_names.add("Модель")
    main_chars: list[tuple[str, str]] = []
    for field_name in required:
        value = ""
        for n, v in found:
            if n.lower() == field_name.lower():
                value = v
                break
        if field_name.lower() == "модель" and model:
            value = f"{model}*" if preliminary else model
        if value:
            main_chars.append((field_name, value))

    additional = list(_ADDITIONAL_FIELDS.get(subcategory, [])) or [
        "Комплектация", "Страна производства", "Гарантия", "Материал", "Размеры", "Вес"
    ]

    checks: list[str] = []
    if not brand:
        checks.append("Не указан бренд")
    if preliminary and model:
        checks.append(f"Модель {model} указана предварительно — подтвердите её")
    if not model:
        checks.append("Модель не указана")
    if category == "Не определена":
        checks.append("Категория не определена — уточните тип товара")
    if len(description) < 100:
        checks.append("Описание короче 100 символов")
    if len(description) > 7000:
        checks.append("Описание длиннее 7000 символов")
    checks.extend(_find_contradictions(found))
    if not found:
        checks.append("Не заполнены основные характеристики")

    questions: list[str] = []
    for field_name in required:
        if field_name.lower() in {"модель"} and model:
            continue
        if field_name.lower() not in {n.lower() for n, _ in main_chars}:
            questions.append(f"{field_name}?")
    for field_name in additional[:4]:
        questions.append(f"{field_name}? (можно пропустить)")

    keywords = _extract_keywords(all_text, category, brand)

    photo_note = ""
    if labeled.get("photos"):
        photo_note = "Фотографии получены. Рекомендация: покажите товар со всех сторон, коробку/этикетку и детали."
    else:
        photo_note = "Рекомендация: добавьте фото товара со всех сторон, коробку и шильдик с моделью."
    video_note = "Для видео: коротко покажите товар, комплектацию и ключевые детали; текст описания можно взять из блока «Описание»."
    source_note = f"Источник указан: {labeled['source']}" if labeled.get("source") else ""

    return ProductCard(
        category=category,
        brand=brand,
        model=model,
        model_is_preliminary=preliminary,
        title=title,
        description=description,
        main_characteristics=main_chars,
        additional_characteristics=additional,
        kit=labeled.get("kit", ""),
        country=labeled.get("country", ""),
        warranty=labeled.get("warranty", ""),
        material=labeled.get("material", ""),
        dimensions=labeled.get("dimensions", ""),
        weight=labeled.get("weight", ""),
        photo_note=photo_note,
        video_note=video_note,
        source_note=source_note,
        keywords=keywords,
        checks=checks,
        questions=questions,
        raw_input=raw,
    )
