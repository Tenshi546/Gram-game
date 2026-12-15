# ============================================================
# GRAMM — БОТ + МАГАЗИН + АДМИНКА + MINI APP (ЧАСТЬ 1/6)
# ============================================================

import asyncio
import logging
import sqlite3
import os
import json
import random
from datetime import datetime, timedelta
from urllib.parse import parse_qsl

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, CallbackQuery, WebAppInfo,
    InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardRemove, MenuButtonWebApp,
)
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import uvicorn

# ---------- ENV ----------
BOT_TOKEN = os.getenv("CLIENT_BOT_TOKEN", "") or os.getenv("BOT_TOKEN", "")
MAIN_ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
WEBAPP_URL = os.getenv("WEBAPP_URL", "")
PORT = int(os.getenv("PORT", "8080"))

ADMIN_PASSWORD = "WERIF_ADMiN_135!=END"
MAX_FAILED = 3
LOCK_HOURS = 24

DB_PATH = "gramm.db"
MIN_GRAM = 0.5
MAX_GRAM = 250.0
EXPIRY_MINUTES = 30
HOUSE_EDGE = 0.05

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
log = logging.getLogger("gramm")

# ---------- DB ----------
def db():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c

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
    "text_welcome_ru": "✨ <b>Добро пожаловать в GRAMM</b> ✨\n\nПремиальный сервис GRAM + игровой центр.\nВыберите действие 👇",
    "text_welcome_ua": "✨ <b>Ласкаво просимо до GRAMM</b> ✨\n\nПреміальний сервіс GRAM + ігровий центр.\nОберіть дію 👇",
    "text_about_ru": "📖 <b>Как это работает</b>\n\n1. Купить GRAM в магазине.\n2. Играть в Mini App (кейсы, минёр, апгрейдер).\n3. Выигрыш зачисляется на баланс GRAM.\n\n⚠️ Это развлекательная игра. GRAM — виртуальный баланс.",
    "text_about_ua": "📖 <b>Як це працює</b>\n\n1. Купити GRAM у магазині.\n2. Грати в Mini App (кейси, мінер, апгрейдер).\n3. Виграш зараховується на баланс GRAM.\n\n⚠️ Це розважальна гра. GRAM — віртуальний баланс.",
}

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT, first_name TEXT,
            lang TEXT DEFAULT 'ru', currency TEXT DEFAULT 'RUB',
            balance REAL DEFAULT 0, registered_at TEXT
        );
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            number TEXT UNIQUE, user_id INTEGER, username TEXT,
            type TEXT, gram REAL, amount REAL, currency TEXT, rate REAL,
            status TEXT, receipt_file_id TEXT, receipt_caption TEXT,
            processed_by INTEGER, processed_at TEXT,
            created_at TEXT, updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS admins (user_id INTEGER PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS admin_stats (
            admin_id INTEGER PRIMARY KEY,
            processed_count INTEGER DEFAULT 0,
            turnover_rub REAL DEFAULT 0, turnover_uah REAL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS admin_access (
            user_id INTEGER PRIMARY KEY, failed INTEGER DEFAULT 0, locked_until TEXT
        );
        CREATE TABLE IF NOT EXISTS mines_sessions (
            user_id INTEGER PRIMARY KEY,
            bet REAL, mines INTEGER, field TEXT, opened TEXT,
            active INTEGER DEFAULT 0, created_at TEXT
        );
        """)
        for k, v in DEFAULT_SETTINGS.items():
            c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))
        if MAIN_ADMIN_ID:
            c.execute("INSERT OR IGNORE INTO admins(user_id) VALUES(?)", (MAIN_ADMIN_ID,))
            c.execute("INSERT OR IGNORE INTO admin_stats(admin_id) VALUES(?)", (MAIN_ADMIN_ID,))

def get_setting(key, default=""):
    with db() as c:
        row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default

def set_setting(key, value):
    with db() as c:
        c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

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
    with db() as c:
        return bool(c.execute("SELECT 1 FROM admins WHERE user_id=?", (uid,)).fetchone())

def ensure_user(uid, username, first_name):
    with db() as c:
        c.execute("INSERT OR IGNORE INTO users(user_id,username,first_name,registered_at) VALUES(?,?,?,?)",
                  (uid, username or "", first_name or "", now_iso()))

def get_user(uid):
    with db() as c:
        return c.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()

def gen_number():
    return "G" + datetime.now().strftime("%y%m%d%H%M%S") + str(int(datetime.now().microsecond/1000)).zfill(3)

def active_request_of(uid):
    with db() as c:
        return c.execute("SELECT * FROM requests WHERE user_id=? AND status IN ('new','checking') ORDER BY id DESC LIMIT 1", (uid,)).fetchone()

def create_request(uid, username, rtype, gram, amount, currency):
    num = gen_number()
    with db() as c:
        c.execute("INSERT INTO requests(number,user_id,username,type,gram,amount,currency,rate,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                  (num, uid, username or "", rtype, gram, amount, currency, get_rate(currency), "new", now_iso(), now_iso()))
    return num

def get_request(num):
    with db() as c:
        return c.execute("SELECT * FROM requests WHERE number=?", (num,)).fetchone()

def set_status(num, status, admin_id=None):
    with db() as c:
        if admin_id:
            c.execute("UPDATE requests SET status=?,updated_at=?,processed_by=?,processed_at=? WHERE number=?",
                      (status, now_iso(), admin_id, now_iso(), num))
        else:
            c.execute("UPDATE requests SET status=?,updated_at=? WHERE number=?", (status, now_iso(), num))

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

def admin_ids():
    with db() as c:
        ids = [r["user_id"] for r in c.execute("SELECT user_id FROM admins").fetchall()]
    if MAIN_ADMIN_ID and MAIN_ADMIN_ID not in ids:
        ids.append(MAIN_ADMIN_ID)
    return ids

def balance_of(uid):
    u = get_user(uid)
    return float(u["balance"] or 0) if u else 0.0

def add_balance(uid, delta):
    with db() as c:
        c.execute("UPDATE users SET balance = COALESCE(balance,0) + ? WHERE user_id=?", (delta, uid))

# ---------- КЕЙСЫ ----------
CASES = [
    {"id": "c05",  "name": "Старт",      "price": 0.5,  "emoji": "🎁", "color": "#4f46e5",
     "drops": [(70, 0.0), (20, 0.3), (9, 0.5), (1, 1.0)]},
    {"id": "c1",   "name": "Новичок",    "price": 1.0,  "emoji": "📦", "color": "#0ea5e9",
     "drops": [(68, 0.0), (20, 0.6), (10, 1.0), (2, 2.0)]},
    {"id": "c2",   "name": "Бронза",     "price": 2.0,  "emoji": "🥉", "color": "#b45309",
     "drops": [(66, 0.0), (20, 1.2), (11, 2.0), (3, 4.0)]},
    {"id": "c3",   "name": "Серебро",    "price": 3.0,  "emoji": "🥈", "color": "#94a3b8",
     "drops": [(65, 0.0), (20, 1.8), (12, 3.0), (3, 6.0)]},
    {"id": "c5",   "name": "Золото",     "price": 5.0,  "emoji": "🥇", "color": "#eab308",
     "drops": [(64, 0.0), (20, 3.0), (13, 5.0), (3, 10.0)]},
    {"id": "c7",   "name": "Платина",    "price": 7.0,  "emoji": "💠", "color": "#06b6d4",
     "drops": [(63, 0.0), (20, 4.2), (14, 7.0), (3, 14.0)]},
    {"id": "c10",  "name": "Алмаз",      "price": 10.0, "emoji": "💎", "color": "#3b82f6",
     "drops": [(62, 0.0), (20, 6.0), (15, 10.0), (3, 20.0)]},
    {"id": "c12",  "name": "Сапфир",     "price": 12.0, "emoji": "🔷", "color": "#1d4ed8",
     "drops": [(61, 0.0), (20, 7.2), (16, 12.0), (3, 24.0)]},
    {"id": "c13",  "name": "Изумруд",    "price": 13.0, "emoji": "🟢", "color": "#10b981",
     "drops": [(60, 0.0), (20, 7.8), (17, 13.0), (3, 26.0)]},
    {"id": "c15",  "name": "Рубин",      "price": 15.0, "emoji": "🔴", "color": "#dc2626",
     "drops": [(59, 0.0), (20, 9.0), (18, 15.0), (3, 30.0)]},
    {"id": "c20",  "name": "Легенда",    "price": 20.0, "emoji": "👑", "color": "#a855f7",
     "drops": [(58, 0.0), (20, 12.0), (19, 20.0), (3, 40.0)]},
]

def case_by_id(cid):
    for c in CASES:
        if c["id"] == cid:
            return c
    return None

def case_open(cid):
    c = case_by_id(cid)
    if not c:
        return None, None
    total = sum(w for w, _ in c["drops"])
    r = random.uniform(0, total)
    acc = 0
    for w, win in c["drops"]:
        acc += w
        if r <= acc:
            return c, win
    return c, c["drops"][-1][1]

# ---------- МИНЁР ----------
def mines_new_field(mines):
    cells = list(range(16))
    random.shuffle(cells)
    return set(cells[:mines])

def mines_multiplier(mines, opened):
    total = 16
    safe = total - mines
    if opened <= 0:
        return 1.0
    mult = 1.0
    for i in range(opened):
        mult *= (safe - i) / (total - i - 1) if total - i - 1 > 0 else 1.0
    return round(mult * (1 - HOUSE_EDGE), 4)

# ---------- АПГРЕЙДЕР ----------
def upgrade_chance(amount, win):
    if win <= 0:
        return 0
    return max(0.0, min(1.0, (amount / win) * (1 - HOUSE_EDGE)))

# === КОНЕЦ ЧАСТИ 1 ===
# ============================================================
# ЧАСТЬ 2/6 — КЛИЕНТСКИЙ БОТ
# ============================================================

bot = Bot(token=BOT_TOKEN or "0:placeholder", default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

pending_buy = {}
awaiting_receipt = {}
admin_state = {}
in_admin_panel = set()

def T(uid, ru, ua):
    return ru if user_lang(uid) == "ru" else ua

def main_menu_ikb(uid):
    rows = [
        [InlineKeyboardButton(text=T(uid, "👤 Профиль", "👤 Профіль"), callback_data="m_profile"),
         InlineKeyboardButton(text=T(uid, "💎 Купить GRAM", "💎 Купити GRAM"), callback_data="m_buy")],
        [InlineKeyboardButton(text=T(uid, "📤 Заявка на вывод", "📤 Заявка на вивід"), callback_data="m_withdraw"),
         InlineKeyboardButton(text="💱 Курс GRAM", callback_data="m_rate")],
        [InlineKeyboardButton(text=T(uid, "⭐ Отзывы", "⭐ Відгуки"), callback_data="m_reviews"),
         InlineKeyboardButton(text=T(uid, "📢 Наш канал", "📢 Наш канал"), callback_data="m_channel")],
        [InlineKeyboardButton(text=T(uid, "🆘 Поддержка", "🆘 Підтримка"), callback_data="m_support"),
         InlineKeyboardButton(text=T(uid, "🌐 Язык и валюта", "🌐 Мова та валюта"), callback_data="m_lang")],
        [InlineKeyboardButton(text=T(uid, "📖 Как это работает", "📖 Як це працює"), callback_data="m_about")],
    ]
    if WEBAPP_URL:
        rows.insert(0, [InlineKeyboardButton(
            text=T(uid, "🎮 Открыть Mini App", "🎮 Відкрити Mini App"),
            web_app=WebAppInfo(url=WEBAPP_URL))])
    return InlineKeyboardMarkup(inline_keyboard=rows)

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

@dp.message(CommandStart())
async def cmd_start(m: Message):
    ensure_user(m.from_user.id, m.from_user.username, m.from_user.first_name)
    uid = m.from_user.id
    in_admin_panel.discard(uid)
    admin_state.pop(uid, None)
    pending_buy.pop(uid, None)
    key = "text_welcome_ru" if user_lang(uid) == "ru" else "text_welcome_ua"
    await m.answer(get_setting(key, DEFAULT_SETTINGS[key]), reply_markup=ReplyKeyboardRemove())
    await m.answer(T(uid, "🏠 <b>Главное меню</b>", "🏠 <b>Головне меню</b>"), reply_markup=main_menu_ikb(uid))

@dp.callback_query(F.data == "m_menu")
async def c_menu(c: CallbackQuery):
    pending_buy.pop(c.from_user.id, None)
    await c.message.edit_text(T(c.from_user.id, "🏠 <b>Главное меню</b>", "🏠 <b>Головне меню</b>"), reply_markup=main_menu_ikb(c.from_user.id))
    await c.answer()

@dp.callback_query(F.data == "m_about")
async def c_about(c: CallbackQuery):
    uid = c.from_user.id
    key = "text_about_ru" if user_lang(uid) == "ru" else "text_about_ua"
    await c.message.edit_text(get_setting(key, DEFAULT_SETTINGS[key]), reply_markup=back_ikb(uid))
    await c.answer()

@dp.callback_query(F.data == "m_profile")
async def c_profile(c: CallbackQuery):
    uid = c.from_user.id
    u = get_user(uid)
    with db() as conn:
        cnt = conn.execute("SELECT COUNT(*) c FROM requests WHERE user_id=?", (uid,)).fetchone()["c"]
    bal = u["balance"] if u else 0
    if user_lang(uid) == "ru":
        text = (f"👤 <b>Профиль</b>\n\n"
                f"Имя: <b>{c.from_user.full_name}</b>\n"
                f"Username: @{c.from_user.username or '—'}\n"
                f"ID: <code>{uid}</code>\n"
                f"Дата регистрации: {u['registered_at'] if u else '—'}\n"
                f"Заявок: <b>{cnt}</b>\n"
                f"💎 Баланс GRAM: <b>{bal:.2f}</b>\n"
                f"Язык: 🇷🇺 Русский\nВалюта: 🇷🇺 RUB")
    else:
        text = (f"👤 <b>Профіль</b>\n\n"
                f"Ім'я: <b>{c.from_user.full_name}</b>\n"
                f"Username: @{c.from_user.username or '—'}\n"
                f"ID: <code>{uid}</code>\n"
                f"Дата реєстрації: {u['registered_at'] if u else '—'}\n"
                f"Заявок: <b>{cnt}</b>\n"
                f"💎 Баланс GRAM: <b>{bal:.2f}</b>\n"
                f"Мова: 🇺🇦 Українська\nВалюта: 🇺🇦 UAH")
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()

@dp.callback_query(F.data == "m_rate")
async def c_rate(c: CallbackQuery):
    uid = c.from_user.id
    cur = user_currency(uid)
    rate = get_rate(cur)
    pending_buy[uid] = {"mode": "rate"}
    if user_lang(uid) == "ru":
        text = (f"💱 <b>Текущий курс</b>\n\n"
                f"1 GRAM = <b>{rate:.2f} RUB</b>\n\n"
                f"Минимум: {MIN_GRAM} GRAM\nМаксимум: {MAX_GRAM} GRAM\nШаг: 0.1 GRAM\n\n"
                "Введите количество GRAM для расчёта:")
    else:
        text = (f"💱 <b>Поточний курс</b>\n\n"
                f"1 GRAM = <b>{rate:.2f} UAH</b>\n\n"
                f"Мінімум: {MIN_GRAM} GRAM\nМаксимум: {MAX_GRAM} GRAM\nКрок: 0.1 GRAM\n\n"
                "Введіть кількість GRAM для розрахунку:")
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()

@dp.callback_query(F.data == "m_buy")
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
            reply_markup=back_ikb(uid))
        await c.answer()
        return
    pending_buy[uid] = {"mode": "buy"}
    if user_lang(uid) == "ru":
        text = (f"💎 <b>Покупка GRAM</b>\n\n"
                f"Введите количество GRAM (от {MIN_GRAM} до {MAX_GRAM}, шаг 0.1).\n\n"
                "Примеры: <code>0.5</code>, <code>0.6</code>, <code>1.2</code>, <code>2.8</code>, <code>10.5</code>.")
    else:
        text = (f"💎 <b>Купівля GRAM</b>\n\n"
                f"Введіть кількість GRAM (від {MIN_GRAM} до {MAX_GRAM}, крок 0.1).\n\n"
                "Приклади: <code>0.5</code>, <code>0.6</code>, <code>1.2</code>, <code>2.8</code>, <code>10.5</code>.")
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()

@dp.callback_query(F.data == "m_withdraw")
async def c_withdraw(c: CallbackQuery):
    uid = c.from_user.id
    act = active_request_of(uid)
    if act:
        await c.message.edit_text(
            T(uid, f"⚠️ У вас уже есть активная заявка <code>{act['number']}</code>.",
                 f"⚠️ У вас вже є активна заявка <code>{act['number']}</code>."),
            reply_markup=back_ikb(uid))
        await c.answer()
        return
    pending_buy[uid] = {"mode": "withdraw"}
    await c.message.edit_text(
        T(uid, f"📤 <b>Заявка на вывод</b>\n\nВведите количество GRAM (от {MIN_GRAM} до {MAX_GRAM}, шаг 0.1):",
             f"📤 <b>Заявка на вивід</b>\n\nВведіть кількість GRAM (від {MIN_GRAM} до {MAX_GRAM}, крок 0.1):"),
        reply_markup=back_ikb(uid))
    await c.answer()

@dp.callback_query(F.data == "m_reviews")
async def c_reviews(c: CallbackQuery):
    uid = c.from_user.id
    with db() as conn:
        rows = conn.execute("SELECT text FROM reviews ORDER BY id DESC LIMIT 20").fetchall()
    head = "⭐ <b>Отзывы</b>" if user_lang(uid) == "ru" else "⭐ <b>Відгуки</b>"
    empty = "Пока отзывов нет." if user_lang(uid) == "ru" else "Відгуків поки немає."
    text = f"{head}\n\n{empty}" if not rows else f"{head}\n\n" + "\n\n".join(f"• {r['text']}" for r in rows)
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()

@dp.callback_query(F.data == "m_channel")
async def c_channel(c: CallbackQuery):
    uid = c.from_user.id
    ch = get_setting("channel", "")
    text = f"📢 {ch}" if ch else ("Канал ещё не указан." if user_lang(uid) == "ru" else "Канал ще не вказаний.")
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()

@dp.callback_query(F.data == "m_support")
async def c_support(c: CallbackQuery):
    uid = c.from_user.id
    sup = get_setting("support", "")
    text = f"🆘 {sup}" if sup else ("Поддержка ещё не указана." if user_lang(uid) == "ru" else "Підтримка ще не вказана.")
    await c.message.edit_text(text, reply_markup=back_ikb(uid))
    await c.answer()

@dp.callback_query(F.data == "m_lang")
async def c_lang(c: CallbackQuery):
    uid = c.from_user.id
    await c.message.edit_text(T(uid, "🌐 <b>Язык и валюта</b>", "🌐 <b>Мова та валюта</b>"), reply_markup=lang_ikb(uid))
    await c.answer()

@dp.callback_query(F.data.startswith("lang:"))
async def c_lang_set(c: CallbackQuery):
    _, lang, cur = c.data.split(":")
    uid = c.from_user.id
    with db() as conn:
        conn.execute("UPDATE users SET lang=?, currency=? WHERE user_id=?", (lang, cur, uid))
    pending_buy.pop(uid, None)
    key = "text_welcome_ru" if lang == "ru" else "text_welcome_ua"
    await c.message.edit_text(get_setting(key, DEFAULT_SETTINGS[key]), reply_markup=main_menu_ikb(uid))
    await c.answer()

@dp.callback_query(F.data == "buy_confirm")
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
    num = create_request(uid, c.from_user.username or "", data.get("mode", "buy"),
                         data["gram"], data["amount"], data["currency"])
    lang = user_lang(uid)
    reqs = get_setting("requisites_ua" if lang == "ua" else "requisites_ru", "")
    if lang == "ru":
        text = (f"✅ <b>Заявка создана</b>\n\nНомер: <code>{num}</code>\n"
                f"Количество GRAM: <b>{data['gram']}</b>\nК оплате: <b>{data['amount']:.2f} RUB</b>\n\n"
                f"💳 <b>Реквизиты для оплаты</b>\n{reqs}\n\n"
                f"⚠️ В комментарии к переводу обязательно укажите номер:\n<code>{num}</code>\n\n"
                "⏱ Заявка будет автоматически отменена через 30 минут, если оплата не поступит.\n"
                "После перевода нажмите «📎 Прикрепить чек».")
    else:
        text = (f"✅ <b>Заявку створено</b>\n\nНомер: <code>{num}</code>\n"
                f"Кількість GRAM: <b>{data['gram']}</b>\nДо сплати: <b>{data['amount']:.2f} UAH</b>\n\n"
                f"💳 <b>Реквізити для оплати</b>\n{reqs}\n\n"
                f"⚠️ У коментарі до переказу обов'язково вкажіть номер:\n<code>{num}</code>\n\n"
                "⏱ Заявка автоматично скасується через 30 хвилин.\n"
                "Після переказу натисніть «📎 Прикріпити чек».")
    await c.message.edit_text(text, reply_markup=receipt_ikb(uid, num))
    await notify_new_request(num)
    await c.answer()

@dp.callback_query(F.data.startswith("receipt:"))
async def c_receipt(c: CallbackQuery):
    uid = c.from_user.id
    num = c.data.split(":", 1)[1]
    awaiting_receipt[uid] = num
    await c.message.answer(T(uid, "📎 Отправьте фото или файл чека одним сообщением.", "📎 Надішліть фото або файл чека одним повідомленням."))
    await c.answer()

# === КОНЕЦ ЧАСТИ 2 ===
# ============================================================
# ЧАСТЬ 3/6 — АДМИН-ПАНЕЛЬ, УВЕДОМЛЕНИЯ, ДОСТУП
# ============================================================

def admin_menu_ikb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📥 Активные заявки", callback_data="a_active")],
        [InlineKeyboardButton(text="🕓 История заявок", callback_data="a_history")],
        [InlineKeyboardButton(text="👤 Профиль", callback_data="a_profile"),
         InlineKeyboardButton(text="📊 Статистика", callback_data="a_stats")],
        [InlineKeyboardButton(text="💎 Выдать GRAM", callback_data="a_give_gram")],
        [InlineKeyboardButton(text="💱 Курс RUB", callback_data="a_rate_rub"),
         InlineKeyboardButton(text="💱 Курс UAH", callback_data="a_rate_uah")],
        [InlineKeyboardButton(text="💳 Реквизиты", callback_data="a_reqs"),
         InlineKeyboardButton(text="📝 Тексты", callback_data="a_texts")],
        [InlineKeyboardButton(text="⭐ Отзывы", callback_data="a_reviews"),
         InlineKeyboardButton(text="👮 Администраторы", callback_data="a_admins")],
        [InlineKeyboardButton(text="📢 Канал", callback_data="a_channel"),
         InlineKeyboardButton(text="🆘 Поддержка", callback_data="a_support")],
        [InlineKeyboardButton(text="🚪 Выйти из админки", callback_data="a_exit")],
    ])

def admin_back_ikb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 В меню админки", callback_data="a_menu")]
    ])

def req_action_ikb(num):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"req_ok:{num}"),
         InlineKeyboardButton(text="❌ Отклонить", callback_data=f"req_no:{num}")],
        [InlineKeyboardButton(text="📋 Подробнее", callback_data=f"req_info:{num}")],
    ])

def req_view_ikb(num, active=True):
    if active:
        return InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"req_ok:{num}"),
             InlineKeyboardButton(text="❌ Отклонить", callback_data=f"req_no:{num}")],
            [InlineKeyboardButton(text="🏠 В меню админки", callback_data="a_menu")],
        ])
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 В меню админки", callback_data="a_menu")]
    ])

def get_access(uid):
    with db() as c:
        row = c.execute("SELECT * FROM admin_access WHERE user_id=?", (uid,)).fetchone()
        if not row:
            c.execute("INSERT OR IGNORE INTO admin_access(user_id, failed) VALUES(?, 0)", (uid,))
            row = c.execute("SELECT * FROM admin_access WHERE user_id=?", (uid,)).fetchone()
    return row

def is_locked(uid):
    row = get_access(uid)
    if row and row["locked_until"]:
        try:
            until = datetime.strptime(row["locked_until"], "%Y-%m-%d %H:%M:%S")
            if until > now_dt():
                return until
        except ValueError:
            return None
    return None

def register_fail(uid):
    row = get_access(uid)
    failed = (row["failed"] if row else 0) + 1
    with db() as c:
        if failed >= MAX_FAILED:
            until = (now_dt() + timedelta(hours=LOCK_HOURS)).strftime("%Y-%m-%d %H:%M:%S")
            c.execute("UPDATE admin_access SET failed=0, locked_until=? WHERE user_id=?", (until, uid))
        else:
            c.execute("UPDATE admin_access SET failed=? WHERE user_id=?", (failed, uid))
    return failed

def reset_access(uid):
    with db() as c:
        c.execute("UPDATE admin_access SET failed=0, locked_until=NULL WHERE user_id=?", (uid,))

async def notify_new_request(num):
    r = get_request(num)
    if not r:
        return
    text = (f"📥 <b>Новая заявка {num}</b>\n\n"
            f"👤 @{r['username'] or '—'}\n🆔 <code>{r['user_id']}</code>\n"
            f"🧾 Тип: {r['type']}\n💎 GRAM: <b>{r['gram']}</b>\n"
            f"💰 Сумма: <b>{r['amount']:.2f} {r['currency']}</b>\n"
            f"📈 Курс: {r['rate']:.2f} {r['currency']}\n"
            f"🕓 Создана: {r['created_at']}")
    for adm in admin_ids():
        try:
            await bot.send_message(adm, text, reply_markup=req_action_ikb(num))
        except Exception as e:
            log.warning("Админ %s не уведомлён: %s", adm, e)

async def notify_receipt(num, file_id, caption):
    r = get_request(num)
    if not r:
        return
    text = (f"📎 <b>Чек по заявке {num}</b>\n\n"
            f"👤 @{r['username'] or '—'} — <code>{r['user_id']}</code>\n"
            f"💎 {r['gram']} GRAM — <b>{r['amount']:.2f} {r['currency']}</b>\n")
    if caption:
        text += f"\n💬 Комментарий: {caption}"
    for adm in admin_ids():
        try:
            try:
                await bot.send_photo(adm, file_id, caption=text, reply_markup=req_action_ikb(num))
            except Exception:
                await bot.send_document(adm, file_id, caption=text, reply_markup=req_action_ikb(num))
        except Exception as e:
            log.warning("Чек админу %s не отправлен: %s", adm, e)

def check_admin_cb(c: CallbackQuery):
    return is_admin(c.from_user.id)

@dp.message(Command("admin", "adm"))
async def cmd_admin(m: Message):
    uid = m.from_user.id
    ensure_user(uid, m.from_user.username, m.from_user.first_name)
    if is_admin(uid):
        in_admin_panel.add(uid)
        await m.answer(
            "👋 <b>Добро пожаловать в админ-панель GRAMM</b>\n\n"
            "Доступные функции:\n"
            "• 📥 Активные заявки и история\n"
            "• 👤 Профиль и оборот\n"
            "• 📊 Статистика\n"
            "• 💎 Ручная выдача GRAM\n"
            "• 💱 Курсы RUB / UAH\n"
            "• 💳 Реквизиты RU / UA\n"
            "• 📝 Тексты бота\n"
            "• ⭐ Отзывы и 👮 администраторы\n"
            "• 📢 Канал / 🆘 Поддержка\n\n"
            "Выберите раздел 👇",
            reply_markup=ReplyKeyboardRemove())
        await m.answer("🏠 <b>Меню админки</b>", reply_markup=admin_menu_ikb())
        return

    locked_until = is_locked(uid)
    if locked_until:
        left = locked_until - now_dt()
        hours, rem = divmod(int(left.total_seconds()), 3600)
        minutes = rem // 60
        await m.answer(f"⛔ Доступ заблокирован на 24 часа.\nОсталось: {hours} ч {minutes} мин.")
        return

    admin_state[uid] = "await_password"
    await m.answer("🔐 <b>Вход в админ-панель</b>\n\nВведите пароль для доступа:", reply_markup=ReplyKeyboardRemove())

@dp.callback_query(F.data == "a_menu")
async def a_menu(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    admin_state.pop(c.from_user.id, None)
    await c.message.edit_text("🏠 <b>Меню админки</b>", reply_markup=admin_menu_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_exit")
async def a_exit(c: CallbackQuery):
    uid = c.from_user.id
    in_admin_panel.discard(uid)
    admin_state.pop(uid, None)
    await c.message.edit_text("🚪 Вы вышли из админ-панели.")
    await c.message.answer(T(uid, "🏠 <b>Главное меню</b>", "🏠 <b>Головне меню</b>"), reply_markup=main_menu_ikb(uid))
    await c.answer()

@dp.callback_query(F.data == "a_active")
async def a_active(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    with db() as conn:
        rows = conn.execute("SELECT * FROM requests WHERE status IN ('new','checking') ORDER BY id DESC LIMIT 20").fetchall()
    if not rows:
        await c.message.edit_text("Активных заявок нет.", reply_markup=admin_back_ikb())
        await c.answer()
        return
    lines = ["📥 <b>Активные заявки</b>\n"]
    for r in rows:
        lines.append(f"<code>{r['number']}</code> — @{r['username'] or '—'} — {r['gram']} GRAM — {r['amount']:.2f} {r['currency']} — <b>{r['status']}</b>")
    await c.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"Открыть {rows[0]['number']}", callback_data=f"req_info:{rows[0]['number']}")],
        [InlineKeyboardButton(text="🏠 В меню админки", callback_data="a_menu")],
    ]))
    await c.answer()

@dp.callback_query(F.data == "a_history")
async def a_history(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    with db() as conn:
        rows = conn.execute("SELECT * FROM requests WHERE status IN ('confirmed','rejected','expired') ORDER BY id DESC LIMIT 20").fetchall()
    if not rows:
        await c.message.edit_text("История пуста.", reply_markup=admin_back_ikb())
        await c.answer()
        return
    lines = ["🕓 <b>История заявок</b>\n"]
    for r in rows:
        lines.append(f"<code>{r['number']}</code> — {r['gram']} GRAM — {r['amount']:.2f} {r['currency']} — <b>{r['status']}</b>")
    await c.message.edit_text("\n".join(lines), reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data.startswith("req_info:"))
async def a_req_info(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    num = c.data.split(":", 1)[1]
    r = get_request(num)
    if not r:
        await c.answer("Заявка не найдена", show_alert=True)
        return
    text = (f"📋 <b>Заявка {r['number']}</b>\n\n"
            f"👤 @{r['username'] or '—'}\n🆔 <code>{r['user_id']}</code>\n"
            f"🧾 Тип: {r['type']}\n💎 GRAM: <b>{r['gram']}</b>\n"
            f"💰 Сумма: <b>{r['amount']:.2f} {r['currency']}</b>\n"
            f"📈 Курс: {r['rate']:.2f} {r['currency']}\n"
            f"📌 Статус: <b>{r['status']}</b>\n"
            f"🕓 Создана: {r['created_at']}\n🔄 Обновлена: {r['updated_at']}\n")
    if r["processed_by"]:
        text += f"👮 Обработал: <code>{r['processed_by']}</code> в {r['processed_at']}\n"
    if r["receipt_file_id"]:
        text += "\n📎 Чек прикреплён (см. следующее сообщение)."
    else:
        text += "\n📎 Чек не прикреплён."
    active = r["status"] in ("new", "checking")
    await c.message.edit_text(text, reply_markup=req_view_ikb(num, active))
    if r["receipt_file_id"]:
        try:
            await bot.send_photo(c.from_user.id, r["receipt_file_id"], caption=f"Чек по заявке {num}")
        except Exception:
            try:
                await bot.send_document(c.from_user.id, r["receipt_file_id"], caption=f"Чек по заявке {num}")
            except Exception as e:
                log.warning("Чек не отправлен: %s", e)
    await c.answer()

@dp.callback_query(F.data.startswith("req_ok:"))
async def a_req_ok(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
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
        conn.execute("UPDATE users SET balance = COALESCE(balance,0) + ? WHERE user_id=?", (r["gram"], r["user_id"]))
        st = conn.execute("SELECT * FROM admin_stats WHERE admin_id=?", (c.from_user.id,)).fetchone()
        add_rub = r["amount"] if r["currency"] == "RUB" else 0
        add_uah = r["amount"] if r["currency"] == "UAH" else 0
        if st:
            conn.execute("UPDATE admin_stats SET processed_count=processed_count+1, turnover_rub=turnover_rub+?, turnover_uah=turnover_uah+? WHERE admin_id=?",
                         (add_rub, add_uah, c.from_user.id))
        else:
            conn.execute("INSERT INTO admin_stats(admin_id, processed_count, turnover_rub, turnover_uah) VALUES(?,1,?,?)",
                         (c.from_user.id, add_rub, add_uah))
    try:
        await c.message.edit_reply_markup(reply_markup=req_view_ikb(num, False))
    except Exception:
        pass
    await c.answer("Подтверждено")
    lang = user_lang(r["user_id"])
    cur = r["currency"]
    if lang == "ru":
        msg = (f"✅ <b>Оплата подтверждена</b>\n\nЗаявка: <code>{num}</code>\n"
               f"Количество GRAM: <b>{r['gram']}</b>\nСумма: <b>{r['amount']:.2f} {cur}</b>\n\n"
               "GRAM зачислены на ваш баланс.")
    else:
        msg = (f"✅ <b>Оплату підтверджено</b>\n\nЗаявка: <code>{num}</code>\n"
               f"Кількість GRAM: <b>{r['gram']}</b>\nСума: <b>{r['amount']:.2f} {cur}</b>\n\n"
               "GRAM зараховані на ваш баланс.")
    try:
        await bot.send_message(r["user_id"], msg)
    except Exception as e:
        log.warning("Клиент не уведомлён: %s", e)

@dp.callback_query(F.data.startswith("req_no:"))
async def a_req_no(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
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
        msg = f"❌ <b>Заявка отклонена</b>\n\nЗаявка: <code>{num}</code>\nПо вопросам обратитесь в поддержку."
    else:
        msg = f"❌ <b>Заявку відхилено</b>\n\nЗаявка: <code>{num}</code>\nЗ питань зверніться до підтримки."
    try:
        await bot.send_message(r["user_id"], msg)
    except Exception as e:
        log.warning("Клиент не уведомлён: %s", e)

# === КОНЕЦ ЧАСТИ 3 ===
# ============================================================
# ЧАСТЬ 4/6 — АДМИНКА (ПРОФИЛЬ, СТАТИСТИКА, КУРСЫ, РЕКВИЗИТЫ,
# ТЕКСТЫ, ОТЗЫВЫ, КАНАЛ, ПОДДЕРЖКА, АДМИНЫ, СОСТОЯНИЯ)
# ============================================================

@dp.callback_query(F.data == "a_profile")
async def a_profile(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    uid = c.from_user.id
    with db() as conn:
        st = conn.execute("SELECT * FROM admin_stats WHERE admin_id=?", (uid,)).fetchone()
    cnt = st["processed_count"] if st else 0
    tr_rub = st["turnover_rub"] if st else 0
    tr_uah = st["turnover_uah"] if st else 0
    role = "👑 Главный администратор" if uid == MAIN_ADMIN_ID else "👤 Администратор"
    text = (f"👤 <b>Профиль администратора</b>\n\n"
            f"🆔 <code>{uid}</code>\n👑 Роль: {role}\n\n"
            f"📦 Обработано заявок: <b>{cnt}</b>\n"
            f"💰 Оборот RUB: <b>{tr_rub:.2f} RUB</b>\n"
            f"💰 Оборот UAH: <b>{tr_uah:.2f} UAH</b>")
    await c.message.edit_text(text, reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_stats")
async def a_stats(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    with db() as conn:
        tu = conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
        tr = conn.execute("SELECT COUNT(*) c FROM requests").fetchone()["c"]
        ac = conn.execute("SELECT COUNT(*) c FROM requests WHERE status IN ('new','checking')").fetchone()["c"]
        cf = conn.execute("SELECT COUNT(*) c FROM requests WHERE status='confirmed'").fetchone()["c"]
        rj = conn.execute("SELECT COUNT(*) c FROM requests WHERE status='rejected'").fetchone()["c"]
        ex = conn.execute("SELECT COUNT(*) c FROM requests WHERE status='expired'").fetchone()["c"]
        today = datetime.now().strftime("%Y-%m-%d")
        td = conn.execute("SELECT COUNT(*) c FROM requests WHERE substr(created_at,1,10)=?", (today,)).fetchone()["c"]
    text = (f"📊 <b>Статистика</b>\n\n👥 Пользователей: <b>{tu}</b>\n"
            f"📦 Всего заявок: <b>{tr}</b>\n📥 Активных: <b>{ac}</b>\n"
            f"✅ Подтверждено: <b>{cf}</b>\n❌ Отклонено: <b>{rj}</b>\n"
            f"⏱ Автоотменено: <b>{ex}</b>\n📅 За сегодня: <b>{td}</b>")
    await c.message.edit_text(text, reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_give_gram")
async def a_give_gram(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    admin_state[c.from_user.id] = "give_gram_uid"
    await c.message.edit_text("💎 <b>Ручная выдача GRAM</b>\n\nВведите Telegram ID клиента (только цифры):", reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data.startswith("give_confirm:"))
async def a_give_confirm(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    _, uid_s, amount_s = c.data.split(":")
    uid = int(uid_s)
    amount = float(amount_s)
    with db() as conn:
        u = conn.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
        if not u:
            await c.answer("Пользователь не найден", show_alert=True)
            return
        new_bal = (u["balance"] or 0) + amount
        conn.execute("UPDATE users SET balance = COALESCE(balance,0) + ? WHERE user_id=?", (amount, uid))
    await c.message.edit_text(f"✅ Начислено <b>{amount} GRAM</b> пользователю <code>{uid}</code>.\nТекущий баланс: <b>{new_bal:.2f} GRAM</b>.", reply_markup=admin_back_ikb())
    try:
        await bot.send_message(uid, f"💎 Вам начислено <b>{amount} GRAM</b> на баланс.")
    except Exception:
        pass
    await c.answer()

@dp.callback_query(F.data.startswith("give_cancel"))
async def a_give_cancel(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    admin_state.pop(c.from_user.id, None)
    await c.message.edit_text("Отменено.", reply_markup=admin_menu_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_rate_rub")
async def a_rate_rub(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    admin_state[c.from_user.id] = "rate_rub"
    await c.message.edit_text(f"💱 Текущий курс: 1 GRAM = <b>{get_rate('RUB'):.2f} RUB</b>\n\nВведите новый курс:", reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_rate_uah")
async def a_rate_uah(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    admin_state[c.from_user.id] = "rate_uah"
    await c.message.edit_text(f"💱 Текущий курс: 1 GRAM = <b>{get_rate('UAH'):.2f} UAH</b>\n\nВведите новый курс:", reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_reqs")
async def a_reqs(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    await c.message.edit_text("💳 <b>Реквизиты</b>\n\nВыберите язык:", reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇷🇺 Реквизиты RU", callback_data="r_ru")],
        [InlineKeyboardButton(text="🇺🇦 Реквізити UA", callback_data="r_ua")],
        [InlineKeyboardButton(text="🏠 В меню админки", callback_data="a_menu")],
    ]))
    await c.answer()

@dp.callback_query(F.data == "r_ru")
async def a_reqs_ru(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    admin_state[c.from_user.id] = "reqs_ru"
    await c.message.edit_text(f"🇷🇺 Текущие реквизиты RU:\n\n{get_setting('requisites_ru')}\n\nОтправьте новый текст:", reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "r_ua")
async def a_reqs_ua(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    admin_state[c.from_user.id] = "reqs_ua"
    await c.message.edit_text(f"🇺🇦 Текущие реквизиты UA:\n\n{get_setting('requisites_ua')}\n\nОтправьте новый текст:", reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_texts")
async def a_texts(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    await c.message.edit_text("📝 <b>Тексты бота</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇷🇺 Приветствие", callback_data="t_welcome_ru")],
        [InlineKeyboardButton(text="🇺🇦 Привітання", callback_data="t_welcome_ua")],
        [InlineKeyboardButton(text="🇷🇺 Как это работает", callback_data="t_about_ru")],
        [InlineKeyboardButton(text="🇺🇦 Як це працює", callback_data="t_about_ua")],
        [InlineKeyboardButton(text="🏠 В меню админки", callback_data="a_menu")],
    ]))
    await c.answer()

@dp.callback_query(F.data.startswith("t_"))
async def a_text_edit(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    key = f"text_{c.data[2:]}"
    admin_state[c.from_user.id] = key
    cur = get_setting(key, DEFAULT_SETTINGS.get(key, ""))
    await c.message.edit_text(f"Текущий текст:\n\n{cur}\n\nОтправьте новый текст:", reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_reviews")
async def a_reviews(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    with db() as conn:
        rows = conn.execute("SELECT id, text FROM reviews ORDER BY id DESC LIMIT 20").fetchall()
    if not rows:
        text = "⭐ Отзывов пока нет.\n\nОтправьте текст нового отзыва."
    else:
        text = ("⭐ <b>Отзывы</b>\n\n" + "\n".join(f"#{r['id']}: {r['text'][:80]}" for r in rows)
                + "\n\nОтправьте новый отзыв или /del_review ID")
    admin_state[c.from_user.id] = "review_add"
    await c.message.edit_text(text, reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_channel")
async def a_channel(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    admin_state[c.from_user.id] = "channel"
    await c.message.edit_text(f"📢 Текущий канал: {get_setting('channel') or '—'}\n\nОтправьте ссылку или @username:", reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_support")
async def a_support(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    admin_state[c.from_user.id] = "support"
    await c.message.edit_text(f"🆘 Текущая поддержка: {get_setting('support') or '—'}\n\nОтправьте ссылку или @username:", reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_admins")
async def a_admins(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    ids = admin_ids()
    text = "👮 <b>Администраторы</b>\n\n"
    for i in ids:
        text += f"{'👑 Главный' if i == MAIN_ADMIN_ID else '👤 Админ'}: <code>{i}</code>\n"
    text += "\nДобавить: /add_admin ID\nУдалить: /del_admin ID\n\n⚠️ Главного удалить нельзя."
    await c.message.edit_text(text, reply_markup=admin_back_ikb())
    await c.answer()

@dp.message(Command("add_admin"))
async def cmd_add_admin(m: Message):
    if not is_admin(m.from_user.id):
        return
    parts = (m.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await m.answer("Использование: /add_admin 123456789")
        return
    new_id = int(parts[1])
    with db() as conn:
        conn.execute("INSERT OR IGNORE INTO admins(user_id) VALUES(?)", (new_id,))
        conn.execute("INSERT OR IGNORE INTO admin_stats(admin_id) VALUES(?)", (new_id,))
    await m.answer(f"✅ Администратор <code>{new_id}</code> добавлен.", reply_markup=admin_menu_ikb())

@dp.message(Command("del_admin"))
async def cmd_del_admin(m: Message):
    if not is_admin(m.from_user.id):
        return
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
        await m.answer(f"✅ Администратор <code>{target}</code> удалён.", reply_markup=admin_menu_ikb())
    else:
        await m.answer("Администратор не найден.")

@dp.message(Command("del_review"))
async def cmd_del_review(m: Message):
    if not is_admin(m.from_user.id):
        return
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

# === КОНЕЦ ЧАСТИ 4 ===
# ============================================================
# ЧАСТЬ 5/6 — ЧЕКИ, ВВОД, АВТООТМЕНА, ЗАПУСК
# ============================================================

@dp.message(F.photo | F.document)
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
    await m.answer(
        T(uid, "✅ Чек получен и передан администратору на проверку.",
             "✅ Чек отримано та передано адміністратору на перевірку."),
        reply_markup=back_ikb(uid),
    )
    await notify_receipt(num, file_id, cap)

@dp.message()
async def text_router(m: Message):
    uid = m.from_user.id
    text = (m.text or "").strip()
    if not text or text.startswith("/"):
        return

    state = admin_state.get(uid)

    # Ожидание пароля админа
    if state == "await_password":
        locked_until = is_locked(uid)
        if locked_until:
            admin_state.pop(uid, None)
            await m.answer("⛔ Доступ заблокирован на 24 часа.")
            return
        if text == ADMIN_PASSWORD:
            reset_access(uid)
            admin_state.pop(uid, None)
            in_admin_panel.add(uid)
            await m.answer(
                "✅ <b>Пароль верный</b>\n\n👋 <b>Добро пожаловать в админ-панель GRAMM</b>\n\nВыберите раздел 👇",
                reply_markup=admin_menu_ikb(),
            )
        else:
            failed = register_fail(uid)
            if failed >= MAX_FAILED:
                admin_state.pop(uid, None)
                await m.answer("⛔ Неверный пароль 3 раза. Доступ заблокирован на 24 часа.")
            else:
                left = MAX_FAILED - failed
                await m.answer(f"❌ Неверный пароль. Осталось попыток: <b>{left}</b>.")
        return

    # Состояния ввода админа
    if is_admin(uid) and state:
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
            await m.answer(f"✅ Курс обновлён: 1 GRAM = {v:.2f} {cur}", reply_markup=admin_menu_ikb())
            return
        if state == "give_gram_uid":
            if not text.isdigit():
                await m.answer("Введите числовой Telegram ID.")
                return
            admin_state[uid] = f"give_gram_amount:{text}"
            await m.answer(f"ID: <code>{text}</code>\n\nВведите количество GRAM (можно дробное, например 12.5):")
            return
        if state.startswith("give_gram_amount:"):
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
                [InlineKeyboardButton(text="✅ Подтвердить выдачу", callback_data=f"give_confirm:{target_uid}:{amount}")],
                [InlineKeyboardButton(text="❌ Отмена", callback_data="give_cancel")],
            ])
            await m.answer(
                f"💎 Подтвердите выдачу:\n\nПользователь ID: <code>{target_uid}</code>\nКоличество: <b>{amount} GRAM</b>",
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
        if state.startswith("text_"):
            set_setting(state, text)
            admin_state.pop(uid, None)
            await m.answer("✅ Текст сохранён.", reply_markup=admin_menu_ikb())
            return
        if state == "review_add":
            with db() as conn:
                conn.execute("INSERT INTO reviews(text, created_at) VALUES(?, ?)", (text, now_iso()))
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

    # Клиентский ввод GRAM
    lang = user_lang(uid)
    cur = user_currency(uid)
    val, err = parse_gram(text)
    if val is None:
        if err == "step":
            msg = ("⚠️ Введите сумму, кратную 0.1.\n\nПримеры: <code>0.5</code>, <code>1</code>, <code>1.2</code>, <code>1.5</code>, <code>2.8</code>, <code>10.5</code>."
                   if lang == "ru"
                   else "⚠️ Введіть суму, кратну 0.1.\n\nПриклади: <code>0.5</code>, <code>1</code>, <code>1.2</code>, <code>1.5</code>, <code>2.8</code>, <code>10.5</code>.")
        elif err == "range":
            msg = ("⚠️ Допустимый диапазон: от 0.5 до 250 GRAM."
                   if lang == "ru"
                   else "⚠️ Допустимий діапазон: від 0.5 до 250 GRAM.")
        else:
            msg = "⚠️ Введите число GRAM."
        await m.answer(msg, reply_markup=back_ikb(uid))
        return

    state_buy = pending_buy.get(uid)
    mode = state_buy.get("mode", "buy") if state_buy else "buy"
    rate = get_rate(cur)
    amount = round(val * rate, 2)
    pending_buy[uid] = {"gram": val, "amount": amount, "currency": cur, "mode": mode}

    if mode == "rate":
        if lang == "ru":
            out = (f"💱 <b>Результат расчёта</b>\n\nКоличество: <b>{val} GRAM</b>\n"
                   f"Курс: 1 GRAM = {rate:.2f} RUB\nСтоимость: <b>{amount:.2f} RUB</b>")
        else:
            out = (f"💱 <b>Результат розрахунку</b>\n\nКількість: <b>{val} GRAM</b>\n"
                   f"Курс: 1 GRAM = {rate:.2f} UAH\nВартість: <b>{amount:.2f} UAH</b>")
        pending_buy.pop(uid, None)
        await m.answer(out, reply_markup=back_ikb(uid))
        return

    if lang == "ru":
        txt = (f"💎 <b>Расчёт стоимости</b>\n\nКоличество: <b>{val} GRAM</b>\n"
               f"Курс: 1 GRAM = {rate:.2f} RUB\nК оплате: <b>{amount:.2f} RUB</b>\n\nПодтвердить заявку?")
    else:
        txt = (f"💎 <b>Розрахунок вартості</b>\n\nКількість: <b>{val} GRAM</b>\n"
               f"Курс: 1 GRAM = {rate:.2f} UAH\nДо сплати: <b>{amount:.2f} UAH</b>\n\nПідтвердити заявку?")
    await m.answer(txt, reply_markup=confirm_ikb(uid))

async def expiry_worker():
    while True:
        try:
            threshold = (now_dt() - timedelta(minutes=EXPIRY_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")
            with db() as conn:
                rows = conn.execute(
                    "SELECT * FROM requests WHERE status IN ('new','checking') AND created_at <= ?",
                    (threshold,),
                ).fetchall()
            for r in rows:
                set_status(r["number"], "expired")
                lang = user_lang(r["user_id"])
                if lang == "ru":
                    msg = (f"⏱ <b>Заявка {r['number']} автоматически отменена</b>\n\n"
                           f"Оплата не поступила в течение {EXPIRY_MINUTES} минут.")
                else:
                    msg = (f"⏱ <b>Заявка {r['number']} автоматично скасована</b>\n\n"
                           f"Оплата не надійшла протягом {EXPIRY_MINUTES} хвилин.")
                try:
                    await bot.send_message(r["user_id"], msg)
                except Exception:
                    pass
                for adm in admin_ids():
                    try:
                        await bot.send_message(
                            adm,
                            f"⏱ Заявка <code>{r['number']}</code> автоматически отменена (истекло {EXPIRY_MINUTES} мин).",
                        )
                    except Exception:
                        pass
        except Exception as e:
            log.warning("expiry_worker error: %s", e)
        await asyncio.sleep(60)

# ---------- MINI APP API ----------
app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

def verify_init_data(init_data: str):
    # Упрощённая проверка: берём user_id из initData
    try:
        pairs = dict(parse_qsl(init_data))
        user_json = pairs.get("user")
        if not user_json:
            return None
        user = json.loads(user_json)
        return int(user["id"])
    except Exception:
        return None

@app.post("/api/me")
async def api_me(request: Request):
    data = await request.json()
    uid = verify_init_data(data.get("initData", ""))
    if not uid:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    ensure_user(uid, "", "")
    return {"balance": balance_of(uid)}

@app.get("/api/cases")
async def api_cases():
    return {"cases": [
        {"id": c["id"], "name": c["name"], "price": c["price"], "emoji": c["emoji"],
         "color": c["color"], "drops": [{"win": w} for _, w in c["drops"]]}
        for c in CASES
    ]}

@app.post("/api/cases/open")
async def api_case_open(request: Request):
    data = await request.json()
    uid = verify_init_data(data.get("initData", ""))
    if not uid:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    cid = data.get("case_id")
    c = case_by_id(cid)
    if not c:
        return JSONResponse({"error": "case not found"}, status_code=404)
    if balance_of(uid) < c["price"]:
        return JSONResponse({"error": "not enough balance"}, status_code=400)
    add_balance(uid, -c["price"])
    _, win = case_open(cid)
    add_balance(uid, win)
    return {"win": win, "balance": balance_of(uid), "case": c["name"]}

# === КОНЕЦ ЧАСТИ 5 ===
<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<title>GRAMM Play</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; -webkit-tap-highlight-color: transparent; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    background: #0b0d12;
    color: #ffffff;
    min-height: 100vh;
    padding-bottom: 90px;
  }
  .top {
    position: sticky; top: 0; z-index: 10;
    background: rgba(11,13,18,0.85);
    backdrop-filter: blur(20px);
    padding: 16px 20px;
    display: flex; justify-content: space-between; align-items: center;
    border-bottom: 1px solid rgba(255,255,255,0.06);
  }
  .brand { font-weight: 800; font-size: 18px; letter-spacing: 1px; }
  .balance-box {
    background: linear-gradient(135deg, #1a1d26, #12141a);
    border: 1px solid rgba(255,255,255,0.08);
    padding: 8px 14px; border-radius: 14px;
    display: flex; align-items: center; gap: 8px;
  }
  .balance-box .val { font-weight: 800; font-size: 16px; color: #fbbf24; }
  .tabs {
    display: flex; gap: 8px; padding: 16px 20px 8px;
    overflow-x: auto; scrollbar-width: none;
  }
  .tabs::-webkit-scrollbar { display: none; }
  .tab {
    background: #151821; color: #8b93a7;
    padding: 10px 18px; border-radius: 14px;
    font-weight: 600; font-size: 14px;
    white-space: nowrap; cursor: pointer;
    border: 1px solid transparent;
    transition: 0.2s;
  }
  .tab.active {
    background: linear-gradient(135deg, #6366f1, #8b5cf6);
    color: #fff; border-color: rgba(255,255,255,0.1);
  }
  .section { padding: 16px 20px; display: none; }
  .section.active { display: block; }

  /* Кейсы */
  .cases-grid {
    display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px;
  }
  .case-card {
    background: #151821; border-radius: 18px;
    padding: 18px 14px; cursor: pointer;
    border: 1px solid rgba(255,255,255,0.06);
    position: relative; overflow: hidden;
    transition: 0.2s;
  }
  .case-card:active { transform: scale(0.97); }
  .case-card .glow {
    position: absolute; top: -30px; right: -30px;
    width: 100px; height: 100px; border-radius: 50%;
    filter: blur(40px); opacity: 0.5;
  }
  .case-card .emoji { font-size: 42px; margin-bottom: 8px; display: block; }
  .case-card .name { font-weight: 700; font-size: 15px; margin-bottom: 4px; }
  .case-card .price { font-size: 13px; color: #fbbf24; font-weight: 700; }

  /* Модалка кейса */
  .modal-back {
    position: fixed; inset: 0; background: rgba(0,0,0,0.7);
    display: none; align-items: flex-end; z-index: 100;
  }
  .modal-back.show { display: flex; }
  .modal {
    background: #151821; width: 100%; border-radius: 24px 24px 0 0;
    padding: 24px 20px 32px; max-height: 80vh; overflow-y: auto;
    animation: slideUp 0.3s ease;
  }
  @keyframes slideUp { from { transform: translateY(100%); } to { transform: translateY(0); } }
  .modal h2 { font-size: 20px; margin-bottom: 6px; }
  .modal .price-tag { color: #fbbf24; font-weight: 700; margin-bottom: 16px; }
  .drops-list { margin-top: 16px; }
  .drop-row {
    display: flex; justify-content: space-between;
    background: #1c202b; padding: 12px 14px; border-radius: 12px;
    margin-bottom: 8px; font-size: 14px;
  }
  .drop-row .win { font-weight: 700; color: #10b981; }
  .btn {
    width: 100%; padding: 16px; border-radius: 16px; border: none;
    font-size: 16px; font-weight: 700; cursor: pointer;
    background: linear-gradient(135deg, #6366f1, #8b5cf6);
    color: #fff; margin-top: 16px;
    transition: 0.2s;
  }
  .btn:active { transform: scale(0.98); }
  .btn.red { background: linear-gradient(135deg, #ef4444, #dc2626); }
  .btn.green { background: linear-gradient(135deg, #10b981, #059669); }
  .btn.dark { background: #1c202b; color: #8b93a7; }
  .btn:disabled { opacity: 0.5; cursor: not-allowed; }

  /* Минёр */
  .mines-controls { margin-bottom: 16px; }
  .mines-controls label { display: block; font-size: 13px; color: #8b93a7; margin-bottom: 6px; }
  .mines-controls input, .mines-controls select {
    width: 100%; padding: 14px; border-radius: 14px;
    background: #1c202b; border: 1px solid rgba(255,255,255,0.08);
    color: #fff; font-size: 16px; margin-bottom: 12px;
  }
  .mines-grid {
    display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px;
    margin-top: 16px;
  }
  .mine-cell {
    aspect-ratio: 1; background: #1c202b; border-radius: 14px;
    display: flex; align-items: center; justify-content: center;
    font-size: 24px; cursor: pointer;
    border: 1px solid rgba(255,255,255,0.06);
    transition: 0.15s;
  }
  .mine-cell:active { transform: scale(0.95); }
  .mine-cell.opened { background: #064e3b; border-color: #10b981; }
  .mine-cell.bomb { background: #7f1d1d; border-color: #ef4444; }
  .mine-cell.disabled { pointer-events: none; }
  .mines-info {
    margin-top: 16px; padding: 14px; background: #1c202b;
    border-radius: 14px; display: flex; justify-content: space-between; font-size: 14px;
  }
  .mines-info .val { font-weight: 700; color: #fbbf24; }

  /* Апгрейдер */
  .upg-wheel-wrap {
    position: relative; width: 260px; height: 260px; margin: 20px auto;
  }
  .upg-wheel {
    width: 100%; height: 100%; border-radius: 50%;
    background: conic-gradient(#ef4444 0deg var(--win-deg, 180deg), #1c202b var(--win-deg, 180deg) 360deg);
    position: relative; transition: transform 5s cubic-bezier(0.15, 0.85, 0.25, 1);
  }
  .upg-wheel::after {
    content: ''; position: absolute; inset: 14px;
    background: #151821; border-radius: 50%;
  }
  .upg-arrow {
    position: absolute; top: -8px; left: 50%; transform: translateX(-50%);
    width: 0; height: 0; border-left: 12px solid transparent;
    border-right: 12px solid transparent; border-top: 22px solid #fbbf24;
    z-index: 5;
  }
  .upg-center {
    position: absolute; inset: 0; display: flex;
    align-items: center; justify-content: center;
    font-size: 32px; font-weight: 800; color: #fff; z-index: 4;
  }
  .upg-controls { margin-top: 16px; }
  .upg-controls label { display: block; font-size: 13px; color: #8b93a7; margin-bottom: 6px; }
  .upg-controls input {
    width: 100%; padding: 14px; border-radius: 14px;
    background: #1c202b; border: 1px solid rgba(255,255,255,0.08);
    color: #fff; font-size: 16px; margin-bottom: 12px;
  }
  .upg-presets {
    display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-bottom: 12px;
  }
  .upg-preset {
    background: #1c202b; border: 1px solid rgba(255,255,255,0.08);
    padding: 10px; border-radius: 12px; color: #fff;
    font-size: 13px; font-weight: 600; cursor: pointer;
  }
  .upg-preset.active { background: linear-gradient(135deg, #6366f1, #8b5cf6); border-color: transparent; }
  .upg-info {
    display: flex; justify-content: space-between; padding: 12px 0;
    font-size: 14px; color: #8b93a7;
  }
  .upg-info .val { color: #fbbf24; font-weight: 700; }
  .toast {
    position: fixed; bottom: 100px; left: 50%; transform: translateX(-50%);
    background: #1c202b; color: #fff; padding: 12px 24px;
    border-radius: 14px; font-size: 14px; font-weight: 600;
    z-index: 200; opacity: 0; transition: opacity 0.3s;
    border: 1px solid rgba(255,255,255,0.1);
  }
  .toast.show { opacity: 1; }
</style>
</head>
<body>

<div class="top">
  <div class="brand">GRAMM</div>
  <div class="balance-box">
    <span>💎</span>
    <span class="val" id="balance">0.00</span>
  </div>
</div>

<div class="tabs">
  <div class="tab active" data-tab="cases">🎁 Кейсы</div>
  <div class="tab" data-tab="mines">💣 Минёр</div>
  <div class="tab" data-tab="upgrade">📈 Апгрейдер</div>
</div>

<!-- Кейсы -->
<div class="section active" id="sec-cases">
  <div class="cases-grid" id="cases-grid"></div>
</div>

<!-- Минёр -->
<div class="section" id="sec-mines">
  <div class="mines-controls">
    <label>Ставка (GRAM)</label>
    <input type="number" id="mines-bet" min="0.5" max="250" step="0.1" value="1" placeholder="Например 1.5">
    <label>Количество мин (3–8)</label>
    <select id="mines-count">
      <option value="3">3 мины</option>
      <option value="4">4 мины</option>
      <option value="5">5 мин</option>
      <option value="6">6 мин</option>
      <option value="7">7 мин</option>
      <option value="8">8 мин</option>
    </select>
    <button class="btn" id="mines-start">▶️ Начать игру</button>
  </div>
  <div class="mines-grid" id="mines-grid"></div>
  <div class="mines-info" id="mines-info" style="display:none;">
    <div>Открыто: <span class="val" id="mines-opened">0</span></div>
    <div>Множитель: <span class="val" id="mines-mult">1.00x</span></div>
    <div>Выигрыш: <span class="val" id="mines-win">0.00</span></div>
  </div>
  <button class="btn green" id="mines-cashout" style="display:none;">💰 Забрать выигрыш</button>
</div>

<!-- Апгрейдер -->
<div class="section" id="sec-upgrade">
  <div class="upg-controls">
    <label>Ставка (GRAM)</label>
    <input type="number" id="upg-bet" min="0.5" step="0.1" value="1" placeholder="Например 1.5">
    <label>Целевой выигрыш (GRAM)</label>
    <input type="number" id="upg-win" min="0.5" step="0.1" value="2" placeholder="Например 2">
    <div class="upg-presets">
      <div class="upg-preset" data-chance="25">25%</div>
      <div class="upg-preset active" data-chance="33">33%</div>
      <div class="upg-preset" data-chance="50">50%</div>
      <div class="upg-preset" data-chance="75">75%</div>
    </div>
    <div class="upg-info">
      <span>Шанс победы: <span class="val" id="upg-chance-display">33%</span></span>
      <span>Выигрыш: <span class="val" id="upg-win-display">3.00</span> GRAM</span>
    </div>
    <button class="btn" id="upg-spin">🎡 Крутить</button>
  </div>
  <div class="upg-wheel-wrap">
    <div class="upg-arrow"></div>
    <div class="upg-wheel" id="upg-wheel"></div>
    <div class="upg-center" id="upg-center">🎡</div>
  </div>
</div>

<!-- Модалка кейса -->
<div class="modal-back" id="case-modal">
  <div class="modal">
    <h2 id="modal-title">Кейс</h2>
    <div class="price-tag" id="modal-price">0 GRAM</div>
    <button class="btn" id="modal-buy">🎁 Купить кейс</button>
    <button class="btn dark" id="modal-close">Закрыть</button>
    <div class="drops-list" id="modal-drops"></div>
  </div>
</div>

<div class="toast" id="toast"></div>

<script>
const tg = window.Telegram.WebApp;
tg.ready();
tg.expand();
const initData = tg.initData;

let balance = 0;
let cases = [];
let currentCase = null;

let minesActive = false;
let minesField = [];
let minesOpened = [];
let minesBet = 0;
let minesCount = 0;
let minesMultiplier = 1;

let upgTarget = 2;
let upgWin = 0;
let upgSpinning = false;

const API = window.location.origin;

async function api(path, body) {
  const res = await fetch(API + path, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ initData, ...body })
  });
  return res.json();
}

function toast(text) {
  const t = document.getElementById('toast');
  t.textContent = text;
  t.classList.add('show');
  setTimeout(() => t.classList.remove('show'), 2000);
}

function updateBalance() {
  document.getElementById('balance').textContent = balance.toFixed(2);
}

async function loadMe() {
  try {
    const res = await fetch(API + '/api/me', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ initData })
    });
    const data = await res.json();
    if (data.balance !== undefined) {
      balance = data.balance;
      updateBalance();
    }
  } catch (e) {}
}

async function loadCases() {
  try {
    const res = await fetch(API + '/api/cases');
    const data = await res.json();
    cases = data.cases || [];
    renderCases();
  } catch (e) {}
}

function renderCases() {
  const grid = document.getElementById('cases-grid');
  grid.innerHTML = '';
  cases.forEach(c => {
    const card = document.createElement('div');
    card.className = 'case-card';
    card.innerHTML = `
      <div class="glow" style="background:${c.color}"></div>
      <span class="emoji">${c.emoji}</span>
      <div class="name">${c.name}</div>
      <div class="price">${c.price} GRAM</div>
    `;
    card.onclick = () => openCaseModal(c);
    grid.appendChild(card);
  });
}

function openCaseModal(c) {
  currentCase = c;
  document.getElementById('modal-title').textContent = c.emoji + ' ' + c.name;
  document.getElementById('modal-price').textContent = c.price + ' GRAM';
  const drops = document.getElementById('modal-drops');
  drops.innerHTML = '<h3 style="margin-bottom:8px;font-size:15px;">Содержимое:</h3>';
  const uniq = [...new Set(c.drops.map(d => d.win))].sort((a,b) => a-b);
  uniq.forEach(w => {
    const row = document.createElement('div');
    row.className = 'drop-row';
    row.innerHTML = `<span>🎁 Выигрыш</span><span class="win">${w} GRAM</span>`;
    drops.appendChild(row);
  });
  document.getElementById('case-modal').classList.add('show');
}

document.getElementById('modal-close').onclick = () => {
  document.getElementById('case-modal').classList.remove('show');
};

document.getElementById('modal-buy').onclick = async () => {
  if (!currentCase) return;
  if (balance < currentCase.price) { toast('Недостаточно GRAM'); return; }
  const btn = document.getElementById('modal-buy');
  btn.disabled = true;
  try {
    const res = await api('/api/cases/open', { case_id: currentCase.id });
    if (res.error) { toast(res.error); btn.disabled = false; return; }
    balance = res.balance;
    updateBalance();
    toast(`🎉 Выигрыш: ${res.win} GRAM`);
    document.getElementById('case-modal').classList.remove('show');
  } catch (e) { toast('Ошибка'); }
  btn.disabled = false;
};

// --- Минёр ---
document.getElementById('mines-start').onclick = async () => {
  const bet = parseFloat(document.getElementById('mines-bet').value);
  const cnt = parseInt(document.getElementById('mines-count').value);
  if (isNaN(bet) || bet < 0.5) { toast('Минимальная ставка 0.5'); return; }
  if (bet > balance) { toast('Недостаточно GRAM'); return; }
  if (minesActive) return;

  minesBet = bet;
  minesCount = cnt;
  minesActive = true;
  minesOpened = [];
  minesMultiplier = 1;

  // генерируем поле на клиенте (для простоты, сервер проверит позже)
  minesField = Array(16).fill(false);
  const indices = [...Array(16).keys()];
  indices.sort(() => Math.random() - 0.5);
  for (let i = 0; i < cnt; i++) minesField[indices[i]] = true;

  renderMinesGrid();
  document.getElementById('mines-info').style.display = 'flex';
  document.getElementById('mines-cashout').style.display = 'block';
  document.getElementById('mines-opened').textContent = '0';
  document.getElementById('mines-mult').textContent = '1.00x';
  document.getElementById('mines-win').textContent = '0.00';
};

function renderMinesGrid() {
  const grid = document.getElementById('mines-grid');
  grid.innerHTML = '';
  for (let i = 0; i < 16; i++) {
    const cell = document.createElement('div');
    cell.className = 'mine-cell';
    cell.dataset.index = i;
    cell.onclick = () => openMineCell(i, cell);
    grid.appendChild(cell);
  }
}

function openMineCell(i, cell) {
  if (!minesActive || cell.classList.contains('opened') || cell.classList.contains('bomb')) return;
  if (minesField[i]) {
    cell.classList.add('bomb');
    cell.textContent = '💣';
    endMines(false);
    return;
  }
  cell.classList.add('opened');
  cell.textContent = '💎';
  minesOpened.push(i);
  const safe = 16 - minesCount;
  minesMultiplier = 1;
  for (let k = 0; k < minesOpened.length; k++) {
    minesMultiplier *= (safe - k) / (16 - k - 1);
  }
  minesMultiplier = Math.round(minesMultiplier * 0.95 * 100) / 100;
  document.getElementById('mines-opened').textContent = minesOpened.length;
  document.getElementById('mines-mult').textContent = minesMultiplier.toFixed(2) + 'x';
  document.getElementById('mines-win').textContent = (minesBet * minesMultiplier).toFixed(2);
}

function endMines(win) {
  minesActive = false;
  document.querySelectorAll('.mine-cell').forEach(c => c.classList.add('disabled'));
  document.getElementById('mines-cashout').style.display = 'none';
  if (win) {
    balance += minesBet * minesMultiplier;
    updateBalance();
    toast(`💰 Выигрыш: ${(minesBet * minesMultiplier).toFixed(2)} GRAM`);
  } else {
    balance -= minesBet;
    updateBalance();
    toast(`💣 Бомба! Потеряно ${minesBet} GRAM`);
  }
}

document.getElementById('mines-cashout').onclick = () => {
  if (!minesActive) return;
  endMines(true);
};

// --- Апгрейдер ---
document.querySelectorAll('.upg-preset').forEach(el => {
  el.onclick = () => {
    document.querySelectorAll('.upg-preset').forEach(x => x.classList.remove('active'));
    el.classList.add('active');
    const chance = parseInt(el.dataset.chance);
    const bet = parseFloat(document.getElementById('upg-bet').value) || 1;
    const win = bet / (chance / 100);
    document.getElementById('upg-win').value = win.toFixed(2);
    updateUpgDisplay();
  };
});

function updateUpgDisplay() {
  const bet = parseFloat(document.getElementById('upg-bet').value) || 0;
  const win = parseFloat(document.getElementById('upg-win').value) || 0;
  if (bet > 0 && win > 0) {
    const chance = Math.min(100, (bet / win) * 95);
    document.getElementById('upg-chance-display').textContent = chance.toFixed(1) + '%';
    document.getElementById('upg-win-display').textContent = win.toFixed(2);
    const deg = chance / 100 * 360;
    document.getElementById('upg-wheel').style.setProperty('--win-deg', deg + 'deg');
  }
}

document.getElementById('upg-bet').oninput = updateUpgDisplay;
document.getElementById('upg-win').oninput = updateUpgDisplay;

document.getElementById('upg-spin').onclick = () => {
  if (upgSpinning) return;
  const bet = parseFloat(document.getElementById('upg-bet').value) || 0;
  const win = parseFloat(document.getElementById('upg-win').value) || 0;
  if (bet < 0.5) { toast('Минимальная ставка 0.5'); return; }
  if (bet > balance) { toast('Недостаточно GRAM'); return; }
  if (win <= bet) { toast('Целевой выигрыш должен быть больше ставки'); return; }

  const chance = Math.min(100, (bet / win) * 95);
  const winDeg = chance / 100 * 360;
  const spins = 5 + Math.random() * 3;
  const angle = spins * 360 + Math.random() * 360;
  upgSpinning = true;
  const wheel = document.getElementById('upg-wheel');
  wheel.style.transition = 'transform 5s cubic-bezier(0.15, 0.85, 0.25, 1)';
  wheel.style.transform = `rotate(${angle}deg)`;
  document.getElementById('upg-center').textContent = '⏳';

  setTimeout(() => {
    const finalAngle = angle % 360;
    const isWin = finalAngle <= winDeg;
    if (isWin) {
      balance = balance - bet + win;
      updateBalance();
      toast(`🎉 Победа! +${(win - bet).toFixed(2)} GRAM`);
    } else {
      balance -= bet;
      updateBalance();
      toast(`😔 Поражение. -${bet} GRAM`);
    }
    document.getElementById('upg-center').textContent = isWin ? '✅' : '❌';
    upgSpinning = false;
    setTimeout(() => {
      wheel.style.transition = 'none';
      wheel.style.transform = 'rotate(0deg)';
      document.getElementById('upg-center').textContent = '🎡';
    }, 1500);
  }, 5100);
};

// --- Вкладки ---
document.querySelectorAll('.tab').forEach(tab => {
  tab.onclick = () => {
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    tab.classList.add('active');
    document.querySelectorAll('.section').forEach(s => s.classList.remove('active'));
    document.getElementById('sec-' + tab.dataset.tab).classList.add('active');
  };
});

// --- Старт ---
loadMe();
loadCases();
updateUpgDisplay();
</script>
</body>
</html>
