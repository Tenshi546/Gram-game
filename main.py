# ============================================================
# GRAMM — ЕДИНЫЙ ФАЙЛ. ЧАСТЬ 1 ИЗ 2.
# Вставь Часть 2 СРАЗУ СНИЗУ под этой строкой.
# ============================================================

import asyncio
import logging
import sqlite3
import os
from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardRemove,
)
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

CLIENT_BOT_TOKEN = os.getenv("CLIENT_BOT_TOKEN", "")
ADMIN_BOT_TOKEN  = os.getenv("ADMIN_BOT_TOKEN", "")
MAIN_ADMIN_ID    = int(os.getenv("ADMIN_ID", "0"))

DB_PATH = "gramm.db"
MIN_GRAM = 0.5
MAX_GRAM = 250.0
EXPIRY_MINUTES = 30

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("gramm")

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def now_iso():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def now_dt():
    return datetime.now()

DEFAULT_SETTINGS = {
    "rate_rub": "85",
    "rate_uah": "45",
    "requisites_ru": "💳 Карта: 0000 0000 0000 0000\n👤 Получатель: Имя\n📝 Комментарий: номер заявки",
    "requisites_ua": "💳 Картка: 0000 0000 0000 0000\n👤 Отримувач: Ім'я\n📝 Коментар: номер заявки",
    "channel": "",
    "support": "",
    "text_welcome_ru": "✨ <b>Добро пожаловать в GRAMM</b> ✨\n\nПремиальный сервис покупки и сопровождения GRAM.\nВыберите действие в меню ниже 👇",
    "text_welcome_ua": "✨ <b>Ласкаво просимо до GRAMM</b> ✨\n\nПреміальний сервіс купівлі та супроводу GRAM.\nОберіть дію в меню нижче 👇",
    "text_about_ru": "📖 <b>Как это работает</b>\n\n1. Нажмите «💎 Купить GRAM».\n2. Введите количество GRAM (шаг 0.1, от 0.5 до 250).\n3. Подтвердите заявку.\n4. Переведите по реквизитам и отправьте чек.\n5. Админ подтвердит оплату и выдаст GRAM.\n\n⚠️ Заявка автоматически отменяется через 30 минут.",
    "text_about_ua": "📖 <b>Як це працює</b>\n\n1. Натисніть «💎 Купити GRAM».\n2. Введіть кількість GRAM (крок 0.1, від 0.5 до 250).\n3. Підтвердіть заявку.\n4. Перекажіть за реквізитами та надішліть чек.\n5. Адмін підтвердить оплату та видасть GRAM.\n\n⚠️ Заявка автоматично скасовується через 30 хвилин.",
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
            balance REAL DEFAULT 0,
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
            processed_by INTEGER,
            processed_at TEXT,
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
        CREATE TABLE IF NOT EXISTS admin_stats (
            admin_id INTEGER PRIMARY KEY,
            processed_count INTEGER DEFAULT 0,
            turnover_rub REAL DEFAULT 0,
            turnover_uah REAL DEFAULT 0
        );
        """)
        for table, col, typ in [
            ("users", "balance", "REAL DEFAULT 0"),
            ("requests", "processed_by", "INTEGER"),
            ("requests", "processed_at", "TEXT"),
        ]:
            try:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
            except sqlite3.OperationalError:
                pass
        for k, v in DEFAULT_SETTINGS.items():
            conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (k, v))
        if MAIN_ADMIN_ID:
            conn.execute("INSERT OR IGNORE INTO admins(user_id) VALUES(?)", (MAIN_ADMIN_ID,))
            conn.execute("INSERT OR IGNORE INTO admin_stats(admin_id) VALUES(?)", (MAIN_ADMIN_ID,))

def get_setting(key, default=""):
    with db() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default

def set_setting(key, value):
    with db() as conn:
        conn.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )

def get_rate(currency):
    key = "rate_uah" if currency == "UAH" else "rate_rub"
    default = "45" if currency == "UAH" else "85"
    try:
        v = float(get_setting(key, default))
        return v if v > 0 else float(default)
    except ValueError:
        return float(default)

def is_admin(uid):
    if uid == MAIN_ADMIN_ID:
        return True
    with db() as conn:
        return bool(conn.execute("SELECT 1 FROM admins WHERE user_id=?", (uid,)).fetchone())

def ensure_user(uid, username, first_name):
    with db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO users(user_id, username, first_name, registered_at) "
            "VALUES(?, ?, ?, ?)",
            (uid, username or "", first_name or "", now_iso()),
        )

def get_user(uid):
    with db() as conn:
        return conn.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()

def gen_number():
    return "G" + datetime.now().strftime("%y%m%d%H%M%S") + str(
        int(datetime.now().microsecond / 1000)
    ).zfill(3)

def active_request_of(uid):
    with db() as conn:
        return conn.execute(
            "SELECT * FROM requests WHERE user_id=? AND status IN ('new','checking') "
            "ORDER BY id DESC LIMIT 1",
            (uid,),
        ).fetchone()

def create_request(uid, username, rtype, gram, amount, currency):
    num = gen_number()
    with db() as conn:
        conn.execute(
            "INSERT INTO requests(number, user_id, username, type, gram, amount, "
            "currency, rate, status, created_at, updated_at) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (num, uid, username or "", rtype, gram, amount, currency,
             get_rate(currency), "new", now_iso(), now_iso()),
        )
    return num

def get_request(num):
    with db() as conn:
        return conn.execute("SELECT * FROM requests WHERE number=?", (num,)).fetchone()

def set_status(num, status, admin_id=None):
    with db() as conn:
        if admin_id:
            conn.execute(
                "UPDATE requests SET status=?, updated_at=?, processed_by=?, processed_at=? "
                "WHERE number=?",
                (status, now_iso(), admin_id, now_iso(), num),
            )
        else:
            conn.execute(
                "UPDATE requests SET status=?, updated_at=? WHERE number=?",
                (status, now_iso(), num),
            )

def parse_gram(text):
    try:
        v = float(text.replace(",", "."))
    except ValueError:
        return None, "format"
    if v < MIN_GRAM or v > MAX_GRAM:
        return None, "range"
    if abs(round(v, 1) - v) > 1e-6:
        return None, "step"
    return round(v, 1), "ok"

def user_currency(uid):
    u = get_user(uid)
    return u["currency"] if u and u["currency"] in ("RUB", "UAH") else "RUB"

def user_lang(uid):
    u = get_user(uid)
    return u["lang"] if u and u["lang"] in ("ru", "ua") else "ru"

# ---------- CLIENT BOT ----------
client_bot = Bot(
    token=CLIENT_BOT_TOKEN or "0:placeholder",
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
client_dp = Dispatcher()
pending_buy = {}
awaiting_receipt = {}

def T(uid, ru, ua):
    return ru if user_lang(uid) == "ru" else ua

def main_menu_ikb(uid):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=T(uid, "👤 Профиль", "👤 Профіль"), callback_data="m_profile"),
            InlineKeyboardButton(text=T(uid, "💎 Купить GRAM", "💎 Купити GRAM"), callback_data="m_buy"),
        ],
        [
            InlineKeyboardButton(text=T(uid, "📤 Заявка на вывод", "📤 Заявка на вивід"), callback_data="m_withdraw"),
            InlineKeyboardButton(text="💱 Курс GRAM", callback_data="m_rate"),
        ],
        [
            InlineKeyboardButton(text=T(uid, "⭐ Отзывы", "⭐ Відгуки"), callback_data="m_reviews"),
            InlineKeyboardButton(text=T(uid, "📢 Наш канал", "📢 Наш канал"), callback_data="m_channel"),
        ],
        [
            InlineKeyboardButton(text=T(uid, "🆘 Поддержка", "🆘 Підтримка"), callback_data="m_support"),
            InlineKeyboardButton(text=T(uid, "🌐 Язык и валюта", "🌐 Мова та валюта"), callback_data="m_lang"),
        ],
        [
            InlineKeyboardButton(text=T(uid, "📖 Как это работает", "📖 Як це працює"), callback_data="m_about"),
        ],
    ])

def back_ikb(uid):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=T(uid, "🏠 Главное меню", "🏠 Головне меню"), callback_data="m_menu")]
    ])

def confirm_ikb(uid):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=T(uid, "✅ Подтвердить заявку", "✅ Підтвердити заявку"), callback_data="buy_confirm")],
        [InlineKeyboardButton(text=T(uid, "❌ Отмена", "❌ Скасувати"), callback_data="m_menu")],
    ])

def receipt_ikb(uid, num):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=T(uid, "📎 Прикрепить чек", "📎 Прикріпити чек"), callback_data=f"receipt:{num}")],
        [InlineKeyboardButton(text=T(uid, "🏠 Главное меню", "🏠 Головне меню"), callback_data="m_menu")],
    ])

def lang_ikb(uid):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇷🇺 Русский / RUB", callback_data="lang:ru:RUB")],
        [InlineKeyboardButton(text="🇺🇦 Українська / UAH", callback_data="lang:ua:UAH")],
        [InlineKeyboardButton(text=T(uid, "🏠 Главное меню", "🏠 Головне меню"), callback_data="m_menu")],
    ])

@client_dp.message(CommandStart())
async def c_start(m: Message):
    ensure_user(m.from_user.id, m.from_user.username, m.from_user.first_name)
    uid = m.from_user.id
    key = "text_welcome_ru" if user_lang(uid) == "ru" else "text_welcome_ua"
    await m.answer(get_setting(key, DEFAULT_SETTINGS[key]), reply_markup=ReplyKeyboardRemove())
    await m.answer(T(uid, "🏠 <b>Главное меню</b>", "🏠 <b>Головне меню</b>"), reply_markup=main_menu_ikb(uid))

@client_dp.callback_query(F.data == "m_menu")
async def c_menu(c: CallbackQuery):
    pending_buy.pop(c.from_user.id, None)
    await c.message.edit_text(T(c.from_user.id, "🏠 <b>Главное меню</b>", "🏠 <b>Головне меню</b>"), reply_markup=main_menu_ikb(c.from_user.id))
    await c.answer()

@client_dp.callback_query(F.data == "m_about")
async def c_about(c: CallbackQuery):
    uid = c.from_user.id
    key = "text_about_ru" if user_lang(uid) == "ru" else "text_about_ua"
    await c.message.edit_text(get_setting(key, DEFAULT_SETTINGS[key]), reply_markup=back_ikb(uid))
    await c.answer()

@client_dp.callback_query(F.data == "m_profile")
async def c_profile(c: CallbackQuery):
    uid = c.from_user.id
    u = get_user(uid)
    with db() as conn:
        cnt = conn.execute("SELECT COUNT(*) c FROM requests WHERE user_id=?", (uid,)).fetchone()["c"]
    lang = user_lang(uid)
    bal = u["balance"] if u else 0
    if lang == "ru":
        text = (
            f"👤 <b>Профиль</b>\n\n"
            f"Имя: <b>{c.from_user.full_name}</b>\n"
            f"Username: @{c.from_user.username or '—'}\n"
            f"ID: <code>{uid}</code>\n"
            f"Дата регистрации: {u['registered_at'] if u else '—'}\n"
            f"Заявок: <b>{cnt}</b>\n"
            f"💎 Баланс GRAM: <b>{bal:.2f}</b>\n"
            f"Язык: 🇷🇺 Русский\nВалюта: 🇷🇺 RUB"
        )
    else:
        text = (
            f"👤 <b>Профіль</b>\n\n"
            f"Ім'я: <b>{c.from_user.full_name}</b>\n"
            f"Username: @{c.from_user.username or '—'}\n"
            f"ID: <code>{uid}</code>\n"
            f"Дата реєстрації: {u['registered_at'] if u else '—'}\n"
            f"Заявок: <b>{cnt}</b>\n"
            f"💎 Баланс GRAM: <b>{bal:.2f}</b>\n"
            f"Мова: 🇺🇦 Українська\nВалюта: 🇺🇦 UAH"
        )
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()

@client_dp.callback_query(F.data == "m_rate")
async def c_rate(c: CallbackQuery):
    uid = c.from_user.id
    cur = user_currency(uid)
    rate = get_rate(cur)
    pending_buy[uid] = {"mode": "rate"}
    if user_lang(uid) == "ru":
        text = (
            f"💱 <b>Текущий курс</b>\n\n"
            f"1 GRAM = <b>{rate:.2f} RUB</b>\n\n"
            f"Минимум: {MIN_GRAM} GRAM\nМаксимум: {MAX_GRAM} GRAM\nШаг: 0.1 GRAM\n\n"
            "Введите количество GRAM для расчёта:"
        )
    else:
        text = (
            f"💱 <b>Поточний курс</b>\n\n"
            f"1 GRAM = <b>{rate:.2f} UAH</b>\n\n"
            f"Мінімум: {MIN_GRAM} GRAM\nМаксимум: {MAX_GRAM} GRAM\nКрок: 0.1 GRAM\n\n"
            "Введіть кількість GRAM для розрахунку:"
        )
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()

@client_dp.callback_query(F.data == "m_buy")
async def c_buy(c: CallbackQuery):
    uid = c.from_user.id
    act = active_request_of(uid)
    if act:
        await c.message.edit_text(
            T(uid,
              f"⚠️ У вас уже есть активная заявка <code>{act['number']}</code>.\n"
              "Дождитесь её завершения или отмены (30 мин).",
              f"⚠️ У вас вже є активна заявка <code>{act['number']}</code>.\n"
              "Дочекайтеся її завершення або скасування (30 хв)."),
            reply_markup=back_ikb(uid),
        )
        await c.answer()
        return
    pending_buy[uid] = {"mode": "buy"}
    if user_lang(uid) == "ru":
        text = (
            f"💎 <b>Покупка GRAM</b>\n\n"
            f"Введите количество GRAM (от {MIN_GRAM} до {MAX_GRAM}, шаг 0.1).\n\n"
            "Примеры: <code>0.5</code>, <code>0.6</code>, <code>1.2</code>, <code>2.8</code>, <code>10.5</code>."
        )
    else:
        text = (
            f"💎 <b>Купівля GRAM</b>\n\n"
            f"Введіть кількість GRAM (від {MIN_GRAM} до {MAX_GRAM}, крок 0.1).\n\n"
            "Приклади: <code>0.5</code>, <code>0.6</code>, <code>1.2</code>, <code>2.8</code>, <code>10.5</code>."
        )
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()

@client_dp.callback_query(F.data == "m_withdraw")
async def c_withdraw(c: CallbackQuery):
    uid = c.from_user.id
    act = active_request_of(uid)
    if act:
        await c.message.edit_text(
            T(uid,
              f"⚠️ У вас уже есть активная заявка <code>{act['number']}</code>.",
              f"⚠️ У вас вже є активна заявка <code>{act['number']}</code>."),
            reply_markup=back_ikb(uid),
        )
        await c.answer()
        return
    pending_buy[uid] = {"mode": "withdraw"}
    if user_lang(uid) == "ru":
        text = f"📤 <b>Заявка на вывод</b>\n\nВведите количество GRAM (от {MIN_GRAM} до {MAX_GRAM}, шаг 0.1):"
    else:
        text = f"📤 <b>Заявка на вивід</b>\n\nВведіть кількість GRAM (від {MIN_GRAM} до {MAX_GRAM}, крок 0.1):"
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()

@client_dp.callback_query(F.data == "m_reviews")
async def c_reviews(c: CallbackQuery):
    uid = c.from_user.id
    with db() as conn:
        rows = conn.execute("SELECT text FROM reviews ORDER BY id DESC LIMIT 20").fetchall()
    head = "⭐ <b>Отзывы</b>" if user_lang(uid) == "ru" else "⭐ <b>Відгуки</b>"
    empty = "Пока отзывов нет." if user_lang(uid) == "ru" else "Відгуків поки немає."
    text = f"{head}\n\n{empty}" if not rows else f"{head}\n\n" + "\n\n".join(f"• {r['text']}" for r in rows)
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()

@client_dp.callback_query(F.data == "m_channel")
async def c_channel(c: CallbackQuery):
    uid = c.from_user.id
    ch = get_setting("channel", "")
    text = f"📢 {ch}" if ch else ("Канал ещё не указан." if user_lang(uid) == "ru" else "Канал ще не вказаний.")
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()

@client_dp.callback_query(F.data == "m_support")
async def c_support(c: CallbackQuery):
    uid = c.from_user.id
    sup = get_setting("support", "")
    text = f"🆘 {sup}" if sup else ("Поддержка ещё не указана." if user_lang(uid) == "ru" else "Підтримка ще не вказана.")
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()

@client_dp.callback_query(F.data == "m_lang")
async def c_lang(c: CallbackQuery):
    uid = c.from_user.id
    await c.message.edit_text(T(uid, "🌐 <b>Язык и валюта</b>", "🌐 <b>Мова та валюта</b>"), reply_markup=lang_ikb(uid))
    await c.answer()

@client_dp.callback_query(F.data.startswith("lang:"))
async def c_lang_set(c: CallbackQuery):
    _, lang, cur = c.data.split(":")
    uid = c.from_user.id
    with db() as conn:
        conn.execute("UPDATE users SET lang=?, currency=? WHERE user_id=?", (lang, cur, uid))
    pending_buy.pop(uid, None)
    key = "text_welcome_ru" if lang == "ru" else "text_welcome_ua"
    await c.message.edit_text(get_setting(key, DEFAULT_SETTINGS[key]), reply_markup=main_menu_ikb(uid))
    await c.answer()

@client_dp.callback_query(F.data == "buy_confirm")
async def c_buy_confirm(c: CallbackQuery):
    uid = c.from_user.id
    data = pending_buy.pop(uid, None)
    if not data or "gram" not in data:
        await c.answer("Заявка устарела.", show_alert=True)
        return
    if data.get("mode") == "rate":
        await c.message.edit_text(T(uid, "🏠 <b>Главное меню</b>", "🏠 <b>Головне меню</b>"), reply_markup=main_menu_ikb(uid))
        await c.answer()
        return
    act = active_request_of(uid)
    if act:
        await c.answer("У вас уже есть активная заявка", show_alert=True)
        return
    num = create_request(
        uid, c.from_user.username or "",
        data.get("mode", "buy"),
        data["gram"], data["amount"], data["currency"],
    )
    lang = user_lang(uid)
    reqs = get_setting("requisites_ua" if lang == "ua" else "requisites_ru", "")
    if lang == "ru":
        text = (
            f"✅ <b>Заявка создана</b>\n\n"
            f"Номер: <code>{num}</code>\n"
            f"Количество GRAM: <b>{data['gram']}</b>\n"
            f"К оплате: <b>{data['amount']:.2f} RUB</b>\n\n"
            f"💳 <b>Реквизиты для оплаты</b>\n{reqs}\n\n"
            f"⚠️ В комментарии к переводу обязательно укажите номер заявки:\n<code>{num}</code>\n\n"
            "⏱ Заявка будет автоматически отменена через 30 минут, если оплата не поступит.\n"
            "После перевода нажмите «📎 Прикрепить чек»."
        )
    else:
        text = (
            f"✅ <b>Заявку створено</b>\n\n"
            f"Номер: <code>{num}</code>\n"
            f"Кількість GRAM: <b>{data['gram']}</b>\n"
            f"До сплати: <b>{data['amount']:.2f} UAH</b>\n\n"
            f"💳 <b>Реквізити для оплати</b>\n{reqs}\n\n"
            f"⚠️ У коментарі до переказу обов'язково вкажіть номер заявки:\n<code>{num}</code>\n\n"
            "⏱ Заявка автоматично скасується через 30 хвилин, якщо оплата не надійде.\n"
            "Після переказу натисніть «📎 Прикріпити чек»."
        )
    await c.message.edit_text(text, reply_markup=receipt_ikb(uid, num))
    await notify_new_request(num)
    await c.answer()

@client_dp.callback_query(F.data.startswith("receipt:"))
async def c_receipt(c: CallbackQuery):
    uid = c.from_user.id
    num = c.data.split(":", 1)[1]
    awaiting_receipt[uid] = num
    await c.message.answer(T(uid, "📎 Отправьте фото или файл чека одним сообщением.", "📎 Надішліть фото або файл чека одним повідомленням."))
    await c.answer()

@client_dp.message(F.photo | F.document)
async def c_receipt_file(m: Message):
    uid = m.from_user.id
    num = awaiting_receipt.pop(uid, None)
    if not num:
        return
    r = get_request(num)
    if not r or r["status"] not in ("new", "checking"):
        await m.answer("Заявка уже неактуальна.")
        return
    file_id = m.photo[-1].file_id if m.photo else m.document.file_id
    cap = m.caption or ""
    with db() as conn:
        conn.execute(
            "UPDATE requests SET receipt_file_id=?, receipt_caption=?, status='checking', updated_at=? WHERE number=?",
            (file_id, cap, now_iso(), num),
        )
    await m.answer(T(uid, "✅ Чек получен и передан администратору на проверку.", "✅ Чек отримано та передано адміністратору на перевірку."), reply_markup=back_ikb(uid))
    await notify_receipt(num, file_id, cap)

@client_dp.message()
async def c_text(m: Message):
    uid = m.from_user.id
    text = (m.text or "").strip()
    if text.startswith("/"):
        return
    lang = user_lang(uid)
    cur = user_currency(uid)
    val, err = parse_gram(text)
    if val is None:
        if err == "step":
            msg = (
                "⚠️ Введите сумму, кратную 0.1.\n\n"
                "Примеры: <code>0.5</code>, <code>1</code>, <code>1.2</code>, <code>1.5</code>, <code>2.8</code>, <code>10.5</code>."
                if lang == "ru"
                else "⚠️ Введіть суму, кратну 0.1.\n\n"
                     "Приклади: <code>0.5</code>, <code>1</code>, <code>1.2</code>, <code>1.5</code>, <code>2.8</code>, <code>10.5</code>."
            )
        elif err == "range":
            msg = (
                f"⚠️ Допустимый диапазон: от {MIN_GRAM} до {MAX_GRAM} GRAM."
                if lang == "ru"
                else f"⚠️ Допустимий діапазон: від {MIN_GRAM} до {MAX_GRAM} GRAM."
            )
        else:
            msg = (
                "⚠️ Введите число GRAM.\n\nПримеры: <code>0.5</code>, <code>1.2</code>, <code>2.8</code>."
                if lang == "ru"
                else "⚠️ Введіть число GRAM.\n\nПриклади: <code>0.5</code>, <code>1.2</code>, <code>2.8</code>."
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
                f"💱 <b>Результат расчёта</b>\n\n"
                f"Количество: <b>{val} GRAM</b>\n"
                f"Курс: 1 GRAM = {rate:.2f} RUB\n"
                f"Стоимость: <b>{amount:.2f} RUB</b>"
            )
        else:
            out = (
                f"💱 <b>Результат розрахунку</b>\n\n"
                f"Кількість: <b>{val} GRAM</b>\n"
                f"Курс: 1 GRAM = {rate:.2f} UAH\n"
                f"Вартість: <b>{amount:.2f} UAH</b>"
            )
        pending_buy.pop(uid, None)
        await m.answer(out, reply_markup=back_ikb(uid))
        return
    if lang == "ru":
        txt = (
            f"💎 <b>Расчёт стоимости</b>\n\n"
            f"Количество: <b>{val} GRAM</b>\n"
            f"Курс: 1 GRAM = {rate:.2f} RUB\n"
            f"К оплате: <b>{amount:.2f} RUB</b>\n\n"
            "Подтвердить заявку?"
        )
    else:
        txt = (
            f"💎 <b>Розрахунок вартості</b>\n\n"
            f"Кількість: <b>{val} GRAM</b>\n"
            f"Курс: 1 GRAM = {rate:.2f} UAH\n"
            f"До сплати: <b>{amount:.2f} UAH</b>\n\n"
            "Підтвердити заявку?"
        )
    await m.answer(txt, reply_markup=confirm_ikb(uid))

# === КОНЕЦ ЧАСТИ 1 ===# ============================================================
# GRAMM — ЕДИНЫЙ ФАЙЛ. ЧАСТЬ 2 ИЗ 2.
# Вставь СРАЗУ СНИЗУ под "# === КОНЕЦ ЧАСТИ 1 ===".
# ============================================================

# ---------- ADMIN BOT ----------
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


def admin_menu_ikb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📥 Активные заявки", callback_data="a_active")],
        [InlineKeyboardButton(text="🕓 История заявок", callback_data="a_history")],
        [
            InlineKeyboardButton(text="👤 Профиль", callback_data="a_profile"),
            InlineKeyboardButton(text="📊 Статистика", callback_data="a_stats"),
        ],
        [InlineKeyboardButton(text="💎 Выдать GRAM", callback_data="a_give_gram")],
        [
            InlineKeyboardButton(text="💱 Курс RUB", callback_data="a_rate_rub"),
            InlineKeyboardButton(text="💱 Курс UAH", callback_data="a_rate_uah"),
        ],
        [
            InlineKeyboardButton(text="💳 Реквизиты", callback_data="a_reqs"),
            InlineKeyboardButton(text="📝 Тексты", callback_data="a_texts"),
        ],
        [
            InlineKeyboardButton(text="⭐ Отзывы", callback_data="a_reviews"),
            InlineKeyboardButton(text="👮 Администраторы", callback_data="a_admins"),
        ],
        [
            InlineKeyboardButton(text="📢 Канал", callback_data="a_channel"),
            InlineKeyboardButton(text="🆘 Поддержка", callback_data="a_support"),
        ],
    ])


def admin_back_ikb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 В меню", callback_data="a_menu")]
    ])


def req_action_ikb(num):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"req_ok:{num}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"req_no:{num}"),
        ],
        [InlineKeyboardButton(text="📋 Подробнее", callback_data=f"req_info:{num}")],
    ])


def req_view_ikb(num, active=True):
    if active:
        return InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"req_ok:{num}"),
                InlineKeyboardButton(text="❌ Отклонить", callback_data=f"req_no:{num}"),
            ],
            [InlineKeyboardButton(text="🏠 В меню", callback_data="a_menu")],
        ])
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 В меню", callback_data="a_menu")]
    ])


@admin_dp.message(CommandStart())
@admin_only
async def a_start(m: Message):
    await m.answer(
        "👋 <b>GRAMM — панель администратора</b>\n\n"
        "Здесь вы управляете заявками, курсами, реквизитами и пользователями.\n"
        "Выберите раздел:",
        reply_markup=ReplyKeyboardRemove(),
    )
    await m.answer("🏠 <b>Главное меню</b>", reply_markup=admin_menu_ikb())


@admin_dp.callback_query(F.data == "a_menu")
@admin_only
async def a_menu(c: CallbackQuery):
    admin_state.pop(c.from_user.id, None)
    await c.message.edit_text("🏠 <b>Главное меню</b>", reply_markup=admin_menu_ikb())
    await c.answer()


@admin_dp.callback_query(F.data == "a_active")
@admin_only
async def a_active(c: CallbackQuery):
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM requests WHERE status IN ('new','checking') ORDER BY id DESC LIMIT 20"
        ).fetchall()
    if not rows:
        await c.message.edit_text("Активных заявок нет.", reply_markup=admin_back_ikb())
        await c.answer()
        return
    lines = ["📥 <b>Активные заявки</b>\n"]
    for r in rows:
        lines.append(
            f"<code>{r['number']}</code> — @{r['username'] or '—'} — "
            f"{r['gram']} GRAM — {r['amount']:.2f} {r['currency']} — <b>{r['status']}</b>"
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


@admin_dp.callback_query(F.data == "a_history")
@admin_only
async def a_history(c: CallbackQuery):
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM requests WHERE status IN ('confirmed','rejected','expired') "
            "ORDER BY id DESC LIMIT 20"
        ).fetchall()
    if not rows:
        await c.message.edit_text("История пуста.", reply_markup=admin_back_ikb())
        await c.answer()
        return
    lines = ["🕓 <b>История заявок</b>\n"]
    for r in rows:
        lines.append(
            f"<code>{r['number']}</code> — {r['gram']} GRAM — "
            f"{r['amount']:.2f} {r['currency']} — <b>{r['status']}</b>"
        )
    await c.message.edit_text("\n".join(lines), reply_markup=admin_back_ikb())
    await c.answer()


@admin_dp.callback_query(F.data.startswith("req_info:"))
@admin_only
async def a_req_info(c: CallbackQuery):
    num = c.data.split(":", 1)[1]
    r = get_request(num)
    if not r:
        await c.answer("Заявка не найдена", show_alert=True)
        return
    text = (
        f"📋 <b>Заявка {r['number']}</b>\n\n"
        f"👤 @{r['username'] or '—'}\n🆔 <code>{r['user_id']}</code>\n"
        f"🧾 Тип: {r['type']}\n💎 GRAM: <b>{r['gram']}</b>\n"
        f"💰 Сумма: <b>{r['amount']:.2f} {r['currency']}</b>\n"
        f"📈 Курс: {r['rate']:.2f} {r['currency']}\n"
        f"📌 Статус: <b>{r['status']}</b>\n"
        f"🕓 Создана: {r['created_at']}\n🔄 Обновлена: {r['updated_at']}\n"
    )
    if r["processed_by"]:
        text += f"👮 Обработал: <code>{r['processed_by']}</code> в {r['processed_at']}\n"
    if r["receipt_file_id"]:
        text += "\n📎 Чек прикреплён (см. след. сообщение)."
    else:
        text += "\n📎 Чек не прикреплён."
    active = r["status"] in ("new", "checking")
    await c.message.edit_text(text, reply_markup=req_view_ikb(num, active))
    if r["receipt_file_id"]:
        try:
            await admin_bot.send_photo(
                c.from_user.id, r["receipt_file_id"], caption=f"Чек по заявке {num}"
            )
        except Exception:
            try:
                await admin_bot.send_document(
                    c.from_user.id, r["receipt_file_id"], caption=f"Чек по заявке {num}"
                )
            except Exception as e:
                log.warning("Чек не отправлен: %s", e)
    await c.answer()


@admin_dp.callback_query(F.data.startswith("req_ok:"))
@admin_only
async def a_req_ok(c: CallbackQuery):
    num = c.data.split(":", 1)[1]
    r = get_request(num)
    if not r:
        await c.answer("Заявка не найдена", show_alert=True)
        return
    if r["status"] in ("confirmed", "rejected", "expired"):
        await c.answer("Заявка уже обработана", show_alert=True)
        return
    set_status(num, "confirmed", admin_id=c.from_user.id)
    with db() as conn:
        conn.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id=?",
            (r["gram"], r["user_id"]),
        )
        st = conn.execute(
            "SELECT * FROM admin_stats WHERE admin_id=?", (c.from_user.id,)
        ).fetchone()
        add_rub = r["amount"] if r["currency"] == "RUB" else 0
        add_uah = r["amount"] if r["currency"] == "UAH" else 0
        if st:
            conn.execute(
                "UPDATE admin_stats SET processed_count=processed_count+1, "
                "turnover_rub=turnover_rub+?, turnover_uah=turnover_uah+? WHERE admin_id=?",
                (add_rub, add_uah, c.from_user.id),
            )
        else:
            conn.execute(
                "INSERT INTO admin_stats(admin_id, processed_count, turnover_rub, turnover_uah) "
                "VALUES(?, 1, ?, ?)",
                (c.from_user.id, add_rub, add_uah),
            )
    try:
        await c.message.edit_reply_markup(reply_markup=req_view_ikb(num, False))
    except Exception:
        pass
    await c.answer("Подтверждено")
    lang = user_lang(r["user_id"])
    cur = r["currency"]
    if lang == "ru":
        msg = (
            f"✅ <b>Оплата подтверждена</b>\n\n"
            f"Заявка: <code>{num}</code>\n"
            f"Количество GRAM: <b>{r['gram']}</b>\n"
            f"Сумма: <b>{r['amount']:.2f} {cur}</b>\n\n"
            "GRAM зачислены на ваш баланс."
        )
    else:
        msg = (
            f"✅ <b>Оплату підтверджено</b>\n\n"
            f"Заявка: <code>{num}</code>\n"
            f"Кількість GRAM: <b>{r['gram']}</b>\n"
            f"Сума: <b>{r['amount']:.2f} {cur}</b>\n\n"
            "GRAM зараховані на ваш баланс."
        )
    try:
        await client_bot.send_message(r["user_id"], msg)
    except Exception as e:
        log.warning("Клиент не уведомлён: %s", e)


@admin_dp.callback_query(F.data.startswith("req_no:"))
@admin_only
async def a_req_no(c: CallbackQuery):
    num = c.data.split(":", 1)[1]
    r = get_request(num)
    if not r:
        await c.answer("Заявка не найдена", show_alert=True)
        return
    if r["status"] in ("confirmed", "rejected", "expired"):
        await c.answer("Заявка уже обработана", show_alert=True)
        return
    set_status(num, "rejected", admin_id=c.from_user.id)
    try:
        await c.message.edit_reply_markup(reply_markup=req_view_ikb(num, False))
    except Exception:
        pass
    await c.answer("Отклонено")
    lang = user_lang(r["user_id"])
    if lang == "ru":
        msg = (
            f"❌ <b>Заявка отклонена</b>\n\n"
            f"Заявка: <code>{num}</code>\n"
            "По вопросам обратитесь в поддержку."
        )
    else:
        msg = (
            f"❌ <b>Заявку відхилено</b>\n\n"
            f"Заявка: <code>{num}</code>\n"
            "З питань зверніться до підтримки."
        )
    try:
        await client_bot.send_message(r["user_id"], msg)
    except Exception as e:
        log.warning("Клиент не уведомлён: %s", e)


@admin_dp.callback_query(F.data == "a_profile")
@admin_only
async def a_profile(c: CallbackQuery):
    uid = c.from_user.id
    with db() as conn:
        st = conn.execute(
            "SELECT * FROM admin_stats WHERE admin_id=?", (uid,)
        ).fetchone()
    cnt = st["processed_count"] if st else 0
    tr_rub = st["turnover_rub"] if st else 0
    tr_uah = st["turnover_uah"] if st else 0
    role = "👑 Главный администратор" if uid == MAIN_ADMIN_ID else "👤 Администратор"
    text = (
        f"👤 <b>Профиль администратора</b>\n\n"
        f"🆔 <code>{uid}</code>\n👑 Роль: {role}\n\n"
        f"📦 Обработано заявок: <b>{cnt}</b>\n"
        f"💰 Оборот RUB: <b>{tr_rub:.2f} RUB</b>\n"
        f"💰 Оборот UAH: <b>{tr_uah:.2f} UAH</b>"
    )
    await c.message.edit_text(text, reply_markup=admin_back_ikb())
    await c.answer()


@admin_dp.callback_query(F.data == "a_stats")
@admin_only
async def a_stats(c: CallbackQuery):
    with db() as conn:
        tu = conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
        tr = conn.execute("SELECT COUNT(*) c FROM requests").fetchone()["c"]
        ac = conn.execute(
            "SELECT COUNT(*) c FROM requests WHERE status IN ('new','checking')"
        ).fetchone()["c"]
        cf = conn.execute(
            "SELECT COUNT(*) c FROM requests WHERE status='confirmed'"
        ).fetchone()["c"]
        rj = conn.execute(
            "SELECT COUNT(*) c FROM requests WHERE status='rejected'"
        ).fetchone()["c"]
        ex = conn.execute(
            "SELECT COUNT(*) c FROM requests WHERE status='expired'"
        ).fetchone()["c"]
        today = datetime.now().strftime("%Y-%m-%d")
        td = conn.execute(
            "SELECT COUNT(*) c FROM requests WHERE substr(created_at,1,10)=?",
            (today,),
        ).fetchone()["c"]
    text = (
        f"📊 <b>Статистика</b>\n\n"
        f"👥 Пользователей: <b>{tu}</b>\n"
        f"📦 Всего заявок: <b>{tr}</b>\n"
        f"📥 Активных: <b>{ac}</b>\n"
        f"✅ Подтверждено: <b>{cf}</b>\n"
        f"❌ Отклонено: <b>{rj}</b>\n"
        f"⏱ Автоотменено: <b>{ex}</b>\n"
        f"📅 За сегодня: <b>{td}</b>"
    )
    await c.message.edit_text(text, reply_markup=admin_back_ikb())
    await c.answer()


@admin_dp.callback_query(F.data == "a_give_gram")
@admin_only
async def a_give_gram(c: CallbackQuery):
    admin_state[c.from_user.id] = "give_gram_uid"
    await c.message.edit_text(
        "💎 <b>Ручная выдача GRAM</b>\n\nВведите Telegram ID клиента (только цифры):",
        reply_markup=admin_back_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data.startswith("give_confirm:"))
@admin_only
async def a_give_confirm(c: CallbackQuery):
    _, uid_s, amount_s = c.data.split(":")
    uid = int(uid_s)
    amount = float(amount_s)
    with db() as conn:
        u = conn.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
        if not u:
            await c.answer("Пользователь не найден", show_alert=True)
            return
        new_bal = (u["balance"] or 0) + amount
        conn.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, uid)
        )
    await c.message.edit_text(
        f"✅ Начислено <b>{amount} GRAM</b> пользователю <code>{uid}</code>.\n"
        f"Текущий баланс: <b>{new_bal:.2f} GRAM</b>.",
        reply_markup=admin_back_ikb(),
    )
    try:
        await client_bot.send_message(
            uid, f"💎 Вам начислено <b>{amount} GRAM</b> на баланс."
        )
    except Exception:
        pass
    await c.answer()


@admin_dp.callback_query(F.data.startswith("give_cancel"))
@admin_only
async def a_give_cancel(c: CallbackQuery):
    admin_state.pop(c.from_user.id, None)
    await c.message.edit_text("Отменено.", reply_markup=admin_menu_ikb())
    await c.answer()


@admin_dp.callback_query(F.data == "a_rate_rub")
@admin_only
async def a_rate_rub(c: CallbackQuery):
    admin_state[c.from_user.id] = "rate_rub"
    await c.message.edit_text(
        f"💱 Текущий курс: 1 GRAM = <b>{get_rate('RUB'):.2f} RUB</b>\n\n"
        "Введите новый курс:",
        reply_markup=admin_back_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data == "a_rate_uah")
@admin_only
async def a_rate_uah(c: CallbackQuery):
    admin_state[c.from_user.id] = "rate_uah"
    await c.message.edit_text(
        f"💱 Текущий курс: 1 GRAM = <b>{get_rate('UAH'):.2f} UAH</b>\n\n"
        "Введите новый курс:",
        reply_markup=admin_back_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data == "a_reqs")
@admin_only
async def a_reqs(c: CallbackQuery):
    await c.message.edit_text(
        "💳 <b>Реквизиты</b>\n\nВыберите язык:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🇷🇺 Реквизиты RU", callback_data="r_ru")],
            [InlineKeyboardButton(text="🇺🇦 Реквізити UA", callback_data="r_ua")],
            [InlineKeyboardButton(text="🏠 В меню", callback_data="a_menu")],
        ]),
    )
    await c.answer()


@admin_dp.callback_query(F.data == "r_ru")
@admin_only
async def a_reqs_ru(c: CallbackQuery):
    admin_state[c.from_user.id] = "reqs_ru"
    await c.message.edit_text(
        f"🇷🇺 Текущие реквизиты RU:\n\n{get_setting('requisites_ru')}\n\n"
        "Отправьте новый текст:",
        reply_markup=admin_back_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data == "r_ua")
@admin_only
async def a_reqs_ua(c: CallbackQuery):
    admin_state[c.from_user.id] = "reqs_ua"
    await c.message.edit_text(
        f"🇺🇦 Текущие реквизиты UA:\n\n{get_setting('requisites_ua')}\n\n"
        "Отправьте новый текст:",
        reply_markup=admin_back_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data == "a_texts")
@admin_only
async def a_texts(c: CallbackQuery):
    await c.message.edit_text(
        "📝 <b>Тексты бота</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🇷🇺 Приветствие", callback_data="t_welcome_ru")],
            [InlineKeyboardButton(text="🇺🇦 Привітання", callback_data="t_welcome_ua")],
            [InlineKeyboardButton(text="🇷🇺 Как это работает", callback_data="t_about_ru")],
            [InlineKeyboardButton(text="🇺🇦 Як це працює", callback_data="t_about_ua")],
            [InlineKeyboardButton(text="🏠 В меню", callback_data="a_menu")],
        ]),
    )
    await c.answer()


@admin_dp.callback_query(F.data.startswith("t_"))
@admin_only
async def a_text_edit(c: CallbackQuery):
    key = f"text_{c.data[2:]}"
    admin_state[c.from_user.id] = key
    cur = get_setting(key, DEFAULT_SETTINGS.get(key, ""))
    await c.message.edit_text(
        f"Текущий текст:\n\n{cur}\n\nОтправьте новый текст:",
        reply_markup=admin_back_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data == "a_reviews")
@admin_only
async def a_reviews(c: CallbackQuery):
    with db() as conn:
        rows = conn.execute(
            "SELECT id, text FROM reviews ORDER BY id DESC LIMIT 20"
        ).fetchall()
    if not rows:
        text = "⭐ Отзывов пока нет.\n\nОтправьте текст нового отзыва."
    else:
        text = (
            "⭐ <b>Отзывы</b>\n\n"
            + "\n".join(f"#{r['id']}: {r['text'][:80]}" for r in rows)
            + "\n\nОтправьте новый отзыв или /del_review ID"
        )
    admin_state[c.from_user.id] = "review_add"
    await c.message.edit_text(text, reply_markup=admin_back_ikb())
    await c.answer()


@admin_dp.callback_query(F.data == "a_channel")
@admin_only
async def a_channel(c: CallbackQuery):
    admin_state[c.from_user.id] = "channel"
    await c.message.edit_text(
        f"📢 Текущий канал: {get_setting('channel') or '—'}\n\n"
        "Отправьте ссылку или @username:",
        reply_markup=admin_back_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data == "a_support")
@admin_only
async def a_support(c: CallbackQuery):
    admin_state[c.from_user.id] = "support"
    await c.message.edit_text(
        f"🆘 Текущая поддержка: {get_setting('support') or '—'}\n\n"
        "Отправьте ссылку или @username:",
        reply_markup=admin_back_ikb(),
    )
    await c.answer()


@admin_dp.callback_query(F.data == "a_admins")
@admin_only
async def a_admins(c: CallbackQuery):
    with db() as conn:
        ids = [
            r["user_id"]
            for r in conn.execute("SELECT user_id FROM admins").fetchall()
        ]
    if MAIN_ADMIN_ID not in ids:
        ids.append(MAIN_ADMIN_ID)
    text = "👮 <b>Администраторы</b>\n\n"
    for i in ids:
        text += f"{'👑 Главный' if i == MAIN_ADMIN_ID else '👤 Админ'}: <code>{i}</code>\n"
    text += (
        "\nДобавить: /add_admin ID\n"
        "Удалить: /del_admin ID\n\n"
        "⚠️ Главного удалить нельзя."
    )
    await c.message.edit_text(text, reply_markup=admin_back_ikb())
    await c.answer()


@admin_dp.message(Command("add_admin"))
@admin_only
async def a_add_admin(m: Message):
    parts = (m.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await m.answer("Использование: /add_admin 123456789")
        return
    new_id = int(parts[1])
    with db() as conn:
        conn.execute("INSERT OR IGNORE INTO admins(user_id) VALUES(?)", (new_id,))
        conn.execute(
            "INSERT OR IGNORE INTO admin_stats(admin_id) VALUES(?)", (new_id,)
        )
    await m.answer(
        f"✅ Администратор <code>{new_id}</code> добавлен.",
        reply_markup=admin_menu_ikb(),
    )


@admin_dp.message(Command("del_admin"))
@admin_only
async def a_del_admin(m: Message):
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
async def a_del_review(m: Message):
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
async def a_text(m: Message):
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

    if state == "give_gram_uid":
        if not text.isdigit():
            await m.answer("Введите числовой Telegram ID.")
            return
        admin_state[uid] = f"give_gram_amount:{text}"
        await m.answer(
            f"ID: <code>{text}</code>\n\n"
            "Введите количество GRAM (можно дробное, например 12.5):"
        )
        return

    if state and state.startswith("give_gram_amount:"):
        target_uid = state.split(":", 1)[1]
        try:
            amount = float(text.replace(",", "."))
            if amount <= 0:
                raise ValueError
        except ValueError:
            await m.answer("Введите положительное число.")
            return
        admin_state.pop(uid, None)
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="✅ Подтвердить выдачу",
                callback_data=f"give_confirm:{target_uid}:{amount}",
            )],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="give_cancel")],
        ])
        await m.answer(
            f"💎 Подтвердите выдачу:\n\n"
            f"Пользователь ID: <code>{target_uid}</code>\n"
            f"Количество: <b>{amount} GRAM</b>",
            reply_markup=kb,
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


# ---------- NOTIFICATIONS ----------
def admin_ids():
    with db() as conn:
        ids = [
            r["user_id"]
            for r in conn.execute("SELECT user_id FROM admins").fetchall()
        ]
    if MAIN_ADMIN_ID and MAIN_ADMIN_ID not in ids:
        ids.append(MAIN_ADMIN_ID)
    return ids


async def notify_new_request(num):
    r = get_request(num)
    if not r:
        return
    text = (
        f"📥 <b>Новая заявка {num}</b>\n\n"
        f"👤 @{r['username'] or '—'}\n🆔 <code>{r['user_id']}</code>\n"
        f"🧾 Тип: {r['type']}\n💎 GRAM: <b>{r['gram']}</b>\n"
        f"💰 Сумма: <b>{r['amount']:.2f} {r['currency']}</b>\n"
        f"📈 Курс: {r['rate']:.2f} {r['currency']}\n"
        f"🕓 Создана: {r['created_at']}"
    )
    for adm in admin_ids():
        try:
            await admin_bot.send_message(adm, text, reply_markup=req_action_ikb(num))
        except Exception as e:
            log.warning("Админ %s не уведомлён: %s", adm, e)


async def notify_receipt(num, file_id, caption):
    r = get_request(num)
    if not r:
        return
    text = (
        f"📎 <b>Чек по заявке {num}</b>\n\n"
        f"👤 @{r['username'] or '—'} — <code>{r['user_id']}</code>\n"
        f"💎 {r['gram']} GRAM — <b>{r['amount']:.2f} {r['currency']}</b>\n"
    )
    if caption:
        text += f"\n💬 Комментарий: {caption}"
    for adm in admin_ids():
        try:
            try:
                await admin_bot.send_photo(
                    adm, file_id, caption=text, reply_markup=req_action_ikb(num)
                )
            except Exception:
                await admin_bot.send_document(
                    adm, file_id, caption=text, reply_markup=req_action_ikb(num)
                )
        except Exception as e:
            log.warning("Чек админу %s не отправлен: %s", adm, e)


# ---------- AUTOEXPIRE ----------
async def expiry_worker():
    while True:
        try:
            threshold = (now_dt() - timedelta(minutes=EXPIRY_MINUTES)).strftime(
                "%Y-%m-%d %H:%M:%S"
            )
            with db() as conn:
                rows = conn.execute(
                    "SELECT * FROM requests WHERE status IN ('new','checking') "
                    "AND created_at <= ?",
                    (threshold,),
                ).fetchall()
            for r in rows:
                set_status(r["number"], "expired")
                lang = user_lang(r["user_id"])
                if lang == "ru":
                    msg = (
                        f"⏱ <b>Заявка {r['number']} автоматически отменена</b>\n\n"
                        f"Оплата не поступила в течение {EXPIRY_MINUTES} минут."
                    )
                else:
                    msg = (
                        f"⏱ <b>Заявка {r['number']} автоматично скасована</b>\n\n"
                        f"Оплата не надійшла протягом {EXPIRY_MINUTES} хвилин."
                    )
                try:
                    await client_bot.send_message(r["user_id"], msg)
                except Exception:
                    pass
                for adm in admin_ids():
                    try:
                        await admin_bot.send_message(
                            adm,
                            f"⏱ Заявка <code>{r['number']}</code> автоматически "
                            f"отменена (истекло {EXPIRY_MINUTES} мин).",
                        )
                    except Exception:
                        pass
        except Exception as e:
            log.warning("expiry_worker error: %s", e)
        await asyncio.sleep(60)


# ---------- MAIN ----------
async def main():
    if not CLIENT_BOT_TOKEN or not ADMIN_BOT_TOKEN or not MAIN_ADMIN_ID:
        raise SystemExit(
            "Заполните CLIENT_BOT_TOKEN, ADMIN_BOT_TOKEN, ADMIN_ID в Railway Variables."
        )
    init_db()
    log.info("База данных инициализирована. Запуск ботов...")
    asyncio.create_task(expiry_worker())
    await asyncio.gather(
        client_dp.start_polling(client_bot),
        admin_dp.start_polling(admin_bot),
    )


if __name__ == "__main__":
    asyncio.run(main())
