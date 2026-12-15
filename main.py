# ============================================================
# GRAMM — Telegram-проект (клиент + админ в одном файле)
# Полная рабочая версия. RUB / UAH раздельно. 0.1 шаг. Чеки.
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
# НАСТРОЙКИ ИЗ RAILWAY VARIABLES
# ============================================================

CLIENT_BOT_TOKEN = os.getenv("CLIENT_BOT_TOKEN", "")
ADMIN_BOT_TOKEN  = os.getenv("ADMIN_BOT_TOKEN", "")
MAIN_ADMIN_ID    = int(os.getenv("ADMIN_ID", "0"))

DB_PATH = "gramm.db"
MIN_GRAM = 0.5
MAX_GRAM = 250.0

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
    "rate_rub": "85",
    "rate_uah": "45",
    "requisites_ru": "💳 Карта: 0000 0000 0000 0000\n👤 Получатель: Имя\n📝 Комментарий: номер заявки",
    "requisites_ua": "💳 Картка: 0000 0000 0000 0000\n👤 Отримувач: Ім'я\n📝 Коментар: номер заявки",
    "channel": "",
    "support": "",
    "text_welcome_ru": (
        "✨ <b>Добро пожаловать в GRAMM</b> ✨\n\n"
        "Премиальный сервис покупки и сопровождения GRAM.\n\n"
        "• 💎 Покупка GRAM по выгодному курсу\n"
        "• 💱 Актуальный курс и калькулятор\n"
        "• 📤 Заявки на вывод\n"
        "• ⭐ Отзывы и поддержка\n\n"
        "Выберите действие в меню ниже 👇"
    ),
    "text_welcome_ua": (
        "✨ <b>Ласкаво просимо до GRAMM</b> ✨\n\n"
        "Преміальний сервіс купівлі та супроводу GRAM.\n\n"
        "• 💎 Купівля GRAM за вигідним курсом\n"
        "• 💱 Актуальний курс і калькулятор\n"
        "• 📤 Заявки на вивід\n"
        "• ⭐ Відгуки та підтримка\n\n"
        "Оберіть дію в меню нижче 👇"
    ),
    "text_about_ru": (
        "📖 <b>Как это работает</b>\n\n"
        "1. Нажмите «💎 Купить GRAM».\n"
        "2. Введите количество GRAM (шаг 0.1, от 0.5 до 250).\n"
        "3. Бот рассчитает стоимость в рублях.\n"
        "4. Подтвердите — создастся заявка с номером.\n"
        "5. Переведите сумму по реквизитам, указав номер в комментарии.\n"
        "6. Нажмите «📎 Прикрепить чек» и отправьте фото/файл.\n"
        "7. Администратор проверит оплату и выдаст GRAM вручную."
    ),
    "text_about_ua": (
        "📖 <b>Як це працює</b>\n\n"
        "1. Натисніть «💎 Купити GRAM».\n"
        "2. Введіть кількість GRAM (крок 0.1, від 0.5 до 250).\n"
        "3. Бот розрахує вартість у гривнях.\n"
        "4. Підтвердіть — створиться заявка з номером.\n"
        "5. Перекажіть суму за реквізитами, вказавши номер у коментарі.\n"
        "6. Натисніть «📎 Прикріпити чек» та надішліть фото/файл.\n"
        "7. Адміністратор перевірить оплату та видасть GRAM вручну."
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


def get_rate(currency: str) -> float:
    key = "rate_uah" if currency == "UAH" else "rate_rub"
    default = "45" if currency == "UAH" else "85"
    try:
        v = float(get_setting(key, default))
        return v if v > 0 else float(default)
    except ValueError:
        return float(default)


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


def create_request(user_id: int, username: str, rtype: str,
                   gram: float, amount: float, currency: str):
    number = gen_request_number()
    with db() as conn:
        conn.execute(
            "INSERT INTO requests(number, user_id, username, type, gram, amount, "
            "currency, rate, status, created_at, updated_at) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (number, user_id, username or "", rtype, gram, amount, currency,
             get_rate(currency), "new", now_iso(), now_iso()),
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


def parse_gram(text: str):
    try:
        v = float(text.replace(",", "."))
    except ValueError:
        return None, "format"
    if v < MIN_GRAM or v > MAX_GRAM:
        return None, "range"
    if abs(round(v, 1) - v) > 1e-6:
        return None, "step"
    return round(v, 1), "ok"


def user_currency(user_id: int) -> str:
    u = get_user(user_id)
    return (u["currency"] if u and u["currency"] in ("RUB", "UAH") else "RUB")


def user_lang(user_id: int) -> str:
    u = get_user(user_id)
    return (u["lang"] if u and u["lang"] in ("ru", "ua") else "ru")


# ============================================================
# КЛИЕНТСКИЙ БОТ
# ============================================================

client_bot = Bot(
    token=CLIENT_BOT_TOKEN or "0:placeholder",
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
client_dp = Dispatcher()

pending_buy = {}       # user_id -> dict
awaiting_receipt = {}  # user_id -> number


def T(uid: int, ru: str, ua: str) -> str:
    return ru if user_lang(uid) == "ru" else ua


def main_menu_ikb(uid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=T(uid, "👤 Профиль", "👤 Профіль"),
                                 callback_data="m_profile"),
            InlineKeyboardButton(text=T(uid, "💎 Купить GRAM", "💎 Купити GRAM"),
                                 callback_data="m_buy"),
        ],
        [
            InlineKeyboardButton(text=T(uid, "📤 Заявка на вывод", "📤 Заявка на вивід"),
                                 callback_data="m_withdraw"),
            InlineKeyboardButton(text=T(uid, "💱 Курс GRAM", "💱 Курс GRAM"),
                                 callback_data="m_rate"),
        ],
        [
            InlineKeyboardButton(text=T(uid, "⭐ Отзывы", "⭐ Відгуки"),
                                 callback_data="m_reviews"),
            InlineKeyboardButton(text=T(uid, "📢 Наш канал", "📢 Наш канал"),
                                 callback_data="m_channel"),
        ],
        [
            InlineKeyboardButton(text=T(uid, "🆘 Поддержка", "🆘 Підтримка"),
                                 callback_data="m_support"),
            InlineKeyboardButton(text=T(uid, "🌐 Язык и валюта", "🌐 Мова та валюта"),
                                 callback_data="m_lang"),
        ],
        [
            InlineKeyboardButton(text=T(uid, "📖 Как это работает", "📖 Як це працює"),
                                 callback_data="m_about"),
        ],
    ])


def back_ikb(uid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=T(uid, "🏠 Главное меню", "🏠 Головне меню"),
                              callback_data="m_menu")]
    ])


def confirm_ikb(uid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=T(uid, "✅ Подтвердить заявку", "✅ Підтвердити заявку"),
                              callback_data="buy_confirm")],
        [InlineKeyboardButton(text=T(uid, "❌ Отмена", "❌ Скасувати"),
                              callback_data="m_menu")],
    ])


def receipt_ikb(uid: int, number: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=T(uid, "📎 Прикрепить чек", "📎 Прикріпити чек"),
                              callback_data=f"receipt:{number}")],
        [InlineKeyboardButton(text=T(uid, "🏠 Главное меню", "🏠 Головне меню"),
                              callback_data="m_menu")],
    ])


def lang_ikb(uid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇷🇺 Русский / RUB", callback_data="lang:ru:RUB")],
        [InlineKeyboardButton(text="🇺🇦 Українська / UAH", callback_data="lang:ua:UAH")],
        [InlineKeyboardButton(text=T(uid, "🏠 Главное меню", "🏠 Головне меню"),
                              callback_data="m_menu")],
    ])


@client_dp.message(CommandStart())
async def client_start(m: Message):
    ensure_user(m.from_user.id, m.from_user.username, m.from_user.first_name)
    uid = m.from_user.id
    lang = user_lang(uid)
    welcome_key = "text_welcome_ru" if lang == "ru" else "text_welcome_ua"
    text = get_setting(welcome_key, DEFAULT_SETTINGS[welcome_key])
    await m.answer(text, reply_markup=ReplyKeyboardRemove())
    await m.answer(T(uid, "🏠 <b>Главное меню</b>", "🏠 <b>Головне меню</b>"),
                   reply_markup=main_menu_ikb(uid))


@client_dp.callback_query(F.data == "m_menu")
async def cb_menu(c: CallbackQuery):
    pending_buy.pop(c.from_user.id, None)
    await c.message.edit_text(
        T(c.from_user.id, "🏠 <b>Главное меню</b>", "🏠 <b>Головне меню</b>"),
        reply_markup=main_menu_ikb(c.from_user.id),
    )
    await c.answer()


@client_dp.callback_query(F.data == "m_about")
async def cb_about(c: CallbackQuery):
    uid = c.from_user.id
    key = "text_about_ru" if user_lang(uid) == "ru" else "text_about_ua"
    await c.message.edit_text(
        get_setting(key, DEFAULT_SETTINGS[key]),
        reply_markup=back_ikb(uid),
    )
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
    cur = user_currency(uid)
    if lang == "ru":
        text = (
            "👤 <b>Профиль</b>\n\n"
            f"Имя: <b>{c.from_user.full_name}</b>\n"
            f"Username: @{c.from_user.username or '—'}\n"
            f"ID: <code>{uid}</code>\n"
            f"Дата регистрации: {u['registered_at'] if u else '—'}\n"
            f"Заявок: <b>{cnt}</b>\n"
            f"Язык: 🇷🇺 Русский\n"
            f"Валюта: 🇷🇺 RUB"
        )
    else:
        text = (
            "👤 <b>Профіль</b>\n\n"
            f"Ім'я: <b>{c.from_user.full_name}</b>\n"
            f"Username: @{c.from_user.username or '—'}\n"
            f"ID: <code>{uid}</code>\n"
            f"Дата реєстрації: {u['registered_at'] if u else '—'}\n"
            f"Заявок: <b>{cnt}</b>\n"
            f"Мова: 🇺🇦 Українська\n"
            f"Валюта: 🇺🇦 UAH"
        )
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()


@client_dp.callback_query(F.data == "m_rate")
async def cb_rate(c: CallbackQuery):
    uid = c.from_user.id
    lang = user_lang(uid)
    cur = user_currency(uid)
    rate = get_rate(cur)
    pending_buy[uid] = {"mode": "rate"}
    if lang == "ru":
        text = (
            "💱 <b>Текущий курс</b>\n\n"
            f"1 GRAM = <b>{rate:.2f} RUB</b>\n\n"
            f"Минимум: {MIN_GRAM} GRAM\n"
            f"Максимум: {MAX_GRAM} GRAM\n"
            "Шаг: 0.1 GRAM\n\n"
            "Введите количество GRAM для расчёта (например 1, 1.5, 2.8):"
        )
    else:
        text = (
            "💱 <b>Поточний курс</b>\n\n"
            f"1 GRAM = <b>{rate:.2f} UAH</b>\n\n"
            f"Мінімум: {MIN_GRAM} GRAM\n"
            f"Максимум: {MAX_GRAM} GRAM\n"
            "Крок: 0.1 GRAM\n\n"
            "Введіть кількість GRAM для розрахунку (наприклад 1, 1.5, 2.8):"
        )
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()


@client_dp.callback_query(F.data == "m_buy")
async def cb_buy(c: CallbackQuery):
    uid = c.from_user.id
    lang = user_lang(uid)
    pending_buy[uid] = {"mode": "buy"}
    if lang == "ru":
        text = (
            "💎 <b>Покупка GRAM</b>\n\n"
            f"Введите количество GRAM (от {MIN_GRAM} до {MAX_GRAM}, шаг 0.1).\n\n"
            "Примеры: <code>0.5</code>, <code>0.6</code>, <code>1.2</code>, "
            "<code>2.8</code>, <code>10.5</code>."
        )
    else:
        text = (
            "💎 <b>Купівля GRAM</b>\n\n"
            f"Введіть кількість GRAM (від {MIN_GRAM} до {MAX_GRAM}, крок 0.1).\n\n"
            "Приклади: <code>0.5</code>, <code>0.6</code>, <code>1.2</code>, "
            "<code>2.8</code>, <code>10.5</code>."
        )
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()


@client_dp.callback_query(F.data == "m_withdraw")
async def cb_withdraw(c: CallbackQuery):
    uid = c.from_user.id
    lang = user_lang(uid)
    pending_buy[uid] = {"mode": "withdraw"}
    if lang == "ru":
        text = (
            "📤 <b>Заявка на вывод</b>\n\n"
            "1. Введите количество GRAM.\n"
            "2. Бот создаст заявку с уникальным номером.\n"
            "3. Переведите по реквизитам и пришлите чек.\n"
            "4. Администратор выдаст GRAM вручную.\n\n"
            f"Введите количество GRAM (от {MIN_GRAM} до {MAX_GRAM}, шаг 0.1):"
        )
    else:
        text = (
            "📤 <b>Заявка на вивід</b>\n\n"
            "1. Введіть кількість GRAM.\n"
            "2. Бот створить заявку з унікальним номером.\n"
            "3. Перекажіть за реквізитами та надішліть чек.\n"
            "4. Адміністратор видасть GRAM вручну.\n\n"
            f"Введіть кількість GRAM (від {MIN_GRAM} до {MAX_GRAM}, крок 0.1):"
        )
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
    if lang == "ru":
        head = "⭐ <b>Отзывы</b>"
        empty = "Пока отзывов нет."
    else:
        head = "⭐ <b>Відгуки</b>"
        empty = "Відгуків поки немає."
    text = f"{head}\n\n{empty}" if not rows else (
        f"{head}\n\n" + "\n\n".join(f"• {r['text']}" for r in rows)
    )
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
        T(uid,
          "🌐 <b>Язык и валюта</b>\n\nВыберите язык и валюту отображения:",
          "🌐 <b>Мова та валюта</b>\n\nОберіть мову та валюту відображення:"),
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
    welcome_key = "text_welcome_ru" if lang == "ru" else "text_welcome_ua"
    welcome = get_setting(welcome_key, DEFAULT_SETTINGS[welcome_key])
    await c.message.edit_text(welcome, reply_markup=main_menu_ikb(uid))
    await c.answer()


@client_dp.callback_query(F.data == "buy_confirm")
async def cb_buy_confirm(c: CallbackQuery):
    uid = c.from_user.id
    data = pending_buy.pop(uid, None)
    if not data or "gram" not in data:
        await c.answer("Заявка устарела.", show_alert=True)
        return
    if data.get("mode") == "rate":
        await c.message.edit_text(
            T(uid, "🏠 <b>Главное меню</b>", "🏠 <b>Головне меню</b>"),
            reply_markup=main_menu_ikb(uid),
        )
        await c.answer()
        return

    number = create_request(
        uid, c.from_user.username or "",
        data.get("mode", "buy"),
        data["gram"], data["amount"], data["currency"],
    )
    lang = user_lang(uid)
    cur = data["currency"]
    req_key = "requisites_ua" if lang == "ua" else "requisites_ru"
    reqs = get_setting(req_key, DEFAULT_SETTINGS[req_key])

    if lang == "ru":
        text = (
            "✅ <b>Заявка создана</b>\n\n"
            f"Номер: <code>{number}</code>\n"
            f"Количество GRAM: <b>{data['gram']}</b>\n"
            f"К оплате: <b>{data['amount']:.2f} RUB</b>\n\n"
            f"💳 <b>Реквизиты для оплаты</b>\n{reqs}\n\n"
            "⚠️ В комментарии к переводу обязательно укажите номер заявки:\n"
            f"<code>{number}</code>\n\n"
            "После перевода нажмите «📎 Прикрепить чек» и отправьте фото или файл."
        )
    else:
        text = (
            "✅ <b>Заявку створено</b>\n\n"
            f"Номер: <code>{number}</code>\n"
            f"Кількість GRAM: <b>{data['gram']}</b>\n"
            f"До сплати: <b>{data['amount']:.2f} UAH</b>\n\n"
            f"💳 <b>Реквізити для оплати</b>\n{reqs}\n\n"
            "⚠️ У коментарі до переказу обов'язково вкажіть номер заявки:\n"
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

    lang = user_lang(uid)
    cur = user_currency(uid)
    val, err = parse_gram(text)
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

    state = pending_buy.get(uid)
    mode = state.get("mode", "buy") if state else "buy"
    rate = get_rate(cur)
    amount = round(val * rate, 2)
    pending_buy[uid] = {"gram": val, "amount": amount, "currency": cur, "mode": mode}

    if mode == "rate":
        if lang == "ru":
            out = (
                "💱 <b>Результат расчёта</b>\n\n"
                f"Количество: <b>{val} GRAM</b>\n"
                f"Курс: 1 GRAM = {rate:.2f} RUB\n"
                f"Стоимость: <b>{amount:.2f} RUB</b>\n\n"
                "Чтобы купить — выберите «💎 Купить GRAM» в меню."
            )
        else:
            out = (
                "💱 <b>Результат розрахунку</b>\n\n"
                f"Кількість: <b>{val} GRAM</b>\n"
                f"Курс: 1 GRAM = {rate:.2f} UAH\n"
                f"Вартість: <b>{amount:.2f} UAH</b>\n\n"
                "Щоб купити — оберіть «💎 Купити GRAM» у меню."
            )
        pending_buy.pop(uid, None)
        await m.answer(out, reply_markup=back_ikb(uid))
        return

    if lang == "ru":
        calc_text = (
            "💎 <b>Расчёт стоимости</b>\n\n"
            f"Количество: <b>{val} GRAM</b>\n"
            f"Курс: 1 GRAM = {rate:.2f} RUB\n"
            f"К оплате: <b>{amount:.2f} RUB</b>\n\n"
            "Подтвердить заявку?"
        )
    else:
        calc_text = (
            "💎 <b>Розрахунок вартості</b>\n\n"
            f"Кількість: <b>{val} GRAM</b>\n"
            f"Курс: 1 GRAM = {rate:.2f} UAH\n"
            f"До сплати: <b>{amount:.2f} UAH</b>\n\n"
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

admin_state = {}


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
        [InlineKeyboardButton(text="📊 Статистика", callback_data="a_stats")],
        [InlineKeyboardButton(text="💱 Курс RUB", callback_data="a_rate_rub"),
         InlineKeyboardButton(text="💱 Курс UAH", callback_data="a_rate_uah")],
        [InlineKeyboardButton(text="💳 Реквизиты", callback_data="a_reqs")],
        [InlineKeyboardButton(text="📝 Тексты бота", callback_data="a_texts")],
        [InlineKeyboardButton(text="⭐ Отзывы", callback_data="a_reviews")],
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
        f"📈 Курс: {r['rate']:.2f} {r['currency']}\n"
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
                c.from_user.id, r["receipt_file_id"],
                caption=f"Чек по заявке {r['number']}",
            )
        except Exception:
            try:
                await admin_bot.send_document(
                    c.from_user.id, r["receipt_file_id"],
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
    try:
        await c.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await c.answer("Подтверждено")
    lang = user_lang(r["user_id"])
    cur = r["currency"]
    if lang == "ru":
        msg = (
            "✅ <b>Оплата подтверждена</b>\n\n"
            f"Заявка: <code>{number}</code>\n"
            f"Количество GRAM: <b>{r['gram']}</b>\n"
            f"Сумма: <b>{r['amount']:.2f} {cur}</b>\n\n"
            "GRAM будут выданы вручную администратором в ближайшее время."
        )
    else:
        msg = (
            "✅ <b>Оплату підтверджено</b>\n\n"
            f"Заявка: <code>{number}</code>\n"
            f"Кількість GRAM: <b>{r['gram']}</b>\n"
            f"Сума: <b>{r['amount']:.2f} {cur}</b>\n\n"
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
    try:
        await c.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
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


@admin_dp.callback_query(F.data == "a_rate_rub")
@admin_only
async def admin_rate_rub(c: CallbackQuery):
    admin_state[c.from_user.id] = "rate_rub"
    await c.message.edit_text(
        f"💱 Текущий курс: 1 GRAM = <b>{get_rate('RUB'):.2f} RUB</b>\n\n"
        "Введите новый курс (положительное число, например 90 или 87.5):",
        reply_markup=admin_back_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data == "a_rate_uah")
@admin_only
async def admin_rate_uah(c: CallbackQuery):
    admin_state[c.from_user.id] = "rate_uah"
    await c.message.edit_text(
        f"💱 Текущий курс: 1 GRAM = <b>{get_rate('UAH'):.2f} UAH</b>\n\n"
        "Введите новый курс (положительное число, например 45 или 47.5):",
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
    key = c.data[2:]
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
    await m.answer(
        f"✅ Пользователь <code>{new_id}</code> добавлен в администраторы.",
        reply_markup=admin_menu_ikb(),
    )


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
        await m.answer(
            f"✅ Администратор <code>{target}</code> удалён.",
            reply_markup=admin_menu_ikb(),
        )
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

    if state in ("rate_rub", "rate_uah"):
        try:
            v = float(text.replace(",", "."))
            if v <= 0:
                raise ValueError
        except ValueError:
            await m.answer("Введите положительное число, например 85 или 87.5")
            return
        key = "rate_rub" if state == "rate_rub" else "rate_uah"
        cur = "RUB" if state == "rate_rub" else "UAH"
        set_setting(key, str(v))
        admin_state.pop(uid, None)
        await m.answer(
            f"✅ Курс обновлён: 1 GRAM = {v:.2f} {cur}",
            reply_markup=admin_menu_ikb(),
        )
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

    await m.answer(
        "Выберите раздел меню или отправьте /start.",
        reply_markup=admin_menu_ikb(),
    )


# ============================================================
# УВЕДОМЛЕНИЯ
# ============================================================

def admin_ids():
    with db() as conn:
        ids = [row["user_id"] for row in
               conn.execute("SELECT user_id FROM admins").fetchall()]
    if MAIN_ADMIN_ID and MAIN_ADMIN_ID not in ids:
        ids.append(MAIN_ADMIN_ID)
    return ids


async def notify_admin_new_request(number: str):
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
        f"📈 Курс: {r['rate']:.2f} {r['currency']}\n"
        f"🕓 Создана: {r['created_at']}"
    )
    for adm in admin_ids():
        try:
            await admin_bot.send_message(
                adm, text, reply_markup=req_action_ikb(number)
            )
        except Exception as e:
            log.warning("Не удалось уведомить админа %s: %s", adm, e)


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
        text += f"\n💬 Комментарий: {caption}"
    for adm in admin_ids():
        try:
            try:
                await admin_bot.send_photo(
                    adm, file_id, caption=text,
                    reply_markup=req_action_ikb(number),
                )
            except Exception:
                await admin_bot.send_document(
                    adm, file_id, caption=text,
                    reply_markup=req_action_ikb(number),
                )
        except Exception as e:
            log.warning("Не удалось отправить чек админу %s: %s", adm, e)


# ============================================================
# ЗАПУСК
# ============================================================

async def main():
    if not CLIENT_BOT_TOKEN or not ADMIN_BOT_TOKEN or not MAIN_ADMIN_ID:
        raise SystemExit(
            "Заполните переменные CLIENT_BOT_TOKEN, ADMIN_BOT_TOKEN и ADMIN_ID "
            "в настройках Railway → Variables."
        )
    init_db()
    log.info("База данных инициализирована. Запуск ботов...")
    await asyncio.gather(
        client_dp.start_polling(client_bot),
        admin_dp.start_polling(admin_bot),
    )


if __name__ == "__main__":
    asyncio.run(main())
