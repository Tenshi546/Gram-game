# ============================================================
# GRAMM — Telegram-проект (клиентский бот + админ-бот)
# Один файл, одна база SQLite, запуск обоих ботов сразу.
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
    ReplyKeyboardMarkup, KeyboardButton,
)
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

# ============================================================
# НАСТРОЙКИ — ВПИШИТЕ СВОИ ЗНАЧЕНИЯ ЗДЕСЬ
# ============================================================

CLIENT_BOT_TOKEN = ""   # токен клиентского бота от BotFather
ADMIN_BOT_TOKEN = ""    # токен админ-бота от BotFather
ADMIN_ID = 0            # ваш Telegram ID (число, узнать у @userinfobot)

# ============================================================
# КОНСТАНТЫ
# ============================================================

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


def init_db():
    with db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            registered_at TEXT
        );
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            number TEXT UNIQUE,
            user_id INTEGER,
            username TEXT,
            type TEXT,
            gram REAL,
            rub REAL,
            rate REAL,
            status TEXT,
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
        """)
        defaults = {
            "rate": "85",
            "requisites": "Реквизиты для оплаты ещё не заполнены администратором.",
            "channel": "",
            "support": "",
        }
        for k, v in defaults.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)",
                (k, v),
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


def get_rate() -> float:
    try:
        return float(get_setting("rate", "85"))
    except ValueError:
        return 85.0


def ensure_user(user_id: int, username: str, first_name: str):
    with db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO users(user_id, username, first_name, registered_at) "
            "VALUES(?, ?, ?, ?)",
            (user_id, username or "", first_name or "", now_iso()),
        )


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def gen_request_number() -> str:
    return "G" + datetime.now().strftime("%y%m%d%H%M%S") + str(
        int(datetime.now().microsecond / 1000)
    ).zfill(3)


def create_request(user_id: int, username: str, rtype: str, gram: float, rub: float):
    number = gen_request_number()
    rate = get_rate()
    with db() as conn:
        conn.execute(
            "INSERT INTO requests(number, user_id, username, type, gram, rub, rate, "
            "status, created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (number, user_id, username or "", rtype, gram, rub, rate,
             "new", now_iso(), now_iso()),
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
    try:
        v = float(text.replace(",", "."))
    except ValueError:
        return None
    if v < MIN_GRAM or v > MAX_GRAM:
        return None
    return round(v, 4)


def fmt_rub(v: float) -> str:
    return f"{v:.2f} RUB"


def calc_rub(gram: float) -> float:
    return round(gram * get_rate(), 2)


# ============================================================
# КЛАВИАТУРЫ КЛИЕНТА
# ============================================================

def client_menu_kb() -> ReplyKeyboardMarkup:
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="👤 Профиль"), KeyboardButton(text="💎 Купить GRAM")],
            [KeyboardButton(text="📤 Заявка на вывод"), KeyboardButton(text="⭐ Отзывы")],
            [KeyboardButton(text="📢 Наш канал"), KeyboardButton(text="💱 Курс GRAM")],
            [KeyboardButton(text="🆘 Поддержка")],
        ],
        resize_keyboard=True,
    )
    return kb


def back_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="⬅️ Назад")]],
        resize_keyboard=True,
    )


def confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Оставить заявку", callback_data="buy_confirm")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="buy_cancel")],
    ])


# ============================================================
# КЛИЕНТСКИЙ БОТ
# ============================================================

client_bot = Bot(
    token=CLIENT_BOT_TOKEN or "0:placeholder",
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
client_dp = Dispatcher()

# временное состояние покупки: user_id -> {"gram": float, "rub": float}
pending_buy = {}


@client_dp.message(CommandStart())
async def client_start(m: Message):
    ensure_user(m.from_user.id, m.from_user.username, m.from_user.first_name)
    await m.answer(
        "Добро пожаловать в <b>GRAMM</b>!\n\n"
        "Здесь вы можете посмотреть курс GRAM, ознакомиться с условиями, "
        "оставить заявку и проверить свой профиль.",
        reply_markup=client_menu_kb(),
    )


@client_dp.message(F.text == "👤 Профиль")
async def client_profile(m: Message):
    uid = m.from_user.id
    ensure_user(uid, m.from_user.username, m.from_user.first_name)
    with db() as conn:
        u = conn.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
        cnt = conn.execute(
            "SELECT COUNT(*) AS c FROM requests WHERE user_id=?", (uid,)
        ).fetchone()["c"]
    await m.answer(
        f"👤 <b>Профиль</b>\n\n"
        f"Имя: {m.from_user.full_name}\n"
        f"Username: @{m.from_user.username or '—'}\n"
        f"Telegram ID: <code>{uid}</code>\n"
        f"Дата регистрации: {u['registered_at'] if u else '—'}\n"
        f"Количество заявок: {cnt}\n"
        f"Статус аккаунта: активен",
        reply_markup=client_menu_kb(),
    )


@client_dp.message(F.text == "💱 Курс GRAM")
async def client_rate(m: Message):
    rate = get_rate()
    await m.answer(
        f"💱 <b>Текущий курс</b>\n\n"
        f"1 GRAM = {rate:.2f} RUB\n\n"
        f"Минимум: {MIN_GRAM} GRAM\n"
        f"Максимум: {MAX_GRAM} GRAM\n\n"
        f"Введите количество GRAM для расчёта стоимости:",
        reply_markup=back_kb(),
    )


@client_dp.message(F.text == "💎 Купить GRAM")
async def client_buy_start(m: Message):
    rate = get_rate()
    await m.answer(
        f"💎 <b>Покупка GRAM</b>\n\n"
        f"Текущий курс: 1 GRAM = {rate:.2f} RUB\n"
        f"Введите количество GRAM (от {MIN_GRAM} до {MAX_GRAM}):",
        reply_markup=back_kb(),
    )


@client_dp.message(F.text == "📤 Заявка на вывод")
async def client_withdraw(m: Message):
    await m.answer(
        "📤 <b>Заявка на вывод</b>\n\n"
        "Порядок подачи:\n"
        "1. Укажите количество GRAM.\n"
        "2. Бот создаст заявку с уникальным номером.\n"
        "3. Переведите оплату по реквизитам администратора.\n"
        "4. После подтверждения оплаты администратор выдаст GRAM вручную.\n\n"
        "Введите количество GRAM (от 0.5 до 250):",
        reply_markup=back_kb(),
    )


@client_dp.message(F.text == "⭐ Отзывы")
async def client_reviews(m: Message):
    with db() as conn:
        rows = conn.execute(
            "SELECT text FROM reviews ORDER BY id DESC LIMIT 20"
        ).fetchall()
    if not rows:
        text = "⭐ <b>Отзывы</b>\n\nПока отзывов нет."
    else:
        text = "⭐ <b>Отзывы</b>\n\n" + "\n\n".join(
            f"• {r['text']}" for r in rows
        )
    await m.answer(text, reply_markup=client_menu_kb())


@client_dp.message(F.text == "📢 Наш канал")
async def client_channel(m: Message):
    ch = get_setting("channel", "")
    if not ch:
        await m.answer(
            "📢 Канал ещё не указан администратором.",
            reply_markup=client_menu_kb(),
        )
    else:
        await m.answer(
            f"📢 Наш канал: {ch}",
            reply_markup=client_menu_kb(),
        )


@client_dp.message(F.text == "🆘 Поддержка")
async def client_support(m: Message):
    sup = get_setting("support", "")
    if not sup:
        await m.answer(
            "🆘 Поддержка ещё не указана администратором.",
            reply_markup=client_menu_kb(),
        )
    else:
        await m.answer(
            f"🆘 Поддержка: {sup}",
            reply_markup=client_menu_kb(),
        )


@client_dp.message(F.text == "⬅️ Назад")
async def client_back(m: Message):
    pending_buy.pop(m.from_user.id, None)
    await m.answer("Главное меню:", reply_markup=client_menu_kb())


@client_dp.callback_query(F.data == "buy_confirm")
async def client_buy_confirm(c: CallbackQuery):
    data = pending_buy.pop(c.from_user.id, None)
    if not data:
        await c.answer("Заявка уже неактуальна.", show_alert=True)
        return
    number = create_request(
        c.from_user.id, c.from_user.username or "",
        "buy", data["gram"], data["rub"],
    )
    reqs = get_setting("requisites", "")
    await c.message.edit_text(
        f"✅ <b>Заявка создана</b>\n\n"
        f"Номер заявки: <code>{number}</code>\n"
        f"Количество GRAM: {data['gram']}\n"
        f"Сумма к оплате: {fmt_rub(data['rub'])}\n\n"
        f"💳 <b>Реквизиты для оплаты</b>\n{reqs}\n\n"
        f"В комментарии к переводу укажите номер заявки: <code>{number}</code>\n\n"
        f"После подтверждения оплаты администратор выдаст GRAM вручную.",
        reply_markup=None,
    )
    await notify_admin_new_request(number)
    await c.answer("Заявка создана")


@client_dp.callback_query(F.data == "buy_cancel")
async def client_buy_cancel(c: CallbackQuery):
    pending_buy.pop(c.from_user.id, None)
    await c.message.edit_text("Отменено.")
    await c.answer()


@client_dp.message()
async def client_text_router(m: Message):
    """Обработка ввода чисел (курс-калькулятор, покупка, вывод)."""
    text = (m.text or "").strip()
    if text.startswith("/"):
        return

    # Определяем контекст по последнему сообщению бота не храним —
    # просто проверяем: если это число в диапазоне, обрабатываем.
    val = parse_gram(text)
    if val is None:
        # Не число — показываем меню
        await m.answer(
            "Не понял. Введите число от 0.5 до 250 или выберите пункт меню.",
            reply_markup=client_menu_kb(),
        )
        return

    rub = calc_rub(val)
    rate = get_rate()

    # Сохраняем как потенциальную покупку
    pending_buy[m.from_user.id] = {"gram": val, "rub": rub}

    await m.answer(
        f"💎 <b>Расчёт</b>\n\n"
        f"Количество GRAM: {val}\n"
        f"Курс: 1 GRAM = {rate:.2f} RUB\n"
        f"Стоимость: {fmt_rub(rub)}\n\n"
        f"Оставить заявку?",
        reply_markup=confirm_kb(),
    )


# ============================================================
# АДМИН-БОТ
# ============================================================

admin_bot = Bot(
    token=ADMIN_BOT_TOKEN or "0:placeholder",
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
admin_dp = Dispatcher()

# состояние ожидания ввода: admin_id -> ("rate"|"requisites"|"channel"|"support"|"review")
admin_state = {}


def admin_only(func):
    async def wrapper(event, *args, **kwargs):
        uid = event.from_user.id
        if ADMIN_ID == 0 or uid != ADMIN_ID:
            if isinstance(event, Message):
                await event.answer("⛔ Доступ запрещён.")
            else:
                await event.answer("⛔ Доступ запрещён.", show_alert=True)
            return
        return await func(event, *args, **kwargs)
    return wrapper


def admin_menu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📥 Заявки"), KeyboardButton(text="👥 Пользователи")],
            [KeyboardButton(text="📊 Статистика"), KeyboardButton(text="💱 Изменить курс")],
            [KeyboardButton(text="⭐ Управление отзывами"), KeyboardButton(text="💳 Реквизиты")],
            [KeyboardButton(text="⚙️ Настройки")],
        ],
        resize_keyboard=True,
    )


def admin_cancel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="⬅️ Назад")]],
        resize_keyboard=True,
    )


@admin_dp.message(CommandStart())
@admin_only
async def admin_start(m: Message):
    await m.answer(
        "👋 <b>GRAMM — панель администратора</b>\n\nВыберите раздел:",
        reply_markup=admin_menu_kb(),
    )


@admin_dp.message(F.text == "📥 Заявки")
@admin_only
async def admin_requests(m: Message):
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM requests ORDER BY id DESC LIMIT 20"
        ).fetchall()
    if not rows:
        await m.answer("Заявок пока нет.", reply_markup=admin_menu_kb())
        return
    for r in rows:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"adm_ok:{r['number']}"),
                InlineKeyboardButton(text="❌ Отклонить", callback_data=f"adm_no:{r['number']}"),
            ],
            [InlineKeyboardButton(text="📋 Подробнее", callback_data=f"adm_info:{r['number']}")],
        ])
        await m.answer(
            f"📥 <b>Заявка {r['number']}</b>\n"
            f"Пользователь: @{r['username'] or '—'}\n"
            f"ID: <code>{r['user_id']}</code>\n"
            f"Тип: {r['type']}\n"
            f"GRAM: {r['gram']}\n"
            f"Сумма: {fmt_rub(r['rub'])}\n"
            f"Статус: <b>{r['status']}</b>\n"
            f"Создана: {r['created_at']}",
            reply_markup=kb,
        )
    await m.answer("Показаны последние 20 заявок.", reply_markup=admin_menu_kb())


@admin_dp.callback_query(F.data.startswith("adm_ok:"))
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
    try:
        await client_bot.send_message(
            r["user_id"],
            f"✅ <b>Оплата подтверждена</b>\n\n"
            f"Заявка: <code>{number}</code>\n"
            f"Количество GRAM: {r['gram']}\n"
            f"Сумма: {fmt_rub(r['rub'])}\n\n"
            f"GRAM будут выданы вручную администратором в ближайшее время.",
        )
    except Exception as e:
        log.warning("Не удалось уведомить клиента: %s", e)


@admin_dp.callback_query(F.data.startswith("adm_no:"))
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
    try:
        await client_bot.send_message(
            r["user_id"],
            f"❌ <b>Заявка отклонена</b>\n\n"
            f"Заявка: <code>{number}</code>\n"
            f"По вопросам обратитесь в поддержку.",
        )
    except Exception as e:
        log.warning("Не удалось уведомить клиента: %s", e)


@admin_dp.callback_query(F.data.startswith("adm_info:"))
@admin_only
async def admin_req_info(c: CallbackQuery):
    number = c.data.split(":", 1)[1]
    r = get_request(number)
    if not r:
        await c.answer("Заявка не найдена", show_alert=True)
        return
    await c.answer(
        f"Заявка {number}\n"
        f"ID: {r['user_id']}\n"
        f"Тип: {r['type']}\n"
        f"GRAM: {r['gram']}\n"
        f"RUB: {r['rub']}\n"
        f"Курс: {r['rate']}\n"
        f"Статус: {r['status']}\n"
        f"Создана: {r['created_at']}\n"
        f"Обновлена: {r['updated_at']}",
        show_alert=True,
    )


@admin_dp.message(F.text == "👥 Пользователи")
@admin_only
async def admin_users(m: Message):
    with db() as conn:
        rows = conn.execute(
            "SELECT u.user_id, u.username, u.registered_at, "
            "(SELECT COUNT(*) FROM requests WHERE user_id=u.user_id) AS cnt "
            "FROM users u ORDER BY u.registered_at DESC LIMIT 30"
        ).fetchall()
    if not rows:
        await m.answer("Пользователей пока нет.", reply_markup=admin_menu_kb())
        return
    text = "👥 <b>Пользователи</b>\n\n" + "\n".join(
        f"• @{r['username'] or '—'} — <code>{r['user_id']}</code> — "
        f"заявок: {r['cnt']} — рег: {r['registered_at']}"
        for r in rows
    )
    await m.answer(text, reply_markup=admin_menu_kb())


@admin_dp.message(F.text == "📊 Статистика")
@admin_only
async def admin_stats(m: Message):
    with db() as conn:
        total_users = conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
        total_req = conn.execute("SELECT COUNT(*) c FROM requests").fetchone()["c"]
        new_req = conn.execute(
            "SELECT COUNT(*) c FROM requests WHERE status='new'"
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
    await m.answer(
        f"📊 <b>Статистика</b>\n\n"
        f"Всего пользователей: {total_users}\n"
        f"Всего заявок: {total_req}\n"
        f"Новые заявки: {new_req}\n"
        f"Принятые (подтверждённые): {confirmed}\n"
        f"Отклонённые: {rejected}\n"
        f"Заявок за сегодня: {today_req}",
        reply_markup=admin_menu_kb(),
    )


@admin_dp.message(F.text == "💱 Изменить курс")
@admin_only
async def admin_rate_change(m: Message):
    admin_state[m.from_user.id] = "rate"
    await m.answer(
        f"Текущий курс: 1 GRAM = {get_rate():.2f} RUB\n\n"
        f"Введите новый курс (положительное число):",
        reply_markup=admin_cancel_kb(),
    )


@admin_dp.message(F.text == "💳 Реквизиты")
@admin_only
async def admin_requisites(m: Message):
    admin_state[m.from_user.id] = "requisites"
    await m.answer(
        f"Текущие реквизиты:\n{get_setting('requisites', '')}\n\n"
        f"Отправьте новый текст реквизитов одним сообщением:",
        reply_markup=admin_cancel_kb(),
    )


@admin_dp.message(F.text == "⚙️ Настройки")
@admin_only
async def admin_settings(m: Message):
    await m.answer(
        f"⚙️ <b>Настройки</b>\n\n"
        f"Канал: {get_setting('channel') or '—'}\n"
        f"Поддержка: {get_setting('support') or '—'}\n"
        f"Курс: 1 GRAM = {get_rate():.2f} RUB\n\n"
        f"Используйте кнопки меню для изменения: «💱 Изменить курс», "
        f"«💳 Реквизиты». Для канала и поддержки отправьте команды:\n"
        f"/set_channel текст\n/set_support текст",
        reply_markup=admin_menu_kb(),
    )


@admin_dp.message(Command("set_channel"))
@admin_only
async def admin_set_channel(m: Message):
    parts = (m.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await m.answer("Использование: /set_channel @имя_канала или ссылка")
        return
    set_setting("channel", parts[1].strip())
    await m.answer("✅ Канал сохранён.", reply_markup=admin_menu_kb())


@admin_dp.message(Command("set_support"))
@admin_only
async def admin_set_support(m: Message):
    parts = (m.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await m.answer("Использование: /set_support @поддержка или ссылка")
        return
    set_setting("support", parts[1].strip())
    await m.answer("✅ Поддержка сохранена.", reply_markup=admin_menu_kb())


@admin_dp.message(F.text == "⭐ Управление отзывами")
@admin_only
async def admin_reviews(m: Message):
    with db() as conn:
        rows = conn.execute(
            "SELECT id, text FROM reviews ORDER BY id DESC LIMIT 20"
        ).fetchall()
    if not rows:
        await m.answer(
            "Отзывов пока нет. Отправьте текст отзыва, чтобы добавить.\n"
            "Для удаления используйте /del_review ID",
            reply_markup=admin_cancel_kb(),
        )
    else:
        text = "⭐ <b>Отзывы</b>\n\n" + "\n".join(
            f"#{r['id']}: {r['text'][:80]}" for r in rows
        )
        text += "\n\nОтправьте текст нового отзыва или /del_review ID"
        await m.answer(text, reply_markup=admin_cancel_kb())
    admin_state[m.from_user.id] = "review"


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
        await m.answer(f"✅ Отзыв #{rid} удалён.", reply_markup=admin_menu_kb())
    else:
        await m.answer("Отзыв не найден.")


@admin_dp.message(F.text == "⬅️ Назад")
@admin_only
async def admin_back(m: Message):
    admin_state.pop(m.from_user.id, None)
    await m.answer("Главное меню:", reply_markup=admin_menu_kb())


@admin_dp.message()
@admin_only
async def admin_text_router(m: Message):
    state = admin_state.get(m.from_user.id)
    text = (m.text or "").strip()

    if state == "rate":
        try:
            v = float(text.replace(",", "."))
            if v <= 0:
                raise ValueError
        except ValueError:
            await m.answer("Введите положительное число, например 90 или 87.5")
            return
        set_setting("rate", str(v))
        admin_state.pop(m.from_user.id, None)
        await m.answer(
            f"✅ Курс обновлён: 1 GRAM = {v:.2f} RUB",
            reply_markup=admin_menu_kb(),
        )
        return

    if state == "requisites":
        set_setting("requisites", text)
        admin_state.pop(m.from_user.id, None)
        await m.answer(
            "✅ Реквизиты сохранены.",
            reply_markup=admin_menu_kb(),
        )
        return

    if state == "review":
        with db() as conn:
            conn.execute(
                "INSERT INTO reviews(text, created_at) VALUES(?, ?)",
                (text, now_iso()),
            )
        admin_state.pop(m.from_user.id, None)
        await m.answer(
            "✅ Отзыв добавлен.",
            reply_markup=admin_menu_kb(),
        )
        return

    await m.answer(
        "Выберите раздел меню.",
        reply_markup=admin_menu_kb(),
    )


async def notify_admin_new_request(number: str):
    if ADMIN_ID == 0:
        return
    r = get_request(number)
    if not r:
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"adm_ok:{number}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"adm_no:{number}"),
        ],
        [InlineKeyboardButton(text="📋 Подробнее", callback_data=f"adm_info:{number}")],
    ])
    try:
        await admin_bot.send_message(
            ADMIN_ID,
            f"📥 <b>Новая заявка {number}</b>\n"
            f"Пользователь: @{r['username'] or '—'}\n"
            f"ID: <code>{r['user_id']}</code>\n"
            f"Тип: {r['type']}\n"
            f"GRAM: {r['gram']}\n"
            f"Сумма: {fmt_rub(r['rub'])}\n"
            f"Создана: {r['created_at']}",
            reply_markup=kb,
        )
    except Exception as e:
        log.warning("Не удалось уведомить админа: %s", e)


# ============================================================
# ЗАПУСК
# ============================================================

async def main():
    if not CLIENT_BOT_TOKEN or not ADMIN_BOT_TOKEN or not ADMIN_ID:
        raise SystemExit(
            "Заполните CLIENT_BOT_TOKEN, ADMIN_BOT_TOKEN и ADMIN_ID в начале файла."
        )
    init_db()
    log.info("База данных инициализирована. Запуск ботов...")
    await asyncio.gather(
        client_dp.start_polling(client_bot),
        admin_dp.start_polling(admin_bot),
    )


if __name__ == "__main__":
    asyncio.run(main())
