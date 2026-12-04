import os
from decimal import Decimal
from aiogram import BaseMiddleware
from aiogram.filters import Filter
from aiogram.types import KeyboardButton as KB, ReplyKeyboardMarkup as RM
from html import escape
from aiogram.types import InlineKeyboardButton as IB, InlineKeyboardMarkup as IM
import db

COMMISSION = Decimal("0.05")
ADMINS = {int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x}

B_PROD, B_SEARCH, B_CART, B_ORDERS = "🛍 Mahsulotlar", "🔍 Qidirish", "🛒 Savat", "📦 Buyurtmalarim"
B_ADD, B_MINE, B_SALES, B_ADMIN = "➕ Mahsulot qo'shish", "📋 Mening mahsulotlarim", "📦 Kelgan buyurtmalar", "⚙️ Admin panel"
B_STATS, B_PROFILE, B_ROLE = "📊 Statistika", "👤 Profil", "🔄 Rolni almashtirish"
B_CANCEL = "❌ Bekor qilish"
B_PAY = "💳 Komissiyani to‘lash"

ROLES = {"seller": "🧑‍🌾 Sotuvchi", "buyer": "🛒 Xaridor", "business": "🏪 Restoran / Chakana biznes"}
BTYPES = {"restaurant": "🍽 Restoran / Kafe", "retail": "🏬 Do'kon / Chakana savdo", "other": "🏢 Boshqa"}
BUYING = ("buyer", "business")

STATUS = {"new": "🆕 Yangi", "confirmed": "✅ Tasdiqlangan", "delivered": "🚚 Yetkazilgan", "cancelled": "❌ Bekor qilingan"}
PSTATUS = {"pending": "⏳ Tekshiruvda", "approved": "✅ Tasdiqlangan", "rejected": "❌ Rad etilgan", "removed": "🚫 Admin olib tashlagan"}
SSTATUS = {"pending": "⏳ Tekshiruvda", "approved": "✅ Tasdiqlangan", "rejected": "❌ Rad etilgan", "blocked": "⛔ Bloklangan"}
SELLER_OK = "seller_id IN (SELECT id FROM users WHERE seller_status='approved')"


def money(x): return f"{Decimal(x):,.0f}".replace(",", " ") + " so'm"
def num(x):
    x = Decimal(x); return str(int(x)) if x == x.to_integral() else str(x)


_ROLE = {}  # user id -> active role, refreshed on every update by UserMW


def menu(uid, role=None):
    role = role or _ROLE.get(uid)
    if role == "seller":
        rows = [[KB(text=B_ADD), KB(text=B_MINE)], [KB(text=B_SALES), KB(text=B_STATS)], [KB(text=B_PAY)],
                [KB(text=B_PROFILE), KB(text=B_ROLE)]]
    elif role in BUYING:
        rows = [[KB(text=B_PROD), KB(text=B_SEARCH)], [KB(text=B_CART), KB(text=B_ORDERS)],
                [KB(text=B_PROFILE), KB(text=B_ROLE)]]
    else:
        rows = []
    if uid in ADMINS: rows.append([KB(text=B_ADMIN)])
    return RM(keyboard=rows, resize_keyboard=True)


def set_role(uid, role): _ROLE[uid] = role


def cancel_kb(): return RM(keyboard=[[KB(text=B_CANCEL)]], resize_keyboard=True)


async def ensure_user(m):
    u = m.from_user
    await db.pool.execute("INSERT INTO users(id,name) VALUES($1,$2) ON CONFLICT(id) DO NOTHING", u.id, u.full_name)


class UserMW(BaseMiddleware):
    """Loads the registered user's profile into handler data as `u` (None if unregistered)."""
    async def __call__(self, handler, event, data):
        tu = data.get("event_from_user"); u = None
        if tu:
            row = await db.pool.fetchrow("SELECT * FROM users WHERE id=$1", tu.id)
            if row and row["registered_at"] and row["role"]: u = row
            _ROLE[tu.id] = u["role"] if u else None
        data["u"] = u
        return await handler(event, data)


class Role(Filter):
    def __init__(self, *roles): self.roles = roles
    async def __call__(self, event, u=None): return bool(u) and u["role"] in self.roles


class GateMW(BaseMiddleware):
    """Blocks everything except admins for users who have not registered yet."""
    async def __call__(self, handler, event, data):
        if data.get("u") is None and data["event_from_user"].id not in ADMINS:
            text = "Avval ro'yxatdan o'ting: /start buyrug'ini yuboring."
            if hasattr(event, "answer") and hasattr(event, "data"):
                return await event.answer(text, show_alert=True)
            return await event.answer(text)
        return await handler(event, data)


def seller_text(u):
    return (f"🧑‍🌾 <b>Sotuvchi</b>: {escape(u['name'] or '—')}\nXo'jalik: {escape(u['farm_name'] or '—')}\n"
            f"📞 {escape(u['phone'] or '—')}\n📍 {escape(u['address'] or '—')}\n"
            f"Username: {'@' + escape(u['username']) if u['username'] else '—'}\nHolat: {SSTATUS[u['seller_status']]}")


def seller_kb(u):
    i, st = u["id"], u["seller_status"]
    def b(t, a): return IB(text=t, callback_data=f"sv:{i}:{a}")
    if st == "pending": rows = [[b("✅ Tasdiqlash", "approve"), b("❌ Rad etish", "reject")]]
    elif st == "approved": rows = [[b("⛔ Bloklash", "block")]]
    elif st == "rejected": rows = [[b("✅ Tasdiqlash", "approve")]]
    else: rows = [[b("🔓 Blokdan chiqarish", "unblock")]]
    return IM(inline_keyboard=rows)


async def notify(send, uid, content, **options):
    """Keep business notices available in both the app and Telegram."""
    body = options.get("caption", content)
    await db.pool.execute("INSERT INTO mobile_notifications(uid,body) VALUES($1,$2)", uid, body)
    return await send(uid, content, **options)
