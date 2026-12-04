"""Registration (/start), profile, profile editing and role switching."""
import re
from html import escape
from aiogram import F, Router
from aiogram.filters import CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (InlineKeyboardButton as IB, InlineKeyboardMarkup as IM, KeyboardButton as KB,
                           Message, CallbackQuery, ReplyKeyboardMarkup as RM, ReplyKeyboardRemove)
import db
from common import *

reg = Router()


class Reg(StatesGroup):
    role = State(); name = State(); phone = State(); address = State(); farm = State(); biz_name = State(); biz_type = State()
class Edit(StatesGroup):
    name = State(); phone = State(); address = State(); farm = State(); biz_name = State(); biz_type = State()


PROMPTS = {
    "name": "👤 To'liq ismingizni yozing (ism va familiya):",
    "phone": "📞 Telefon raqamingizni quyidagi tugma orqali yuboring:",
    "address": "📍 Manzilingizni yozing (viloyat, tuman, ko'cha, uy):",
    "farm": "🌾 Xo'jaligingiz (fermangiz) nomini yozing:",
    "biz_name": "🏪 Biznesingiz nomini yozing (masalan: «Navro'z» restorani):",
    "biz_type": "Biznes turini tanlang:",
}
STEPS = {"seller": ["farm"], "buyer": [], "business": ["biz_name", "biz_type"]}


def role_kb():
    return RM(keyboard=[[KB(text=t)] for t in ROLES.values()], resize_keyboard=True)

def type_kb():
    return RM(keyboard=[[KB(text=t)] for t in BTYPES.values()] + [[KB(text=B_CANCEL)]], resize_keyboard=True)

def phone_kb():
    return RM(keyboard=[[KB(text="📞 Raqamni yuborish", request_contact=True)], [KB(text=B_CANCEL)]], resize_keyboard=True)

def kb_for(step, m=None):
    if step == "phone": return phone_kb()
    if step == "biz_type": return type_kb()
    return cancel_kb()


def valid_name(t):
    t = (t or "").strip()
    return t if 2 <= len(t.split()) <= 6 and 5 <= len(t) <= 100 else None

def valid_text(t, lo=2, hi=150):
    t = (t or "").strip()
    return t if lo <= len(t) <= hi else None

def norm_phone(p):
    d = re.sub(r"\D", "", p or "")
    return "+" + d if 9 <= len(d) <= 15 else None

def pick(table, text):
    return next((k for k, v in table.items() if v == text), None)


BAD = {"name": "Iltimos, ism va familiyani to'liq yozing (masalan: Alisher Karimov).",
       "address": "Manzil juda qisqa. Iltimos, to'liqroq yozing.",
       "farm": "Nom juda qisqa. Qaytadan yozing.", "biz_name": "Nom juda qisqa. Qaytadan yozing.",
       "biz_type": "Iltimos, ro'yxatdagi tugmalardan birini tanlang.",
       "phone": "Iltimos, o'z raqamingizni «📞 Raqamni yuborish» tugmasi orqali yuboring."}


def parse(step, m: Message):
    """Validate one answer; returns (db_field, value) or None."""
    if step == "phone":
        if not m.contact or m.contact.user_id != m.from_user.id: return None
        p = norm_phone(m.contact.phone_number); return ("phone", p) if p else None
    t = m.text
    if step == "name": v = valid_name(t); return ("name", v) if v else None
    if step == "address": v = valid_text(t, 5, 250); return ("address", v) if v else None
    if step == "farm": v = valid_text(t); return ("farm_name", v) if v else None
    if step == "biz_name": v = valid_text(t); return ("business_name", v) if v else None
    if step == "biz_type": v = pick(BTYPES, t); return ("business_type", v) if v else None


def profile_text(u):
    t = (f"👤 <b>Profil</b>\n\nIsm: {escape(u['name'] or '—')}\nTelefon: {escape(u['phone'] or '—')}\n"
         f"Manzil: {escape(u['address'] or '—')}\nFaol rol: {ROLES[u['role']]}\n"
         f"Barcha rollar: {', '.join(ROLES[r] for r in u['roles'])}")
    if "seller" in u["roles"]: t += f"\nXo'jalik: {escape(u['farm_name'] or '—')}"
    if "business" in u["roles"]:
        t += f"\nBiznes: {escape(u['business_name'] or '—')} ({BTYPES.get(u['business_type'], '—')})"
    return t


def profile_kb(u):
    rows = [[IB(text="✏️ Ism", callback_data="pf:name"), IB(text="✏️ Telefon", callback_data="pf:phone")],
            [IB(text="✏️ Manzil", callback_data="pf:address")]]
    if "seller" in u["roles"]: rows.append([IB(text="✏️ Xo'jalik nomi", callback_data="pf:farm")])
    if "business" in u["roles"]: rows.append([IB(text="✏️ Biznes ma'lumotlari", callback_data="pf:biz_name")])
    return IM(inline_keyboard=rows)


# ---------- /start & registration ----------
@reg.message(CommandStart())
async def start(m: Message, state: FSMContext, u=None):
    await state.clear(); await ensure_user(m)
    if u:
        return await m.answer("🌾 <b>Dehqondan Xaridorgacha</b> botiga xush kelibsiz!\n\n"
            "Dehqonlar mahsulotini to'g'ridan-to'g'ri xaridorlarga soting va sifatli, yangi mahsulotlarni arzon narxda xarid qiling.\n"
            f"Ro'yxatdan o'tish va e'lon joylash bepul. Xaridor faqat mahsulot narxini to'laydi; 5% xizmat haqi faqat sotuvchidan, muvaffaqiyatli yetkazilgan sotuvdan olinadi.\n\nFaol rol: {ROLES[u['role']]}", reply_markup=menu(m.from_user.id, u["role"]))
    await state.set_state(Reg.role)
    await m.answer("🌾 <b>Dehqondan Xaridorgacha</b> botiga xush kelibsiz!\n\n"
        "Davom etish uchun ro'yxatdan o'ting. Siz kimsiz?\n"
        "Ro'yxatdan o'tish va e'lon joylash bepul. Xaridor faqat mahsulot narxini to'laydi; 5% xizmat haqi faqat sotuvchidan, muvaffaqiyatli yetkazilgan sotuvdan olinadi.", reply_markup=role_kb())


@reg.message(F.text == B_CANCEL, StateFilter(Reg, Edit))
async def cancel(m: Message, state: FSMContext, u=None):
    d = await state.get_data(); await state.clear()
    if u: return await m.answer("Bekor qilindi.", reply_markup=menu(m.from_user.id, u["role"]))
    await m.answer("Bekor qilindi. Qayta boshlash uchun /start yuboring.", reply_markup=ReplyKeyboardRemove())


async def advance(m: Message, state: FSMContext, u=None):
    d = await state.get_data()
    if not d["steps"]: return await finish(m, state, d)
    s = d["steps"][0]; await state.set_state(getattr(Reg, s))
    await m.answer(PROMPTS[s], reply_markup=kb_for(s))


async def start_flow(m: Message, state: FSMContext, role, adding, user):
    steps = list(STEPS[role]) if adding else ["name", "phone", "address"] + STEPS[role]
    await state.update_data(role=role, adding=adding, steps=steps, vals={}, uid=user.id, username=user.username)
    await advance(m, state)


@reg.message(Reg.role)
async def pick_role(m: Message, state: FSMContext):
    role = pick(ROLES, m.text)
    if not role: return await m.answer("Iltimos, quyidagi tugmalardan birini tanlang.", reply_markup=role_kb())
    await start_flow(m, state, role, False, m.from_user)


async def step_answer(m: Message, state: FSMContext, step):
    r = parse(step, m)
    if not r: return await m.answer(BAD[step], reply_markup=kb_for(step))
    d = await state.get_data(); vals = d["vals"]; vals[r[0]] = r[1]
    await state.update_data(vals=vals, steps=d["steps"][1:])
    await advance(m, state)

def _reg_handler(step):
    async def h(m: Message, state: FSMContext): await step_answer(m, state, step)
    return h

for _s in ("name", "phone", "address", "farm", "biz_name", "biz_type"):
    reg.message.register(_reg_handler(_s), getattr(Reg, _s))


async def finish(m: Message, state: FSMContext, d):
    uid, role, v = d["uid"], d["role"], d["vals"]; await state.clear()
    fields = {k: v.get(k) for k in ("name", "phone", "address", "farm_name", "business_name", "business_type")}
    await db.pool.execute("""
        INSERT INTO users(id,name,phone,address,username,role,roles,farm_name,business_name,business_type,registered_at)
        VALUES($1,$2,$3,$4,$5,$6::text,ARRAY[$6::text],$7,$8,$9,now())
        ON CONFLICT(id) DO UPDATE SET
          name=COALESCE($2,users.name), phone=COALESCE($3,users.phone), address=COALESCE($4,users.address),
          username=$5, role=$6::text,
          roles=CASE WHEN $6::text = ANY(users.roles) THEN users.roles ELSE array_append(users.roles,$6::text) END,
          farm_name=COALESCE($7,users.farm_name), business_name=COALESCE($8,users.business_name),
          business_type=COALESCE($9,users.business_type),
          registered_at=COALESCE(users.registered_at, now())""",
        uid, fields["name"], fields["phone"], fields["address"], d["username"], role,
        fields["farm_name"], fields["business_name"], fields["business_type"])
    set_role(uid, role)
    head = f"✅ {ROLES[role]} roli qo'shildi." if d["adding"] else "✅ Ro'yxatdan muvaffaqiyatli o'tdingiz!"
    await m.answer(f"{head}\nFaol rol: {ROLES[role]}", reply_markup=menu(uid, role))
    if role == "seller":
        row = await db.pool.fetchrow("SELECT * FROM users WHERE id=$1", uid)
        if row["seller_status"] == "pending":
            await m.answer("⏳ Sotuvchi hisobingiz administrator tomonidan tekshiriladi. Tasdiqlangach mahsulot joylay olasiz va xabar olasiz.", reply_markup=menu(uid, role))
            for a in ADMINS:
                try: await notify(m.bot.send_message, a, "🆕 Yangi sotuvchi ro'yxatdan o'tdi:\n\n" + seller_text(row), reply_markup=seller_kb(row))
                except Exception: pass


# ---------- profile & editing ----------
@reg.message(F.text == B_PROFILE, Role("seller", "buyer", "business"))
async def profile(m: Message, u):
    await m.answer(profile_text(u), reply_markup=profile_kb(u))


EDIT_PROMPTS = {"name": "name", "phone": "phone", "address": "address", "farm": "farm", "biz_name": "biz_name"}

@reg.callback_query(F.data.startswith("pf:"), Role("seller", "buyer", "business"))
async def edit_cb(c: CallbackQuery, state: FSMContext, u):
    f = c.data[3:]
    if f not in EDIT_PROMPTS: return await c.answer()
    if (f == "farm" and "seller" not in u["roles"]) or (f == "biz_name" and "business" not in u["roles"]):
        return await c.answer("Mumkin emas", show_alert=True)
    await state.set_state(getattr(Edit, f)); await c.answer()
    await c.message.answer(PROMPTS[f], reply_markup=kb_for(f))


async def save_edit(m: Message, state: FSMContext, step, u):
    r = parse(step, m)
    if not r: return await m.answer(BAD[step], reply_markup=kb_for(step))
    col, val = r
    await db.pool.execute(f"UPDATE users SET {col}=$1 WHERE id=$2", val, m.from_user.id)  # col comes from parse(), never user input
    if step == "biz_name":  # business details are two steps: name, then type
        await state.set_state(Edit.biz_type)
        return await m.answer(PROMPTS["biz_type"], reply_markup=type_kb())
    await state.clear()
    u = await db.pool.fetchrow("SELECT * FROM users WHERE id=$1", m.from_user.id)
    await m.answer("✅ Yangilandi.", reply_markup=menu(m.from_user.id, u["role"]))
    await m.answer(profile_text(u), reply_markup=profile_kb(u))

def _edit_handler(step):
    async def h(m: Message, state: FSMContext, u=None): await save_edit(m, state, step, u)
    return h

for _s in ("name", "phone", "address", "farm", "biz_name", "biz_type"):
    reg.message.register(_edit_handler(_s), getattr(Edit, _s))


# ---------- role switching ----------
@reg.message(F.text == B_ROLE, Role("seller", "buyer", "business"))
async def role_menu(m: Message, u):
    rows = []
    for k, t in ROLES.items():
        mark = "✅ " if k == u["role"] else ("" if k in u["roles"] else "➕ ")
        rows.append([IB(text=mark + t, callback_data=f"role:{k}")])
    await m.answer("🔄 Rolni tanlang.\n✅ — hozirgi rol, ➕ — yangi rol qo'shish.", reply_markup=IM(inline_keyboard=rows))


@reg.callback_query(F.data.startswith("role:"), Role("seller", "buyer", "business"))
async def role_cb(c: CallbackQuery, state: FSMContext, u):
    role = c.data[5:]
    if role not in ROLES: return await c.answer()
    await c.answer(); await c.message.delete()
    if role == u["role"]: return
    if role in u["roles"]:
        await db.pool.execute("UPDATE users SET role=$1 WHERE id=$2", role, u["id"]); set_role(u["id"], role)
        return await c.message.answer(f"✅ Faol rol: {ROLES[role]}", reply_markup=menu(u["id"], role))
    await c.message.answer(f"{ROLES[role]} roli uchun qo'shimcha ma'lumot kerak.")
    await start_flow(c.message, state, role, True, c.from_user)
