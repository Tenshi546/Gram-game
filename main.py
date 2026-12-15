# ============================================================
# GRAMM — Telegram-проект (клиентский бот + админ-бот)
# Единый файл. SQLite. RU/UA + RUB/UAH. Чеки. Настройки в БД.
# ============================================================

import asyncio
import logging
import sqlite3
import os
from datetime import datetime

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardRemove,
)
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

# ============================================================
# НАСТРОЙКИ (берутся из Variables на Railway)
# ============================================================

CLIENT_BOT_TOKEN = os.getenv("CLIENT_BOT_TOKEN", "")
ADMIN_BOT_TOKEN  = os.getenv("ADMIN_BOT_TOKEN", "")
MAIN_ADMIN_ID    = int(os.getenv("ADMIN_ID", "0"))

DB_PATH = "gramm.db"
MIN_GRAM = 0.5
MAX_GRAM = 250.0
STEP_GRAM = 0.1

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("gramm")

# ============================================================
# БАЗА ДАННЫХ
# ============================================================

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


DEFAULT_SETTINGS = {
    "rate_gram": "85",
    "rate_uah": "2.05",  # RUB за 1 UAH
    "requisites_ru": "💳 Карта: 0000 0000 0000 0000\n👤 Получатель: Имя\n📝 Комментарий: номер заявки",
    "requisites_ua": "💳 Картка: 0000 0000 0000 0000\n👤 Отримувач: Ім'я\n📝 Коментар: номер заявки",
    "channel": "",
    "support": "",
    "text_welcome_ru": (
        "✨ <b>Добро пожаловать в GRAMM</b> ✨\n\n"
        "Мы — премиальный сервис покупки и сопровождения GRAM.\n\n"
        "Что вы можете здесь:\n"
        "• 💎 Купить GRAM по актуальному курсу\n"
        "• 💱 Посмотреть курс и рассчитать стоимость\n"
        "• 📤 Оставить заявку на вывод\n"
        "• ⭐ Почитать отзывы и наш канал\n"
        "• 🆘 Написать в поддержку\n\n"
        "Выберите действие в меню ниже 👇"
    ),
    "text_welcome_ua": (
        "✨ <b>Ласкаво просимо до GRAMM</b> ✨\n\n"
        "Ми — преміальний сервіс купівлі та супроводу GRAM.\n\n"
        "Що ви можете тут:\n"
        "• 💎 Купити GRAM за актуальним курсом\n"
        "• 💱 Переглянути курс і розрахувати вартість\n"
        "• 📤 Залишити заявку на вивід\n"
        "• ⭐ Почитати відгуки та наш канал\n"
        "• 🆘 Написати в підтримку\n\n"
        "Оберіть дію в меню нижче 👇"
    ),
    "text_about_ru": (
        "📖 <b>Как это работает</b>\n\n"
        "1. Выберите «💎 Купить GRAM».\n"
        "2. Введите количество GRAM — можно любое число с шагом 0.1 "
        "(например 0.6, 1.2, 2.8, 10.5).\n"
        "3. Бот рассчитает стоимость в рублях или гривнах.\n"
        "4. Подтвердите — создастся заявка с уникальным номером.\n"
        "5. Переведите сумму по реквизитам, указав номер заявки в комментарии.\n"
        "6. Нажмите «📎 Прикрепить чек» и отправьте фото/файл.\n"
        "7. Администратор проверит оплату и выдаст GRAM вручную.\n\n"
        "⚠️ Минимальная сумма: 0.5 GRAM. Максимальная: 250 GRAM.\n"
        "Шаг количества: 0.1 GRAM."
    ),
    "text_about_ua": (
        "📖 <b>Як це працює</b>\n\n"
        "1. Оберіть «💎 Купити GRAM».\n"
        "2. Введіть кількість GRAM — можна будь-яке число з кроком 0.1 "
        "(наприклад 0.6, 1.2, 2.8, 10.5).\n"
        "3. Бот розрахує вартість у рублях або гривнях.\n"
        "4. Підтвердіть — створиться заявка з унікальним номером.\n"
        "5. Перекажіть суму за реквізитами, вказавши номер заявки в коментарі.\n"
        "6. Натисніть «📎 Прикріпити чек» та надішліть фото/файл.\n"
        "7. Адміністратор перевірить оплату та видасть GRAM вручну.\n\n"
        "⚠️ Мінімальна сума: 0.5 GRAM. Максимальна: 250 GRAM.\n"
        "Крок кількості: 0.1 GRAM."
    ),
}


def init_db():
    with db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            lang TEXT DEFAULT 'ru',
            currency TEXT DEFAULT 'RUB',
            registered_at TEXT
        );
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            number TEXT UNIQUE,
            user_id INTEGER,
            username TEXT,
            type TEXT,
            gram REAL,
            amount REAL,
            currency TEXT,
            rate REAL,
            status TEXT,
            receipt_file_id TEXT,
            receipt_caption TEXT,
            created_at TEXT,
            updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        );
        CREATE TABLE IF NOT EXISTS admins (
            user_id INTEGER PRIMARY KEY
        );
        """)

        for table, col, typ in [
            ("users", "lang", "TEXT DEFAULT 'ru'"),
            ("users", "currency", "TEXT DEFAULT 'RUB'"),
            ("requests", "amount", "REAL DEFAULT 0"),
            ("requests", "currency", "TEXT DEFAULT 'RUB'"),
            ("requests", "receipt_file_id", "TEXT"),
            ("requests", "receipt_caption", "TEXT"),
        ]:
            try:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
            except sqlite3.OperationalError:
                pass

        for k, v in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)",
                (k, v),
            )
        if MAIN_ADMIN_ID:
            conn.execute(
                "INSERT OR IGNORE INTO admins(user_id) VALUES(?)",
                (MAIN_ADMIN_ID,),
            )


def get_setting(key: str, default: str = "") -> str:
    with db() as conn:
        row = conn.execute(
            "SELECT value FROM settings WHERE key=?", (key,)
        ).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str):
    with db() as conn:
        conn.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )


def get_rate_gram() -> float:
    try:
        v = float(get_setting("rate_gram", "85"))
        return v if v > 0 else 85.0
    except ValueError:
        return 85.0


def get_rate_uah() -> float:
    try:
        v = float(get_setting("rate_uah", "2.05"))
        return v if v > 0 else 2.05
    except ValueError:
        return 2.05


def is_admin(user_id: int) -> bool:
    if user_id == MAIN_ADMIN_ID:
        return True
    with db() as conn:
        row = conn.execute(
            "SELECT 1 FROM admins WHERE user_id=?", (user_id,)
        ).fetchone()
    return bool(row)


def ensure_user(user_id: int, username: str, first_name: str):
    with db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO users(user_id, username, first_name, registered_at) "
            "VALUES(?, ?, ?, ?)",
            (user_id, username or "", first_name or "", now_iso()),
        )


def get_user(user_id: int):
    with db() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE user_id=?", (user_id,)
        ).fetchone()


def gen_request_number() -> str:
    return "G" + datetime.now().strftime("%y%m%d%H%M%S") + str(
        int(datetime.now().microsecond / 1000)
    ).zfill(3)


def create_request(user_id: int, username: str, rtype: str, gram: float,
                   amount: float, currency: str):
    number = gen_request_number()
    with db() as conn:
        conn.execute(
            "INSERT INTO requests(number, user_id, username, type, gram, amount, "
            "currency, rate, status, created_at, updated_at) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (number, user_id, username or "", rtype, gram, amount, currency,
             get_rate_gram(), "new", now_iso(), now_iso()),
        )
    return number


def get_request(number: str):
    with db() as conn:
        return conn.execute(
            "SELECT * FROM requests WHERE number=?", (number,)
        ).fetchone()


def update_request_status(number: str, status: str):
    with db() as conn:
        conn.execute(
            "UPDATE requests SET status=?, updated_at=? WHERE number=?",
            (status, now_iso(), number),
        )


# ============================================================
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# ============================================================

def parse_gram(text: str):
    """Возвращает число GRAM или None. Проверяет диапазон и шаг 0.1."""
    try:
        v = float(text.replace(",", "."))
    except ValueError:
        return None, "format"
    if v < MIN_GRAM or v > MAX_GRAM:
        return None, "range"
    # Проверка кратности 0.1 (с небольшой погрешностью float)
    if abs(round(v, 1) - v) > 1e-6:
        return None, "step"
    return round(v, 1), "ok"


def convert_amount(gram: float, currency: str) -> float:
    rub = gram * get_rate_gram()
    if currency == "UAH":
        return round(rub / get_rate_uah(), 2)
    return round(rub, 2)


def user_currency(user_id: int) -> str:
    u = get_user(user_id)
    return (u["currency"] if u and u["currency"] in ("RUB", "UAH") else "RUB")


def user_lang(user_id: int) -> str:
    u = get_user(user_id)
    return (u["lang"] if u and u["lang"] in ("ru", "ua") else "ru")


# ============================================================
# ЛОКАЛИЗАЦИЯ КЛИЕНТА
# ============================================================

L = {
    "ru": {
        "profile": "👤 Профиль",
        "buy": "💎 Купить GRAM",
        "withdraw": "📤 Заявка на вывод",
        "reviews": "⭐ Отзывы",
        "channel": "📢 Наш канал",
        "rate": "💱 Курс GRAM",
        "support": "🆘 Поддержка",
        "settings": "🌐 Язык и валюта",
        "about": "📖 Как это работает",
        "back": "⬅️ Назад",
        "menu": "🏠 Главное меню",
        "confirm": "✅ Подтвердить заявку",
        "cancel": "❌ Отмена",
        "attach_receipt": "📎 Прикрепить чек",
        "lang_ru": "🇷🇺 Русский / RUB",
        "lang_ua": "🇺🇦 Українська / UAH",
    },
    "ua": {
        "profile": "👤 Профіль",
        "buy": "💎 Купити GRAM",
        "withdraw": "📤 Заявка на вивід",
        "reviews": "⭐ Відгуки",
        "channel": "📢 Наш канал",
        "rate": "💱 Курс GRAM",
        "support": "🆘 Підтримка",
        "settings": "🌐 Мова та валюта",
        "about": "📖 Як це працює",
        "back": "⬅️ Назад",
        "menu": "🏠 Головне меню",
        "confirm": "✅ Підтвердити заявку",
        "cancel": "❌ Скасувати",
        "attach_receipt": "📎 Прикріпити чек",
        "lang_ru": "🇷🇺 Русский / RUB",
        "lang_ua": "🇺🇦 Українська / UAH",
    },
}


def tr(user_id: int, key: str) -> str:
    return L[user_lang(user_id)][key]


# ============================================================
# КЛИЕНТСКИЙ БОТ
# ============================================================

client_bot = Bot(
    token=CLIENT_BOT_TOKEN or "0:placeholder",
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
client_dp = Dispatcher()

pending_buy = {}       # user_id -> dict
awaiting_receipt = {}  # user_id -> request number


def main_menu_ikb(uid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=tr(uid, "profile"), callback_data="m_profile"),
            InlineKeyboardButton(text=tr(uid, "buy"), callback_data="m_buy"),
        ],
        [
            InlineKeyboardButton(text=tr(uid, "withdraw"), callback_data="m_withdraw"),
            InlineKeyboardButton(text=tr(uid, "rate"), callback_data="m_rate"),
        ],
        [
            InlineKeyboardButton(text=tr(uid, "reviews"), callback_data="m_reviews"),
            InlineKeyboardButton(text=tr(uid, "channel"), callback_data="m_channel"),
        ],
        [
            InlineKeyboardButton(text=tr(uid, "support"), callback_data="m_support"),
            InlineKeyboardButton(text=tr(uid, "settings"), callback_data="m_lang"),
        ],
        [
            InlineKeyboardButton(text=tr(uid, "about"), callback_data="m_about"),
        ],
    ])


def back_ikb(uid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(uid, "menu"), callback_data="m_menu")]
    ])


def confirm_ikb(uid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(uid, "confirm"), callback_data="buy_confirm")],
        [InlineKeyboardButton(text=tr(uid, "cancel"), callback_data="m_menu")],
    ])


def receipt_ikb(uid: int, number: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(uid, "attach_receipt"), callback_data=f"receipt:{number}")],
        [InlineKeyboardButton(text=tr(uid, "menu"), callback_data="m_menu")],
    ])


def lang_ikb(uid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(uid, "lang_ru"), callback_data="lang:ru:RUB")],
        [InlineKeyboardButton(text=tr(uid, "lang_ua"), callback_data="lang:ua:UAH")],
        [InlineKeyboardButton(text=tr(uid, "menu"), callback_data="m_menu")],
    ])


@client_dp.message(CommandStart())
async def client_start(m: Message):
    ensure_user(m.from_user.id, m.from_user.username, m.from_user.first_name)
    uid = m.from_user.id
    lang = user_lang(uid)
    welcome_key = "text_welcome_ru" if lang == "ru" else "text_welcome_ua"
    text = get_setting(welcome_key, DEFAULT_SETTINGS[welcome_key])
    await m.answer(text, reply_markup=ReplyKeyboardRemove())
    await m.answer(tr(uid, "menu"), reply_markup=main_menu_ikb(uid))


@client_dp.callback_query(F.data == "m_menu")
async def cb_menu(c: CallbackQuery):
    await c.message.edit_text(
        tr(c.from_user.id, "menu"),
        reply_markup=main_menu_ikb(c.from_user.id),
    )
    await c.answer()


@client_dp.callback_query(F.data == "m_about")
async def cb_about(c: CallbackQuery):
    uid = c.from_user.id
    lang = user_lang(uid)
    key = "text_about_ru" if lang == "ru" else "text_about_ua"
    text = get_setting(key, DEFAULT_SETTINGS[key])
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()


@client_dp.callback_query(F.data == "m_profile")
async def cb_profile(c: CallbackQuery):
    uid = c.from_user.id
    ensure_user(uid, c.from_user.username, c.from_user.first_name)
    u = get_user(uid)
    with db() as conn:
        cnt = conn.execute(
            "SELECT COUNT(*) AS c FROM requests WHERE user_id=?", (uid,)
        ).fetchone()["c"]
    lang = user_lang(uid)
    if lang == "ru":
        text = (
            "👤 <b>Профиль</b>\n\n"
            f"Имя: <b>{c.from_user.full_name}</b>\n"
            f"Username: @{c.from_user.username or '—'}\n"
            f"Telegram ID: <code>{uid}</code>\n"
            f"Дата регистрации: {u['registered_at'] if u else '—'}\n"
            f"Количество заявок: <b>{cnt}</b>\n"
            f"Статус аккаунта: активен\n"
            f"Язык: Русский\n"
            f"Валюта: {u['currency'] if u else 'RUB'}"
        )
    else:
        text = (
            "👤 <b>Профіль</b>\n\n"
            f"Ім'я: <b>{c.from_user.full_name}</b>\n"
            f"Username: @{c.from_user.username or '—'}\n"
            f"Telegram ID: <code>{uid}</code>\n"
            f"Дата реєстрації: {u['registered_at'] if u else '—'}\n"
            f"Кількість заявок: <b>{cnt}</b>\n"
            f"Статус акаунта: активний\n"
            f"Мова: Українська\n"
            f"Валюта: {u['currency'] if u else 'UAH'}"
        )
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()


@client_dp.callback_query(F.data == "m_rate")
async def cb_rate(c: CallbackQuery):
    uid = c.from_user.id
    lang = user_lang(uid)
    rg = get_rate_gram()
    ru = get_rate_uah()
    if lang == "ru":
        text = (
            "💱 <b>Текущий курс</b>\n\n"
            f"1 GRAM = <b>{rg:.2f} RUB</b>\n"
            f"1 GRAM = <b>{rg / ru:.2f} UAH</b>\n\n"
            f"Минимум: {MIN_GRAM} GRAM\n"
            f"Максимум: {MAX_GRAM} GRAM\n"
            f"Шаг: {STEP_GRAM} GRAM\n\n"
            "Введите количество GRAM для расчёта (например 1, 1.5, 2.8):"
        )
    else:
        text = (
            "💱 <b>Поточний курс</b>\n\n"
            f"1 GRAM = <b>{rg:.2f} RUB</b>\n"
            f"1 GRAM = <b>{rg / ru:.2f} UAH</b>\n\n"
            f"Мінімум: {MIN_GRAM} GRAM\n"
            f"Максимум: {MAX_GRAM} GRAM\n"
            f"Крок: {STEP_GRAM} GRAM\n\n"
            "Введіть кількість GRAM для розрахунку (наприклад 1, 1.5, 2.8):"
        )
    pending_buy[uid] = {"mode": "rate"}
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()


@client_dp.callback_query(F.data == "m_buy")
async def cb_buy(c: CallbackQuery):
    uid = c.from_user.id
    lang = user_lang(uid)
    if lang == "ru":
        text = (
            "💎 <b>Покупка GRAM</b>\n\n"
            f"Введите количество GRAM (от {MIN_GRAM} до {MAX_GRAM}, шаг {STEP_GRAM}).\n\n"
            "Примеры: <code>0.5</code>, <code>0.6</code>, <code>1.2</code>, "
            "<code>2.8</code>, <code>10.5</code>."
        )
    else:
        text = (
            "💎 <b>Купівля GRAM</b>\n\n"
            f"Введіть кількість GRAM (від {MIN_GRAM} до {MAX_GRAM}, крок {STEP_GRAM}).\n\n"
            "Приклади: <code>0.5</code>, <code>0.6</code>, <code>1.2</code>, "
            "<code>2.8</code>, <code>10.5</code>."
        )
    pending_buy[uid] = {"mode": "buy"}
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()


@client_dp.callback_query(F.data == "m_withdraw")
async def cb_withdraw(c: CallbackQuery):
    uid = c.from_user.id
    lang = user_lang(uid)
    if lang == "ru":
        text = (
            "📤 <b>Заявка на вывод</b>\n\n"
            "Порядок подачи:\n"
            "1. Укажите количество GRAM.\n"
            "2. Бот создаст заявку с уникальным номером.\n"
            "3. Переведите сумму по реквизитам и пришлите чек.\n"
            "4. После проверки администратор выдаст GRAM вручную.\n\n"
            f"Введите количество GRAM (от {MIN_GRAM} до {MAX_GRAM}, шаг {STEP_GRAM}):"
        )
    else:
        text = (
            "📤 <b>Заявка на вивід</b>\n\n"
            "Порядок подання:\n"
            "1. Вкажіть кількість GRAM.\n"
            "2. Бот створить заявку з унікальним номером.\n"
            "3. Перекажіть суму за реквізитами та надішліть чек.\n"
            "4. Після перевірки адміністратор видасть GRAM вручну.\n\n"
            f"Введіть кількість GRAM (від {MIN_GRAM} до {MAX_GRAM}, крок {STEP_GRAM}):"
        )
    pending_buy[uid] = {"mode": "withdraw"}
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()


@client_dp.callback_query(F.data == "m_reviews")
async def cb_reviews(c: CallbackQuery):
    uid = c.from_user.id
    lang = user_lang(uid)
    with db() as conn:
        rows = conn.execute(
            "SELECT text FROM reviews ORDER BY id DESC LIMIT 20"
        ).fetchall()
    head = "⭐ <b>Отзывы</b>" if lang == "ru" else "⭐ <b>Відгуки</b>"
    empty = "Пока отзывов нет." if lang == "ru" else "Відгуків поки немає."
    if not rows:
        text = f"{head}\n\n{empty}"
    else:
        text = f"{head}\n\n" + "\n\n".join(f"• {r['text']}" for r in rows)
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()


@client_dp.callback_query(F.data == "m_channel")
async def cb_channel(c: CallbackQuery):
    uid = c.from_user.id
    lang = user_lang(uid)
    ch = get_setting("channel", "")
    if ch:
        text = f"📢 {ch}"
    else:
        text = "Канал ещё не указан." if lang == "ru" else "Канал ще не вказаний."
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()


@client_dp.callback_query(F.data == "m_support")
async def cb_support(c: CallbackQuery):
    uid = c.from_user.id
    lang = user_lang(uid)
    sup = get_setting("support", "")
    if sup:
        text = f"🆘 {sup}"
    else:
        text = "Поддержка ещё не указана." if lang == "ru" else "Підтримка ще не вказана."
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()


@client_dp.callback_query(F.data == "m_lang")
async def cb_lang(c: CallbackQuery):
    uid = c.from_user.id
    await c.message.edit_text(
        "🌐 <b>Язык и валюта / Мова та валюта</b>\n\n"
        "Выберите язык и валюту отображения:",
        reply_markup=lang_ikb(uid),
    )
    await c.answer()


@client_dp.callback_query(F.data.startswith("lang:"))
async def cb_lang_set(c: CallbackQuery):
    _, lang, cur = c.data.split(":")
    uid = c.from_user.id
    with db() as conn:
        conn.execute(
            "UPDATE users SET lang=?, currency=? WHERE user_id=?",
            (lang, cur, uid),
        )
    pending_buy.pop(uid, None)
    lang_now = user_lang(uid)
    saved = "✅ Настройки сохранены." if lang_now == "ru" else "✅ Налаштування збережено."
    welcome_key = "text_welcome_ru" if lang_now == "ru" else "text_welcome_ua"
    welcome = get_setting(welcome_key, DEFAULT_SETTINGS[welcome_key])
    await c.message.edit_text(saved + "\n\n" + welcome,
                              reply_markup=main_menu_ikb(uid))
    await c.answer()


@client_dp.callback_query(F.data == "buy_confirm")
async def cb_buy_confirm(c: CallbackQuery):
    uid = c.from_user.id
    data = pending_buy.pop(uid, None)
    if not data or "gram" not in data:
        await c.answer("Заявка устарела.", show_alert=True)
        return
    if data.get("mode") == "rate":
        # Из режима "курс" просто показываем меню
        await c.message.edit_text(tr(uid, "menu"), reply_markup=main_menu_ikb(uid))
        await c.answer()
        return

    number = create_request(
        uid, c.from_user.username or "",
        data.get("mode", "buy"),
        data["gram"], data["amount"], data["currency"],
    )
    lang = user_lang(uid)
    req_key = "requisites_ua" if lang == "ua" else "requisites_ru"
    reqs = get_setting(req_key, DEFAULT_SETTINGS[req_key])

    if lang == "ru":
        text = (
            "✅ <b>Заявка создана</b>\n\n"
            f"Номер: <code>{number}</code>\n"
            f"Количество GRAM: <b>{data['gram']}</b>\n"
            f"К оплате: <b>{data['amount']:.2f} {data['currency']}</b>\n\n"
            f"💳 <b>Реквизиты для оплаты</b>\n{reqs}\n\n"
            "⚠️ В комментарии к переводу обязательно укажите номер заявки: "
            f"<code>{number}</code>\n\n"
            "После перевода нажмите «📎 Прикрепить чек» и отправьте фото или файл."
        )
    else:
        text = (
            "✅ <b>Заявку створено</b>\n\n"
            f"Номер: <code>{number}</code>\n"
            f"Кількість GRAM: <b>{data['gram']}</b>\n"
            f"До сплати: <b>{data['amount']:.2f} {data['currency']}</b>\n\n"
            f"💳 <b>Реквізити для оплати</b>\n{reqs}\n\n"
            "⚠️ У коментарі до переказу обов'язково вкажіть номер заявки: "
            f"<code>{number}</code>\n\n"
            "Після переказу натисніть «📎 Прикріпити чек» та надішліть фото або файл."
        )
    await c.message.edit_text(text, reply_markup=receipt_ikb(uid, number))
    await notify_admin_new_request(number)
    await c.answer()


@client_dp.callback_query(F.data.startswith("receipt:"))
async def cb_receipt(c: CallbackQuery):
    uid = c.from_user.id
    number = c.data.split(":", 1)[1]
    awaiting_receipt[uid] = number
    lang = user_lang(uid)
    if lang == "ru":
        await c.message.answer("📎 Отправьте фото или файл чека одним сообщением.")
    else:
        await c.message.answer("📎 Надішліть фото або файл чека одним повідомленням.")
    await c.answer()


@client_dp.message(F.photo | F.document)
async def client_receipt_file(m: Message):
    uid = m.from_user.id
    number = awaiting_receipt.pop(uid, None)
    if not number:
        return
    file_id = m.photo[-1].file_id if m.photo else m.document.file_id
    caption = m.caption or ""
    with db() as conn:
        conn.execute(
            "UPDATE requests SET receipt_file_id=?, receipt_caption=?, "
            "status='checking', updated_at=? WHERE number=?",
            (file_id, caption, now_iso(), number),
        )
    lang = user_lang(uid)
    if lang == "ru":
        await m.answer("✅ Чек получен и передан администратору на проверку.",
                       reply_markup=back_ikb(uid))
    else:
        await m.answer("✅ Чек отримано та передано адміністратору на перевірку.",
                       reply_markup=back_ikb(uid))
    await notify_admin_receipt(number, file_id, caption)


@client_dp.message()
async def client_text_router(m: Message):
    uid = m.from_user.id
    text = (m.text or "").strip()
    if text.startswith("/"):
        return

    state = pending_buy.get(uid)
    if not state:
        # Пользователь не выбрал действие, но ввёл число — считаем как расчёт
        val, err = parse_gram(text)
        lang = user_lang(uid)
        if val is None:
            if err == "step":
                if lang == "ru":
                    msg = (
                        "⚠️ Введите сумму, кратную 0.1.\n\n"
                        "Примеры: <code>0.5</code>, <code>1</code>, <code>1.2</code>, "
                        "<code>1.5</code>, <code>2.8</code>, <code>10.5</code>."
                    )
                else:
                    msg = (
                        "⚠️ Введіть суму, кратну 0.1.\n\n"
                        "Приклади: <code>0.5</code>, <code>1</code>, <code>1.2</code>, "
                        "<code>1.5</code>, <code>2.8</code>, <code>10.5</code>."
                    )
            elif err == "range":
                if lang == "ru":
                    msg = f"⚠️ Допустимый диапазон: от {MIN_GRAM} до {MAX_GRAM} GRAM."
                else:
                    msg = f"⚠️ Допустимий діапазон: від {MIN_GRAM} до {MAX_GRAM} GRAM."
            else:
                if lang == "ru":
                    msg = (
                        "⚠️ Введите число GRAM.\n\n"
                        "Примеры: <code>0.5</code>, <code>1.2</code>, <code>2.8</code>."
                    )
                else:
                    msg = (
                        "⚠️ Введіть число GRAM.\n\n"
                        "Приклади: <code>0.5</code>, <code>1.2</code>, <code>2.8</code>."
                    )
            await m.answer(msg, reply_markup=back_ikb(uid))
            return
        cur = user_currency(uid)
        amount = convert_amount(val, cur)
        rate = get_rate_gram() if cur == "RUB" else get_rate_gram() / get_rate_uah()
        pending_buy[uid] = {"gram": val, "amount": amount, "currency": cur, "mode": "buy"}
        if lang == "ru":
            calc_text = (
                "💎 <b>Расчёт стоимости</b>\n\n"
                f"Количество: <b>{val} GRAM</b>\n"
                f"Курс: 1 GRAM = {rate:.2f} {cur}\n"
                f"К оплате: <b>{amount:.2f} {cur}</b>\n\n"
                "Подтвердить заявку?"
            )
        else:
            calc_text = (
                "💎 <b>Розрахунок вартості</b>\n\n"
                f"Кількість: <b>{val} GRAM</b>\n"
                f"Курс: 1 GRAM = {rate:.2f} {cur}\n"
                f"До сплати: <b>{amount:.2f} {cur}</b>\n\n"
                "Підтвердити заявку?"
            )
        await m.answer(calc_text, reply_markup=confirm_ikb(uid))
        return

    mode = state.get("mode", "buy")
    val, err = parse_gram(text)
    lang = user_lang(uid)
    if val is None:
        if err == "step":
            if lang == "ru":
                msg = (
                    "⚠️ Введите сумму, кратную 0.1.\n\n"
                    "Примеры: <code>0.5</code>, <code>1</code>, <code>1.2</code>, "
                    "<code>1.5</code>, <code>2.8</code>, <code>10.5</code>."
                )
            else:
                msg = (
                    "⚠️ Введіть суму, кратну 0.1.\n\n"
                    "Приклади: <code>0.5</code>, <code>1</code>, <code>1.2</code>, "
                    "<code>1.5</code>, <code>2.8</code>, <code>10.5</code>."
                )
        elif err == "range":
            if lang == "ru":
                msg = f"⚠️ Допустимый диапазон: от {MIN_GRAM} до {MAX_GRAM} GRAM."
            else:
                msg = f"⚠️ Допустимий діапазон: від {MIN_GRAM} до {MAX_GRAM} GRAM."
        else:
            if lang == "ru":
                msg = (
                    "⚠️ Введите число GRAM.\n\n"
                    "Примеры: <code>0.5</code>, <code>1.2</code>, <code>2.8</code>."
                )
            else:
                msg = (
                    "⚠️ Введіть число GRAM.\n\n"
                    "Приклади: <code>0.5</code>, <code>1.2</code>, <code>2.8</code>."
                )
        await m.answer(msg, reply_markup=back_ikb(uid))
        return

    cur = user_currency(uid)
    amount = convert_amount(val, cur)
    rate = get_rate_gram() if cur == "RUB" else get_rate_gram() / get_rate_uah()
    pending_buy[uid] = {"gram": val, "amount": amount, "currency": cur, "mode": mode}
    if mode == "rate":
        if lang == "ru":
            text_out = (
                "💱 <b>Результат расчёта</b>\n\n"
                f"Количество: <b>{val} GRAM</b>\n"
                f"Курс: 1 GRAM = {rate:.2f} {cur}\n"
                f"Стоимость: <b>{amount:.2f} {cur}</b>\n\n"
                "Чтобы купить — выберите «💎 Купить GRAM» в меню."
            )
        else:
            text_out = (
                "💱 <b>Результат розрахунку</b>\n\n"
                f"Кількість: <b>{val} GRAM</b>\n"
                f"Курс: 1 GRAM = {rate:.2f} {cur}\n"
                f"Вартість: <b>{amount:.2f} {cur}</b>\n\n"
                "Щоб купити — оберіть «💎 Купити GRAM» у меню."
            )
        await m.answer(text_out, reply_markup=back_ikb(uid))
        pending_buy.pop(uid, None)
        return

    if lang == "ru":
        calc_text = (
            "💎 <b>Расчёт стоимости</b>\n\n"
            f"Количество: <b>{val} GRAM</b>\n"
            f"Курс: 1 GRAM = {rate:.2f} {cur}\n"
            f"К оплате: <b>{amount:.2f} {cur}</b>\n\n"
            "Подтвердить заявку?"
        )
    else:
        calc_text = (
            "💎 <b>Розрахунок вартості</b>\n\n"
            f"Кількість: <b>{val} GRAM</b>\n"
            f"Курс: 1 GRAM = {rate:.2f} {cur}\n"
            f"До сплати: <b>{amount:.2f} {cur}</b>\n\n"
            "Підтвердити заявку?"
        )
    await m.answer(calc_text, reply_markup=confirm_ikb(uid))


# ============================================================
# АДМИН-БОТ
# ============================================================

admin_bot = Bot(
    token=ADMIN_BOT_TOKEN or "0:placeholder",
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
admin_dp = Dispatcher()

admin_state = {}  # admin_id -> action string


def admin_only(func):
    async def wrapper(event, *args, **kwargs):
        uid = event.from_user.id
        if not is_admin(uid):
            if isinstance(event, Message):
                await event.answer("⛔ Доступ запрещён.")
            else:
                await event.answer("⛔ Доступ запрещён.", show_alert=True)
            return
        return await func(event, *args, **kwargs)
    return wrapper


def admin_menu_ikb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📥 Заявки", callback_data="a_requests"),
         InlineKeyboardButton(text="👥 Пользователи", callback_data="a_users")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="a_stats"),
         InlineKeyboardButton(text="💱 Курс GRAM", callback_data="a_rate_gram")],
        [InlineKeyboardButton(text="💵 Курс UAH", callback_data="a_rate_uah"),
         InlineKeyboardButton(text="💳 Реквизиты", callback_data="a_reqs")],
        [InlineKeyboardButton(text="📝 Тексты бота", callback_data="a_texts"),
         InlineKeyboardButton(text="⭐ Отзывы", callback_data="a_reviews")],
        [InlineKeyboardButton(text="📢 Канал", callback_data="a_channel"),
         InlineKeyboardButton(text="🆘 Поддержка", callback_data="a_support")],
        [InlineKeyboardButton(text="👮 Администраторы", callback_data="a_admins")],
    ])


def admin_back_ikb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 В меню", callback_data="a_menu")]
    ])


def texts_menu_ikb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇷🇺 Приветствие", callback_data="t_welcome_ru")],
        [InlineKeyboardButton(text="🇺🇦 Привітання", callback_data="t_welcome_ua")],
        [InlineKeyboardButton(text="🇷🇺 Как это работает", callback_data="t_about_ru")],
        [InlineKeyboardButton(text="🇺🇦 Як це працює", callback_data="t_about_ua")],
        [InlineKeyboardButton(text="🏠 В меню", callback_data="a_menu")],
    ])


def reqs_menu_ikb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇷🇺 Реквизиты RU", callback_data="r_ru")],
        [InlineKeyboardButton(text="🇺🇦 Реквізити UA", callback_data="r_ua")],
        [InlineKeyboardButton(text="🏠 В меню", callback_data="a_menu")],
    ])


def req_action_ikb(number: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"req_ok:{number}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"req_no:{number}"),
        ],
        [InlineKeyboardButton(text="📋 Подробнее", callback_data=f"req_info:{number}")],
    ])


@admin_dp.message(CommandStart())
@admin_only
async def admin_start(m: Message):
    await m.answer(
        "👋 <b>GRAMM — панель администратора</b>\n\nВыберите раздел:",
        reply_markup=ReplyKeyboardRemove(),
    )
    await m.answer("Главное меню:", reply_markup=admin_menu_ikb())


@admin_dp.callback_query(F.data == "a_menu")
@admin_only
async def admin_menu(c: CallbackQuery):
    admin_state.pop(c.from_user.id, None)
    await c.message.edit_text("Главное меню:", reply_markup=admin_menu_ikb())
    await c.answer()


@admin_dp.callback_query(F.data == "a_requests")
@admin_only
async def admin_requests(c: CallbackQuery):
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM requests ORDER BY id DESC LIMIT 20"
        ).fetchall()
    if not rows:
        await c.message.edit_text("Заявок пока нет.", reply_markup=admin_back_ikb())
        await c.answer()
        return
    lines = ["📥 <b>Последние 20 заявок</b>\n"]
    for r in rows:
        lines.append(
            f"<code>{r['number']}</code> — @{r['username'] or '—'} — "
            f"{r['gram']} GRAM — {r['amount']:.2f} {r['currency']} — "
            f"<b>{r['status']}</b>"
        )
    # Показываем список, и отдельно карточку последней заявки
    await c.message.edit_text(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text=f"Открыть {rows[0]['number']}",
                callback_data=f"req_info:{rows[0]['number']}",
            )],
            [InlineKeyboardButton(text="🏠 В меню", callback_data="a_menu")],
        ]),
    )
    await c.answer()


@admin_dp.callback_query(F.data.startswith("req_info:"))
@admin_only
async def admin_req_info(c: CallbackQuery):
    number = c.data.split(":", 1)[1]
    r = get_request(number)
    if not r:
        await c.answer("Заявка не найдена", show_alert=True)
        return
    text = (
        f"📋 <b>Заявка {r['number']}</b>\n\n"
        f"👤 Пользователь: @{r['username'] or '—'}\n"
        f"🆔 ID: <code>{r['user_id']}</code>\n"
        f"🧾 Тип: {r['type']}\n"
        f"💎 GRAM: <b>{r['gram']}</b>\n"
        f"💰 Сумма: <b>{r['amount']:.2f} {r['currency']}</b>\n"
        f"📈 Курс GRAM: {r['rate']:.2f} RUB\n"
        f"📌 Статус: <b>{r['status']}</b>\n"
        f"🕓 Создана: {r['created_at']}\n"
        f"🔄 Обновлена: {r['updated_at']}\n"
    )
    if r["receipt_file_id"]:
        text += "\n📎 Чек прикреплён (см. следующее сообщение)."
    else:
        text += "\n📎 Чек не прикреплён."
    await c.message.edit_text(text, reply_markup=req_action_ikb(number))
    if r["receipt_file_id"]:
        try:
            await admin_bot.send_photo(
                c.from_user.id,
                r["receipt_file_id"],
                caption=f"Чек по заявке {r['number']}",
            )
        except Exception:
            try:
                await admin_bot.send_document(
                    c.from_user.id,
                    r["receipt_file_id"],
                    caption=f"Чек по заявке {r['number']}",
                )
            except Exception as e:
                log.warning("Не удалось отправить чек: %s", e)
    await c.answer()


@admin_dp.callback_query(F.data.startswith("req_ok:"))
@admin_only
async def admin_req_ok(c: CallbackQuery):
    number = c.data.split(":", 1)[1]
    r = get_request(number)
    if not r:
        await c.answer("Заявка не найдена", show_alert=True)
        return
    if r["status"] == "confirmed":
        await c.answer("Уже подтверждена", show_alert=True)
        return
    update_request_status(number, "confirmed")
    await c.message.edit_reply_markup(reply_markup=None)
    await c.answer("Подтверждено")
    lang = user_lang(r["user_id"])
    if lang == "ru":
        msg = (
            "✅ <b>Оплата подтверждена</b>\n\n"
            f"Заявка: <code>{number}</code>\n"
            f"Количество GRAM: <b>{r['gram']}</b>\n"
            f"Сумма: <b>{r['amount']:.2f} {r['currency']}</b>\n\n"
            "GRAM будут выданы вручную администратором в ближайшее время."
        )
    else:
        msg = (
            "✅ <b>Оплату підтверджено</b>\n\n"
            f"Заявка: <code>{number}</code>\n"
            f"Кількість GRAM: <b>{r['gram']}</b>\n"
            f"Сума: <b>{r['amount']:.2f} {r['currency']}</b>\n\n"
            "GRAM будуть видані вручну адміністратором найближчим часом."
        )
    try:
        await client_bot.send_message(r["user_id"], msg)
    except Exception as e:
        log.warning("Не удалось уведомить клиента: %s", e)


@admin_dp.callback_query(F.data.startswith("req_no:"))
@admin_only
async def admin_req_no(c: CallbackQuery):
    number = c.data.split(":", 1)[1]
    r = get_request(number)
    if not r:
        await c.answer("Заявка не найдена", show_alert=True)
        return
    if r["status"] == "rejected":
        await c.answer("Уже отклонена", show_alert=True)
        return
    update_request_status(number, "rejected")
    await c.message.edit_reply_markup(reply_markup=None)
    await c.answer("Отклонено")
    lang = user_lang(r["user_id"])
    if lang == "ru":
        msg = (
            "❌ <b>Заявка отклонена</b>\n\n"
            f"Заявка: <code>{number}</code>\n"
            "По вопросам обратитесь в поддержку."
        )
    else:
        msg = (
            "❌ <b>Заявку відхилено</b>\n\n"
            f"Заявка: <code>{number}</code>\n"
            "З питань зверніться до підтримки."
        )
    try:
        await client_bot.send_message(r["user_id"], msg)
    except Exception as e:
        log.warning("Не удалось уведомить клиента: %s", e)


@admin_dp.callback_query(F.data == "a_users")
@admin_only
async def admin_users(c: CallbackQuery):
    with db() as conn:
        rows = conn.execute(
            "SELECT u.user_id, u.username, u.registered_at, u.lang, u.currency, "
            "(SELECT COUNT(*) FROM requests WHERE user_id=u.user_id) AS cnt "
            "FROM users u ORDER BY u.registered_at DESC LIMIT 30"
        ).fetchall()
    if not rows:
        await c.message.edit_text("Пользователей пока нет.", reply_markup=admin_back_ikb())
        await c.answer()
        return
    text = "👥 <b>Пользователи (до 30)</b>\n\n" + "\n".join(
        f"• @{r['username'] or '—'} — <code>{r['user_id']}</code> — "
        f"заявок: {r['cnt']} — {r['currency']} — {r['registered_at']}"
        for r in rows
    )
    await c.message.edit_text(text, reply_markup=admin_back_ikb())
    await c.answer()


@admin_dp.callback_query(F.data == "a_stats")
@admin_only
async def admin_stats(c: CallbackQuery):
    with db() as conn:
        total_users = conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
        total_req = conn.execute("SELECT COUNT(*) c FROM requests").fetchone()["c"]
        new_req = conn.execute(
            "SELECT COUNT(*) c FROM requests WHERE status='new'"
        ).fetchone()["c"]
        checking = conn.execute(
            "SELECT COUNT(*) c FROM requests WHERE status='checking'"
        ).fetchone()["c"]
        confirmed = conn.execute(
            "SELECT COUNT(*) c FROM requests WHERE status='confirmed'"
        ).fetchone()["c"]
        rejected = conn.execute(
            "SELECT COUNT(*) c FROM requests WHERE status='rejected'"
        ).fetchone()["c"]
        today = datetime.now().strftime("%Y-%m-%d")
        today_req = conn.execute(
            "SELECT COUNT(*) c FROM requests WHERE substr(created_at,1,10)=?",
            (today,),
        ).fetchone()["c"]
    text = (
        "📊 <b>Статистика</b>\n\n"
        f"👥 Пользователей: <b>{total_users}</b>\n"
        f"📦 Всего заявок: <b>{total_req}</b>\n"
        f"🆕 Новых: <b>{new_req}</b>\n"
        f"🔍 На проверке (чек): <b>{checking}</b>\n"
        f"✅ Подтверждено: <b>{confirmed}</b>\n"
        f"❌ Отклонено: <b>{rejected}</b>\n"
        f"📅 За сегодня: <b>{today_req}</b>"
    )
    await c.message.edit_text(text, reply_markup=admin_back_ikb())
    await c.answer()


@admin_dp.callback_query(F.data == "a_rate_gram")
@admin_only
async def admin_rate_gram(c: CallbackQuery):
    admin_state[c.from_user.id] = "rate_gram"
    await c.message.edit_text(
        f"💱 Текущий курс: 1 GRAM = <b>{get_rate_gram():.2f} RUB</b>\n\n"
        "Введите новый курс (положительное число, например 90 или 87.5):",
        reply_markup=admin_back_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data == "a_rate_uah")
@admin_only
async def admin_rate_uah(c: CallbackQuery):
    admin_state[c.from_user.id] = "rate_uah"
    await c.message.edit_text(
        f"💵 Текущий курс: 1 UAH = <b>{get_rate_uah():.2f} RUB</b>\n\n"
        "Введите новый курс (положительное число, например 2.05):",
        reply_markup=admin_back_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data == "a_reqs")
@admin_only
async def admin_reqs(c: CallbackQuery):
    await c.message.edit_text(
        "💳 <b>Реквизиты для оплаты</b>\n\n"
        "Выберите язык реквизитов, который хотите изменить:",
        reply_markup=reqs_menu_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data == "r_ru")
@admin_only
async def admin_reqs_ru(c: CallbackQuery):
    admin_state[c.from_user.id] = "reqs_ru"
    await c.message.edit_text(
        f"🇷🇺 Текущие реквизиты RU:\n\n{get_setting('requisites_ru')}\n\n"
        "Отправьте новый текст одним сообщением.",
        reply_markup=admin_back_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data == "r_ua")
@admin_only
async def admin_reqs_ua(c: CallbackQuery):
    admin_state[c.from_user.id] = "reqs_ua"
    await c.message.edit_text(
        f"🇺🇦 Текущие реквизиты UA:\n\n{get_setting('requisites_ua')}\n\n"
        "Отправьте новый текст одним сообщением.",
        reply_markup=admin_back_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data == "a_texts")
@admin_only
async def admin_texts(c: CallbackQuery):
    await c.message.edit_text(
        "📝 <b>Тексты бота</b>\n\nВыберите, что хотите изменить:",
        reply_markup=texts_menu_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data.startswith("t_"))
@admin_only
async def admin_texts_edit(c: CallbackQuery):
    key = c.data[2:]  # welcome_ru / welcome_ua / about_ru / about_ua
    setting_key = f"text_{key}"
    admin_state[c.from_user.id] = setting_key
    current = get_setting(setting_key, DEFAULT_SETTINGS.get(setting_key, ""))
    await c.message.edit_text(
        f"Текущий текст:\n\n{current}\n\n"
        "Отправьте новый текст (поддерживается HTML: &lt;b&gt;, &lt;i&gt;, &lt;code&gt;).",
        reply_markup=admin_back_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data == "a_reviews")
@admin_only
async def admin_reviews(c: CallbackQuery):
    with db() as conn:
        rows = conn.execute(
            "SELECT id, text FROM reviews ORDER BY id DESC LIMIT 20"
        ).fetchall()
    if not rows:
        text = "⭐ Отзывов пока нет.\n\nОтправьте текст нового отзыва."
    else:
        text = "⭐ <b>Отзывы</b>\n\n" + "\n".join(
            f"#{r['id']}: {r['text'][:80]}" for r in rows
        ) + "\n\nОтправьте текст нового отзыва или /del_review ID"
    admin_state[c.from_user.id] = "review_add"
    await c.message.edit_text(text, reply_markup=admin_back_ikb())
    await c.answer()


@admin_dp.callback_query(F.data == "a_channel")
@admin_only
async def admin_channel(c: CallbackQuery):
    admin_state[c.from_user.id] = "channel"
    await c.message.edit_text(
        f"📢 Текущий канал: {get_setting('channel') or '—'}\n\n"
        "Отправьте ссылку или @username канала:",
        reply_markup=admin_back_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data == "a_support")
@admin_only
async def admin_support(c: CallbackQuery):
    admin_state[c.from_user.id] = "support"
    await c.message.edit_text(
        f"🆘 Текущая поддержка: {get_setting('support') or '—'}\n\n"
        "Отправьте ссылку или @username поддержки:",
        reply_markup=admin_back_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data == "a_admins")
@admin_only
async def admin_admins(c: CallbackQuery):
    with db() as conn:
        rows = conn.execute("SELECT user_id FROM admins").fetchall()
    ids = [r["user_id"] for r in rows]
    if MAIN_ADMIN_ID not in ids:
        ids.append(MAIN_ADMIN_ID)
    text = "👮 <b>Администраторы</b>\n\n"
    for i in ids:
        role = "👑 Главный" if i == MAIN_ADMIN_ID else "👤 Админ"
        text += f"{role}: <code>{i}</code>\n"
    text += (
        "\nДобавить: /add_admin ID\n"
        "Удалить: /del_admin ID\n\n"
        "⚠️ Главного администратора удалить нельзя."
    )
    await c.message.edit_text(text, reply_markup=admin_back_ikb())
    await c.answer()


@admin_dp.message(Command("add_admin"))
@admin_only
async def admin_add_admin(m: Message):
    parts = (m.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await m.answer("Использование: /add_admin 123456789")
        return
    new_id = int(parts[1])
    with db() as conn:
        conn.execute("INSERT OR IGNORE INTO admins(user_id) VALUES(?)", (new_id,))
    await m.answer(f"✅ Пользователь <code>{new_id}</code> добавлен в администраторы.",
                   reply_markup=admin_menu_ikb())


@admin_dp.message(Command("del_admin"))
@admin_only
async def admin_del_admin(m: Message):
    parts = (m.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await m.answer("Использование: /del_admin 123456789")
        return
    target = int(parts[1])
    if target == MAIN_ADMIN_ID:
        await m.answer("⛔ Главного администратора удалить нельзя.")
        return
    with db() as conn:
        cur = conn.execute("DELETE FROM admins WHERE user_id=?", (target,))
    if cur.rowcount:
        await m.answer(f"✅ Администратор <code>{target}</code> удалён.",
                       reply_markup=admin_menu_ikb())
    else:
        await m.answer("Администратор не найден.")


@admin_dp.message(Command("del_review"))
@admin_only
async def admin_del_review(m: Message):
    parts = (m.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await m.answer("Использование: /del_review ID")
        return
    rid = int(parts[1])
    with db() as conn:
        cur = conn.execute("DELETE FROM reviews WHERE id=?", (rid,))
    if cur.rowcount:
        await m.answer(f"✅ Отзыв #{rid} удалён.", reply_markup=admin_menu_ikb())
    else:
        await m.answer("Отзыв не найден.")


@admin_dp.message()
@admin_only
async def admin_text_router(m: Message):
    uid = m.from_user.id
    state = admin_state.get(uid)
    text = (m.text or "").strip()

    if state == "rate_gram":
        try:
            v = float(text.replace(",", "."))
            if v <= 0:
                raise ValueError
        except ValueError:
            await m.answer("Введите положительное число, например 90 или 87.5")
            return
        set_setting("rate_gram", str(v))
        admin_state.pop(uid, None)
        await m.answer(f"✅ Курс GRAM обновлён: 1 GRAM = {v:.2f} RUB",
                       reply_markup=admin_menu_ikb())
        return

    if state == "rate_uah":
        try:
            v = float(text.replace(",", "."))
            if v <= 0:
                raise ValueError
        except ValueError:
            await m.answer("Введите положительное число, например 2.05")
            return
        set_setting("rate_uah", str(v))
        admin_state.pop(uid, None)
        await m.answer(f"✅ Курс UAH обновлён: 1 UAH = {v:.2f} RUB",
                       reply_markup=admin_menu_ikb())
        return

    if state == "reqs_ru":
        set_setting("requisites_ru", text)
        admin_state.pop(uid, None)
        await m.answer("✅ Реквизиты RU сохранены.", reply_markup=admin_menu_ikb())
        return

    if state == "reqs_ua":
        set_setting("requisites_ua", text)
        admin_state.pop(uid, None)
        await m.answer("✅ Реквізити UA збережено.", reply_markup=admin_menu_ikb())
        return

    if state and state.startswith("text_"):
        set_setting(state, text)
        admin_state.pop(uid, None)
        await m.answer("✅ Текст сохранён.", reply_markup=admin_menu_ikb())
        return

    if state == "review_add":
        with db() as conn:
            conn.execute(
                "INSERT INTO reviews(text, created_at) VALUES(?, ?)",
                (text, now_iso()),
            )
        admin_state.pop(uid, None)
        await m.answer("✅ Отзыв добавлен.", reply_markup=admin_menu_ikb())
        return

    if state == "channel":
        set_setting("channel", text)
        admin_state.pop(uid, None)
        await m.answer("✅ Канал сохранён.", reply_markup=admin_menu_ikb())
        return

    if state == "support":
        set_setting("support", text)
        admin_state.pop(uid, None)
        await m.answer("✅ Поддержка сохранена.", reply_markup=admin_menu_ikb())
        return

    await m.answer("Выберите раздел меню или отправьте /start.",
                   reply_markup=admin_menu_ikb())


# ============================================================
# УВЕДОМЛЕНИЯ АДМИНУ
# ============================================================

async def notify_admin_new_request(number: str):
    if not MAIN_ADMIN_ID:
        return
    r = get_request(number)
    if not r:
        return
    text = (
        f"📥 <b>Новая заявка {number}</b>\n\n"
        f"👤 Пользователь: @{r['username'] or '—'}\n"
        f"🆔 ID: <code>{r['user_id']}</code>\n"
        f"🧾 Тип: {r['type']}\n"
        f"💎 GRAM: <b>{r['gram']}</b>\n"
        f"💰 Сумма: <b>{r['amount']:.2f} {r['currency']}</b>\n"
        f"📈 Курс GRAM: {r['rate']:.2f} RUB\n"
        f"🕓 Создана: {r['created_at']}"
    )
    # Рассылаем всем админам
    with db() as conn:
        ids = [row["user_id"] for row in conn.execute("SELECT user_id FROM admins").fetchall()]
    if MAIN_ADMIN_ID and MAIN_ADMIN_ID not in ids:
        ids.append(MAIN_ADMIN_ID)
    for adm_id in ids:
        try:
            await admin_bot.send_message(
                adm_id, text, reply_markup=req_action_ikb(number)
            )
        except Exception as e:
            log.warning("Не удалось уведомить админа %s: %s", adm_id, e)


async def notify_admin_receipt(number: str, file_id: str, caption: str):
    r = get_request(number)
    if not r:
        return
    text = (
        f"📎 <b>Чек по заявке {number}</b>\n\n"
        f"👤 @{r['username'] or '—'} — <code>{r['user_id']}</code>\n"
        f"💎 {r['gram']} GRAM — <b>{r['amount']:.2f} {r['currency']}</b>\n"
    )
    if caption:
        text += f"\n💬 Комментарий клиента: {caption}"
    with db() as conn:
        ids = [row["user_id"] for row in conn.execute("SELECT user_id FROM admins").fetchall()]
    if MAIN_ADMIN_ID and MAIN_ADMIN_ID not in ids:
        ids.append(MAIN_ADMIN_ID)
    for adm_id in ids:
        try:
            try:
                await admin_bot.send_photo(
                    adm_id, file_id, caption=text,
                    reply_markup=req_action_ikb(number),
                )
            except Exception:
                await admin_bot.send_document(
                    adm_id, file_id, caption=text,
                    reply_markup=req_action_ikb(number),
                )
        except Exception as e:
            log.warning("Не удалось отправить чек админу %s: %s", adm_id, e)


# ============================================================
# ЗАПУСК
# ============================================================

async def main():
    if not CLIENT_BOT_TOKEN or not ADMIN_BOT_TOKEN or not MAIN_ADMIN_ID:
        raise SystemExit(
            "Заполните переменные CLIENT_BOT_TOKEN, ADMIN_BOT_TOKEN и ADMIN_ID "
            "в настройках Railway (Variables)."
        )
    init_db()
    log.info("База данных инициализирована. Запуск ботов...")
    await asyncio.gather(
        client_dp.start_polling(client_bot),
        admin_dp.start_polling(admin_bot),
    )


if __name__ == "__main__":
    asyncio.run(main())
