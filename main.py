# ============================================================
# GRAMM — БОТ + МАГАЗИН + АДМИНКА + MINI APP + РАССЫЛКА
# main.py — v7 (с проверкой подписки на канал)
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

CHANNEL_ID = "@gram_game_go"
CHANNEL_URL = "https://t.me/gram_game_go"

ADMIN_PASSWORD = "WERIF_ADMiN_135!=END"
MAX_FAILED = 3
LOCK_HOURS = 24

DB_PATH = "gramm.db"
MIN_GRAM = 0.5
MIN_BET = 0.05
MAX_GRAM = 250.0
MAX_GRAM_BUY = 5000.0
EXPIRY_MINUTES = 30
HOUSE_EDGE = 0.05
MAX_UPGRADE_CHANCE = 0.80
ANTI_DRAIN_THRESHOLD = 0.60
GRAM_STEP = 0.1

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
    "card_number": "0000 0000 0000 0000",
    "card_holder": "Имя Получателя",
    "channel": "",
    "support": "",
    "promo_channel": "https://t.me/gram_game_go",
    "sub_channel_url": "https://t.me/gram_game_go",
    "sub_reviews_url": "https://t.me/gram_game_go",
    "text_welcome": "✨ <b>Добро пожаловать в GRAMM</b> ✨\n\n━━━━━━━━━━━━━━━\n\n💎 <b>Премиальный сервис GRAM + игровой центр</b>\n\n🎮 В нашем Mini App тебя ждут:\n• 🎁 Кейсы с ценными призами\n• 💣 Минёр — рискни и забери выигрыш\n• 📈 Апгрейдер — испытай удачу\n• 🪙 Орёл/Решка — удвой ставку\n• 🎲 Лаки-Дайс — угадай сумму\n\n📦 Ежедневный бокс — заходи каждый день\n🎟 Промокоды — забирай бонусы\n\n━━━━━━━━━━━━━━━\n\nВыберите раздел 👇",
    "text_about": "📖 <b>Как это работает</b>\n\n━━━━━━━━━━━━━━━\n\n1️⃣ <b>Купить GRAM</b>\n   • Выберите количество (от 0.5 до 5000 GRAM)\n   • Переведите на карту\n   • Прикрепите чек и нажмите «Я оплатил»\n   • Ждите подтверждения\n\n2️⃣ <b>Играть в Mini App</b>\n   🎁 Кейсы — открывай и выигрывай\n   💣 Минёр — открывай клетки\n   📈 Апгрейдер — крути колесо\n   🪙 Орёл/Решка — удвой ставку\n   🎲 Лаки-Дайс — угадай сумму\n\n3️⃣ <b>Вывести GRAM</b>\n   • Создайте заявку на вывод\n   • Укажите TON-кошелёк или @username\n   • Дождитесь подтверждения\n\n━━━━━━━━━━━━━━━\n\n🎟 <b>Промокоды</b> — забирайте бонусы\n📦 <b>Ежедневный бокс</b> — доступен после 1-го пополнения\n\n⚠️ <i>Это развлекательная игра. GRAM — виртуальный баланс.</i>",
    "text_promo": "🎟 <b>Промокоды</b>\n\n━━━━━━━━━━━━━━━\n\nВведите промокод ниже, чтобы получить бонус GRAM.\n\n📢 Следите за новыми промокодами здесь:\n{promo_channel}",
}

DEFAULT_BUTTONS = {
    "btn_profile":       {"text": "👤 Профиль",            "enabled": 1, "photo": "", "caption": "", "cb": "m_profile"},
    "btn_buy":           {"text": "💎 Купить GRAM",         "enabled": 1, "photo": "", "caption": "", "cb": "m_buy"},
    "btn_withdraw":      {"text": "📤 Заявка на вывод",     "enabled": 1, "photo": "", "caption": "", "cb": "m_withdraw"},
    "btn_rate":          {"text": "💱 Курс GRAM",           "enabled": 1, "photo": "", "caption": "", "cb": "m_rate"},
    "btn_promo":         {"text": "🎟 Промокоды",           "enabled": 1, "photo": "", "caption": "", "cb": "m_promo"},
    "btn_my_requests":   {"text": "📋 Мои заявки",          "enabled": 1, "photo": "", "caption": "", "cb": "m_my_requests"},
    "btn_reviews":       {"text": "⭐ Отзывы",              "enabled": 1, "photo": "", "caption": "", "cb": "m_reviews"},
    "btn_channel":       {"text": "📢 Наш канал",           "enabled": 1, "photo": "", "caption": "", "cb": "m_channel"},
    "btn_support":       {"text": "🆘 Поддержка",           "enabled": 1, "photo": "", "caption": "", "cb": "m_support"},
    "btn_about":         {"text": "📖 Как это работает",    "enabled": 1, "photo": "", "caption": "", "cb": "m_about"},
}

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT, first_name TEXT,
            balance REAL DEFAULT 0, registered_at TEXT
        );
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            number TEXT UNIQUE, user_id INTEGER, username TEXT,
            type TEXT, gram REAL, amount REAL, rate REAL,
            status TEXT, receipt_file_id TEXT, receipt_caption TEXT,
            processed_by INTEGER, processed_at TEXT,
            created_at TEXT, updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS withdraw_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, username TEXT, first_name TEXT,
            rating INTEGER, text TEXT,
            withdraw_gram REAL, withdraw_amount REAL,
            request_number TEXT,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS admins (user_id INTEGER PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS admin_stats (
            admin_id INTEGER PRIMARY KEY,
            processed_count INTEGER DEFAULT 0,
            turnover_rub REAL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS admin_access (
            user_id INTEGER PRIMARY KEY, failed INTEGER DEFAULT 0, locked_until TEXT
        );
        CREATE TABLE IF NOT EXISTS mines_sessions (
            user_id INTEGER PRIMARY KEY,
            bet REAL, mines INTEGER, field TEXT, opened TEXT,
            active INTEGER DEFAULT 0, created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS game_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, game TEXT, bet REAL, win REAL,
            multiplier REAL, extra TEXT, created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS order_drafts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, gram REAL, amount REAL, rate REAL,
            receipt_file_id TEXT, receipt_caption TEXT,
            status TEXT DEFAULT 'draft',
            created_at TEXT, updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS admin_actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER, action TEXT, target TEXT, details TEXT, created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS user_bans (
            user_id INTEGER PRIMARY KEY, banned INTEGER DEFAULT 0,
            reason TEXT, banned_by INTEGER, banned_at TEXT
        );
        CREATE TABLE IF NOT EXISTS promocodes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            bonus REAL NOT NULL,
            max_uses INTEGER NOT NULL,
            uses INTEGER DEFAULT 0,
            created_by INTEGER,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS promocode_uses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL,
            user_id INTEGER NOT NULL,
            used_at TEXT,
            UNIQUE(code, user_id)
        );
        CREATE TABLE IF NOT EXISTS coin_stats (
            user_id INTEGER PRIMARY KEY,
            wins INTEGER DEFAULT 0, losses INTEGER DEFAULT 0,
            streak_win INTEGER DEFAULT 0, streak_loss INTEGER DEFAULT 0,
            total_bet REAL DEFAULT 0, total_win REAL DEFAULT 0,
            updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS dice_stats (
            user_id INTEGER PRIMARY KEY,
            wins INTEGER DEFAULT 0, losses INTEGER DEFAULT 0,
            streak_win INTEGER DEFAULT 0, streak_loss INTEGER DEFAULT 0,
            total_bet REAL DEFAULT 0, total_win REAL DEFAULT 0,
            updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS daily_boxes (
            user_id INTEGER PRIMARY KEY,
            last_claim_date TEXT,
            streak INTEGER DEFAULT 0,
            last_claim_at TEXT
        );
        CREATE TABLE IF NOT EXISTS daily_bonuses (
            user_id INTEGER PRIMARY KEY,
            bonus_percent REAL DEFAULT 0,
            expires_at TEXT
        );
        CREATE TABLE IF NOT EXISTS menu_buttons (
            key TEXT PRIMARY KEY,
            text TEXT, enabled INTEGER DEFAULT 1,
            photo TEXT, caption TEXT, cb TEXT
        );
        CREATE TABLE IF NOT EXISTS subscriptions (
            user_id INTEGER PRIMARY KEY,
            subscribed INTEGER DEFAULT 0,
            checked_at TEXT
        );
        """)
        for k, v in DEFAULT_SETTINGS.items():
            c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))
        c.execute("DELETE FROM settings WHERE key='requisites_ru'")
        for key, b in DEFAULT_BUTTONS.items():
            c.execute(
                "INSERT OR IGNORE INTO menu_buttons(key,text,enabled,photo,caption,cb) VALUES(?,?,?,?,?,?)",
                (key, b["text"], b["enabled"], b["photo"], b["caption"], b["cb"]))
        for table, col, typ in [
            ("users", "balance", "REAL DEFAULT 0"),
            ("requests", "amount", "REAL DEFAULT 0"),
            ("requests", "rate", "REAL DEFAULT 85"),
            ("requests", "processed_by", "INTEGER"),
            ("requests", "processed_at", "TEXT"),
            ("requests", "receipt_file_id", "TEXT"),
            ("requests", "receipt_caption", "TEXT"),
            ("admin_stats", "turnover_rub", "REAL DEFAULT 0"),
        ]:
            try:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
            except sqlite3.OperationalError:
                pass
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

def get_rate():
    try:
        v = float(get_setting("rate_rub", "85"))
        return v if v > 0 else 85.0
    except ValueError:
        return 85.0

def is_admin(uid):
    if uid == MAIN_ADMIN_ID:
        return True
    with db() as c:
        return bool(c.execute("SELECT 1 FROM admins WHERE user_id=?", (uid,)).fetchone())

def is_banned(uid):
    with db() as c:
        row = c.execute("SELECT banned FROM user_bans WHERE user_id=?", (uid,)).fetchone()
    return bool(row and row["banned"])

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

def create_request(uid, username, rtype, gram, amount, receipt_file_id=None, receipt_caption=None):
    num = gen_number()
    with db() as c:
        c.execute(
            "INSERT INTO requests(number,user_id,username,type,gram,amount,rate,status,receipt_file_id,receipt_caption,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (num, uid, username or "", rtype, gram, amount, get_rate(), "new", receipt_file_id, receipt_caption, now_iso(), now_iso()))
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

def parse_gram(text, max_val=MAX_GRAM, step=GRAM_STEP):
    try:
        v = float(text.replace(",", "."))
    except ValueError:
        return None, "format"
    if v < MIN_GRAM or v > max_val:
        return None, "range"
    if abs(round(v / step) * step - v) > 1e-6:
        return None, "step"
    return round(v, 2), "ok"

def admin_ids():
    with db() as c:
        ids = [r["user_id"] for r in c.execute("SELECT user_id FROM admins").fetchall()]
    if MAIN_ADMIN_ID and MAIN_ADMIN_ID not in ids:
        ids.append(MAIN_ADMIN_ID)
    return ids

def all_user_ids():
    with db() as c:
        return [r["user_id"] for r in c.execute("SELECT user_id FROM users").fetchall()]

def balance_of(uid):
    u = get_user(uid)
    return float(u["balance"] or 0) if u else 0.0

def add_balance(uid, delta):
    with db() as c:
        c.execute(
            "UPDATE users SET balance = MAX(0, COALESCE(balance,0) + ?) WHERE user_id=?",
            (delta, uid),
        )

def log_game(uid, game, bet, win, multiplier=0.0, extra=None):
    try:
        with db() as c:
            c.execute(
                "INSERT INTO game_logs(user_id,game,bet,win,multiplier,extra,created_at) VALUES(?,?,?,?,?,?,?)",
                (uid, game, bet, win, multiplier, json.dumps(extra) if extra else None, now_iso()),
            )
    except Exception as e:
        log.warning("log_game error: %s", e)

def log_admin_action(admin_id, action, target="", details=""):
    try:
        with db() as c:
            c.execute(
                "INSERT INTO admin_actions(admin_id,action,target,details,created_at) VALUES(?,?,?,?,?)",
                (admin_id, action, str(target), str(details)[:500], now_iso()),
            )
    except Exception as e:
        log.warning("log_admin_action error: %s", e)

# ---------- ПОДПИСКА НА КАНАЛ ----------
async def is_subscribed(user_id: int) -> bool:
    """Проверка подписки на канал через getChatMember."""
    try:
        member = await bot.get_chat_member(chat_id=CHANNEL_ID, user_id=user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception as e:
        log.warning("is_subscribed error for %s: %s", user_id, e)
        return False

def save_subscription(uid, subscribed: bool):
    with db() as c:
        c.execute(
            "INSERT INTO subscriptions(user_id,subscribed,checked_at) VALUES(?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET subscribed=excluded.subscribed, checked_at=excluded.checked_at",
            (uid, 1 if subscribed else 0, now_iso()))

def subscribe_ikb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 Подписаться на канал", url=CHANNEL_URL)],
        [InlineKeyboardButton(text="✅ Проверить подписку", callback_data="check_sub")],
    ])

# ---------- ЧЕРНОВИКИ ----------
def get_draft(uid):
    with db() as c:
        return c.execute("SELECT * FROM order_drafts WHERE user_id=? AND status='draft' ORDER BY id DESC LIMIT 1", (uid,)).fetchone()

def create_draft(uid, gram, amount, rate):
    with db() as c:
        c.execute("DELETE FROM order_drafts WHERE user_id=? AND status='draft'", (uid,))
        c.execute(
            "INSERT INTO order_drafts(user_id,gram,amount,rate,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
            (uid, gram, amount, rate, "draft", now_iso(), now_iso()),
        )
        return c.execute("SELECT * FROM order_drafts WHERE user_id=? ORDER BY id DESC LIMIT 1", (uid,)).fetchone()

def update_draft_receipt(draft_id, file_id, caption):
    with db() as c:
        c.execute("UPDATE order_drafts SET receipt_file_id=?, receipt_caption=?, updated_at=? WHERE id=?",
                  (file_id, caption, now_iso(), draft_id))

def close_draft(draft_id, status="closed"):
    with db() as c:
        c.execute("UPDATE order_drafts SET status=?, updated_at=? WHERE id=?", (status, now_iso(), draft_id))

def list_drafts():
    with db() as c:
        return c.execute("SELECT * FROM order_drafts WHERE status='draft' ORDER BY id DESC LIMIT 30").fetchall()

def get_requisites_text():
    card = get_setting("card_number", "0000 0000 0000 0000")
    holder = get_setting("card_holder", "Имя Получателя")
    return f"💳 <b>Номер карты:</b>\n<code>{card}</code>\n\n👤 <b>Получатель:</b>\n<b>{holder}</b>"

# ---------- ПРОМОКОДЫ ----------
def create_promo(code, bonus, max_uses, created_by):
    code = code.strip().upper()
    with db() as c:
        c.execute(
            "INSERT INTO promocodes(code,bonus,max_uses,uses,created_by,created_at) VALUES(?,?,?,0,?,?)",
            (code, bonus, max_uses, created_by, now_iso()),
        )

def get_promo(code):
    with db() as c:
        return c.execute("SELECT * FROM promocodes WHERE code=?", (code.strip().upper(),)).fetchone()

def list_promos():
    with db() as c:
        return c.execute("SELECT * FROM promocodes ORDER BY id DESC").fetchall()

def delete_promo(code):
    with db() as c:
        cur = c.execute("DELETE FROM promocodes WHERE code=?", (code.strip().upper(),))
        c.execute("DELETE FROM promocode_uses WHERE code=?", (code.strip().upper(),))
        return cur.rowcount

def activate_promo(code, uid):
    code = code.strip().upper()
    with db() as c:
        p = c.execute("SELECT * FROM promocodes WHERE code=?", (code,)).fetchone()
        if not p:
            return "not_found", 0
        if c.execute("SELECT 1 FROM promocode_uses WHERE code=? AND user_id=?", (code, uid)).fetchone():
            return "used_by_user", 0
        if p["uses"] >= p["max_uses"]:
            return "exhausted", 0
        c.execute("INSERT INTO promocode_uses(code,user_id,used_at) VALUES(?,?,?)", (code, uid, now_iso()))
        c.execute("UPDATE promocodes SET uses=uses+1 WHERE code=?", (code,))
        bonus = float(p["bonus"])
    add_balance(uid, bonus)
    return "ok", bonus

# ---------- СТАТИСТИКА ИГР ----------
def _get_stat(table, uid):
    with db() as c:
        row = c.execute(f"SELECT * FROM {table} WHERE user_id=?", (uid,)).fetchone()
        if not row:
            c.execute(f"INSERT OR IGNORE INTO {table}(user_id,updated_at) VALUES(?,?)", (uid, now_iso()))
            row = c.execute(f"SELECT * FROM {table} WHERE user_id=?", (uid,)).fetchone()
    return row

def _update_stat(table, uid, bet, win, is_win):
    row = _get_stat(table, uid)
    sw = (row["streak_win"] or 0)
    sl = (row["streak_loss"] or 0)
    if is_win:
        sw += 1; sl = 0
    else:
        sl += 1; sw = 0
    with db() as c:
        c.execute(
            f"UPDATE {table} SET wins=wins+?, losses=losses+?, streak_win=?, streak_loss=?, "
            f"total_bet=total_bet+?, total_win=total_win+?, updated_at=? WHERE user_id=?",
            (1 if is_win else 0, 0 if is_win else 1, sw, sl, bet, win if is_win else 0, now_iso(), uid))

# ---------- КНОПКИ МЕНЮ ----------
def get_menu_button(key):
    with db() as c:
        row = c.execute("SELECT * FROM menu_buttons WHERE key=?", (key,)).fetchone()
    return row

def all_menu_buttons():
    with db() as c:
        return c.execute("SELECT * FROM menu_buttons ORDER BY key").fetchall()

def set_menu_button_field(key, field, value):
    if field not in ("text", "enabled", "photo", "caption"):
        return
    with db() as c:
        c.execute(f"UPDATE menu_buttons SET {field}=? WHERE key=?", (value, key))

# ---------- ОТЗЫВЫ ПОСЛЕ ВЫВОДА ----------
def create_withdraw_review(uid, username, first_name, rating, text, withdraw_gram, withdraw_amount, request_number):
    with db() as c:
        c.execute(
            "INSERT INTO withdraw_reviews(user_id,username,first_name,rating,text,withdraw_gram,withdraw_amount,request_number,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (uid, username or "", first_name or "", rating, text or "", withdraw_gram, withdraw_amount, request_number, now_iso()))
        return c.execute("SELECT last_insert_rowid() r").fetchone()["r"]

def get_withdraw_reviews(limit=50):
    with db() as c:
        return c.execute("SELECT * FROM withdraw_reviews ORDER BY id DESC LIMIT ?", (limit,)).fetchall()

def get_withdraw_review_by_id(rid):
    with db() as c:
        return c.execute("SELECT * FROM withdraw_reviews WHERE id=?", (rid,)).fetchone()

def delete_withdraw_review(rid):
    with db() as c:
        cur = c.execute("DELETE FROM withdraw_reviews WHERE id=?", (rid,))
        return cur.rowcount

def list_all_reviews_for_admin(limit=30):
    with db() as c:
        rows = c.execute("SELECT * FROM withdraw_reviews ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        old = c.execute("SELECT * FROM reviews ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return rows, old

# ---------- КЕЙСЫ ----------
CASES = [
    {"id": "c005", "name": "Копейка",    "price": 0.05, "emoji": "🪙", "color": "#64748b",
     "drops": [(60, 0.02), (20, 0.03), (13, 0.05), (6, 0.10), (1, 0.25)]},
    {"id": "c01",  "name": "Мини",       "price": 0.10, "emoji": "🧧", "color": "#7c3aed",
     "drops": [(58, 0.03), (20, 0.06), (13, 0.10), (7, 0.20), (2, 0.50)]},
    {"id": "c03",  "name": "Малыш",      "price": 0.30, "emoji": "🎈", "color": "#ec4899",
     "drops": [(56, 0.05), (20, 0.18), (13, 0.30), (8, 0.60), (3, 1.50)]},
    {"id": "c05",  "name": "Старт",      "price": 0.5,  "emoji": "🎁", "color": "#4f46e5",
     "drops": [(55, 0.10), (20, 0.3), (13, 0.5), (8, 1.0), (3, 2.5), (1, 5.0)]},
    {"id": "c1",   "name": "Новичок",    "price": 1.0,  "emoji": "📦", "color": "#0ea5e9",
     "drops": [(54, 0.15), (20, 0.6), (14, 1.0), (8, 2.0), (3, 5.0), (1, 10.0)]},
    {"id": "c2",   "name": "Бронза",     "price": 2.0,  "emoji": "🥉", "color": "#b45309",
     "drops": [(53, 0.30), (20, 1.2), (14, 2.0), (8, 4.0), (4, 10.0), (1, 20.0)]},
    {"id": "c3",   "name": "Серебро",    "price": 3.0,  "emoji": "🥈", "color": "#94a3b8",
     "drops": [(52, 0.40), (20, 1.8), (14, 3.0), (8, 6.0), (4, 15.0), (2, 30.0)]},
    {"id": "c5",   "name": "Золото",     "price": 5.0,  "emoji": "🥇", "color": "#eab308",
     "drops": [(51, 0.70), (20, 3.0), (15, 5.0), (8, 10.0), (5, 25.0), (1, 50.0)]},
    {"id": "c7",   "name": "Платина",    "price": 7.0,  "emoji": "💠", "color": "#06b6d4",
     "drops": [(50, 1.00), (20, 4.2), (15, 7.0), (9, 14.0), (5, 35.0), (1, 70.0)]},
    {"id": "c10",  "name": "Алмаз",      "price": 10.0, "emoji": "💎", "color": "#3b82f6",
     "drops": [(49, 1.50), (20, 6.0), (16, 10.0), (9, 20.0), (5, 50.0), (1, 100.0)]},
    {"id": "c12",  "name": "Сапфир",     "price": 12.0, "emoji": "🔷", "color": "#1d4ed8",
     "drops": [(48, 1.80), (20, 7.2), (16, 12.0), (10, 24.0), (5, 60.0), (1, 120.0)]},
    {"id": "c13",  "name": "Изумруд",    "price": 13.0, "emoji": "🟢", "color": "#10b981",
     "drops": [(47, 2.00), (20, 7.8), (17, 13.0), (10, 26.0), (5, 65.0), (1, 130.0)]},
    {"id": "c15",  "name": "Рубин",      "price": 15.0, "emoji": "🔴", "color": "#dc2626",
     "drops": [(46, 2.50), (20, 9.0), (17, 15.0), (11, 30.0), (5, 75.0), (1, 150.0)]},
    {"id": "c20",  "name": "Легенда",    "price": 20.0, "emoji": "👑", "color": "#a855f7",
     "drops": [(45, 3.50), (20, 12.0), (18, 20.0), (11, 40.0), (5, 100.0), (1, 200.0)]},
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

# ============================================================
# BOT
# ============================================================
bot = Bot(token=BOT_TOKEN or "0:placeholder", default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

pending_buy = {}
awaiting_withdraw_reqs = {}
awaiting_receipt_draft = {}
awaiting_promo_input = set()
admin_state = {}
in_admin_panel = set()
broadcast_state = {}

review_state = {}
review_browse = {}

# ---------- КЛАВИАТУРЫ ----------
def main_menu_ikb():
    rows = []
    buttons = all_menu_buttons()
    btn_map = {b["key"]: b for b in buttons}
    layout = [
        ("btn_profile", "btn_buy"),
        ("btn_withdraw", "btn_rate"),
        ("btn_promo", "btn_my_requests"),
        ("btn_reviews", "btn_channel"),
        ("btn_support", "btn_about"),
    ]
    for left, right in layout:
        row = []
        for k in (left, right):
            b = btn_map.get(k)
            if b and b["enabled"]:
                row.append(InlineKeyboardButton(text=b["text"], callback_data=b["cb"]))
        if row:
            rows.append(row)
    url = WEBAPP_URL or ""
    if url:
        rows.insert(0, [InlineKeyboardButton(
            text="🎮 Открыть Mini App",
            web_app=WebAppInfo(url=url))])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def back_ikb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="m_back")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="m_menu")],
    ])

def confirm_ikb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Подтвердить заявку", callback_data="buy_confirm")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="m_menu")],
    ])

def back_to_menu_ikb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="m_menu")]
    ])

def draft_ikb(draft_id, has_receipt):
    rows = []
    if has_receipt:
        rows.append([InlineKeyboardButton(text="✅ Я оплатил — создать заявку", callback_data=f"draft_paid:{draft_id}")])
    else:
        rows.append([InlineKeyboardButton(text="📎 Прикрепить чек", callback_data=f"draft_receipt:{draft_id}")])
        rows.append([InlineKeyboardButton(text="✅ Я оплатил (сначала чек)", callback_data=f"draft_paid:{draft_id}")])
    rows.append([InlineKeyboardButton(text="🔄 Изменить сумму", callback_data="m_buy")])
    rows.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="m_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def promo_ikb():
    ch = get_setting("promo_channel", "https://t.me/gram_game_go")
    rows = [[InlineKeyboardButton(text="📢 Канал с промокодами", url=ch)]]
    rows.append([InlineKeyboardButton(text="✏️ Ввести промокод", callback_data="promo_enter")])
    rows.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="m_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def admin_menu_ikb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📥 Активные заявки", callback_data="a_active"),
         InlineKeyboardButton(text="📋 Черновики", callback_data="a_drafts")],
        [InlineKeyboardButton(text="🕓 История заявок", callback_data="a_history")],
        [InlineKeyboardButton(text="👤 Профиль", callback_data="a_profile"),
         InlineKeyboardButton(text="📊 Статистика", callback_data="a_stats")],
        [InlineKeyboardButton(text="📈 Аналитика", callback_data="a_analytics"),
         InlineKeyboardButton(text="🏆 Топ игроков", callback_data="a_top")],
        [InlineKeyboardButton(text="🔍 Найти пользователя", callback_data="a_find_user")],
        [InlineKeyboardButton(text="💎 Выдать GRAM", callback_data="a_give_gram")],
        [InlineKeyboardButton(text="💱 Курс RUB", callback_data="a_rate_rub"),
         InlineKeyboardButton(text="💳 Реквизиты", callback_data="a_reqs")],
        [InlineKeyboardButton(text="🎟 Промокоды", callback_data="a_promo")],
        [InlineKeyboardButton(text="📝 Тексты", callback_data="a_texts"),
         InlineKeyboardButton(text="🔘 Кнопки меню", callback_data="a_buttons")],
        [InlineKeyboardButton(text="⭐ Отзывы", callback_data="a_reviews"),
         InlineKeyboardButton(text="👮 Админы", callback_data="a_admins")],
        [InlineKeyboardButton(text="📢 Канал", callback_data="a_channel"),
         InlineKeyboardButton(text="🆘 Поддержка", callback_data="a_support")],
        [InlineKeyboardButton(text="🔗 Ссылки подписки", callback_data="a_sub_urls")],
        [InlineKeyboardButton(text="📜 Лог действий", callback_data="a_log")],
        [InlineKeyboardButton(text="📣 Рассылка", callback_data="a_broadcast")],
        [InlineKeyboardButton(text="🚪 Выйти из админки", callback_data="a_exit")],
    ])

def admin_back_ikb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="a_menu")]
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
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="a_menu")],
        ])
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="a_menu")]
    ])

def admin_promo_ikb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Создать промокод", callback_data="a_promo_create")],
        [InlineKeyboardButton(text="📋 Список промокодов", callback_data="a_promo_list")],
        [InlineKeyboardButton(text="🗑 Удалить промокод", callback_data="a_promo_delete")],
        [InlineKeyboardButton(text="🔗 Ссылка на канал", callback_data="a_promo_channel")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="a_menu")],
    ])

def review_stars_ikb(current_rating=None):
    stars = []
    for i in range(1, 6):
        label = "⭐" * i
        if current_rating and i == current_rating:
            label = f"✅ {label}"
        stars.append(InlineKeyboardButton(text=label, callback_data=f"rev_rate:{i}"))
    return InlineKeyboardMarkup(inline_keyboard=[
        stars,
        [InlineKeyboardButton(text="❌ Пропустить", callback_data="rev_skip_rate")],
    ])

def review_text_ikb(current_text=None):
    rows = []
    if current_text:
        rows.append([InlineKeyboardButton(text="✏️ Изменить текст", callback_data="rev_edit_text")])
    rows.append([InlineKeyboardButton(text="⏭ Пропустить", callback_data="rev_skip_text")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад к оценке", callback_data="rev_back_to_rating")])
    rows.append([InlineKeyboardButton(text="✅ Отправить отзыв", callback_data="rev_send")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def review_confirm_ikb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Изменить оценку", callback_data="rev_back_to_rating")],
        [InlineKeyboardButton(text="✏️ Изменить текст", callback_data="rev_edit_text")],
        [InlineKeyboardButton(text="✅ Отправить отзыв", callback_data="rev_send")],
    ])

# ---------- ДОСТУП ----------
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

# ---------- СТАРТ (С ПРОВЕРКОЙ ПОДПИСКИ) ----------
@dp.message(CommandStart())
async def cmd_start(m: Message):
    ensure_user(m.from_user.id, m.from_user.username, m.from_user.first_name)
    uid = m.from_user.id

    # Админы всегда имеют доступ
    if not is_admin(uid):
        if not await is_subscribed(uid):
            save_subscription(uid, False)
            await m.answer(
                "🔒 <b>Доступ ограничен</b>\n\n"
                "━━━━━━━━━━━━━━━\n\n"
                "Чтобы пользоваться ботом, подпишитесь на наш канал:\n"
                f"👉 {CHANNEL_URL}\n\n"
                "После подписки нажмите «✅ Проверить подписку».",
                reply_markup=subscribe_ikb()
            )
            return
        else:
            save_subscription(uid, True)

    # Подписан — показываем меню
    in_admin_panel.discard(uid)
    admin_state.pop(uid, None)
    pending_buy.pop(uid, None)
    awaiting_withdraw_reqs.pop(uid, None)
    awaiting_receipt_draft.pop(uid, None)
    awaiting_promo_input.discard(uid)
    review_state.pop(uid, None)
    await m.answer(get_setting("text_welcome", DEFAULT_SETTINGS["text_welcome"]), reply_markup=ReplyKeyboardRemove())
    await m.answer("🏠 <b>Главное меню</b>\n\nВыберите нужный раздел 👇", reply_markup=main_menu_ikb())

@dp.callback_query(F.data == "check_sub")
async def c_check_sub(c: CallbackQuery):
    uid = c.from_user.id
    if await is_subscribed(uid):
        save_subscription(uid, True)
        await c.message.edit_text("✅ <b>Подписка подтверждена!</b>\n\nДобро пожаловать в GRAMM 👋")
        await c.message.answer(get_setting("text_welcome", DEFAULT_SETTINGS["text_welcome"]), reply_markup=ReplyKeyboardRemove())
        await c.message.answer("🏠 <b>Главное меню</b>\n\nВыберите нужный раздел 👇", reply_markup=main_menu_ikb())
        await c.answer("Подписка подтверждена")
    else:
        save_subscription(uid, False)
        await c.answer(
            "❌ Подписка не найдена.\n\nПодпишитесь на канал и нажмите «Проверить» ещё раз.",
            show_alert=True
        )

@dp.callback_query(F.data == "m_menu")
async def c_menu(c: CallbackQuery):
    uid = c.from_user.id
    if not is_admin(uid) and not await is_subscribed(uid):
        await c.message.edit_text(
            "🔒 <b>Доступ ограничен</b>\n\nПодпишитесь на канал:",
            reply_markup=subscribe_ikb())
        await c.answer()
        return
    pending_buy.pop(uid, None)
    awaiting_withdraw_reqs.pop(uid, None)
    awaiting_receipt_draft.pop(uid, None)
    awaiting_promo_input.discard(uid)
    admin_state.pop(uid, None)
    review_state.pop(uid, None)
    await c.message.edit_text("🏠 <b>Главное меню</b>\n\nВыберите нужный раздел 👇", reply_markup=main_menu_ikb())
    await c.answer()

@dp.callback_query(F.data == "m_back")
async def c_back(c: CallbackQuery):
    uid = c.from_user.id
    if not is_admin(uid) and not await is_subscribed(uid):
        await c.message.edit_text("🔒 <b>Доступ ограничен</b>", reply_markup=subscribe_ikb())
        await c.answer()
        return
    pending_buy.pop(uid, None)
    awaiting_withdraw_reqs.pop(uid, None)
    awaiting_receipt_draft.pop(uid, None)
    awaiting_promo_input.discard(uid)
    await c.message.edit_text("🏠 <b>Главное меню</b>\n\nВыберите нужный раздел 👇", reply_markup=main_menu_ikb())
    await c.answer()

@dp.callback_query(F.data == "m_about")
async def c_about(c: CallbackQuery):
    await c.message.edit_text(get_setting("text_about", DEFAULT_SETTINGS["text_about"]), reply_markup=back_ikb())
    await c.answer()

# ---------- ПРОМОКОДЫ (КЛИЕНТ) ----------
@dp.callback_query(F.data == "m_promo")
async def c_promo(c: CallbackQuery):
    uid = c.from_user.id
    awaiting_promo_input.discard(uid)
    ch = get_setting("promo_channel", "https://t.me/gram_game_go")
    tpl = get_setting("text_promo", DEFAULT_SETTINGS["text_promo"])
    text = tpl.replace("{promo_channel}", ch)
    await c.message.edit_text(text, reply_markup=promo_ikb())
    await c.answer()

@dp.callback_query(F.data == "promo_enter")
async def c_promo_enter(c: CallbackQuery):
    uid = c.from_user.id
    awaiting_promo_input.add(uid)
    await c.message.edit_text(
        "🎟 <b>Активация промокода</b>\n"
        "━━━━━━━━━━━━━━━\n\n"
        "✏️ <b>Введите промокод</b> одним сообщением.\n\n"
        "💡 Регистр не важен — <code>gram2025</code> = <code>GRAM2025</code>.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="m_promo")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="m_menu")],
        ]))
    await c.answer()

async def handle_promo_input(m: Message, code: str):
    uid = m.from_user.id
    ensure_user(uid, m.from_user.username, m.from_user.first_name)
    status, bonus = activate_promo(code, uid)
    if status == "ok":
        await m.answer(
            f"✅ <b>Промокод активирован!</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"🎁 Вам начислено: <b>+{bonus:.2f} GRAM</b>\n"
            f"💎 Текущий баланс: <b>{balance_of(uid):.2f} GRAM</b>",
            reply_markup=back_to_menu_ikb())
    elif status == "exhausted":
        await m.answer(
            "😕 <b>Активации этого промокода закончились</b>\n\n"
            "Попробуйте другой промокод или следите за новыми в канале.",
            reply_markup=promo_ikb())
    elif status == "used_by_user":
        await m.answer(
            "⚠️ <b>Вы уже активировали этот промокод</b>\n\n"
            "Один промокод можно активировать только один раз.",
            reply_markup=promo_ikb())
    else:
        await m.answer(
            "❌ <b>Промокод не найден</b>\n\n"
            "Проверьте написание или попробуйте другой.",
            reply_markup=promo_ikb())

# ---------- ПРОФИЛЬ ----------
@dp.callback_query(F.data == "m_profile")
async def c_profile(c: CallbackQuery):
    uid = c.from_user.id
    u = get_user(uid)
    with db() as conn:
        buy_sum = conn.execute("SELECT COALESCE(SUM(gram),0) s FROM requests WHERE user_id=? AND type='buy' AND status='confirmed'", (uid,)).fetchone()["s"]
        wd_sum = conn.execute("SELECT COALESCE(SUM(gram),0) s FROM requests WHERE user_id=? AND type='withdraw' AND status='confirmed'", (uid,)).fetchone()["s"]
        games = conn.execute("SELECT COUNT(*) c, COALESCE(SUM(bet),0) b, COALESCE(SUM(win),0) w FROM game_logs WHERE user_id=?", (uid,)).fetchone()
        promos = conn.execute("SELECT COUNT(*) c FROM promocode_uses WHERE user_id=?", (uid,)).fetchone()["c"]
    bal = float(u["balance"] or 0) if u else 0.0
    text = (f"👤 <b>Профиль</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"🙋 Имя: <b>{c.from_user.full_name}</b>\n"
            f"📛 Username: @{c.from_user.username or '—'}\n"
            f"🆔 ID: <code>{uid}</code>\n"
            f"📅 Регистрация: {u['registered_at'] if u else '—'}\n\n"
            f"━━━━━━━━━━━━━━━\n"
            f"💎 <b>Баланс: {bal:.2f} GRAM</b>\n\n"
            f"━━━━━━━━━━━━━━━\n"
            f"📥 Пополнено: <b>{buy_sum:.2f} GRAM</b>\n"
            f"📤 Выведено: <b>{wd_sum:.2f} GRAM</b>\n"
            f"🎟 Промокодов: <b>{promos}</b>\n"
            f"🎮 Игр сыграно: <b>{games['c']}</b>\n"
            f"💵 Оборот в играх: <b>{games['b']:.2f} GRAM</b>\n"
            f"🏆 Выиграно: <b>{games['w']:.2f} GRAM</b>")
    await c.message.edit_text(text, reply_markup=back_ikb())
    await c.answer()

# ---------- МОИ ЗАЯВКИ ----------
@dp.callback_query(F.data == "m_my_requests")
async def c_my_requests(c: CallbackQuery):
    uid = c.from_user.id
    with db() as conn:
        rows = conn.execute("SELECT * FROM requests WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,)).fetchall()
    if not rows:
        text = "📋 <b>Мои заявки</b>\n\nПока заявок нет."
    else:
        lines = ["📋 <b>Мои заявки</b>\n"]
        icons = {"new": "🟡", "checking": "🟢", "confirmed": "✅", "rejected": "❌", "expired": "⏱"}
        for r in rows:
            tlabel = "Пополнение" if r["type"] == "buy" else "Вывод"
            icon = icons.get(r["status"], "•")
            lines.append(f"{icon} <code>{r['number']}</code>\n   {tlabel} — {r['gram']} GRAM — {r['created_at'][:16]}")
        text = "\n".join(lines)
    await c.message.edit_text(text, reply_markup=back_ikb())
    await c.answer()

# ---------- КУРС ----------
@dp.callback_query(F.data == "m_rate")
async def c_rate(c: CallbackQuery):
    uid = c.from_user.id
    rate = get_rate()
    pending_buy[uid] = {"mode": "rate"}
    text = (f"💱 <b>Калькулятор курса</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"1 GRAM = <b>{rate:.2f} RUB</b>\n\n"
            f"📏 Лимиты: от {MIN_GRAM} до {MAX_GRAM_BUY} GRAM\n"
            f"📐 Шаг: {GRAM_STEP} GRAM\n\n"
            f"✏️ <b>Введите количество GRAM</b> для расчёта.\n"
            f"Примеры: <code>0.5</code>, <code>1.2</code>, <code>10.5</code>")
    await c.message.edit_text(text, reply_markup=back_ikb())
    await c.answer()

# ---------- ПОКУПКА ----------
@dp.callback_query(F.data == "m_buy")
async def c_buy(c: CallbackQuery):
    uid = c.from_user.id
    if is_banned(uid):
        await c.message.edit_text("🚫 <b>Вы заблокированы</b>\n\nОбратитесь в поддержку.", reply_markup=back_ikb())
        await c.answer()
        return
    act = active_request_of(uid)
    if act:
        await c.message.edit_text(
            f"⚠️ <b>У вас уже есть активная заявка</b>\n\n"
            f"🔖 Номер: <code>{act['number']}</code>\n"
            f"📌 Статус: <b>{act['status']}</b>\n\n"
            f"Дождитесь её завершения (автоотмена через {EXPIRY_MINUTES} мин).",
            reply_markup=back_ikb())
        await c.answer()
        return
    pending_buy[uid] = {"mode": "buy"}
    text = (f"💎 <b>Покупка GRAM</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"✏️ <b>Введите количество GRAM</b>\n\n"
            f"📏 Лимиты: от {MIN_GRAM} до {MAX_GRAM_BUY} GRAM\n"
            f"📐 Шаг: {GRAM_STEP} GRAM\n\n"
            f"💡 Примеры: <code>0.5</code>, <code>0.7</code>, <code>0.8</code>, <code>1.2</code>, <code>10.5</code>\n\n"
            f"💱 Курс: 1 GRAM = <b>{get_rate():.2f} RUB</b>")
    await c.message.edit_text(text, reply_markup=back_ikb())
    await c.answer()

# ---------- ВЫВОД ----------
@dp.callback_query(F.data == "m_withdraw")
async def c_withdraw(c: CallbackQuery):
    uid = c.from_user.id
    if is_banned(uid):
        await c.message.edit_text("🚫 <b>Вы заблокированы</b>\n\nОбратитесь в поддержку.", reply_markup=back_ikb())
        await c.answer()
        return
    act = active_request_of(uid)
    if act:
        await c.message.edit_text(
            f"⚠️ <b>У вас уже есть активная заявка</b>\n\n🔖 Номер: <code>{act['number']}</code>",
            reply_markup=back_ikb())
        await c.answer()
        return
    bal = balance_of(uid)
    if bal < MIN_GRAM:
        await c.message.edit_text(
            f"⚠️ <b>Недостаточно GRAM для вывода</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"Минимум: <b>{MIN_GRAM} GRAM</b>\n"
            f"Ваш баланс: <b>{bal:.2f} GRAM</b>\n\n"
            "💡 Пополните баланс в разделе «💎 Купить GRAM»\n"
            "или выиграйте в играх Mini App.",
            reply_markup=back_ikb())
        await c.answer()
        return
    pending_buy[uid] = {"mode": "withdraw"}
    await c.message.edit_text(
        f"📤 <b>Заявка на вывод</b>\n"
        f"━━━━━━━━━━━━━━━\n\n"
        f"✏️ <b>Введите количество GRAM для вывода</b>\n\n"
        f"📏 Лимиты: от {MIN_GRAM} до {MAX_GRAM} GRAM\n"
        f"📐 Шаг: {GRAM_STEP} GRAM\n"
        f"💰 Ваш баланс: <b>{bal:.2f} GRAM</b>\n\n"
        f"📌 После подтверждения вы укажете <b>TON-кошелёк или @username</b>.\n\n"
        f"💡 Примеры: <code>0.5</code>, <code>1.2</code>, <code>10.5</code>",
        reply_markup=back_ikb())
    await c.answer()

# ---------- ОТЗЫВЫ (КЛИЕНТ) ----------
def format_review_card(rv, idx=None, total=None):
    stars = "⭐" * (rv["rating"] or 0) + "☆" * (5 - (rv["rating"] or 0))
    header = ""
    if idx is not None and total is not None:
        header = f"📝 <b>Отзыв {idx} из {total}</b>\n━━━━━━━━━━━━━━━\n\n"
    text = (f"{header}"
            f"{stars} <b>{rv['rating'] or 0}/5</b>\n\n"
            f"💬 <i>{rv['text'] or 'Без текста'}</i>\n\n"
            f"━━━━━━━━━━━━━━━\n"
            f"👤 @{rv['username'] or '—'}\n"
            f"📅 {rv['created_at'][:16]}\n"
            f"💎 Выведено: <b>{rv['withdraw_gram']:.2f} GRAM</b> ({rv['withdraw_amount']:.2f} RUB)")
    return text

def review_browse_ikb(idx, total):
    rows = []
    nav = []
    if idx > 0:
        nav.append(InlineKeyboardButton(text="⬅️ Предыдущий", callback_data=f"rev_browse:{idx-1}"))
    if idx < total - 1:
        nav.append(InlineKeyboardButton(text="▶️ Следующий", callback_data=f"rev_browse:{idx+1}"))
    if nav:
        rows.append(nav)
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="m_back"),
                 InlineKeyboardButton(text="🏠 Главное меню", callback_data="m_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

@dp.callback_query(F.data == "m_reviews")
async def c_reviews(c: CallbackQuery):
    uid = c.from_user.id
    reviews = get_withdraw_reviews(100)
    if not reviews:
        text = "⭐ <b>Отзывы</b>\n\n━━━━━━━━━━━━━━━\n\nПока отзывов нет. Станьте первым!"
        await c.message.edit_text(text, reply_markup=back_ikb())
        await c.answer()
        return
    review_browse[uid] = {"index": 0}
    rv = reviews[0]
    text = format_review_card(rv, idx=1, total=len(reviews))
    await c.message.edit_text(text, reply_markup=review_browse_ikb(0, len(reviews)))
    await c.answer()

@dp.callback_query(F.data.startswith("rev_browse:"))
async def c_rev_browse(c: CallbackQuery):
    uid = c.from_user.id
    idx = int(c.data.split(":", 1)[1])
    reviews = get_withdraw_reviews(100)
    if not reviews:
        await c.message.edit_text("⭐ <b>Отзывы</b>\n\nПока отзывов нет.", reply_markup=back_ikb())
        await c.answer()
        return
    if idx < 0: idx = 0
    if idx >= len(reviews): idx = len(reviews) - 1
    review_browse[uid] = {"index": idx}
    rv = reviews[idx]
    text = format_review_card(rv, idx=idx + 1, total=len(reviews))
    await c.message.edit_text(text, reply_markup=review_browse_ikb(idx, len(reviews)))
    await c.answer()

# ---------- КАНАЛ / ПОДДЕРЖКА ----------
@dp.callback_query(F.data == "m_channel")
async def c_channel(c: CallbackQuery):
    ch = get_setting("channel", "")
    text = f"📢 <b>Наш канал</b>\n\n{ch}" if ch else "📢 Канал ещё не указан."
    await c.message.edit_text(text, reply_markup=back_ikb())
    await c.answer()

@dp.callback_query(F.data == "m_support")
async def c_support(c: CallbackQuery):
    sup = get_setting("support", "")
    text = f"🆘 <b>Поддержка</b>\n\n{sup}" if sup else "🆘 Поддержка ещё не указана."
    await c.message.edit_text(text, reply_markup=back_ikb())
    await c.answer()

# ---------- ПОДТВЕРЖДЕНИЕ ЗАЯВКИ (вывод) ----------
@dp.callback_query(F.data == "buy_confirm")
async def c_buy_confirm(c: CallbackQuery):
    uid = c.from_user.id
    data = pending_buy.pop(uid, None)
    if not data or "gram" not in data:
        await c.answer("Заявка устарела. Нажмите кнопку заново.", show_alert=True)
        return
    if data.get("mode") == "rate":
        await c.message.edit_text("🏠 <b>Главное меню</b>", reply_markup=main_menu_ikb())
        await c.answer()
        return
    act = active_request_of(uid)
    if act:
        await c.answer(f"У вас уже есть активная заявка {act['number']}", show_alert=True)
        return
    mode = data.get("mode", "buy")
    if mode == "withdraw":
        bal = balance_of(uid)
        if data["gram"] > bal:
            await c.answer(f"Недостаточно GRAM. Ваш баланс: {bal:.2f} GRAM", show_alert=True)
            return
        num = create_request(uid, c.from_user.username or "", "withdraw", data["gram"], data["amount"])
        text = (f"✅ <b>Заявка на вывод создана</b>\n"
                f"━━━━━━━━━━━━━━━\n\n"
                f"🔖 Номер: <code>{num}</code>\n"
                f"💎 Количество: <b>{data['gram']} GRAM</b>\n\n"
                f"💳 <b>Отправьте TON-кошелёк или @username в Telegram</b>,\n"
                f"куда нужно отправить GRAM.\n\n"
                f"⏱ Заявка будет автоматически отменена через {EXPIRY_MINUTES} минут.")
        await c.message.edit_text(text, reply_markup=back_ikb())
        awaiting_withdraw_reqs[uid] = num
        await notify_new_request(num)
        await c.answer()
        return

# ---------- ЧЕРНОВИК ПОПОЛНЕНИЯ ----------
async def show_draft_screen(c_or_m, uid, draft):
    reqs_text = get_requisites_text()
    text = (f"🧾 <b>Черновик пополнения</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"💎 Количество: <b>{draft['gram']} GRAM</b>\n"
            f"💱 Курс: 1 GRAM = {draft['rate']:.2f} RUB\n"
            f"💰 К оплате: <b>{draft['amount']:.2f} RUB</b>\n\n"
            f"━━━━━━━━━━━━━━━\n"
            f"{reqs_text}\n\n"
            f"━━━━━━━━━━━━━━━\n"
            f"📌 <b>Порядок действий:</b>\n"
            f"1️⃣ Переведите точную сумму\n"
            f"2️⃣ Прикрепите чек (фото/файл)\n"
            f"3️⃣ Нажмите «✅ Я оплатил»\n\n"
            f"❌ Без чека заявка не будет создана.")
    has_receipt = bool(draft["receipt_file_id"])
    if has_receipt:
        text += f"\n\n✅ <b>Чек прикреплён</b> — можно нажать «Я оплатил»"
    else:
        text += f"\n\n📎 <b>Чек ещё не прикреплён</b>"
    kb = draft_ikb(draft["id"], has_receipt)
    if isinstance(c_or_m, CallbackQuery):
        await c_or_m.message.edit_text(text, reply_markup=kb)
    else:
        await c_or_m.answer(text, reply_markup=kb)

@dp.callback_query(F.data.startswith("draft_receipt:"))
async def c_draft_receipt(c: CallbackQuery):
    uid = c.from_user.id
    draft_id = int(c.data.split(":", 1)[1])
    d = get_draft(uid)
    if not d or d["id"] != draft_id:
        await c.answer("Черновик устарел", show_alert=True)
        return
    awaiting_receipt_draft[uid] = draft_id
    await c.message.answer(
        "📎 <b>Отправка чека</b>\n\n"
        "Отправьте <b>фотографию или файл чека</b> одним сообщением.")
    await c.answer()

@dp.callback_query(F.data.startswith("draft_paid:"))
async def c_draft_paid(c: CallbackQuery):
    uid = c.from_user.id
    draft_id = int(c.data.split(":", 1)[1])
    d = get_draft(uid)
    if not d or d["id"] != draft_id:
        await c.answer("Черновик устарел", show_alert=True)
        return
    if not d["receipt_file_id"]:
        await c.answer("⚠️ Сначала прикрепите чек!", show_alert=True)
        return
    if is_banned(uid):
        await c.answer("🚫 Вы заблокированы", show_alert=True)
        return
    act = active_request_of(uid)
    if act:
        await c.answer(f"У вас уже есть активная заявка {act['number']}", show_alert=True)
        return
    num = create_request(uid, c.from_user.username or "", "buy", d["gram"], d["amount"],
                         receipt_file_id=d["receipt_file_id"], receipt_caption=d["receipt_caption"])
    with db() as conn:
        conn.execute("UPDATE requests SET status='checking', updated_at=? WHERE number=?", (now_iso(), num))
    close_draft(draft_id, "converted")
    text = (f"✅ <b>Заявка создана и отправлена на проверку</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"🔖 Номер: <code>{num}</code>\n"
            f"💎 Количество: <b>{d['gram']} GRAM</b>\n"
            f"💰 Сумма: <b>{d['amount']:.2f} RUB</b>\n"
            f"📌 Статус: <b>🟢 На проверке</b>\n\n"
            f"⏱ Администратор проверит оплату.\n"
            f"Вы получите уведомление о результате.")
    await c.message.edit_text(text, reply_markup=back_ikb())
    await notify_new_request(num)
    await notify_receipt(num, d["receipt_file_id"], d["receipt_caption"] or "")
    await c.answer("Заявка создана")

# ---------- УВЕДОМЛЕНИЯ ----------
async def notify_new_request(num):
    r = get_request(num)
    if not r:
        return
    tlabel = "Пополнение" if r["type"] == "buy" else "Вывод"
    text = (f"📥 <b>Новая заявка {num}</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"👤 @{r['username'] or '—'}\n🆔 <code>{r['user_id']}</code>\n"
            f"🧾 Тип: <b>{tlabel}</b>\n💎 GRAM: <b>{r['gram']}</b>\n"
            f"💰 Сумма: <b>{r['amount']:.2f} RUB</b>\n"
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
            f"💎 {r['gram']} GRAM — <b>{r['amount']:.2f} RUB</b>\n")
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

# ---------- ВХОД В АДМИНКУ ----------
@dp.message(Command("admin", "adm"))
async def cmd_admin(m: Message):
    uid = m.from_user.id
    ensure_user(uid, m.from_user.username, m.from_user.first_name)
    if is_admin(uid):
        in_admin_panel.add(uid)
        await m.answer("👋 <b>Добро пожаловать в админ-панель GRAMM</b>\n\nВыберите раздел 👇", reply_markup=ReplyKeyboardRemove())
        await m.answer("🏠 <b>Меню админки</b>", reply_markup=admin_menu_ikb())
        return
    locked_until = is_locked(uid)
    if locked_until:
        left = locked_until - now_dt()
        hours, rem = divmod(int(left.total_seconds()), 3600)
        minutes = rem // 60
        await m.answer(f"⛔ Доступ заблокирован на {LOCK_HOURS} часов.\nОсталось: {hours} ч {minutes} мин.")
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
    await c.message.answer("🏠 <b>Главное меню</b>", reply_markup=main_menu_ikb())
    await c.answer()

# ---------- РЕДАКТОР КНОПОК МЕНЮ ----------
@dp.callback_query(F.data == "a_buttons")
async def a_buttons(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    buttons = all_menu_buttons()
    lines = ["🔘 <b>Кнопки главного меню</b>\n",
             "━━━━━━━━━━━━━━━\n",
             "<i>Нажмите на кнопку ниже — можно изменить текст, добавить фото, включить/выключить</i>\n"]
    kb_rows = []
    for b in buttons:
        status = "🟢" if b["enabled"] else "🔴"
        photo_mark = "📷" if b["photo"] else "  "
        lines.append(f"{status} {photo_mark} <code>{b['key']}</code> — {b['text']}")
        kb_rows.append([InlineKeyboardButton(
            text=f"{status} {b['text'][:35]}",
            callback_data=f"btn_edit:{b['key']}")])
    kb_rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="a_menu")])
    await c.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows))
    await c.answer()

@dp.callback_query(F.data.startswith("btn_edit:"))
async def a_btn_edit(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    key = c.data.split(":", 1)[1]
    b = get_menu_button(key)
    if not b:
        await c.answer("Кнопка не найдена", show_alert=True)
        return
    text = (f"🔘 <b>Кнопка меню</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"🔑 Ключ: <code>{b['key']}</code>\n"
            f"📝 Текст: <b>{b['text']}</b>\n"
            f"📌 Статус: <b>{'🟢 Активна' if b['enabled'] else '🔴 Выключена'}</b>\n"
            f"📷 Фото: {'✅ Прикреплено' if b['photo'] else '❌ Нет'}\n"
            f"🎯 Callback: <code>{b['cb']}</code>")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Изменить текст", callback_data=f"btn_text:{key}"),
         InlineKeyboardButton(text="📷 Добавить/заменить фото", callback_data=f"btn_photo:{key}")],
        [InlineKeyboardButton(text=("🔴 Выключить" if b["enabled"] else "🟢 Включить"), callback_data=f"btn_toggle:{key}"),
         InlineKeyboardButton(text="🗑 Удалить фото", callback_data=f"btn_photo_del:{key}")],
        [InlineKeyboardButton(text="👁 Предпросмотр", callback_data=f"btn_preview:{key}")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="a_buttons")],
    ])
    await c.message.edit_text(text, reply_markup=kb)
    await c.answer()

@dp.callback_query(F.data.startswith("btn_text:"))
async def a_btn_text(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    key = c.data.split(":", 1)[1]
    b = get_menu_button(key)
    if not b:
        await c.answer("Кнопка не найдена", show_alert=True)
        return
    admin_state[c.from_user.id] = f"btn_text:{key}"
    await c.message.edit_text(
        f"✏️ <b>Изменение текста кнопки</b>\n\n"
        f"Ключ: <code>{key}</code>\n"
        f"Сейчас: <b>{b['text']}</b>\n\n"
        f"Отправьте новый текст (можно с эмодзи):",
        reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data.startswith("btn_photo:"))
async def a_btn_photo(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    key = c.data.split(":", 1)[1]
    admin_state[c.from_user.id] = f"btn_photo:{key}"
    await c.message.edit_text(
        f"📷 <b>Прикрепление фото</b>\n\n"
        f"Ключ: <code>{key}</code>\n\n"
        f"Отправьте <b>фото</b> следующим сообщением.",
        reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data.startswith("btn_photo_del:"))
async def a_btn_photo_del(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    key = c.data.split(":", 1)[1]
    set_menu_button_field(key, "photo", "")
    log_admin_action(c.from_user.id, "btn_photo_del", key, "")
    await c.answer("Фото удалено")
    c.data = f"btn_edit:{key}"
    await a_btn_edit(c)

@dp.callback_query(F.data.startswith("btn_toggle:"))
async def a_btn_toggle(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    key = c.data.split(":", 1)[1]
    b = get_menu_button(key)
    if not b:
        await c.answer("Кнопка не найдена", show_alert=True)
        return
    new_val = 0 if b["enabled"] else 1
    set_menu_button_field(key, "enabled", new_val)
    log_admin_action(c.from_user.id, "btn_toggle", key, f"enabled={new_val}")
    await c.answer("🟢 Включена" if new_val else "🔴 Выключена")
    c.data = f"btn_edit:{key}"
    await a_btn_edit(c)

@dp.callback_query(F.data.startswith("btn_preview:"))
async def a_btn_preview(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    key = c.data.split(":", 1)[1]
    b = get_menu_button(key)
    if not b:
        await c.answer("Кнопка не найдена", show_alert=True)
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=b["text"], callback_data=b["cb"])],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data=f"btn_edit:{key}")],
    ])
    if b["photo"]:
        try:
            await c.message.answer_photo(b["photo"], caption=f"👁 <b>Предпросмотр</b> — {b['text']}", reply_markup=kb)
        except Exception:
            await c.message.answer(f"👁 <b>Предпросмотр</b>\n\n{b['text']}", reply_markup=kb)
    else:
        await c.message.answer(f"👁 <b>Предпросмотр кнопки</b>\n\n{b['text']}", reply_markup=kb)
    await c.answer()

# ---------- ПРОМОКОДЫ (АДМИН) ----------
@dp.callback_query(F.data == "a_promo")
async def a_promo(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    with db() as conn:
        active = conn.execute("SELECT COUNT(*) c, COALESCE(SUM(max_uses - uses),0) left_uses FROM promocodes WHERE uses < max_uses").fetchone()
    text = (f"🎟 <b>Промокоды</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"📋 Активных промокодов: <b>{active['c']}</b>\n"
            f"🎁 Осталось активаций: <b>{int(active['left_uses'] or 0)}</b>\n\n"
            f"🔗 Ссылка на канал: {get_setting('promo_channel', 'https://t.me/gram_game_go')}")
    await c.message.edit_text(text, reply_markup=admin_promo_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_promo_create")
async def a_promo_create(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    admin_state[c.from_user.id] = "promo_code"
    await c.message.edit_text(
        "🎟 <b>Создание промокода</b>\n"
        "━━━━━━━━━━━━━━━\n\n"
        "Шаг 1 из 3: <b>введите код промокода</b>\n\n"
        "💡 Примеры: <code>GRAM2025</code>, <code>BONUS10</code>",
        reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_promo_list")
async def a_promo_list(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    promos = list_promos()
    if not promos:
        await c.message.edit_text("🎟 Промокодов пока нет.", reply_markup=admin_promo_ikb())
        await c.answer()
        return
    lines = ["🎟 <b>Список промокодов</b>\n"]
    for p in promos:
        left = p["max_uses"] - p["uses"]
        if left > 0:
            icon = "🟢"; status = f"осталось {left}/{p['max_uses']}"
        elif left == 0:
            icon = "🔴"; status = f"закончились ({p['uses']}/{p['max_uses']})"
        else:
            icon = "⚠️"; status = f"перебор ({p['uses']}/{p['max_uses']})"
        lines.append(f"{icon} <code>{p['code']}</code> — +{p['bonus']:.2f} GRAM — {status}")
    text = "\n".join(lines) + "\n\nУдалить: /del_promo КОД"
    await c.message.edit_text(text, reply_markup=admin_promo_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_promo_delete")
async def a_promo_delete(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    admin_state[c.from_user.id] = "promo_delete"
    await c.message.edit_text(
        "🗑 <b>Удаление промокода</b>\n\nВведите код промокода:",
        reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_promo_channel")
async def a_promo_channel(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    admin_state[c.from_user.id] = "promo_channel"
    await c.message.edit_text(
        f"🔗 <b>Ссылка на канал с промокодами</b>\n\n"
        f"Сейчас: {get_setting('promo_channel', 'https://t.me/gram_game_go')}\n\n"
        f"Отправьте новую ссылку (начинается с https://):",
        reply_markup=admin_back_ikb())
    await c.answer()

@dp.message(Command("del_promo"))
async def cmd_del_promo(m: Message):
    if not is_admin(m.from_user.id):
        return
    parts = (m.text or "").split()
    if len(parts) < 2:
        await m.answer("Использование: /del_promo КОД")
        return
    code = parts[1].upper()
    cnt = delete_promo(code)
    if cnt:
        log_admin_action(m.from_user.id, "del_promo", code, "")
        await m.answer(f"✅ Промокод <code>{code}</code> удалён.", reply_markup=admin_menu_ikb())
    else:
        await m.answer("Промокод не найден.")

# ---------- ССЫЛКИ ПОДПИСКИ ----------
@dp.callback_query(F.data == "a_sub_urls")
async def a_sub_urls(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    text = (f"🔗 <b>Ссылки для подписки в Mini App</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"📢 Канал: {get_setting('sub_channel_url') or '—'}\n"
            f"⭐ Отзывы: {get_setting('sub_reviews_url') or '—'}\n\n"
            f"Выберите что изменить:")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 Канал", callback_data="a_sub_ch")],
        [InlineKeyboardButton(text="⭐ Отзывы", callback_data="a_sub_rv")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="a_menu")],
    ])
    await c.message.edit_text(text, reply_markup=kb)
    await c.answer()

@dp.callback_query(F.data == "a_sub_ch")
async def a_sub_ch(c: CallbackQuery):
    if not check_admin_cb(c): return
    admin_state[c.from_user.id] = "sub_channel_url"
    await c.message.edit_text("📢 Отправьте ссылку на канал (https://t.me/...):", reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_sub_rv")
async def a_sub_rv(c: CallbackQuery):
    if not check_admin_cb(c): return
    admin_state[c.from_user.id] = "sub_reviews_url"
    await c.message.edit_text("⭐ Отправьте ссылку на канал с отзывами (https://t.me/...):", reply_markup=admin_back_ikb())
    await c.answer()

# ---------- ЗАЯВКИ (АДМИН) ----------
@dp.callback_query(F.data == "a_active")
async def a_active(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    with db() as conn:
        rows = conn.execute("SELECT * FROM requests WHERE status IN ('new','checking') ORDER BY id DESC LIMIT 20").fetchall()
    if not rows:
        await c.message.edit_text("📥 Активных заявок нет.", reply_markup=admin_back_ikb())
        await c.answer()
        return
    lines = ["📥 <b>Активные заявки</b>\n"]
    for r in rows:
        tlabel = "Пополнение" if r["type"] == "buy" else "Вывод"
        icon = "🟢" if r["status"] == "checking" else "🟡"
        lines.append(f"{icon} <code>{r['number']}</code> — {tlabel} — @{r['username'] or '—'} — {r['gram']} GRAM")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"📋 Открыть {rows[i]['number']}", callback_data=f"req_info:{rows[i]['number']}")]
        for i in range(min(len(rows), 5))
    ] + [[InlineKeyboardButton(text="⬅️ Назад", callback_data="a_menu")]])
    await c.message.edit_text("\n".join(lines), reply_markup=kb)
    await c.answer()

@dp.callback_query(F.data == "a_history")
async def a_history(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    with db() as conn:
        rows = conn.execute("SELECT * FROM requests WHERE status IN ('confirmed','rejected','expired') ORDER BY id DESC LIMIT 20").fetchall()
    if not rows:
        await c.message.edit_text("🕓 История пуста.", reply_markup=admin_back_ikb())
        await c.answer()
        return
    lines = ["🕓 <b>История заявок</b>\n"]
    for r in rows:
        tlabel = "Пополнение" if r["type"] == "buy" else "Вывод"
        icon = {"confirmed": "✅", "rejected": "❌", "expired": "⏱"}.get(r["status"], "•")
        lines.append(f"{icon} <code>{r['number']}</code> — {tlabel} — {r['gram']} GRAM")
    await c.message.edit_text("\n".join(lines), reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_drafts")
async def a_drafts(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    drafts = list_drafts()
    if not drafts:
        await c.message.edit_text("📋 Черновиков нет.", reply_markup=admin_back_ikb())
        await c.answer()
        return
    lines = ["📋 <b>Черновики</b>\n",
             "<i>Пользователи, прикрепившие чек, но не нажавшие «Я оплатил»</i>\n"]
    for d in drafts:
        has = "📎" if d["receipt_file_id"] else "—"
        lines.append(f"{has} <code>{d['user_id']}</code> — {d['gram']} GRAM — {d['amount']:.2f} RUB — {d['created_at'][:16]}")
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
    text = (f"📋 <b>Заявка {r['number']}</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"👤 @{r['username'] or '—'}\n🆔 <code>{r['user_id']}</code>\n"
            f"🧾 Тип: <b>{tlabel}</b>\n💎 GRAM: <b>{r['gram']}</b>\n"
            f"💰 Сумма: <b>{r['amount']:.2f} RUB</b>\n"
            f"📌 Статус: <b>{r['status']}</b>\n"
            f"🕓 Создана: {r['created_at']}\n🔄 Обновлена: {r['updated_at']}\n")
    if r["receipt_caption"]:
        text += f"\n💬 Данные от клиента:\n{r['receipt_caption']}"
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
    with db() as conn:
        if r["type"] == "withdraw":
            conn.execute("UPDATE users SET balance = MAX(0, COALESCE(balance,0) - ?) WHERE user_id=?",
                         (r["gram"], r["user_id"]))
        else:
            conn.execute("UPDATE users SET balance = COALESCE(balance,0) + ? WHERE user_id=?",
                         (r["gram"], r["user_id"]))
        st = conn.execute("SELECT * FROM admin_stats WHERE admin_id=?", (c.from_user.id,)).fetchone()
        if st:
            conn.execute("UPDATE admin_stats SET processed_count=processed_count+1, turnover_rub=turnover_rub+? WHERE admin_id=?",
                         (r["amount"], c.from_user.id))
        else:
            conn.execute("INSERT INTO admin_stats(admin_id, processed_count, turnover_rub) VALUES(?,1,?)",
                         (c.from_user.id, r["amount"]))
    log_admin_action(c.from_user.id, "confirm_request", num, f"{r['type']} {r['gram']} GRAM")
    try:
        await c.message.edit_reply_markup(reply_markup=req_view_ikb(num, False))
    except Exception:
        pass
    await c.answer("Подтверждено")

    if r["type"] == "withdraw":
        msg = f"✅ <b>Вывод подтверждён</b>\n\nЗаявка <code>{num}</code>\nСписано: <b>{r['gram']} GRAM</b>"
    else:
        msg = f"✅ <b>Оплата подтверждена</b>\n\nЗаявка <code>{num}</code>\nЗачислено: <b>{r['gram']} GRAM</b>"
    try:
        await bot.send_message(r["user_id"], msg)
    except Exception:
        pass

    if r["type"] == "withdraw":
        await ask_for_review(r)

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
    log_admin_action(c.from_user.id, "reject_request", num, f"{r['type']} {r['gram']} GRAM")
    try:
        await c.message.edit_reply_markup(reply_markup=req_view_ikb(num, False))
    except Exception:
        pass
    await c.answer("Отклонено")
    try:
        await bot.send_message(r["user_id"], f"❌ <b>Заявка отклонена</b>\n\nНомер: <code>{num}</code>")
    except Exception:
        pass

# ---------- СИСТЕМА ОТЗЫВОВ ПОСЛЕ ВЫВОДА ----------
async def ask_for_review(r):
    uid = r["user_id"]
    u = get_user(uid)
    review_state[uid] = {
        "step": "rating",
        "rating": 0,
        "text": "",
        "request_number": r["number"],
        "withdraw_gram": float(r["gram"]),
        "withdraw_amount": float(r["amount"]),
        "username": r["username"] or "",
        "first_name": (u["first_name"] if u else "") or "",
        "msg_id": None,
    }
    text = (f"🎉 <b>Вывод прошёл успешно!</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"💎 Выведено: <b>{r['gram']} GRAM</b>\n"
            f"💰 Сумма: <b>{r['amount']:.2f} RUB</b>\n"
            f"🔖 Заявка: <code>{r['number']}</code>\n\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"⭐ <b>Оставьте отзыв о нашем сервисе</b>\n\n"
            f"Оцените от 1 до 5 звёзд:")
    try:
        msg = await bot.send_message(uid, text, reply_markup=review_stars_ikb())
        review_state[uid]["msg_id"] = msg.message_id
    except Exception as e:
        log.warning("Не удалось отправить запрос отзыва %s: %s", uid, e)

@dp.callback_query(F.data.startswith("rev_rate:"))
async def c_rev_rate(c: CallbackQuery):
    uid = c.from_user.id
    st = review_state.get(uid)
    if not st:
        await c.answer("Сессия отзыва истекла", show_alert=True)
        return
    rating = int(c.data.split(":", 1)[1])
    st["rating"] = rating
    st["step"] = "text"
    text = (f"⭐ <b>Ваша оценка: {rating}/5</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"✍️ <b>Напишите текст отзыва</b>\n\n"
            f"Отправьте сообщение с отзывом или нажмите «⏭ Пропустить».\n\n"
            f"Можно вернуться и изменить оценку.")
    try:
        await c.message.edit_text(text, reply_markup=review_text_ikb())
    except Exception:
        pass
    await c.answer(f"Оценка: {rating}/5")

@dp.callback_query(F.data == "rev_skip_rate")
async def c_rev_skip_rate(c: CallbackQuery):
    uid = c.from_user.id
    st = review_state.get(uid)
    if not st:
        await c.answer("Сессия отзыва истекла", show_alert=True)
        return
    st["rating"] = 0
    st["step"] = "text"
    text = (f"⏭ <b>Оценка пропущена</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"✍️ <b>Напишите текст отзыва</b>\n\n"
            f"Отправьте сообщение с отзывом или нажмите «⏭ Пропустить».")
    try:
        await c.message.edit_text(text, reply_markup=review_text_ikb())
    except Exception:
        pass
    await c.answer()

@dp.callback_query(F.data == "rev_back_to_rating")
async def c_rev_back_to_rating(c: CallbackQuery):
    uid = c.from_user.id
    st = review_state.get(uid)
    if not st:
        await c.answer("Сессия отзыва истекла", show_alert=True)
        return
    st["step"] = "rating"
    rating_line = ""
    if st["rating"]:
        rating_line = f"Текущая оценка: <b>{st['rating']}/5</b>\n\n"
    text = (f"⭐ <b>Выберите оценку</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"{rating_line}"
            f"Оцените от 1 до 5 звёзд:")
    try:
        await c.message.edit_text(text, reply_markup=review_stars_ikb(st["rating"] or None))
    except Exception:
        pass
    await c.answer()

@dp.callback_query(F.data == "rev_edit_text")
async def c_rev_edit_text(c: CallbackQuery):
    uid = c.from_user.id
    st = review_state.get(uid)
    if not st:
        await c.answer("Сессия отзыва истекла", show_alert=True)
        return
    st["step"] = "text"
    text = (f"✏️ <b>Редактирование текста</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"📝 Текущий текст:\n<i>{st['text'] or '— (пока пусто)'}</i>\n\n"
            f"Отправьте новый текст отзыва одним сообщением.")
    try:
        await c.message.edit_text(text, reply_markup=review_text_ikb(st["text"]))
    except Exception:
        pass
    await c.answer()

@dp.callback_query(F.data == "rev_skip_text")
async def c_rev_skip_text(c: CallbackQuery):
    uid = c.from_user.id
    st = review_state.get(uid)
    if not st:
        await c.answer("Сессия отзыва истекла", show_alert=True)
        return
    st["step"] = "confirm"
    stars = "⭐" * (st["rating"] or 0) + "☆" * (5 - (st["rating"] or 0))
    text = (f"📝 <b>Проверьте отзыв</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"{stars} <b>{st['rating'] or 0}/5</b>\n\n"
            f"💬 <i>{st['text'] or 'Без текста'}</i>\n\n"
            f"━━━━━━━━━━━━━━━\n"
            f"Выведено: <b>{st['withdraw_gram']:.2f} GRAM</b>\n"
            f"📅 {now_iso()[:16]}\n\n"
            f"Можно изменить оценку или текст перед отправкой.")
    try:
        await c.message.edit_text(text, reply_markup=review_confirm_ikb())
    except Exception:
        pass
    await c.answer()

@dp.callback_query(F.data == "rev_send")
async def c_rev_send(c: CallbackQuery):
    uid = c.from_user.id
    st = review_state.get(uid)
    if not st:
        await c.answer("Сессия отзыва истекла", show_alert=True)
        return
    rid = create_withdraw_review(
        uid, st["username"], st["first_name"],
        st["rating"], st["text"],
        st["withdraw_gram"], st["withdraw_amount"],
        st["request_number"])
    review_state.pop(uid, None)
    text = (f"✅ <b>Спасибо за отзыв!</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"Ваш отзыв <code>#{rid}</code> опубликован.\n"
            f"Он появится в разделе «⭐ Отзывы».")
    try:
        await c.message.edit_text(text, reply_markup=back_to_menu_ikb())
    except Exception:
        pass
    await c.answer("Отзыв отправлен 🎉")

# ---------- АНАЛИТИКА ----------
@dp.callback_query(F.data == "a_analytics")
async def a_analytics(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    periods = [("24ч", 1), ("7д", 7), ("30д", 30)]
    lines = ["📈 <b>Аналитика</b>\n"]
    with db() as conn:
        for label, days in periods:
            threshold = (now_dt() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
            buy = conn.execute("SELECT COALESCE(SUM(gram),0) s FROM requests WHERE type='buy' AND status='confirmed' AND created_at>=?", (threshold,)).fetchone()["s"]
            wd = conn.execute("SELECT COALESCE(SUM(gram),0) s FROM requests WHERE type='withdraw' AND status='confirmed' AND created_at>=?", (threshold,)).fetchone()["s"]
            games = conn.execute("SELECT COUNT(*) c, COALESCE(SUM(bet),0) b, COALESCE(SUM(win),0) w FROM game_logs WHERE created_at>=?", (threshold,)).fetchone()
            newu = conn.execute("SELECT COUNT(*) c FROM users WHERE registered_at>=?", (threshold,)).fetchone()["c"]
            lines.append(f"━━━ <b>{label}</b> ━━━\n"
                         f"📥 Пополнено: <b>{buy:.2f} GRAM</b>\n"
                         f"📤 Выведено: <b>{wd:.2f} GRAM</b>\n"
                         f"🎮 Игр: <b>{games['c']}</b> | ставки {games['b']:.2f} | выигрыш {games['w']:.2f}\n"
                         f"👥 Новых юзеров: <b>{newu}</b>\n")
    await c.message.edit_text("\n".join(lines), reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_top")
async def a_top(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    with db() as conn:
        by_bet = conn.execute(
            "SELECT user_id, COUNT(*) c, COALESCE(SUM(bet),0) b FROM game_logs GROUP BY user_id ORDER BY b DESC LIMIT 10"
        ).fetchall()
        by_win = conn.execute(
            "SELECT user_id, COUNT(*) c, COALESCE(SUM(win),0) w FROM game_logs GROUP BY user_id ORDER BY w DESC LIMIT 10"
        ).fetchall()
    lines = ["🏆 <b>Топ игроков</b>\n", "━━━ <b>По обороту</b> ━━━"]
    for i, r in enumerate(by_bet, 1):
        lines.append(f"{i}. <code>{r['user_id']}</code> — {r['b']:.2f} GRAM ({r['c']} игр)")
    lines.append("\n━━━ <b>По выигрышу</b> ━━━")
    for i, r in enumerate(by_win, 1):
        lines.append(f"{i}. <code>{r['user_id']}</code> — {r['w']:.2f} GRAM ({r['c']} игр)")
    await c.message.edit_text("\n".join(lines), reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_log")
async def a_log(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    with db() as conn:
        rows = conn.execute("SELECT * FROM admin_actions ORDER BY id DESC LIMIT 30").fetchall()
    if not rows:
        await c.message.edit_text("📜 Лог пуст.", reply_markup=admin_back_ikb())
        await c.answer()
        return
    lines = ["📜 <b>Лог действий админов</b>\n"]
    for r in rows:
        lines.append(f"• <code>{r['admin_id']}</code> — {r['action']} — {r['target']} — {r['created_at'][:16]}")
    await c.message.edit_text("\n".join(lines), reply_markup=admin_back_ikb())
    await c.answer()

# ---------- ПОИСК ПОЛЬЗОВАТЕЛЯ ----------
@dp.callback_query(F.data == "a_find_user")
async def a_find_user(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    admin_state[c.from_user.id] = "find_user"
    await c.message.edit_text(
        "🔍 <b>Поиск пользователя</b>\n\n"
        "Отправьте <b>Telegram ID</b> или <b>@username</b>:",
        reply_markup=admin_back_ikb())
    await c.answer()

async def show_user_card(c_or_m, target_uid):
    u = get_user(target_uid)
    if not u:
        txt = f"❌ Пользователь <code>{target_uid}</code> не найден."
        kb = admin_back_ikb()
        if isinstance(c_or_m, CallbackQuery):
            await c_or_m.message.edit_text(txt, reply_markup=kb)
        else:
            await c_or_m.answer(txt, reply_markup=kb)
        return
    with db() as conn:
        buy_sum = conn.execute("SELECT COALESCE(SUM(gram),0) s FROM requests WHERE user_id=? AND type='buy' AND status='confirmed'", (target_uid,)).fetchone()["s"]
        wd_sum = conn.execute("SELECT COALESCE(SUM(gram),0) s FROM requests WHERE user_id=? AND type='withdraw' AND status='confirmed'", (target_uid,)).fetchone()["s"]
        req_total = conn.execute("SELECT COUNT(*) c FROM requests WHERE user_id=?", (target_uid,)).fetchone()["c"]
        games = conn.execute(
            "SELECT game, COUNT(*) c, COALESCE(SUM(bet),0) bet, COALESCE(SUM(win),0) win FROM game_logs WHERE user_id=? GROUP BY game",
            (target_uid,)).fetchall()
        last_games = conn.execute(
            "SELECT game,bet,win,multiplier,created_at FROM game_logs WHERE user_id=? ORDER BY id DESC LIMIT 5",
            (target_uid,)).fetchall()
        ban = conn.execute("SELECT banned FROM user_bans WHERE user_id=?", (target_uid,)).fetchone()
        promos = conn.execute("SELECT code, used_at FROM promocode_uses WHERE user_id=? ORDER BY id DESC LIMIT 5", (target_uid,)).fetchall()
    banned = bool(ban and ban["banned"])
    bal = float(u["balance"] or 0)
    text = (f"👤 <b>Карточка пользователя</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"🆔 <code>{target_uid}</code>\n"
            f"🙋 {u['first_name'] or '—'}\n"
            f"📛 @{u['username'] or '—'}\n"
            f"📅 Регистрация: {u['registered_at'] or '—'}\n"
            f"🚫 Бан: <b>{'ДА' if banned else 'нет'}</b>\n\n"
            f"💎 <b>Баланс: {bal:.2f} GRAM</b>\n"
            f"📥 Пополнено: <b>{buy_sum:.2f} GRAM</b>\n"
            f"📤 Выведено: <b>{wd_sum:.2f} GRAM</b>\n"
            f"📦 Всего заявок: <b>{req_total}</b>\n\n")
    if games:
        text += "🎮 <b>Игры:</b>\n"
        gmap = {"case": "🎁 Кейсы", "mines": "💣 Минёр", "upgrade": "📈 Апгрейдер",
                "coin": "🪙 Монетка", "dice": "🎲 Кости", "daily_box": "📦 Бокс"}
        for g in games:
            text += (f"  {gmap.get(g['game'], g['game'])}: {g['c']} игр, "
                     f"ставки {g['bet']:.2f}, выигрыш {g['win']:.2f}\n")
    else:
        text += "🎮 Игр пока не было\n"
    if last_games:
        text += "\n🕓 <b>Последние игры:</b>\n"
        for lg in last_games:
            text += f"  • {lg['game']} — {lg['bet']:.2f} → {lg['win']:.2f} ({lg['created_at'][:16]})\n"
    if promos:
        text += "\n🎟 <b>Промокоды:</b>\n"
        for p in promos:
            text += f"  • <code>{p['code']}</code> — {p['used_at'][:16]}\n"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💎 Выдать GRAM", callback_data=f"give_to:{target_uid}"),
         InlineKeyboardButton(text="✏️ Изменить баланс", callback_data=f"edit_bal:{target_uid}")],
        [InlineKeyboardButton(text=("🚫 Забанить" if not banned else "✅ Разбанить"), callback_data=f"toggle_ban:{target_uid}")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="a_menu")],
    ])
    if isinstance(c_or_m, CallbackQuery):
        await c_or_m.message.edit_text(text, reply_markup=kb)
    else:
        await c_or_m.answer(text, reply_markup=kb)

@dp.callback_query(F.data.startswith("toggle_ban:"))
async def a_toggle_ban(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    target_uid = int(c.data.split(":", 1)[1])
    with db() as conn:
        row = conn.execute("SELECT banned FROM user_bans WHERE user_id=?", (target_uid,)).fetchone()
        new_state = 0 if (row and row["banned"]) else 1
        if row:
            conn.execute("UPDATE user_bans SET banned=?, banned_by=?, banned_at=? WHERE user_id=?",
                         (new_state, c.from_user.id, now_iso(), target_uid))
        else:
            conn.execute("INSERT INTO user_bans(user_id,banned,banned_by,banned_at) VALUES(?,?,?,?)",
                         (target_uid, new_state, c.from_user.id, now_iso()))
    log_admin_action(c.from_user.id, "toggle_ban", target_uid, f"new_state={new_state}")
    await c.answer("Обновлено")
    await show_user_card(c, target_uid)

@dp.callback_query(F.data.startswith("edit_bal:"))
async def a_edit_bal(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    target_uid = c.data.split(":", 1)[1]
    admin_state[c.from_user.id] = f"edit_bal_amount:{target_uid}"
    await c.message.edit_text(
        f"✏️ <b>Изменение баланса</b>\n\nПользователь: <code>{target_uid}</code>\n\n"
        "Введите <b>новый баланс</b> GRAM (можно 0 или дробное):",
        reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data.startswith("give_to:"))
async def a_give_to(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    target_uid = c.data.split(":", 1)[1]
    admin_state[c.from_user.id] = f"give_gram_amount:{target_uid}"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="+1 GRAM", callback_data=f"quick_give:{target_uid}:1"),
         InlineKeyboardButton(text="+5 GRAM", callback_data=f"quick_give:{target_uid}:5")],
        [InlineKeyboardButton(text="+10 GRAM", callback_data=f"quick_give:{target_uid}:10"),
         InlineKeyboardButton(text="+50 GRAM", callback_data=f"quick_give:{target_uid}:50")],
        [InlineKeyboardButton(text="✏️ Ввести вручную", callback_data=f"manual_give:{target_uid}")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="a_menu")],
    ])
    await c.message.edit_text(
        f"💎 <b>Выдача GRAM</b>\n\nПользователь: <code>{target_uid}</code>\n\n"
        "Выберите пресет или введите вручную:",
        reply_markup=kb)
    await c.answer()

@dp.callback_query(F.data.startswith("manual_give:"))
async def a_manual_give(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    target_uid = c.data.split(":", 1)[1]
    admin_state[c.from_user.id] = f"give_gram_amount:{target_uid}"
    await c.message.edit_text(
        f"💎 <b>Выдача GRAM</b>\n\nПользователь: <code>{target_uid}</code>\n\n"
        "Введите количество GRAM (можно дробное, например 12.5):",
        reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data.startswith("quick_give:"))
async def a_quick_give(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    _, uid_s, amt_s = c.data.split(":")
    uid = int(uid_s)
    amount = float(amt_s)
    with db() as conn:
        u = conn.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
        if not u:
            await c.answer("Пользователь не найден", show_alert=True)
            return
        new_bal = (u["balance"] or 0) + amount
        conn.execute("UPDATE users SET balance = COALESCE(balance,0) + ? WHERE user_id=?", (amount, uid))
    log_admin_action(c.from_user.id, "quick_give", uid, f"+{amount} GRAM")
    await c.message.edit_text(f"✅ Начислено <b>{amount} GRAM</b> пользователю <code>{uid}</code>.\nБаланс: <b>{new_bal:.2f} GRAM</b>.", reply_markup=admin_back_ikb())
    try:
        await bot.send_message(uid, f"💎 Вам начислено <b>{amount} GRAM</b> на баланс.")
    except Exception:
        pass
    await c.answer()

# ---------- ПРОЧЕЕ В АДМИНКЕ ----------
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
    role = "👑 Главный администратор" if uid == MAIN_ADMIN_ID else "👤 Администратор"
    text = (f"👤 <b>Профиль администратора</b>\n\n"
            f"🆔 <code>{uid}</code>\n"
            f"👑 Роль: {role}\n\n"
            f"📦 Обработано заявок: <b>{cnt}</b>\n"
            f"💰 Оборот RUB: <b>{tr_rub:.2f} RUB</b>")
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
        games = conn.execute("SELECT game, COUNT(*) c, COALESCE(SUM(bet),0) b, COALESCE(SUM(win),0) w FROM game_logs GROUP BY game").fetchall()
        total_buy = conn.execute("SELECT COALESCE(SUM(gram),0) s FROM requests WHERE type='buy' AND status='confirmed'").fetchone()["s"]
        total_wd = conn.execute("SELECT COALESCE(SUM(gram),0) s FROM requests WHERE type='withdraw' AND status='confirmed'").fetchone()["s"]
        total_bal = conn.execute("SELECT COALESCE(SUM(balance),0) s FROM users").fetchone()["s"]
        promo_cnt = conn.execute("SELECT COUNT(*) c FROM promocodes").fetchone()["c"]
        promo_used = conn.execute("SELECT COUNT(*) c FROM promocode_uses").fetchone()["c"]
        reviews_cnt = conn.execute("SELECT COUNT(*) c FROM withdraw_reviews").fetchone()["c"]
    text = (f"📊 <b>Статистика</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"👥 Пользователей: <b>{tu}</b>\n"
            f"💎 Суммарный баланс: <b>{total_bal:.2f} GRAM</b>\n\n"
            f"📦 Всего заявок: <b>{tr}</b>\n"
            f"📥 Активных: <b>{ac}</b>\n"
            f"✅ Подтверждено: <b>{cf}</b>\n"
            f"❌ Отклонено: <b>{rj}</b>\n"
            f"⏱ Автоотменено: <b>{ex}</b>\n"
            f"📅 За сегодня: <b>{td}</b>\n\n"
            f"📥 Пополнено: <b>{total_buy:.2f} GRAM</b>\n"
            f"📤 Выведено: <b>{total_wd:.2f} GRAM</b>\n\n"
            f"🎟 Промокодов: <b>{promo_cnt}</b> | активаций: <b>{promo_used}</b>\n"
            f"⭐ Отзывов: <b>{reviews_cnt}</b>\n\n")
    if games:
        text += "🎮 <b>Игры:</b>\n"
        gmap = {"case": "🎁 Кейсы", "mines": "💣 Минёр", "upgrade": "📈 Апгрейдер",
                "coin": "🪙 Монетка", "dice": "🎲 Кости", "daily_box": "📦 Бокс"}
        for g in games:
            text += f"  {gmap.get(g['game'], g['game'])}: {g['c']} игр, ставки {g['b']:.2f}, выигрыш {g['w']:.2f}\n"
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
    log_admin_action(c.from_user.id, "give_gram", uid, f"+{amount} GRAM")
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
    await c.message.edit_text(f"💱 Текущий курс: 1 GRAM = <b>{get_rate():.2f} RUB</b>\n\nВведите новый курс:", reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_reqs")
async def a_reqs(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    card = get_setting("card_number", "0000 0000 0000 0000")
    holder = get_setting("card_holder", "Имя Получателя")
    text = (f"💳 <b>Настройка реквизитов</b>\n"
            f"━━━━━━━━━━━━━━━\n\n"
            f"💳 Карта: <code>{card}</code>\n"
            f"👤 Получатель: <b>{holder}</b>\n\n"
            f"━━━━━━━━━━━━━━━\n"
            f"<b>Важно:</b> комментарий к переводу бот пишет сам —\n"
            f"указывает «укажите номер заявки».\n\n"
            f"Выберите, что изменить:")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Изменить номер карты", callback_data="a_edit_card")],
        [InlineKeyboardButton(text="👤 Изменить получателя", callback_data="a_edit_holder")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="a_menu")],
    ])
    await c.message.edit_text(text, reply_markup=kb)
    await c.answer()

@dp.callback_query(F.data == "a_edit_card")
async def a_edit_card(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    admin_state[c.from_user.id] = "card_number"
    await c.message.edit_text(
        f"💳 Текущий номер карты: <code>{get_setting('card_number')}</code>\n\nВведите новый номер карты:",
        reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_edit_holder")
async def a_edit_holder(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    admin_state[c.from_user.id] = "card_holder"
    await c.message.edit_text(
        f"👤 Текущий получатель: <b>{get_setting('card_holder')}</b>\n\nВведите новое имя получателя:",
        reply_markup=admin_back_ikb())
    await c.answer()

@dp.callback_query(F.data == "a_texts")
async def a_texts(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    await c.message.edit_text("📝 <b>Тексты бота</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Приветствие", callback_data="t_welcome")],
        [InlineKeyboardButton(text="Как это работает", callback_data="t_about")],
        [InlineKeyboardButton(text="Промокоды", callback_data="t_promo")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="a_menu")],
    ]))
    await c.answer()

@dp.callback_query(F.data.startswith("t_"))
async def a_text_edit(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    key_map = {"t_welcome": "text_welcome", "t_about": "text_about", "t_promo": "text_promo"}
    setting_key = key_map.get(c.data, "text_welcome")
    admin_state[c.from_user.id] = setting_key
    cur = get_setting(setting_key, DEFAULT_SETTINGS.get(setting_key, ""))
    note = ""
    if setting_key == "text_promo":
        note = "\n\n💡 Используйте <code>{promo_channel}</code> для подстановки ссылки."
    await c.message.edit_text(f"Текущий текст:\n\n{cur}{note}\n\nОтправьте новый текст:", reply_markup=admin_back_ikb())
    await c.answer()

# ---------- ОТЗЫВЫ (АДМИН) ----------
@dp.callback_query(F.data == "a_reviews")
async def a_reviews(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    wd_reviews, old_reviews = list_all_reviews_for_admin(30)
    if not wd_reviews and not old_reviews:
        text = "⭐ <b>Отзывы</b>\n\nПока отзывов нет."
        await c.message.edit_text(text, reply_markup=admin_back_ikb())
        await c.answer()
        return

    lines = ["⭐ <b>Отзывы клиентов</b>\n",
             "━━━━━━━━━━━━━━━\n"]
    kb_rows = []

    if wd_reviews:
        lines.append("\n💎 <b>Отзывы после вывода:</b>\n")
        for r in wd_reviews[:15]:
            stars = "⭐" * (r["rating"] or 0)
            lines.append(
                f"#{r['id']} | {stars} ({r['rating'] or 0}/5) | @{r['username'] or '—'} | "
                f"вывел {r['withdraw_gram']:.2f} GRAM | {r['created_at'][:16]}\n"
                f"   💬 {r['text'][:60] if r['text'] else '— (без текста)'}"
            )
            kb_rows.append([InlineKeyboardButton(
                text=f"🗑 Удалить #{r['id']} ({r['rating'] or 0}⭐ @{r['username'] or '—'})",
                callback_data=f"rev_admin_del:{r['id']}")])

    if old_reviews:
        lines.append("\n📝 <b>Старые отзывы (из админки):</b>\n")
        for r in old_reviews[:10]:
            lines.append(f"#{r['id']}: {r['text'][:80]}")

    lines.append("\n💡 Удалить вручную: /del_review ID (старые) или /del_wrev ID (новые)")

    kb_rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="a_menu")])
    await c.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows))
    await c.answer()

@dp.callback_query(F.data.startswith("rev_admin_del:"))
async def a_rev_admin_del(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    rid = int(c.data.split(":", 1)[1])
    cnt = delete_withdraw_review(rid)
    if cnt:
        log_admin_action(c.from_user.id, "del_withdraw_review", rid, "")
        await c.answer(f"🗑 Отзыв #{rid} удалён")
    else:
        await c.answer("Отзыв не найден", show_alert=True)
    c.data = "a_reviews"
    await a_reviews(c)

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
    log_admin_action(m.from_user.id, "add_admin", new_id, "")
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
        log_admin_action(m.from_user.id, "del_admin", target, "")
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
        await m.answer(f"✅ Старый отзыв #{rid} удалён.", reply_markup=admin_menu_ikb())
    else:
        await m.answer("Отзыв не найден.")

@dp.message(Command("del_wrev"))
async def cmd_del_wrev(m: Message):
    if not is_admin(m.from_user.id):
        return
    parts = (m.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await m.answer("Использование: /del_wrev ID")
        return
    rid = int(parts[1])
    cnt = delete_withdraw_review(rid)
    if cnt:
        log_admin_action(m.from_user.id, "del_withdraw_review", rid, "")
        await m.answer(f"✅ Отзыв #{rid} удалён.", reply_markup=admin_menu_ikb())
    else:
        await m.answer("Отзыв не найден.")

# ---------- РАССЫЛКА ----------
@dp.callback_query(F.data == "a_broadcast")
async def a_broadcast(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    broadcast_state[c.from_user.id] = {"stage": "photo", "photo_id": None, "text": None}
    await c.message.edit_text(
        "📣 <b>Рассылка</b>\n\n"
        "Шаг 1 из 2: отправьте <b>фотографию</b> (необязательно).\n"
        "Можно пропустить — нажмите кнопку ниже.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⏭ Пропустить фото", callback_data="bc_skip_photo")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="bc_cancel")],
        ]),
    )
    await c.answer()

@dp.callback_query(F.data == "bc_skip_photo")
async def bc_skip_photo(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    st = broadcast_state.get(c.from_user.id) or {}
    st["photo_id"] = None
    st["stage"] = "text"
    broadcast_state[c.from_user.id] = st
    await c.message.edit_text(
        "📣 <b>Рассылка</b>\n\n"
        "Шаг 2 из 2: отправьте <b>текст</b> рассылки следующим сообщением.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="bc_cancel")],
        ]),
    )
    await c.answer()

@dp.callback_query(F.data == "bc_cancel")
async def bc_cancel(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    broadcast_state.pop(c.from_user.id, None)
    await c.message.edit_text("Рассылка отменена.", reply_markup=admin_menu_ikb())
    await c.answer()

@dp.callback_query(F.data == "bc_confirm_photo")
async def bc_confirm_photo(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    st = broadcast_state.get(c.from_user.id)
    if not st:
        await c.answer("Рассылка неактивна", show_alert=True)
        return
    st["stage"] = "text"
    broadcast_state[c.from_user.id] = st
    await c.message.edit_text(
        "📣 <b>Рассылка</b>\n\nФото сохранено.\nШаг 2 из 2: отправьте <b>текст</b> рассылки.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="bc_cancel")],
        ]),
    )
    await c.answer()

@dp.callback_query(F.data == "bc_confirm_send")
async def bc_confirm_send(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    st = broadcast_state.pop(c.from_user.id, None)
    if not st:
        await c.answer("Рассылка неактивна", show_alert=True)
        return
    photo_id = st.get("photo_id")
    text = st.get("text") or ""
    await c.message.edit_text("⏳ Рассылка запущена...", reply_markup=admin_menu_ikb())
    await c.answer()
    sent = 0
    failed = 0
    for uid in all_user_ids():
        try:
            if photo_id:
                await bot.send_photo(uid, photo_id, caption=text)
            else:
                await bot.send_message(uid, text)
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            failed += 1
    try:
        await bot.send_message(c.from_user.id, f"✅ Рассылка завершена.\nОтправлено: <b>{sent}</b>\nОшибок: <b>{failed}</b>")
    except Exception:
        pass

# ---------- ФОТО / ДОКУМЕНТ ----------
@dp.message(F.photo | F.document)
async def c_photo_router(m: Message):
    uid = m.from_user.id

    st_admin = admin_state.get(uid)
    if is_admin(uid) and st_admin and st_admin.startswith("btn_photo:"):
        key = st_admin.split(":", 1)[1]
        file_id = m.photo[-1].file_id if m.photo else m.document.file_id
        set_menu_button_field(key, "photo", file_id)
        admin_state.pop(uid, None)
        log_admin_action(uid, "btn_photo_set", key, "")
        await m.answer(f"✅ Фото прикреплено к кнопке <code>{key}</code>", reply_markup=admin_menu_ikb())
        return

    if is_admin(uid) and broadcast_state.get(uid, {}).get("stage") == "photo":
        file_id = m.photo[-1].file_id if m.photo else m.document.file_id
        broadcast_state[uid]["photo_id"] = file_id
        await m.answer(
            "📷 Фото получено. Подтвердите или удалите:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Подтвердить фото", callback_data="bc_confirm_photo"),
                 InlineKeyboardButton(text="❌ Удалить", callback_data="bc_delete_photo")],
                [InlineKeyboardButton(text="⏭ Пропустить фото", callback_data="bc_skip_photo")],
                [InlineKeyboardButton(text="❌ Отмена", callback_data="bc_cancel")],
            ]),
        )
        return

    draft_id = awaiting_receipt_draft.pop(uid, None)
    if draft_id:
        d = get_draft(uid)
        if not d or d["id"] != draft_id:
            await m.answer("Черновик устарел. Начните заново из меню.")
            return
        file_id = m.photo[-1].file_id if m.photo else m.document.file_id
        cap = m.caption or ""
        update_draft_receipt(draft_id, file_id, cap)
        d = get_draft(uid)
        await m.answer("✅ <b>Чек получен</b>")
        await show_draft_screen(m, uid, d)
        return

@dp.callback_query(F.data == "bc_delete_photo")
async def bc_delete_photo(c: CallbackQuery):
    if not check_admin_cb(c):
        await c.answer("⛔ Доступ запрещён", show_alert=True)
        return
    st = broadcast_state.get(c.from_user.id)
    if not st:
        await c.answer("Рассылка неактивна", show_alert=True)
        return
    st["photo_id"] = None
    st["stage"] = "photo"
    broadcast_state[c.from_user.id] = st
    await c.message.edit_text(
        "Фото удалено. Отправьте новое фото или нажмите «Пропустить».",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⏭ Пропустить фото", callback_data="bc_skip_photo")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="bc_cancel")],
        ]),
    )
    await c.answer()

# ---------- ТЕКСТОВЫЙ РОУТЕР ----------
@dp.message()
async def text_router(m: Message):
    uid = m.from_user.id
    text = (m.text or "").strip()
    if not text or text.startswith("/"):
        return

    if is_admin(uid) and broadcast_state.get(uid, {}).get("stage") == "text":
        st = broadcast_state[uid]
        st["text"] = text
        broadcast_state[uid] = st
        preview = text
        if len(preview) > 800:
            preview = preview[:800] + "..."
        await m.answer(
            f"📝 <b>Предпросмотр текста рассылки:</b>\n\n{preview}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Отправить всем", callback_data="bc_confirm_send")],
                [InlineKeyboardButton(text="❌ Отмена", callback_data="bc_cancel")],
            ]),
        )
        return

    st_rev = review_state.get(uid)
    if st_rev and st_rev.get("step") == "text":
        st_rev["text"] = text
        st_rev["step"] = "confirm"
        stars = "⭐" * (st_rev["rating"] or 0) + "☆" * (5 - (st_rev["rating"] or 0))
        confirm_text = (f"📝 <b>Проверьте отзыв</b>\n"
                        f"━━━━━━━━━━━━━━━\n\n"
                        f"{stars} <b>{st_rev['rating'] or 0}/5</b>\n\n"
                        f"💬 <i>{text}</i>\n\n"
                        f"━━━━━━━━━━━━━━━\n"
                        f"Выведено: <b>{st_rev['withdraw_gram']:.2f} GRAM</b>\n"
                        f"📅 {now_iso()[:16]}\n\n"
                        f"Можно изменить оценку или текст перед отправкой.")
        await m.answer(confirm_text, reply_markup=review_confirm_ikb())
        return

    w_num = awaiting_withdraw_reqs.get(uid)
    if w_num:
        r = get_request(w_num)
        if r and r["status"] in ("new", "checking"):
            with db() as conn:
                conn.execute(
                    "UPDATE requests SET receipt_caption=?, updated_at=? WHERE number=?",
                    (f"Кошелёк/username для вывода: {text}", now_iso(), w_num),
                )
            awaiting_withdraw_reqs.pop(uid, None)
            await m.answer(
                "✅ <b>Данные для вывода получены</b>\n\n"
                "Они переданы администратору. Ожидайте подтверждения.",
                reply_markup=back_to_menu_ikb(),
            )
            for adm in admin_ids():
                try:
                    await bot.send_message(
                        adm,
                        f"📎 <b>Данные для вывода по заявке {w_num}</b>\n\n"
                        f"👤 @{r['username'] or '—'} — <code>{r['user_id']}</code>\n"
                        f"💎 К выводу: {r['gram']} GRAM\n\n{text}",
                        reply_markup=req_action_ikb(w_num),
                    )
                except Exception:
                    pass
        else:
            awaiting_withdraw_reqs.pop(uid, None)
        return

    if uid in awaiting_promo_input:
        awaiting_promo_input.discard(uid)
        await handle_promo_input(m, text)
        return

    state = admin_state.get(uid)
    if state == "await_password":
        locked_until = is_locked(uid)
        if locked_until:
            admin_state.pop(uid, None)
            await m.answer(f"⛔ Доступ заблокирован на {LOCK_HOURS} часов.")
            return
        if text == ADMIN_PASSWORD:
            reset_access(uid)
            admin_state.pop(uid, None)
            in_admin_panel.add(uid)
            await m.answer("✅ <b>Пароль верный</b>\n\n👋 <b>Добро пожаловать в админ-панель GRAMM</b>", reply_markup=admin_menu_ikb())
        else:
            failed = register_fail(uid)
            if failed >= MAX_FAILED:
                admin_state.pop(uid, None)
                await m.answer(f"⛔ Неверный пароль {MAX_FAILED} раза. Доступ заблокирован на {LOCK_HOURS} часов.")
            else:
                left = MAX_FAILED - failed
                await m.answer(f"❌ Неверный пароль. Осталось попыток: <b>{left}</b>.")
        return

    if is_admin(uid) and state:
        if state == "rate_rub":
            try:
                v = float(text.replace(",", "."))
                if v <= 0: raise ValueError
            except ValueError:
                await m.answer("Введите положительное число, например 85 или 87.5")
                return
            set_setting("rate_rub", str(v))
            admin_state.pop(uid, None)
            await m.answer(f"✅ Курс обновлён: 1 GRAM = {v:.2f} RUB", reply_markup=admin_menu_ikb())
            return
        if state == "card_number":
            set_setting("card_number", text)
            admin_state.pop(uid, None)
            log_admin_action(uid, "set_card", "", text)
            await m.answer(f"✅ Номер карты обновлён: <code>{text}</code>", reply_markup=admin_menu_ikb())
            return
        if state == "card_holder":
            set_setting("card_holder", text)
            admin_state.pop(uid, None)
            log_admin_action(uid, "set_holder", "", text)
            await m.answer(f"✅ Получатель обновлён: <b>{text}</b>", reply_markup=admin_menu_ikb())
            return
        if state == "promo_channel":
            if not (text.startswith("http://") or text.startswith("https://")):
                await m.answer("Ссылка должна начинаться с https://")
                return
            set_setting("promo_channel", text)
            admin_state.pop(uid, None)
            log_admin_action(uid, "set_promo_channel", "", text)
            await m.answer(f"✅ Ссылка на канал с промокодами обновлена:\n{text}", reply_markup=admin_menu_ikb())
            return
        if state == "sub_channel_url":
            if not text.startswith("http"):
                await m.answer("Ссылка должна начинаться с https://")
                return
            set_setting("sub_channel_url", text)
            admin_state.pop(uid, None)
            await m.answer(f"✅ Ссылка на канал обновлена:\n{text}", reply_markup=admin_menu_ikb())
            return
        if state == "sub_reviews_url":
            if not text.startswith("http"):
                await m.answer("Ссылка должна начинаться с https://")
                return
            set_setting("sub_reviews_url", text)
            admin_state.pop(uid, None)
            await m.answer(f"✅ Ссылка на отзывы обновлена:\n{text}", reply_markup=admin_menu_ikb())
            return
        if state == "promo_code":
            code = text.strip().upper()
            if not code or len(code) > 32:
                await m.answer("Код должен быть от 1 до 32 символов. Попробуйте снова:")
                return
            if get_promo(code):
                await m.answer(f"⚠️ Промокод <code>{code}</code> уже существует. Введите другой:")
                return
            admin_state[uid] = f"promo_bonus:{code}"
            await m.answer(f"✅ Код: <code>{code}</code>\n\nШаг 2 из 3: <b>введите бонус в GRAM</b> (например 5 или 2.5):")
            return
        if state.startswith("promo_bonus:"):
            code = state.split(":", 1)[1]
            try:
                bonus = float(text.replace(",", "."))
                if bonus <= 0: raise ValueError
            except ValueError:
                await m.answer("Введите положительное число, например 5 или 2.5")
                return
            admin_state[uid] = f"promo_uses:{code}:{bonus}"
            await m.answer(f"✅ Бонус: <b>{bonus} GRAM</b>\n\nШаг 3 из 3: <b>введите количество активаций</b> (целое число):")
            return
        if state.startswith("promo_uses:"):
            _, code, bonus_s = state.split(":", 2)
            try:
                max_uses = int(text)
                if max_uses <= 0: raise ValueError
            except ValueError:
                await m.answer("Введите целое положительное число, например 100")
                return
            create_promo(code, float(bonus_s), max_uses, uid)
            admin_state.pop(uid, None)
            log_admin_action(uid, "create_promo", code, f"bonus={bonus_s} max_uses={max_uses}")
            await m.answer(
                f"✅ <b>Промокод создан!</b>\n"
                f"━━━━━━━━━━━━━━━\n\n"
                f"🎟 Код: <code>{code}</code>\n"
                f"🎁 Бонус: <b>{float(bonus_s):.2f} GRAM</b>\n"
                f"🔢 Активаций: <b>{max_uses}</b>",
                reply_markup=admin_promo_ikb())
            return
        if state == "promo_delete":
            code = text.strip().upper()
            cnt = delete_promo(code)
            admin_state.pop(uid, None)
            if cnt:
                log_admin_action(uid, "del_promo", code, "")
                await m.answer(f"✅ Промокод <code>{code}</code> удалён.", reply_markup=admin_promo_ikb())
            else:
                await m.answer("Промокод не найден.", reply_markup=admin_promo_ikb())
            return
        if state.startswith("btn_text:"):
            key = state.split(":", 1)[1]
            set_menu_button_field(key, "text", text)
            admin_state.pop(uid, None)
            log_admin_action(uid, "btn_text_set", key, text)
            await m.answer(f"✅ Текст кнопки <code>{key}</code> обновлён: <b>{text}</b>", reply_markup=admin_menu_ikb())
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
                if amount <= 0: raise ValueError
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
        if state.startswith("edit_bal_amount:"):
            target_uid = state.split(":", 1)[1]
            try:
                new_bal = float(text.replace(",", "."))
                if new_bal < 0: raise ValueError
            except ValueError:
                await m.answer("Введите неотрицательное число.")
                return
            with db() as conn:
                conn.execute("UPDATE users SET balance=? WHERE user_id=?", (new_bal, int(target_uid)))
            admin_state.pop(uid, None)
            log_admin_action(uid, "set_balance", target_uid, f"new={new_bal}")
            await m.answer(f"✅ Баланс установлен: <b>{new_bal:.2f} GRAM</b>", reply_markup=admin_menu_ikb())
            return
        if state == "find_user":
            admin_state.pop(uid, None)
            target_uid = None
            if text.isdigit():
                target_uid = int(text)
            elif text.startswith("@"):
                with db() as conn:
                    row = conn.execute("SELECT user_id FROM users WHERE username=?", (text[1:],)).fetchone()
                if row: target_uid = row["user_id"]
            else:
                with db() as conn:
                    row = conn.execute("SELECT user_id FROM users WHERE username=?", (text,)).fetchone()
                if row: target_uid = row["user_id"]
            if target_uid:
                await show_user_card(m, target_uid)
            else:
                await m.answer("❌ Пользователь не найден. Попробуйте ещё раз или нажмите «Назад».", reply_markup=admin_back_ikb())
            return
        if state in ("text_welcome", "text_about", "text_promo"):
            set_setting(state, text)
            admin_state.pop(uid, None)
            await m.answer("✅ Текст сохранён.", reply_markup=admin_menu_ikb())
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

    mode = (pending_buy.get(uid) or {}).get("mode")
    if not mode:
        await m.answer(
            "🤔 Я не понял сообщение.\n\n"
            "Пожалуйста, выберите действие в меню 👇",
            reply_markup=main_menu_ikb(),
        )
        return

    if mode in ("buy", "withdraw"):
        act = active_request_of(uid)
        if act:
            pending_buy.pop(uid, None)
            await m.answer(f"⚠️ У вас уже есть активная заявка {act['number']}", reply_markup=back_ikb())
            return

    max_val = MAX_GRAM_BUY if mode == "buy" else MAX_GRAM
    val, err = parse_gram(text, max_val=max_val)
    if val is None:
        if err == "step":
            msg = (f"⚠️ <b>Неверный шаг суммы</b>\n\n"
                   f"Сумма должна быть кратна {GRAM_STEP} GRAM.\n"
                   f"Примеры: <code>0.5</code>, <code>0.7</code>, <code>0.8</code>, <code>1.2</code>, <code>10.5</code>.")
        elif err == "range":
            msg = f"⚠️ <b>Сумма вне диапазона</b>\n\nДопустимо: от {MIN_GRAM} до {max_val} GRAM."
        else:
            msg = "⚠️ <b>Введите число GRAM</b>\n\nПримеры: <code>0.5</code>, <code>1.2</code>, <code>10.5</code>."
        await m.answer(msg, reply_markup=back_ikb())
        return

    rate = get_rate()
    amount = round(val * rate, 2)

    if mode == "rate":
        out = (f"💱 <b>Результат расчёта</b>\n\n"
               f"Количество: <b>{val} GRAM</b>\n"
               f"Курс: 1 GRAM = {rate:.2f} RUB\n"
               f"Стоимость: <b>{amount:.2f} RUB</b>")
        pending_buy.pop(uid, None)
        await m.answer(out, reply_markup=back_ikb())
        return

    if mode == "withdraw":
        bal = balance_of(uid)
        if val > bal:
            await m.answer(
                f"⚠️ <b>Недостаточно GRAM для вывода</b>\n\n"
                f"Ваш баланс: <b>{bal:.2f} GRAM</b>\n"
                f"Запрошено: <b>{val} GRAM</b>.",
                reply_markup=back_ikb())
            pending_buy.pop(uid, None)
            return
        pending_buy[uid] = {"gram": val, "amount": amount, "mode": "withdraw"}
        txt = (f"📤 <b>Подтверждение вывода</b>\n\n"
               f"Количество GRAM: <b>{val}</b>\n"
               f"Ваш баланс: <b>{bal:.2f} GRAM</b>\n"
               f"После списания: <b>{bal - val:.2f} GRAM</b>\n\n"
               "После подтверждения вы укажете TON-кошелёк или @username.\n\n"
               "Подтвердить?")
        await m.answer(txt, reply_markup=confirm_ikb())
        return

    pending_buy.pop(uid, None)
    d = create_draft(uid, val, amount, rate)
    await show_draft_screen(m, uid, d)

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
                msg = (f"⏱ <b>Заявка {r['number']} автоматически отменена</b>\n\n"
                       f"Время ожидания истекло ({EXPIRY_MINUTES} мин).")
                try:
                    await bot.send_message(r["user_id"], msg)
                except Exception:
                    pass
            with db() as conn:
                conn.execute("DELETE FROM order_drafts WHERE status='draft' AND created_at <= ?", (threshold,))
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
    log_game(uid, "case", c["price"], win, multiplier=round(win / c["price"], 2) if c["price"] else 0, extra={"case": c["name"]})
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
        log_game(uid, "mines", row["bet"], 0, extra={"mines": row["mines"], "opened": len(opened), "result": "bomb"})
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
    log_game(uid, "mines", row["bet"], win, multiplier=mult, extra={"mines": row["mines"], "opened": len(opened), "result": "cashout"})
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
        log_game(uid, "upgrade", bet, win, multiplier=round(win / bet, 2) if bet else 0,
                 extra={"chance": round(chance * 100, 2), "result": "win"})
    else:
        add_balance(uid, -bet)
        log_game(uid, "upgrade", bet, 0, multiplier=0,
                 extra={"chance": round(chance * 100, 2), "result": "lose"})
    return {"win": is_win, "chance": round(chance * 100, 2), "balance": balance_of(uid)}

@app.post("/api/coin/toss")
async def api_coin_toss(request: Request):
    data = await request.json()
    uid = verify_init_data(data.get("initData", ""))
    if not uid:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    bet = float(data.get("bet", 0))
    pick = data.get("pick")
    if pick not in ("heads", "tails"):
        return JSONResponse({"error": "bad pick"}, status_code=400)
    if bet < MIN_BET or bet > 250:
        return JSONResponse({"error": "bad bet"}, status_code=400)
    if balance_of(uid) < bet:
        return JSONResponse({"error": "not enough balance"}, status_code=400)

    st = _get_stat("coin_stats", uid)
    sw = st["streak_win"] or 0
    sl = st["streak_loss"] or 0
    total_bet = float(st["total_bet"] or 0)
    total_win = float(st["total_win"] or 0)

    p_player = 0.475
    if sw >= 2:
        p_player *= 0.45
    elif sw == 1:
        p_player *= 0.72
    if total_win < total_bet * 0.5 and sl >= 2:
        p_player = min(0.55, p_player * 1.35)
    if bet >= 1.0 and bet > balance_of(uid) * 0.05:
        p_player *= 0.80
    p_player = max(0.18, min(0.60, p_player))

    if random.random() < p_player:
        outcome = pick
    else:
        outcome = "tails" if pick == "heads" else "heads"

    is_win = (outcome == pick)
    add_balance(uid, -bet)
    if is_win:
        payout = round(bet * 2, 2)
        add_balance(uid, payout)
    else:
        payout = 0.0

    _update_stat("coin_stats", uid, bet, payout, is_win)
    log_game(uid, "coin", bet, payout, multiplier=2.0 if is_win else 0.0,
             extra={"pick": pick, "outcome": outcome, "chance": round(p_player * 100, 2)})
    return {"win": is_win, "outcome": outcome, "pick": pick,
            "payout": payout, "balance": balance_of(uid),
            "chance": round(p_player * 100, 2)}

@app.post("/api/dice/roll")
async def api_dice_roll(request: Request):
    data = await request.json()
    uid = verify_init_data(data.get("initData", ""))
    if not uid:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    bet = float(data.get("bet", 0))
    target = int(data.get("target", 7))
    mode = data.get("mode", "under")
    if bet < MIN_BET or bet > 250:
        return JSONResponse({"error": "bad bet"}, status_code=400)
    if target < 2 or target > 12:
        return JSONResponse({"error": "bad target"}, status_code=400)
    if mode not in ("under", "over"):
        return JSONResponse({"error": "bad mode"}, status_code=400)
    if balance_of(uid) < bet:
        return JSONResponse({"error": "not enough balance"}, status_code=400)

    dist = {2:1, 3:2, 4:3, 5:4, 6:5, 7:6, 8:5, 9:4, 10:3, 11:2, 12:1}
    if mode == "under":
        win_count = sum(dist[s] for s in range(2, target))
    else:
        win_count = sum(dist[s] for s in range(target + 1, 13))
    if win_count <= 0:
        return JSONResponse({"error": "bad target for mode"}, status_code=400)
    base_chance = win_count / 36.0
    multiplier = round((1.0 / base_chance) * 0.95, 2)

    st = _get_stat("dice_stats", uid)
    sw = st["streak_win"] or 0
    sl = st["streak_loss"] or 0
    total_bet = float(st["total_bet"] or 0)
    total_win = float(st["total_win"] or 0)

    p = base_chance * 0.95
    if sw >= 2:
        p *= 0.50
    elif sw == 1:
        p *= 0.78
    if total_win < total_bet * 0.5 and sl >= 2:
        p = min(base_chance * 1.05, p * 1.25)
    p = max(0.05, min(0.90, p))

    d1 = random.randint(1, 6)
    d2 = random.randint(1, 6)
    total = d1 + d2
    if mode == "under":
        in_range = total < target
    else:
        in_range = total > target

    is_win = in_range and (random.random() < (p / base_chance))

    add_balance(uid, -bet)
    if is_win:
        payout = round(bet * multiplier, 2)
        add_balance(uid, payout)
    else:
        payout = 0.0

    _update_stat("dice_stats", uid, bet, payout, is_win)
    log_game(uid, "dice", bet, payout, multiplier=multiplier if is_win else 0.0,
             extra={"mode": mode, "target": target, "dice": [d1, d2], "total": total,
                    "chance": round(p * 100, 2)})
    return {"win": is_win, "dice": [d1, d2], "total": total,
            "multiplier": multiplier, "payout": payout,
            "balance": balance_of(uid), "mode": mode, "target": target,
            "chance": round(p * 100, 2)}

@app.post("/api/daily/status")
async def api_daily_status(request: Request):
    data = await request.json()
    uid = verify_init_data(data.get("initData", ""))
    if not uid:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    ensure_user(uid, "", "")

    with db() as c:
        dep = c.execute(
            "SELECT 1 FROM requests WHERE user_id=? AND type='buy' AND status='confirmed' LIMIT 1",
            (uid,)).fetchone()
        box = c.execute("SELECT * FROM daily_boxes WHERE user_id=?", (uid,)).fetchone()
        bonus = c.execute("SELECT * FROM daily_bonuses WHERE user_id=?", (uid,)).fetchone()

    has_deposit = bool(dep)
    today = datetime.now().strftime("%Y-%m-%d")
    last_claim = box["last_claim_date"] if box else None
    can_claim = has_deposit and (last_claim != today)

    bonus_active = False
    bonus_percent = 0.0
    bonus_expires = None
    if bonus and bonus["expires_at"]:
        try:
            exp = datetime.strptime(bonus["expires_at"], "%Y-%m-%d %H:%M:%S")
            if exp > now_dt():
                bonus_active = True
                bonus_percent = float(bonus["bonus_percent"] or 0)
                bonus_expires = bonus["expires_at"]
        except ValueError:
            pass

    ch_url = get_setting("sub_channel_url", get_setting("channel", ""))
    rv_url = get_setting("sub_reviews_url", "")

    return {
        "has_deposit": has_deposit,
        "can_claim": can_claim,
        "last_claim": last_claim,
        "streak": box["streak"] if box else 0,
        "bonus_active": bonus_active,
        "bonus_percent": bonus_percent,
        "bonus_expires": bonus_expires,
        "channel_url": ch_url,
        "reviews_url": rv_url,
        "today": today,
    }

@app.post("/api/daily/claim")
async def api_daily_claim(request: Request):
    data = await request.json()
    uid = verify_init_data(data.get("initData", ""))
    if not uid:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    ensure_user(uid, "", "")
    today = datetime.now().strftime("%Y-%m-%d")

    with db() as c:
        dep = c.execute(
            "SELECT 1 FROM requests WHERE user_id=? AND type='buy' AND status='confirmed' LIMIT 1",
            (uid,)).fetchone()
        if not dep:
            return JSONResponse({"error": "deposit_required"}, status_code=400)
        box = c.execute("SELECT * FROM daily_boxes WHERE user_id=?", (uid,)).fetchone()
        if box and box["last_claim_date"] == today:
            return JSONResponse({"error": "already_claimed"}, status_code=400)

    roll = random.random()
    if roll < 0.70:
        bonus = round(random.uniform(5, 10), 1)
        exp = (now_dt() + timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
        with db() as c:
            c.execute(
                "INSERT INTO daily_bonuses(user_id,bonus_percent,expires_at) VALUES(?,?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET bonus_percent=excluded.bonus_percent, expires_at=excluded.expires_at",
                (uid, bonus, exp))
        reward_type = "bonus"
        reward_value = bonus
    elif roll < 0.90:
        val = random.choice([0.01, 0.01, 0.02])
        add_balance(uid, val)
        reward_type = "gram"
        reward_value = val
    elif roll < 0.97:
        val = random.choice([0.03, 0.04])
        add_balance(uid, val)
        reward_type = "gram"
        reward_value = val
    else:
        val = 0.05
        add_balance(uid, val)
        reward_type = "gram"
        reward_value = val

    with db() as c:
        box = c.execute("SELECT * FROM daily_boxes WHERE user_id=?", (uid,)).fetchone()
        if box:
            prev_date = box["last_claim_date"]
            streak = box["streak"] or 0
            if prev_date:
                try:
                    prev = datetime.strptime(prev_date, "%Y-%m-%d")
                    delta = (datetime.strptime(today, "%Y-%m-%d") - prev).days
                    if delta == 1:
                        streak += 1
                    elif delta > 1:
                        streak = 1
                except ValueError:
                    streak = 1
            else:
                streak = 1
            c.execute("UPDATE daily_boxes SET last_claim_date=?, streak=?, last_claim_at=? WHERE user_id=?",
                      (today, streak, now_iso(), uid))
        else:
            c.execute("INSERT INTO daily_boxes(user_id,last_claim_date,streak,last_claim_at) VALUES(?,?,?,?)",
                      (uid, today, 1, now_iso()))

    log_game(uid, "daily_box", 0, reward_value if reward_type == "gram" else 0,
             extra={"type": reward_type, "value": reward_value})
    return {"ok": True, "type": reward_type, "value": reward_value,
            "balance": balance_of(uid)}

# ---------- ЗАПУСК ----------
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