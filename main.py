
# ============================================================
# GRAMM — БОТ + МАГАЗИН + АДМИНКА + MINI APP (ФИНАЛ 2026)
# main.py — ЧАСТЬ 1 из 2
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
    ReplyKeyboardRemove,
)
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
import uvicorn
import pathlib

# ---------- ENV ----------
BOT_TOKEN = os.getenv("CLIENT_BOT_TOKEN", "") or os.getenv("BOT_TOKEN", "")
MAIN_ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
WEBAPP_URL = os.getenv("WEBAPP_URL", "")
PORT = int(os.getenv("PORT", "8080"))

ADMIN_PASSWORD = "WERIF_ADMiN_135!=END"
MAX_FAILED = 3
LOCK_HOURS = 24

DB_PATH = "gramm.db"
MIN_GRAM = 0.5          # минимум для покупки/вывода
MIN_BET = 0.05          # минимум для ставок в играх (Mini App)
MAX_GRAM = 250.0
EXPIRY_MINUTES = 30
HOUSE_EDGE = 0.05
MAX_UPGRADE_CHANCE = 0.80
ANTI_DRAIN_THRESHOLD = 0.60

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
    if abs(round(v, 2) - v) > 1e-6:
        return None, "step"
    return round(v, 2), "ok"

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
        c.execute(
            "UPDATE users SET balance = MAX(0, COALESCE(balance,0) + ?) WHERE user_id=?",
            (delta, uid),
        )

# ---------- КЕЙСЫ ----------
CASES = [
    {"id": "c005", "name": "Копейка",    "price": 0.05, "emoji": "🪙", "color": "#64748b",
     "drops": [(60, 0.0), (20, 0.03), (13, 0.05), (6, 0.10), (1, 0.25)]},
    {"id": "c01",  "name": "Мини",       "price": 0.10, "emoji": "🧧", "color": "#7c3aed",
     "drops": [(58, 0.0), (20, 0.06), (13, 0.10), (7, 0.20), (2, 0.50)]},
    {"id": "c03",  "name": "Малыш",      "price": 0.30, "emoji": "🎈", "color": "#ec4899",
     "drops": [(56, 0.0), (20, 0.18), (13, 0.30), (8, 0.60), (3, 1.50)]},
    {"id": "c05",  "name": "Старт",      "price": 0.5,  "emoji": "🎁", "color": "#4f46e5",
     "drops": [(55, 0.0), (20, 0.3), (13, 0.5), (8, 1.0), (3, 2.5), (1, 5.0)]},
    {"id": "c1",   "name": "Новичок",    "price": 1.0,  "emoji": "📦", "color": "#0ea5e9",
     "drops": [(54, 0.0), (20, 0.6), (14, 1.0), (8, 2.0), (3, 5.0), (1, 10.0)]},
    {"id": "c2",   "name": "Бронза",     "price": 2.0,  "emoji": "🥉", "color": "#b45309",
     "drops": [(53, 0.0), (20, 1.2), (14, 2.0), (8, 4.0), (4, 10.0), (1, 20.0)]},
    {"id": "c3",   "name": "Серебро",    "price": 3.0,  "emoji": "🥈", "color": "#94a3b8",
     "drops": [(52, 0.0), (20, 1.8), (14, 3.0), (8, 6.0), (4, 15.0), (2, 30.0)]},
    {"id": "c5",   "name": "Золото",     "price": 5.0,  "emoji": "🥇", "color": "#eab308",
     "drops": [(51, 0.0), (20, 3.0), (15, 5.0), (8, 10.0), (5, 25.0), (1, 50.0)]},
    {"id": "c7",   "name": "Платина",    "price": 7.0,  "emoji": "💠", "color": "#06b6d4",
     "drops": [(50, 0.0), (20, 4.2), (15, 7.0), (9, 14.0), (5, 35.0), (1, 70.0)]},
    {"id": "c10",  "name": "Алмаз",      "price": 10.0, "emoji": "💎", "color": "#3b82f6",
     "drops": [(49, 0.0), (20, 6.0), (16, 10.0), (9, 20.0), (5, 50.0), (1, 100.0)]},
    {"id": "c12",  "name": "Сапфир",     "price": 12.0, "emoji": "🔷", "color": "#1d4ed8",
     "drops": [(48, 0.0), (20, 7.2), (16, 12.0), (10, 24.0), (5, 60.0), (1, 120.0)]},
    {"id": "c13",  "name": "Изумруд",    "price": 13.0, "emoji": "🟢", "color": "#10b981",
     "drops": [(47, 0.0), (20, 7.8), (17, 13.0), (10, 26.0), (5, 65.0), (1, 130.0)]},
    {"id": "c15",  "name": "Рубин",      "price": 15.0, "emoji": "🔴", "color": "#dc2626",
     "drops": [(46, 0.0), (20, 9.0), (17, 15.0), (11, 30.0), (5, 75.0), (1, 150.0)]},
    {"id": "c20",  "name": "Легенда",    "price": 20.0, "emoji": "👑", "color": "#a855f7",
     "drops": [(45, 0.0), (20, 12.0), (18, 20.0), (11, 40.0), (5, 100.0), (1, 200.0)]},
]

def case_by_id(cid):
    for c in CASES:
        if c["id"] == cid:
            return c
    return None

def case_open(cid, uid):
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
MINES_TABLE = {
    3: [1.13, 1.27, 1.39, 1.46, 1.58, 1.71, 1.85, 2.00, 2.20, 2.45, 2.75, 3.10, 3.55],
    4: [1.19, 1.37, 1.54, 1.68, 1.85, 2.05, 2.30, 2.60, 2.95, 3.40, 3.95, 4.65, 5.60],
    5: [1.23, 1.43, 1.64, 1.82, 2.05, 2.30, 2.60, 2.98, 3.45, 4.05, 4.85, 5.90, 7.40],
    6: [1.28, 1.52, 1.75, 1.98, 2.25, 2.55, 2.92, 3.38, 3.95, 4.70, 5.70, 7.10, 9.10],
    7: [1.33, 1.60, 1.88, 2.18, 2.50, 2.88, 3.35, 3.95, 4.72, 5.75, 7.20, 9.30, 12.50],
    8: [1.37, 1.80, 2.60, 3.05, 3.70, 4.55, 5.70, 7.30, 9.60, 13.00, 18.00, 26.00, 39.00],
}

def mines_new_field(mines):
    cells = list(range(16))
    random.shuffle(cells)
    return set(cells[:mines])

def mines_multiplier(mines, opened):
    arr = MINES_TABLE.get(mines, MINES_TABLE[3])
    if opened <= 0:
        return 1.0
    return arr[min(opened - 1, len(arr) - 1)]

# ---------- АПГРЕЙДЕР ----------
def upgrade_chance(amount, win, uid=None):
    if win <= 0:
        return 0
    raw = (amount / win) * (1 - HOUSE_EDGE)
    if uid:
        bal = balance_of(uid)
        if bal > 0 and amount > bal * ANTI_DRAIN_THRESHOLD:
            raw *= 0.6
    raw *= 0.88
    return max(0.0, min(MAX_UPGRADE_CHANCE, raw))

# === КОНЕЦ ЧАСТИ 1 ===
# ============================================================
# main.py — ЧАСТЬ 2 из 2
# ============================================================

# ---------- BOT ----------
bot = Bot(token=BOT_TOKEN or "0:placeholder", default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

pending_buy = {}
awaiting_receipt = {}
awaiting_withdraw_reqs = {}  # uid -> номер заявки на вывод (ждём реквизиты клиента)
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
    url = WEBAPP_URL or ""
    if url:
        rows.insert(0, [InlineKeyboardButton(
            text=T(uid, "🎮 Открыть Mini App", "🎮 Відкрити Mini App"),
            web_app=WebAppInfo(url=url))])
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
    awaiting_withdraw_reqs.pop(uid, None)
    key = "text_welcome_ru" if user_lang(uid) == "ru" else "text_welcome_ua"
    await m.answer(get_setting(key, DEFAULT_SETTINGS[key]), reply_markup=ReplyKeyboardRemove())
    await m.answer(T(uid, "🏠 <b>Главное меню</b>", "🏠 <b>Головне меню</b>"), reply_markup=main_menu_ikb(uid))

@dp.callback_query(F.data == "m_menu")
async def c_menu(c: CallbackQuery):
    pending_buy.pop(c.from_user.id, None)
    awaiting_withdraw_reqs.pop(c.from_user.id, None)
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
    bal = float(u["balance"] or 0) if u else 0.0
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
                f"Минимум: {MIN_GRAM} GRAM\nМаксимум: {MAX_GRAM} GRAM\nШаг: 0.01 GRAM\n\n"
                "Введите количество GRAM для расчёта:")
    else:
        text = (f"💱 <b>Поточний курс</b>\n\n"
                f"1 GRAM = <b>{rate:.2f} UAH</b>\n\n"
                f"Мінімум: {MIN_GRAM} GRAM\nМаксимум: {MAX_GRAM} GRAM\nКрок: 0.01 GRAM\n\n"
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
              f"⚠️ У вас уже есть активная заявка <code>{act['number']}</code>.\nДождитесь её завершения или отмены (30 мин).",
              f"⚠️ У вас вже є активна заявка <code>{act['number']}</code>.\nДочекайтеся її завершення або скасування (30 хв)."),
            reply_markup=back_ikb(uid))
        await c.answer()
        return
    pending_buy[uid] = {"mode": "buy"}
    if user_lang(uid) == "ru":
        text = (f"💎 <b>Покупка GRAM</b>\n\n"
                f"Введите количество GRAM (от {MIN_GRAM} до {MAX_GRAM}, шаг 0.01).\n\n"
                "Примеры: <code>0.5</code>, <code>0.6</code>, <code>1.2</code>, <code>2.8</code>, <code>10.5</code>.")
    else:
        text = (f"💎 <b>Купівля GRAM</b>\n\n"
                f"Введіть кількість GRAM (від {MIN_GRAM} до {MAX_GRAM}, крок 0.01).\n\n"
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
    bal = balance_of(uid)
    if bal < MIN_GRAM:
        await c.message.edit_text(
            T(uid,
              f"⚠️ <b>Недостаточно GRAM для вывода</b>\n\n"
              f"Минимальная сумма вывода: <b>{MIN_GRAM} GRAM</b>\n"
              f"Ваш баланс: <b>{bal:.2f} GRAM</b>\n\n"
              "Пополните баланс в разделе «💎 Купить GRAM» или выиграйте в играх Mini App.",
              f"⚠️ <b>Недостатньо GRAM для виводу</b>\n\n"
              f"Мінімальна сума виводу: <b>{MIN_GRAM} GRAM</b>\n"
              f"Ваш баланс: <b>{bal:.2f} GRAM</b>\n\n"
              "Поповніть баланс у розділі «💎 Купити GRAM» або виграйте в іграх Mini App."),
            reply_markup=back_ikb(uid))
        await c.answer()
        return
    pending_buy[uid] = {"mode": "withdraw"}
    await c.message.edit_text(
        T(uid,
          f"📤 <b>Заявка на вывод</b>\n\n"
          f"Введите количество GRAM для вывода (от {MIN_GRAM} до {MAX_GRAM}, шаг 0.01).\n\n"
          f"Ваш баланс: <b>{bal:.2f} GRAM</b>.\n\n"
          "После подтверждения вы укажете <b>свои реквизиты</b> для получения средств.",
          f"📤 <b>Заявка на вивід</b>\n\n"
          f"Введіть кількість GRAM для виводу (від {MIN_GRAM} до {MAX_GRAM}, крок 0.01).\n\n"
          f"Ваш баланс: <b>{bal:.2f} GRAM</b>.\n\n"
          "Після підтвердження ви вкажете <b>свої реквізити</b> для отримання коштів."),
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

    mode = data.get("mode", "buy")
    lang = user_lang(uid)

    # Проверка баланса при выводе
    if mode == "withdraw":
        bal = balance_of(uid)
        if data["gram"] > bal:
            await c.answer(
                f"Недостаточно GRAM. Ваш баланс: {bal:.2f} GRAM",
                show_alert=True,
            )
            return

    num = create_request(uid, c.from_user.username or "", mode,
                         data["gram"], data["amount"], data["currency"])

    if mode == "withdraw":
        # Для вывода — просим реквизиты КЛИЕНТА, а не показываем реквизиты админа
        if lang == "ru":
            text = (f"✅ <b>Заявка на вывод создана</b>\n\n"
                    f"Номер: <code>{num}</code>\n"
                    f"Количество GRAM: <b>{data['gram']}</b>\n\n"
                    "💳 <b>Укажите свои реквизиты</b> для получения средств "
                    "(номер карты / кошелёк / телефон) — отправьте их следующим сообщением.\n\n"
                    "⏱ Заявка будет автоматически отменена через 30 минут, если реквизиты не будут указаны.")
        else:
            text = (f"✅ <b>Заявку на вивід створено</b>\n\n"
                    f"Номер: <code>{num}</code>\n"
                    f"Кількість GRAM: <b>{data['gram']}</b>\n\n"
                    "💳 <b>Вкажіть свої реквізити</b> для отримання коштів "
                    "(номер картки / гаманець / телефон) — надішліть їх наступним повідомленням.\n\n"
                    "⏱ Заявка автоматично скасується через 30 хвилин, якщо реквізити не будуть вказані.")
        await c.message.edit_text(text, reply_markup=back_ikb(uid))
        awaiting_withdraw_reqs[uid] = num
        await notify_new_request(num)
        await c.answer()
        return

    # Для покупки — показываем реквизиты администратора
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

# ---------- ADMIN ----------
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

def check_admin_cb(c: CallbackQuery):
    return is_admin(c.from_user.id)

async def notify_new_request(num):
    r = get_request(num)
    if not r:
        return
    rtype_label = "Пополнение" if r["type"] == "buy" else "Вывод"
    text = (f"📥 <b>Новая заявка {num}</b>\n\n"
            f"👤 @{r['username'] or '—'}\n🆔 <code>{r['user_id']}</code>\n"
            f"🧾 Тип: <b>{rtype_label}</b>\n💎 GRAM: <b>{r['gram']}</b>\n"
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

@dp.message(Command("admin", "adm"))
async def cmd_admin(m: Message):
    uid = m.from_user.id
    ensure_user(uid, m.from_user.username, m.from_user.first_name)
    if is_admin(uid):
        in_admin_panel.add(uid)
        await m.answer(
            "👋 <b>Добро пожаловать в админ-панель GRAMM</b>\n\nВыберите раздел 👇",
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
    await m.answer("🔐 <b>Вход в админ-панель</b>\n\nВведите пароль:", reply_markup=ReplyKeyboardRemove())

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
        tlabel = "Пополнение" if r["type"] == "buy" else "Вывод"
        lines.append(f"<code>{r['number']}</code> — {tlabel} — @{r['username'] or '—'} — {r['gram']} GRAM — <b>{r['status']}</b>")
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
        tlabel = "Пополнение" if r["type"] == "buy" else "Вывод"
        lines.append(f"<code>{r['number']}</code> — {tlabel} — {r['gram']} GRAM — <b>{r['status']}</b>")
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
    tlabel = "Пополнение" if r["type"] == "buy" else "Вывод"
    text = (f"📋 <b>Заявка {r['number']}</b>\n\n"
            f"👤 @{r['username'] or '—'}\n🆔 <code>{r['user_id']}</code>\n"
            f"🧾 Тип: <b>{tlabel}</b>\n💎 GRAM: <b>{r['gram']}</b>\n"
            f"💰 Сумма: <b>{r['amount']:.2f} {r['currency']}</b>\n"
            f"📈 Курс: {r['rate']:.2f} {r['currency']}\n"
            f"📌 Статус: <b>{r['status']}</b>\n"
            f"🕓 Создана: {r['created_at']}\n🔄 Обновлена: {r['updated_at']}\n")
    if r["receipt_caption"]:
        text += f"\n💬 Сообщение клиента:\n{r['receipt_caption']}"
    active = r["status"] in ("new", "checking")
    await c.message.edit_text(text, reply_markup=req_view_ikb(num, active))
    if r["receipt_file_id"]:
        try:
            await bot.send_photo(c.from_user.id, r["receipt_file_id"], caption=f"Файл по заявке {num}")
        except Exception:
            try:
                await bot.send_document(c.from_user.id, r["receipt_file_id"], caption=f"Файл по заявке {num}")
            except Exception:
                pass
    await c.answer()

@dp.callback_query(F.data.startswith("req_ok:"))
async def a_req_ok(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    num = c.data.split(":", 1)[1]
    r = get_request(num)
    if not r or r["status"] in ("confirmed", "rejected", "expired"):
        await c.answer("Заявка уже обработана", show_alert=True)
        return
    set_status(num, "confirmed", admin_id=c.from_user.id)

    # Для пополнения (buy) — начисляем GRAM. Для вывода (withdraw) — списываем GRAM с баланса.
    with db() as conn:
        if r["type"] == "withdraw":
            conn.execute(
                "UPDATE users SET balance = MAX(0, COALESCE(balance,0) - ?) WHERE user_id=?",
                (r["gram"], r["user_id"]),
            )
        else:
            conn.execute(
                "UPDATE users SET balance = COALESCE(balance,0) + ? WHERE user_id=?",
                (r["gram"], r["user_id"]),
            )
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

    if r["type"] == "withdraw":
        msg = f"✅ Вывод подтверждён. Заявка <code>{num}</code>. С вашего баланса списано <b>{r['gram']}</b> GRAM."
    else:
        msg = f"✅ Оплата подтверждена. Заявка <code>{num}</code>. GRAM зачислены на баланс."
    try:
        await bot.send_message(r["user_id"], msg)
    except Exception:
        pass

@dp.callback_query(F.data.startswith("req_no:"))
async def a_req_no(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    num = c.data.split(":", 1)[1]
    r = get_request(num)
    if not r or r["status"] in ("confirmed", "rejected", "expired"):
        await c.answer("Заявка уже обработана", show_alert=True)
        return
    set_status(num, "rejected", admin_id=c.from_user.id)
    try:
        await c.message.edit_reply_markup(reply_markup=req_view_ikb(num, False))
    except Exception:
        pass
    await c.answer("Отклонено")
    try:
        await bot.send_message(r["user_id"], f"❌ Заявка <code>{num}</code> отклонена.")
    except Exception:
        pass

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
    text = (f"👤 <b>Профиль администратора</b>\n\n🆔 <code>{uid}</code>\n👑 Роль: {role}\n\n"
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
    await c.message.edit_text(f"✅ Начислено <b>{amount} GRAM</b> пользователю <code>{uid}</code>.\nБаланс: <b>{new_bal:.2f} GRAM</b>.", reply_markup=admin_back_ikb())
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
    await c.message.edit_text("💳 <b>Реквизиты для оплаты (покупка GRAM)</b>\n\nВыберите язык:", reply_markup=InlineKeyboardMarkup(inline_keyboard=[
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
        conn.execute("UPDATE requests SET receipt_file_id=?, receipt_caption=?, status='checking', updated_at=? WHERE number=?",
                     (file_id, cap, now_iso(), num))
    await m.answer(T(uid, "✅ Чек получен и передан администратору на проверку.", "✅ Чек отримано та передано адміністратору на перевірку."), reply_markup=back_ikb(uid))
    await notify_receipt(num, file_id, cap)

@dp.message()
async def text_router(m: Message):
    uid = m.from_user.id
    text = (m.text or "").strip()
    if not text or text.startswith("/"):
        return

    # Если ждём реквизиты клиента для вывода
    w_num = awaiting_withdraw_reqs.get(uid)
    if w_num:
        r = get_request(w_num)
        if r and r["status"] in ("new", "checking"):
            with db() as conn:
                conn.execute(
                    "UPDATE requests SET receipt_caption=?, updated_at=? WHERE number=?",
                    (f"Реквизиты клиента: {text}", now_iso(), w_num),
                )
            awaiting_withdraw_reqs.pop(uid, None)
            await m.answer(
                T(uid,
                  "✅ Реквизиты получены и переданы администратору.\n\nОжидайте подтверждения вывода.",
                  "✅ Реквізити отримано та передано адміністратору.\n\nОчікуйте підтвердження виводу."),
                reply_markup=back_ikb(uid),
            )
            # Уведомим админов текстом
            for adm in admin_ids():
                try:
                    await bot.send_message(
                        adm,
                        f"📎 <b>Реквизиты клиента по заявке {w_num}</b>\n\n"
                        f"👤 @{r['username'] or '—'} — <code>{r['user_id']}</code>\n"
                        f"💎 К выводу: {r['gram']} GRAM\n\n{text}",
                        reply_markup=req_action_ikb(w_num),
                    )
                except Exception:
                    pass
        else:
            awaiting_withdraw_reqs.pop(uid, None)
        return

    state = admin_state.get(uid)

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
            await m.answer("✅ <b>Пароль верный</b>\n\n👋 <b>Добро пожаловать в админ-панель GRAMM</b>\n\nВыберите раздел 👇", reply_markup=admin_menu_ikb())
        else:
            failed = register_fail(uid)
            if failed >= MAX_FAILED:
                admin_state.pop(uid, None)
                await m.answer("⛔ Неверный пароль 3 раза. Доступ заблокирован на 24 часа.")
            else:
                left = MAX_FAILED - failed
                await m.answer(f"❌ Неверный пароль. Осталось попыток: <b>{left}</b>.")
        return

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
            await m.answer(f"💎 Подтвердите выдачу:\n\nПользователь ID: <code>{target_uid}</code>\nКоличество: <b>{amount} GRAM</b>", reply_markup=kb)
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

    lang = user_lang(uid)
    cur = user_currency(uid)
    val, err = parse_gram(text)
    if val is None:
        if err == "step":
            msg = ("⚠️ Введите сумму, кратную 0.01.\n\nПримеры: <code>0.5</code>, <code>0.6</code>, <code>1.2</code>, <code>2.8</code>, <code>10.5</code>."
                   if lang == "ru"
                   else "⚠️ Введіть суму, кратну 0.01.\n\nПриклади: <code>0.5</code>, <code>0.6</code>, <code>1.2</code>, <code>2.8</code>, <code>10.5</code>.")
        elif err == "range":
            msg = (f"⚠️ Допустимый диапазон: от {MIN_GRAM} до {MAX_GRAM} GRAM."
                   if lang == "ru"
                   else f"⚠️ Допустимий діапазон: від {MIN_GRAM} до {MAX_GRAM} GRAM.")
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

    if mode == "withdraw":
        bal = balance_of(uid)
        if val > bal:
            await m.answer(
                T(uid,
                  f"⚠️ Недостаточно GRAM для вывода.\n\nВаш баланс: <b>{bal:.2f} GRAM</b>\nЗапрошено: <b>{val} GRAM</b>.",
                  f"⚠️ Недостатньо GRAM для виводу.\n\nВаш баланс: <b>{bal:.2f} GRAM</b>\nЗапитано: <b>{val} GRAM</b>."),
                reply_markup=back_ikb(uid),
            )
            pending_buy.pop(uid, None)
            return
        if lang == "ru":
            txt = (f"📤 <b>Подтверждение вывода</b>\n\n"
                   f"Количество GRAM: <b>{val}</b>\n"
                   f"Ваш баланс: <b>{bal:.2f} GRAM</b>\n\n"
                   "После подтверждения вы укажете свои реквизиты для получения средств.\n\nПодтвердить?")
        else:
            txt = (f"📤 <b>Підтвердження виводу</b>\n\n"
                   f"Кількість GRAM: <b>{val}</b>\n"
                   f"Ваш баланс: <b>{bal:.2f} GRAM</b>\n\n"
                   "Після підтвердження ви вкажете свої реквізити для отримання коштів.\n\nПідтвердити?")
        await m.answer(txt, reply_markup=confirm_ikb(uid))
        return

    if lang == "ru":
        txt = (f"💎 <b>Расчёт стоимости</b>\n\nКоличество: <b>{val} GRAM</b>\n"
               f"Курс: 1 GRAM = {rate:.2f} RUB\nК оплате: <b>{amount:.2f} RUB</b>\n\nПодтвердить заявку?")
    else:
        txt = (f"💎 <b>Розрахунок вартості</b>\n\nКількість: <b>{val} GRAM</b>\n"
               f"Курс: 1 GRAM = {rate:.2f} UAH\nДо сплати: <b>{amount:.2f} UAH</b>\n\nПідтвердити заявку?")
    await m.answer(txt, reply_markup=confirm_ikb(uid))

# ---------- АВТООТМЕНА ----------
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
                msg = (f"⏱ <b>Заявка {r['number']} автоматически отменена</b>\n\nОплата/реквизиты не поступили в течение {EXPIRY_MINUTES} минут."
                       if lang == "ru"
                       else f"⏱ <b>Заявка {r['number']} автоматично скасована</b>\n\nОплата/реквізити не надійшли протягом {EXPIRY_MINUTES} хвилин.")
                try:
                    await bot.send_message(r["user_id"], msg)
                except Exception:
                    pass
        except Exception as e:
            log.warning("expiry_worker error: %s", e)
        await asyncio.sleep(60)

# ---------- FASTAPI ----------
app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

def verify_init_data(init_data: str):
    try:
        pairs = dict(parse_qsl(init_data))
        user_json = pairs.get("user")
        if not user_json:
            return None
        user = json.loads(user_json)
        return int(user["id"])
    except Exception:
        return None

WEBAPP_DIR = pathlib.Path(__file__).parent / "webapp"
if WEBAPP_DIR.exists():
    app.mount("/webapp", StaticFiles(directory=str(WEBAPP_DIR), html=True), name="webapp")

@app.get("/")
async def root():
    if (WEBAPP_DIR / "index.html").exists():
        return FileResponse(str(WEBAPP_DIR / "index.html"))
    return {"ok": True, "service": "GRAMM Mini App API"}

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
    _, win = case_open(cid, uid)
    add_balance(uid, win)
    return {"win": win, "balance": balance_of(uid), "case": c["name"]}

@app.post("/api/mines/start")
async def api_mines_start(request: Request):
    data = await request.json()
    uid = verify_init_data(data.get("initData", ""))
    if not uid:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    bet = float(data.get("bet", 0))
    mines = int(data.get("mines", 0))
    if bet < MIN_BET or bet > 250:
        return JSONResponse({"error": "bad bet"}, status_code=400)
    if mines < 3 or mines > 8:
        return JSONResponse({"error": "bad mines"}, status_code=400)
    if balance_of(uid) < bet:
        return JSONResponse({"error": "not enough balance"}, status_code=400)
    add_balance(uid, -bet)
    field = mines_new_field(mines)
    with db() as conn:
        conn.execute("INSERT OR REPLACE INTO mines_sessions(user_id,bet,mines,field,opened,active,created_at) VALUES(?,?,?,?,?,?,?)",
                     (uid, bet, mines, json.dumps(sorted(field)), "[]", 1, now_iso()))
    return {"ok": True, "balance": balance_of(uid), "mines": mines, "bet": bet}

@app.post("/api/mines/step")
async def api_mines_step(request: Request):
    data = await request.json()
    uid = verify_init_data(data.get("initData", ""))
    if not uid:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    cell = int(data.get("cell", -1))
    with db() as conn:
        row = conn.execute("SELECT * FROM mines_sessions WHERE user_id=?", (uid,)).fetchone()
    if not row or not row["active"]:
        return JSONResponse({"error": "no active game"}, status_code=400)
    field = set(json.loads(row["field"]))
    opened = json.loads(row["opened"])
    if cell in opened:
        return JSONResponse({"error": "already opened"}, status_code=400)
    if cell in field:
        with db() as conn:
            conn.execute("UPDATE mines_sessions SET active=0 WHERE user_id=?", (uid,))
        return {"bomb": True, "balance": balance_of(uid)}
    opened.append(cell)
    mult = mines_multiplier(row["mines"], len(opened))
    with db() as conn:
        conn.execute("UPDATE mines_sessions SET opened=? WHERE user_id=?", (json.dumps(opened), uid))
    return {"bomb": False, "multiplier": mult, "win": round(row["bet"] * mult, 2)}

@app.post("/api/mines/cashout")
async def api_mines_cashout(request: Request):
    data = await request.json()
    uid = verify_init_data(data.get("initData", ""))
    if not uid:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    with db() as conn:
        row = conn.execute("SELECT * FROM mines_sessions WHERE user_id=?", (uid,)).fetchone()
    if not row or not row["active"]:
        return JSONResponse({"error": "no active game"}, status_code=400)
    opened = json.loads(row["opened"])
    if not opened:
        return JSONResponse({"error": "no opened cells"}, status_code=400)
    mult = mines_multiplier(row["mines"], len(opened))
    win = round(row["bet"] * mult, 2)
    add_balance(uid, win)
    with db() as conn:
        conn.execute("UPDATE mines_sessions SET active=0 WHERE user_id=?", (uid,))
    return {"ok": True, "win": win, "balance": balance_of(uid)}

@app.post("/api/upgrade/spin")
async def api_upgrade_spin(request: Request):
    data = await request.json()
    uid = verify_init_data(data.get("initData", ""))
    if not uid:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    bet = float(data.get("bet", 0))
    win = float(data.get("win", 0))
    if bet < MIN_BET or bet > 250:
        return JSONResponse({"error": "bad bet"}, status_code=400)
    if win <= bet:
        return JSONResponse({"error": "win <= bet"}, status_code=400)
    if balance_of(uid) < bet:
        return JSONResponse({"error": "not enough balance"}, status_code=400)
    chance = upgrade_chance(bet, win, uid)
    if chance > MAX_UPGRADE_CHANCE:
        return JSONResponse({"error": "max chance 80%"}, status_code=400)
    roll = random.random()
    is_win = roll < chance
    if is_win:
        add_balance(uid, win - bet)
    else:
        add_balance(uid, -bet)
    return {"win": is_win, "chance": round(chance * 100, 2), "balance": balance_of(uid)}

async def run_api():
    config = uvicorn.Config(app, host="0.0.0.0", port=PORT, log_level="info")
    server = uvicorn.Server(config)
    await server.serve()

async def main():
    if not BOT_TOKEN or not MAIN_ADMIN_ID:
        raise SystemExit("Заполните CLIENT_BOT_TOKEN и ADMIN_ID в Railway Variables.")
    init_db()
    log.info("База данных инициализирована. Запуск бота и API...")
    asyncio.create_task(expiry_worker())
    await asyncio.gather(dp.start_polling(bot), run_api())

if __name__ == "__main__":
    asyncio.run(main())
