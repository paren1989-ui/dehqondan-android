import asyncio, logging, os
from html import escape
from decimal import Decimal
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (InlineKeyboardButton as IB, InlineKeyboardMarkup as IM,
                           KeyboardButton as KB, Message, CallbackQuery,
                           ReplyKeyboardMarkup as RM, ReplyKeyboardRemove)
import db
from common import *
from registration import reg
from pairing import router as pairing_router

r = Router()
SELLER, BUYER = Role("seller"), Role(*BUYING)

class AddP(StatesGroup):
    name = State(); desc = State(); price = State(); unit = State(); qty = State(); photo = State()
class Search(StatesGroup): q = State()
class Qty(StatesGroup): qty = State()
class Checkout(StatesGroup): address = State()
class EditP(StatesGroup): price = State(); qty = State(); name = State(); desc = State()

@r.message(F.text == B_CANCEL)
async def cancel(m: Message, state: FSMContext):
    await state.clear(); await m.answer("Bekor qilindi.", reply_markup=menu(m.from_user.id))

CATEGORIES = ("Sabzavot", "Meva", "Don", "Sut mahsulotlari", "Go‘sht", "Boshqa")


def category_keys(prefix):
    return IM(inline_keyboard=[[IB(text=label, callback_data=f"{prefix}:{i}")]
                               for i,label in enumerate(CATEGORIES)])


@r.callback_query(F.data.startswith("cat:"), BUYER)
async def filter_category(c:CallbackQuery):
    index=int(c.data.split(":")[1])
    if index not in range(len(CATEGORIES)):
        return await c.answer("Toifa topilmadi.")
    rows=await db.pool.fetch(f"SELECT * FROM products WHERE status='approved' AND {SELLER_OK} AND quantity>0 AND category=$1 ORDER BY id DESC LIMIT 100",CATEGORIES[index])
    await c.answer()
    await send_products(c.message,rows)


@r.callback_query(F.data.startswith("pickcat:"), SELLER)
async def pick_category(c:CallbackQuery,u):
    pid=int(c.data.split(":")[1])
    allowed=await db.pool.fetchval("SELECT id FROM products WHERE id=$1 AND seller_id=$2",pid,c.from_user.id)
    if not allowed or u["seller_status"]!="approved":
        return await c.answer("Ruxsat yo‘q.")
    await c.message.answer("Mahsulot toifasini tanlang.",reply_markup=category_keys(f"setcat:{pid}"))
    await c.answer()


@r.callback_query(F.data.startswith("setcat:"), SELLER)
async def set_category(c:CallbackQuery,u):
    _,pid,index=c.data.split(":")
    if int(index) not in range(len(CATEGORIES)) or u["seller_status"]!="approved":
        return await c.answer("Ruxsat yo‘q.")
    changed=await db.pool.fetchval("UPDATE products SET category=$1 WHERE id=$2 AND seller_id=$3 AND status NOT IN ('removed','rejected') RETURNING id",CATEGORIES[int(index)],int(pid),c.from_user.id)
    await c.answer("Toifa saqlandi." if changed else "Mahsulot topilmadi.")


# ---------- catalog ----------
def card(p):
    return (f"<b>{p['name']}</b>\n{p['description'] or ''}\n\n💵 {money(p['price'])} / {p['unit']}\n"
            f"📦 Mavjud: {num(p['quantity'])} {p['unit']}")

async def send_products(m: Message, rows):
    if not rows:
        return await m.answer("Mahsulot topilmadi.")
    for p in rows:
        kb = IM(inline_keyboard=[[IB(text="🛒 Savatga qo'shish", callback_data=f"add:{p['id']}")],
                                 [IB(text="🚩 Shikoyat qilish", callback_data=f"rp:{p['id']}")]])
        if p["photo_id"]: await m.answer_photo(p["photo_id"], caption=card(p), reply_markup=kb)
        else: await m.answer(card(p), reply_markup=kb)

@r.message(F.text == B_PROD, BUYER)
async def products(m: Message):
    await m.answer("Toifa bo‘yicha saralash", reply_markup=category_keys("cat"))
    rows = await db.pool.fetch(f"SELECT * FROM products WHERE status='approved' AND {SELLER_OK} AND quantity>0 ORDER BY id DESC LIMIT 20")
    await send_products(m, rows)

@r.message(F.text == B_SEARCH, BUYER)
async def search_s(m: Message, state: FSMContext):
    await state.set_state(Search.q); await m.answer("Qidirilayotgan mahsulot nomini yozing:", reply_markup=cancel_kb())

@r.message(Search.q)
async def search_q(m: Message, state: FSMContext):
    await state.clear()
    rows = await db.pool.fetch(f"SELECT * FROM products WHERE status='approved' AND {SELLER_OK} AND quantity>0 AND (name ILIKE $1 OR description ILIKE $1) ORDER BY id DESC LIMIT 20", f"%{m.text}%")
    await m.answer(f"Natijalar: {len(rows)} ta", reply_markup=menu(m.from_user.id))
    await send_products(m, rows)

# ---------- cart ----------
@r.callback_query(F.data.startswith("add:"), BUYER)
async def add_cb(c: CallbackQuery, state: FSMContext):
    pid = int(c.data[4:])
    await state.set_state(Qty.qty); await state.update_data(pid=pid)
    await c.message.answer("Miqdorni kiriting (masalan: 2 yoki 1.5):", reply_markup=cancel_kb()); await c.answer()

@r.message(Qty.qty)
async def qty_in(m: Message, state: FSMContext):
    try: q = Decimal(m.text.replace(",", ".")); assert q > 0
    except Exception: return await m.answer("Iltimos, to'g'ri son kiriting.")
    pid = (await state.get_data())["pid"]; await state.clear(); await ensure_user(m)
    p = await db.pool.fetchrow(f"SELECT * FROM products WHERE id=$1 AND status='approved' AND {SELLER_OK}", pid)
    if not p: return await m.answer("Mahsulot topilmadi.", reply_markup=menu(m.from_user.id))
    if q > p["quantity"]: return await m.answer(f"Omborda faqat {num(p['quantity'])} {p['unit']} bor.", reply_markup=menu(m.from_user.id))
    await db.pool.execute("INSERT INTO cart_items VALUES($1,$2,$3) ON CONFLICT(user_id,product_id) DO UPDATE SET qty=$3", m.from_user.id, pid, q)
    await m.answer(f"✅ Savatga qo'shildi: {p['name']} — {num(q)} {p['unit']}", reply_markup=menu(m.from_user.id))

async def cart_rows(uid):
    return await db.pool.fetch("SELECT c.qty, p.* FROM cart_items c JOIN products p ON p.id=c.product_id WHERE c.user_id=$1 ORDER BY p.id", uid)

@r.message(F.text == B_CART, BUYER)
async def cart(m: Message):
    rows = await cart_rows(m.from_user.id)
    if not rows: return await m.answer("🛒 Savatingiz bo'sh.")
    total = sum(x["qty"] * x["price"] for x in rows)
    txt = "🛒 <b>Savat</b>\n\n" + "\n".join(f"• {x['name']}: {num(x['qty'])} {x['unit']} × {money(x['price'])} = {money(x['qty']*x['price'])}" for x in rows)
    txt += f"\n\n<b>Jami: {money(total)}</b>"
    kb = [[IB(text=f"🗑 {x['name']}", callback_data=f"del:{x['id']}")] for x in rows]
    kb.append([IB(text="✅ Buyurtma berish", callback_data="checkout"), IB(text="🧹 Tozalash", callback_data="clear")])
    await m.answer(txt, reply_markup=IM(inline_keyboard=kb))

@r.callback_query(F.data.startswith("del:"), BUYER)
async def del_cb(c: CallbackQuery):
    await db.pool.execute("DELETE FROM cart_items WHERE user_id=$1 AND product_id=$2", c.from_user.id, int(c.data[4:]))
    await c.answer("O'chirildi"); await c.message.delete()

@r.callback_query(F.data == "clear", BUYER)
async def clear_cb(c: CallbackQuery):
    await db.pool.execute("DELETE FROM cart_items WHERE user_id=$1", c.from_user.id)
    await c.answer("Tozalandi"); await c.message.edit_text("🛒 Savat bo'sh.")

B_USEADDR = "📍 Profildagi manzildan foydalanish"

@r.callback_query(F.data == "checkout", BUYER)
async def checkout(c: CallbackQuery, state: FSMContext, u):
    await state.set_state(Checkout.address)
    rows = ([[KB(text=B_USEADDR)]] if u["address"] else []) + [[KB(text=B_CANCEL)]]
    await c.message.answer(f"📞 Telefon: {u['phone'] or '—'} (profilingizdan)\n📍 Yetkazib berish manzilini yozing:"
                           + (f"\nProfildagi manzil: {u['address']}" if u["address"] else ""),
                           reply_markup=RM(keyboard=rows, resize_keyboard=True))
    await c.answer()

@r.message(Checkout.address)
async def co_addr(m: Message, state: FSMContext, bot: Bot, u):
    await state.clear(); uid = m.from_user.id
    d = {'phone': u['phone']}; addr = u['address'] if m.text == B_USEADDR else m.text
    async with db.pool.acquire() as con, con.transaction():
        await con.execute("SELECT id FROM users WHERE id=$1 FOR UPDATE", uid)
        rows = await con.fetch("SELECT c.qty, p.*, s.seller_status FROM cart_items c JOIN products p ON p.id=c.product_id JOIN users s ON s.id=p.seller_id WHERE c.user_id=$1 ORDER BY p.id FOR UPDATE OF p, c", uid)
        if not rows: return await m.answer("Savat bo'sh.", reply_markup=menu(uid))
        for x in rows:
            if x["qty"] > x["quantity"] or x["status"] != "approved" or x["seller_status"] != "approved":
                return await m.answer(f"«{x['name']}» yetarli emas. Savatni yangilang.", reply_markup=menu(uid))
        total = sum(x["qty"] * x["price"] for x in rows)
        oid = await con.fetchval("INSERT INTO orders(buyer_id,total,commission,phone,address) VALUES($1,$2,$3,$4,$5) RETURNING id", uid, total, Decimal(0), d["phone"], addr)
        for x in rows:
            await con.execute("INSERT INTO order_items(order_id,product_id,seller_id,name,price,qty,unit) VALUES($1,$2,$3,$4,$5,$6,$7)", oid, x["id"], x["seller_id"], x["name"], x["price"], x["qty"], x["unit"])
            await con.execute("UPDATE products SET quantity=quantity-$1 WHERE id=$2", x["qty"], x["id"])
        await con.execute("DELETE FROM cart_items WHERE user_id=$1", uid)
    await m.answer(f"✅ Buyurtma #{oid} qabul qilindi!\nJami to'lov: {money(total)} (qo'shimcha xizmat haqi yo'q)", reply_markup=menu(uid))
    for s in {x["seller_id"] for x in rows}:
        items = [x for x in rows if x["seller_id"] == s]
        t = "\n".join(f"• {x['name']}: {num(x['qty'])} {x['unit']}" for x in items)
        try:
            await notify(bot.send_message, s, f"🆕 Yangi buyurtma #{oid}\n{t}\n👤 {u['name']}\n📞 {d['phone']}\n📍 {addr}",
                reply_markup=IM(inline_keyboard=[[IB(text="✅ Tasdiqlash", callback_data=f"os:{oid}:confirmed"), IB(text="❌ Rad etish", callback_data=f"os:{oid}:cancelled")]]))
        except Exception: pass
    for a in ADMINS:
        try: await notify(bot.send_message, a, f"🆕 Yangi buyurtma #{oid}: {money(total)}")
        except Exception: pass

# ---------- orders ----------
async def order_text(o):
    items = await db.pool.fetch("SELECT * FROM order_items WHERE order_id=$1", o["id"])
    t = "\n".join(f"  • {i['name']}: {num(i['qty'])} {i['unit']} × {money(i['price'])}" for i in items)
    return f"<b>Buyurtma #{o['id']}</b> — {STATUS[o['status']]}\n{t}\nJami: {money(o['total'])}\n📍 {o['address']}"

@r.message(F.text == B_ORDERS, BUYER)
async def my_orders(m: Message):
    rows = await db.pool.fetch("SELECT * FROM orders WHERE buyer_id=$1 ORDER BY id DESC LIMIT 10", m.from_user.id)
    if not rows: return await m.answer("Sizda buyurtmalar yo'q.")
    details = await db.pool.fetchval("SELECT value FROM payment_settings WHERE key='buyer_details'")
    for o in rows:
        kb = IM(inline_keyboard=[[IB(text="❌ Bekor qilish", callback_data=f"os:{o['id']}:cancelled")]]) if o["status"] == "new" else None
        status = await db.pool.fetchval("SELECT status FROM buyer_payments WHERE order_id=$1 ORDER BY id DESC LIMIT 1", o["id"])
        if o["status"] in ("confirmed","delivered") and details and status not in ("pending", "approved"):
            kb = IM(inline_keyboard=[[IB(text="💳 Buyurtmani to‘lash", callback_data=f"buyerpay:{o['id']}")]])
        note = {"pending": "Chek tekshiruvda", "approved": "To‘lov tasdiqlangan", "rejected": "Chek rad etilgan"}
        await m.answer(await order_text(o) + ("\n💳 " + note[status] if status else ""), reply_markup=kb)

@r.message(F.text == B_SALES, SELLER)
async def sales(m: Message):
    rows = await db.pool.fetch("""SELECT o.*, (SELECT sum(price*qty) FROM order_items WHERE order_id=o.id AND seller_id=$1) AS mine
        FROM orders o WHERE o.id IN (SELECT order_id FROM order_items WHERE seller_id=$1) ORDER BY o.id DESC LIMIT 10""", m.from_user.id)
    if not rows: return await m.answer("Hozircha sotuvlar yo'q.")
    for o in rows:
        net = o["mine"] - comm_of(o["mine"])
        kb = None
        if o["status"] == "new": kb = IM(inline_keyboard=[[IB(text="✅ Tasdiqlash", callback_data=f"os:{o['id']}:confirmed"), IB(text="❌ Rad etish", callback_data=f"os:{o['id']}:cancelled")]])
        elif o["status"] == "confirmed": kb = IM(inline_keyboard=[[IB(text="🚚 Yetkazildi", callback_data=f"os:{o['id']}:delivered")]])
        await m.answer(await order_text(o) + f"\n📞 {o['phone']}\n💰 Sotuv: {money(o['mine'])}" + (f"\n➖ Xizmat haqi (5%): {money(comm_of(o['mine']))}\n💰 Sizga: {money(net)}" if o["status"] == "delivered" else "\n(Xizmat haqi faqat yetkazilgan sotuvdan olinadi)"), reply_markup=kb)

@r.callback_query(F.data.startswith("os:"))
async def order_status(c: CallbackQuery, bot: Bot):
    _, oid, st = c.data.split(":"); oid = int(oid); uid = c.from_user.id
    o = await db.pool.fetchrow("SELECT * FROM orders WHERE id=$1", oid)
    if not o: return await c.answer("Topilmadi")
    is_seller = await db.pool.fetchval("SELECT 1 FROM order_items WHERE order_id=$1 AND seller_id=$2", oid, uid)
    allowed = (uid in ADMINS or is_seller or (uid == o["buyer_id"] and st == "cancelled"))
    ok = {"new": {"confirmed", "cancelled"}, "confirmed": {"delivered", "cancelled"}}.get(o["status"], set())
    if not allowed or st not in ok: return await c.answer("Mumkin emas", show_alert=True)
    async with db.pool.acquire() as con, con.transaction():
        await con.execute("SELECT id FROM orders WHERE id=$1 FOR UPDATE", oid)
        if st == "cancelled" and await con.fetchval("SELECT 1 FROM buyer_payments WHERE order_id=$1 AND status!='rejected'", oid):
            return await c.answer("Bu buyurtmada to‘lov cheki mavjud.", show_alert=True)
        n = await con.execute("UPDATE orders SET status=$1 WHERE id=$2 AND status=$3", st, oid, o["status"])
        if not n.endswith("1"): return await c.answer("Mumkin emas", show_alert=True)
        if st == "cancelled":
            await con.execute("UPDATE products p SET quantity=p.quantity+i.qty FROM order_items i WHERE i.order_id=$1 AND p.id=i.product_id", oid)
        if st == "delivered":  # commission is charged to the seller only for completed sales, once per (order, seller)
            await con.execute("""INSERT INTO commission_ledger(order_id,seller_id,sale_amount,commission)
                SELECT order_id, seller_id, sum(price*qty), round(sum(price*qty)*$2, 2) FROM order_items
                WHERE order_id=$1 AND seller_id IS NOT NULL GROUP BY order_id, seller_id ON CONFLICT (order_id, seller_id) DO NOTHING""", oid, COMMISSION)
            await con.execute("UPDATE orders SET commission=(SELECT coalesce(sum(commission),0) FROM commission_ledger WHERE order_id=$1) WHERE id=$1", oid)
    await c.answer("Yangilandi"); await c.message.edit_reply_markup(reply_markup=None)
    try: await notify(bot.send_message, o["buyer_id"], f"Buyurtma #{oid}: {STATUS[st]}")
    except Exception: pass

# ---------- seller: add product ----------
NOT_VERIFIED = {"pending": "⏳ Sotuvchi hisobingiz hali administrator tomonidan tasdiqlanmagan. Tasdiqlangach mahsulot joylay olasiz.",
                "rejected": "❌ Sotuvchi hisobingiz rad etilgan. Mahsulot joylay olmaysiz. Batafsil ma'lumot uchun administratorga murojaat qiling.",
                "blocked": "⛔ Hisobingiz bloklangan. Mahsulot joylay olmaysiz. Administrator bilan bog'laning."}

@r.message(F.text == B_ADD, SELLER)
async def add_start(m: Message, state: FSMContext, u):
    if u["seller_status"] != "approved": return await m.answer(NOT_VERIFIED[u["seller_status"]])
    await ensure_user(m); await state.set_state(AddP.name)
    await m.answer("Mahsulot nomi (masalan: Pomidor):", reply_markup=cancel_kb())

@r.message(AddP.name)
async def a_name(m: Message, state: FSMContext):
    await state.update_data(name=m.text); await state.set_state(AddP.desc); await m.answer("Qisqacha tavsif (hudud, sifat va h.k.):")

@r.message(AddP.desc)
async def a_desc(m: Message, state: FSMContext):
    await state.update_data(desc=m.text); await state.set_state(AddP.price); await m.answer("Narxi (so'm, bir birlik uchun):")

@r.message(AddP.price)
async def a_price(m: Message, state: FSMContext):
    try: v = Decimal(m.text.replace(" ", "").replace(",", ".")); assert v > 0
    except Exception: return await m.answer("To'g'ri narx kiriting.")
    await state.update_data(price=str(v)); await state.set_state(AddP.unit)
    await m.answer("O'lchov birligi:", reply_markup=RM(keyboard=[[KB(text="kg"), KB(text="dona"), KB(text="litr")], [KB(text=B_CANCEL)]], resize_keyboard=True))

@r.message(AddP.unit)
async def a_unit(m: Message, state: FSMContext):
    await state.update_data(unit=m.text[:10]); await state.set_state(AddP.qty); await m.answer("Mavjud miqdor:", reply_markup=cancel_kb())

@r.message(AddP.qty)
async def a_qty(m: Message, state: FSMContext):
    try: v = Decimal(m.text.replace(",", ".")); assert v > 0
    except Exception: return await m.answer("To'g'ri miqdor kiriting.")
    await state.update_data(qty=str(v)); await state.set_state(AddP.photo); await m.answer("📷 Mahsulot rasmini yuboring:")

@r.message(AddP.photo, F.photo)
async def a_photo(m: Message, state: FSMContext, bot: Bot):
    d = await state.get_data(); await state.clear()
    st = await db.pool.fetchval("SELECT seller_status FROM users WHERE id=$1", m.from_user.id)
    if st != "approved": return await m.answer(NOT_VERIFIED.get(st, NOT_VERIFIED["pending"]), reply_markup=menu(m.from_user.id))
    pid = await db.pool.fetchval("INSERT INTO products(seller_id,name,description,price,unit,quantity,photo_id,status) VALUES($1,$2,$3,$4,$5,$6,$7,'approved') RETURNING id",
        m.from_user.id, d["name"], d["desc"], Decimal(d["price"]), d["unit"], Decimal(d["qty"]), m.photo[-1].file_id)
    await m.answer("Mahsulot toifasini tanlashingiz mumkin.", reply_markup=category_keys(f"setcat:{pid}"))
    await m.answer("✅ Mahsulot e'lon qilindi.", reply_markup=menu(m.from_user.id))

@r.message(AddP.photo)
async def a_photo_bad(m: Message): await m.answer("Iltimos, rasm yuboring.")

@r.message(F.text == B_MINE, SELLER)
async def mine(m: Message, u):
    rows = await db.pool.fetch("SELECT * FROM products WHERE seller_id=$1 ORDER BY id DESC LIMIT 20", m.from_user.id)
    if not rows: return await m.answer("Sizda mahsulotlar yo'q.")
    for p in rows:
        kb = IM(inline_keyboard=[[IB(text="✏️ Nomi", callback_data=f"pe:{p['id']}:name"), IB(text="✏️ Tavsif", callback_data=f"pe:{p['id']}:desc")],
                                 [IB(text="✏️ Narx", callback_data=f"pe:{p['id']}:price"), IB(text="✏️ Miqdor", callback_data=f"pe:{p['id']}:qty")],
                                 [IB(text="Toifa", callback_data=f"pickcat:{p['id']}"), IB(text="🗑 O'chirish", callback_data=f"pd:{p['id']}")]]) if p["status"] not in ("rejected", "removed") and u["seller_status"] != "blocked" else None
        t = card(p) + f"\nHolat: {PSTATUS[p['status']]}"
        if p["photo_id"]: await m.answer_photo(p["photo_id"], caption=t, reply_markup=kb)
        else: await m.answer(t, reply_markup=kb)

@r.callback_query(F.data.startswith("pe:"), SELLER)
async def pedit(c: CallbackQuery, state: FSMContext, u):
    _, pid, f = c.data.split(":")
    if f not in ("price", "qty", "name", "desc") or u["seller_status"] == "blocked": return await c.answer("Mumkin emas", show_alert=True)
    p = await db.pool.fetchrow("SELECT * FROM products WHERE id=$1 AND seller_id=$2 AND status NOT IN ('rejected','removed')", int(pid), c.from_user.id)
    if not p: return await c.answer("Topilmadi", show_alert=True)
    await state.set_state(getattr(EditP, f)); await state.update_data(pid=p["id"])
    what = {"price": "narxni (so'm)", "qty": "miqdorni", "name": "nomni", "desc": "tavsifni"}[f]
    await c.message.answer(f"«{p['name']}» uchun yangi {what} kiriting:", reply_markup=cancel_kb()); await c.answer()

@r.message(EditP.name)
@r.message(EditP.desc)
async def pedit_text(m: Message, state: FSMContext):
    is_name = await state.get_state() == EditP.name.state
    t = (m.text or "").strip()
    if not t or len(t) > 200: return await m.answer("Matn bo'sh yoki juda uzun. Qaytadan yozing.")
    pid = (await state.get_data())["pid"]; await state.clear()
    col = "name" if is_name else "description"
    n = await db.pool.execute(f"UPDATE products SET {col}=$1 WHERE id=$2 AND seller_id=$3 AND status NOT IN ('rejected','removed')", t, pid, m.from_user.id)
    await m.answer("✅ Yangilandi." if n.endswith("1") else "Mahsulot topilmadi.", reply_markup=menu(m.from_user.id))

@r.message(EditP.price)
@r.message(EditP.qty)
async def pedit_val(m: Message, state: FSMContext):
    is_price = await state.get_state() == EditP.price.state
    try:
        v = Decimal(m.text.replace(" ", "").replace(",", ".")); assert v > 0 if is_price else v >= 0
    except Exception: return await m.answer("To'g'ri son kiriting.")
    pid = (await state.get_data())["pid"]; await state.clear()
    col = "price" if is_price else "quantity"
    n = await db.pool.execute(f"UPDATE products SET {col}=$1 WHERE id=$2 AND seller_id=$3 AND status NOT IN ('rejected','removed')", v, pid, m.from_user.id)
    await m.answer("✅ Yangilandi." if n.endswith("1") else "Mahsulot topilmadi.", reply_markup=menu(m.from_user.id))

@r.message(F.text == B_STATS, SELLER)
async def stats(m: Message):
    uid = m.from_user.id
    day = "(o.created_at AT TIME ZONE 'Asia/Tashkent')::date = (now() AT TIME ZONE 'Asia/Tashkent')::date"
    s = await db.pool.fetchrow(f"""SELECT count(DISTINCT o.id) n, coalesce(sum(i.price*i.qty),0) gross,
        coalesce(sum(i.price*i.qty) FILTER (WHERE o.status='delivered'),0) delivered,
        coalesce(sum(i.price*i.qty) FILTER (WHERE {day}),0) today,
        coalesce(sum(i.price*i.qty) FILTER (WHERE o.created_at > now()-interval '7 days'),0) d7,
        coalesce(sum(i.price*i.qty) FILTER (WHERE o.created_at > now()-interval '30 days'),0) d30
        FROM order_items i JOIN orders o ON o.id=i.order_id WHERE i.seller_id=$1 AND o.status<>'cancelled'""", uid)
    by = {x["status"]: x["n"] for x in await db.pool.fetch(
        "SELECT o.status, count(DISTINCT o.id) n FROM order_items i JOIN orders o ON o.id=i.order_id WHERE i.seller_id=$1 GROUP BY o.status", uid)}
    top = await db.pool.fetch("""SELECT i.name, sum(i.qty) q, i.unit, sum(i.price*i.qty) t FROM order_items i JOIN orders o ON o.id=i.order_id
        WHERE i.seller_id=$1 AND o.status<>'cancelled' GROUP BY i.name, i.unit ORDER BY t DESC LIMIT 3""", uid)
    pc = {x["status"]: x["n"] for x in await db.pool.fetch("SELECT status, count(*) n FROM products WHERE seller_id=$1 GROUP BY status", uid)}
    L = await db.pool.fetchrow("""SELECT coalesce(sum(sale_amount),0) sales, coalesce(sum(commission),0) comm,
        coalesce(sum(paid_amount),0) paid, coalesce(sum(commission-paid_amount),0) debt
        FROM commission_ledger WHERE seller_id=$1""", uid)
    t = (f"📊 <b>Sotuvlar statistikasi</b>\n\nBuyurtmalar (bekor qilinmagan): {s['n']}\n"
         f"Yangi: {by.get('new', 0)} · Tasdiqlangan: {by.get('confirmed', 0)} · Yetkazilgan: {by.get('delivered', 0)} · Bekor: {by.get('cancelled', 0)}\n\n"
         f"Bugun: {money(s['today'])}\n7 kun: {money(s['d7'])}\n30 kun: {money(s['d30'])}\n\n"
         f"💼 <b>Komissiya hisobi</b> (faqat yetkazilgan sotuvlar)\n"
         f"Jami sotuv: {money(L['sales'])}\n➖ Xizmat haqi (5%): {money(L['comm'])}\n✅ To'langan komissiya: {money(L['paid'])}\n"
         f"⚠️ Qarz (to'lanmagan): {money(L['debt'])}\n💰 Sof daromad (95%): {money(L['sales'] - L['comm'])}\n\n"
         f"Mahsulotlar: {pc.get('approved', 0)} faol, {pc.get('pending', 0)} tekshiruvda")
    if top: t += "\n\n🏆 Eng ko'p sotilgan:\n" + "\n".join(f"{k}. {x['name']} — {num(x['q'])} {x['unit']} ({money(x['t'])})" for k, x in enumerate(top, 1))
    await m.answer(t)

@r.callback_query(F.data.startswith("pd:"), SELLER)
async def pdel(c: CallbackQuery):
    await db.pool.execute("UPDATE products SET status='rejected', quantity=0 WHERE id=$1 AND seller_id=$2 AND status<>'removed'", int(c.data[3:]), c.from_user.id)
    await c.answer("O'chirildi"); await c.message.delete()

# ---------- admin ----------
@r.message(F.text == B_ADMIN)
@r.message(Command("admin"))
async def admin(m: Message):
    if m.from_user.id not in ADMINS: return
    s = await db.pool.fetchrow("SELECT count(*) n, coalesce(sum(total),0) t, (SELECT coalesce(sum(commission),0) FROM commission_ledger) c FROM orders WHERE status<>'cancelled'")
    rows = await db.pool.fetch("SELECT * FROM products WHERE status='pending' ORDER BY id LIMIT 10")
    sellers = await db.pool.fetch("SELECT * FROM users WHERE 'seller' = ANY(roles) AND seller_status='pending' ORDER BY created_at LIMIT 10")
    reps = await db.pool.fetch("""SELECT p.*, count(*) n FROM product_reports r JOIN products p ON p.id=r.product_id
        WHERE r.status='open' AND p.status NOT IN ('rejected','removed') GROUP BY p.id ORDER BY max(r.created_at) DESC LIMIT 10""")
    await m.answer(f"⚙️ <b>Admin panel</b>\nBuyurtmalar: {s['n']}\nAylanma: {money(s['t'])}\n💰 Hisoblangan komissiya (5%, sotuvchidan): {money(s['c'])}\n"
                   f"Tasdiq kutayotgan sotuvchilar: {len(sellers)}\nTasdiq kutayotgan (eski) mahsulotlar: {len(rows)}\nShikoyat qilingan mahsulotlar: {len(reps)}\n\n"
                   "Buyruqlar: /sellers — barcha sotuvchilar, /products — mahsulotlarni boshqarish, /commissions — komissiya qarzlari, /payments — to'lovlar, /paydetails — komissiya rekvizitlari, /orderpaydetails — xaridor rekvizitlari, /orderpayments — buyurtma cheklari")
    for u in sellers: await m.answer(seller_text(u), reply_markup=seller_kb(u))
    for p in reps: await send_admin_product(m, p, f"\n🚩 Shikoyatlar: {p['n']}", report=True)
    for p in rows:
        kb = IM(inline_keyboard=[[IB(text="✅ Tasdiqlash", callback_data=f"ap:{p['id']}:approved"), IB(text="❌ Rad etish", callback_data=f"ap:{p['id']}:rejected")]])
        if p["photo_id"]: await m.answer_photo(p["photo_id"], caption=card(p), reply_markup=kb)
        else: await m.answer(card(p), reply_markup=kb)

async def send_admin_product(m, p, extra="", report=False):
    row = [IB(text="🗑 Olib tashlash", callback_data=f"ar:{p['id']}")]
    if report: row.append(IB(text="✔️ Shikoyatni yopish", callback_data=f"rd:{p['id']}"))
    kb = IM(inline_keyboard=[row])
    t = card(p) + f"\nSotuvchi ID: {p['seller_id']} · Holat: {PSTATUS[p['status']]}" + extra
    if p["photo_id"]: await m.answer_photo(p["photo_id"], caption=t, reply_markup=kb)
    else: await m.answer(t, reply_markup=kb)

@r.message(Command("sellers"))
async def sellers_list(m: Message):
    if m.from_user.id not in ADMINS: return
    rows = await db.pool.fetch("SELECT * FROM users WHERE 'seller' = ANY(roles) ORDER BY created_at DESC LIMIT 30")
    if not rows: return await m.answer("Sotuvchilar yo'q.")
    for u in rows: await m.answer(seller_text(u), reply_markup=seller_kb(u))

@r.message(Command("products"))
async def admin_products(m: Message):
    if m.from_user.id not in ADMINS: return
    rows = await db.pool.fetch("SELECT * FROM products WHERE status IN ('approved','pending') ORDER BY id DESC LIMIT 20")
    if not rows: return await m.answer("Mahsulot topilmadi.")
    for p in rows: await send_admin_product(m, p)

def comm_of(x): return (Decimal(x) * COMMISSION).quantize(Decimal("0.01"))

@r.message(Command("commissions"))
async def commissions(m: Message):
    if m.from_user.id not in ADMINS: return
    T = await db.pool.fetchrow("""SELECT coalesce(sum(sale_amount),0) sales, coalesce(sum(commission),0) comm,
        coalesce(sum(paid_amount),0) paid, coalesce(sum(commission-paid_amount),0) debt FROM commission_ledger""")
    rows = await db.pool.fetch("""SELECT l.seller_id, u.name, u.farm_name, u.phone, count(*) n, sum(l.commission-l.paid_amount) debt
        FROM commission_ledger l LEFT JOIN users u ON u.id=l.seller_id WHERE l.status='due' GROUP BY l.seller_id, u.name, u.farm_name, u.phone ORDER BY debt DESC LIMIT 30""")
    await m.answer(f"💳 <b>Komissiya to'lovlari</b>\nYetkazilgan sotuvlar: {money(T['sales'])}\nHisoblangan komissiya: {money(T['comm'])}\n"
                   f"✅ To'langan: {money(T['paid'])}\n⚠️ Qarz: {money(T['debt'])}\n\n"
                   "To'lov avtomatik yig'ilmaydi: qarz sotuvchi hisobida yoziladi va siz to'lov olganingizdan so'ng «To'landi» tugmasini bosasiz.")
    for x in rows:
        await m.answer(f"🧑‍🌾 {escape(x['name'] or str(x['seller_id']))} ({escape(x['farm_name'] or '—')})\n📞 {escape(x['phone'] or '—')}\n"
                       f"To'lanmagan buyurtmalar: {x['n']}\n⚠️ Qarz: {money(x['debt'])}",
                       reply_markup=IM(inline_keyboard=[[IB(text="✅ To'landi deb belgilash", callback_data=f"cp:{x['seller_id']}")]]))

@r.callback_query(F.data.startswith("cp:"))
async def commission_paid(c: CallbackQuery, bot: Bot):
    if c.from_user.id not in ADMINS: return await c.answer("Ruxsat yo'q", show_alert=True)
    sid = int(c.data[3:])
    async with db.pool.acquire() as con, con.transaction():
        rows = await con.fetch("SELECT id,commission-paid_amount AS remaining FROM commission_ledger WHERE seller_id=$1 AND status='due' ORDER BY id FOR UPDATE", sid)
        if not rows: return await c.answer("Qarz yo'q", show_alert=True)
        tot = sum(x["remaining"] for x in rows)
        await con.execute("UPDATE commission_ledger SET paid_amount=commission,status='paid',paid_at=now(),paid_by=$2 WHERE id=ANY($1::int[])", [x["id"] for x in rows], c.from_user.id)
        await con.execute("INSERT INTO commission_payments(seller_id,amount,status,applied,reviewed_at,reviewed_by) VALUES($1,$2,'approved',$2,now(),$3)", sid, tot, c.from_user.id)
    await c.answer("To'langan deb belgilandi"); await c.message.edit_reply_markup(reply_markup=None)
    try: await notify(bot.send_message, sid, f"✅ Komissiya to'lovi qabul qilindi: {money(tot)}. Rahmat!")
    except Exception: pass

SV = {"approve": ("approved", "✅ Sotuvchi hisobingiz tasdiqlandi! Endi mahsulotlaringizni joylashingiz mumkin — ular avtomatik e'lon qilinadi."),
      "reject": ("rejected", "❌ Afsuski, sotuvchi hisobingiz rad etildi. Mahsulot joylay olmaysiz."),
      "block": ("blocked", "⛔ Hisobingiz bloklandi. Mahsulotlaringiz xaridorlarga ko'rinmaydi."),
      "unblock": ("approved", "🔓 Hisobingiz blokdan chiqarildi. Mahsulotlaringiz yana ko'rinadi.")}

@r.callback_query(F.data.startswith("sv:"))
async def seller_action(c: CallbackQuery, bot: Bot):
    if c.from_user.id not in ADMINS: return await c.answer("Ruxsat yo'q", show_alert=True)
    _, uid, act = c.data.split(":")
    if act not in SV: return await c.answer()
    st, msg = SV[act]
    u = await db.pool.fetchrow("UPDATE users SET seller_status=$1 WHERE id=$2 AND 'seller' = ANY(roles) RETURNING *", st, int(uid))
    if not u: return await c.answer("Topilmadi", show_alert=True)
    await c.answer(SSTATUS[st])
    try: await c.message.edit_text(seller_text(u), reply_markup=seller_kb(u))
    except Exception: pass
    try: await notify(bot.send_message, u["id"], msg)
    except Exception: pass

@r.callback_query(F.data.startswith("ar:"))
async def admin_remove(c: CallbackQuery, bot: Bot):
    if c.from_user.id not in ADMINS: return await c.answer("Ruxsat yo'q", show_alert=True)
    pid = int(c.data[3:])
    p = await db.pool.fetchrow("UPDATE products SET status='removed' WHERE id=$1 RETURNING *", pid)
    if not p: return await c.answer("Topilmadi", show_alert=True)
    await db.pool.execute("DELETE FROM cart_items WHERE product_id=$1", pid)
    await db.pool.execute("UPDATE product_reports SET status='resolved' WHERE product_id=$1", pid)
    await c.answer("Olib tashlandi"); await c.message.edit_reply_markup(reply_markup=None)
    try: await notify(bot.send_message, p["seller_id"], f"🚫 Mahsulotingiz «{p['name']}» qoidalarga mos kelmagani uchun administrator tomonidan olib tashlandi.")
    except Exception: pass

@r.callback_query(F.data.startswith("rd:"))
async def report_dismiss(c: CallbackQuery):
    if c.from_user.id not in ADMINS: return await c.answer("Ruxsat yo'q", show_alert=True)
    await db.pool.execute("UPDATE product_reports SET status='resolved' WHERE product_id=$1", int(c.data[3:]))
    await c.answer("Shikoyat yopildi"); await c.message.edit_reply_markup(reply_markup=None)

@r.callback_query(F.data.startswith("rp:"), BUYER)
async def report_product(c: CallbackQuery, bot: Bot):
    pid = int(c.data[3:])
    p = await db.pool.fetchrow("SELECT * FROM products WHERE id=$1", pid)
    if not p: return await c.answer("Mahsulot topilmadi", show_alert=True)
    n = await db.pool.execute("INSERT INTO product_reports(product_id,reporter_id) VALUES($1,$2) ON CONFLICT DO NOTHING", pid, c.from_user.id)
    if not n.endswith("1"): return await c.answer("Siz allaqachon shikoyat qilgansiz.", show_alert=True)
    await c.answer("🚩 Shikoyatingiz administratorga yuborildi.", show_alert=True)
    cnt = await db.pool.fetchval("SELECT count(*) FROM product_reports WHERE product_id=$1 AND status='open'", pid)
    for a in ADMINS:
        try:
            kb = IM(inline_keyboard=[[IB(text="🗑 Olib tashlash", callback_data=f"ar:{pid}"), IB(text="✔️ Shikoyatni yopish", callback_data=f"rd:{pid}")]])
            t = "🚩 <b>Mahsulotga shikoyat</b>\n\n" + card(p) + f"\nSotuvchi ID: {p['seller_id']}\nShikoyatlar soni: {cnt}"
            if p["photo_id"]: await notify(bot.send_photo, a, p["photo_id"], caption=t, reply_markup=kb)
            else: await notify(bot.send_message, a, t, reply_markup=kb)
        except Exception: pass

@r.callback_query(F.data.startswith("ap:"))
async def approve(c: CallbackQuery, bot: Bot):
    if c.from_user.id not in ADMINS: return await c.answer("Ruxsat yo'q", show_alert=True)
    _, pid, st = c.data.split(":")
    p = await db.pool.fetchrow("UPDATE products SET status=$1 WHERE id=$2 RETURNING *", st, int(pid))
    await c.answer(PSTATUS[st]); await c.message.edit_reply_markup(reply_markup=None)
    try: await notify(bot.send_message, p["seller_id"], f"Mahsulotingiz «{p['name']}»: {PSTATUS[st]}")
    except Exception: pass

# ---------- manual commission payments ----------
class Pay(StatesGroup): amount = State(); receipt = State()
class AdminPay(StatesGroup): details = State()

async def debt_of(con, sid):
    return await con.fetchval("SELECT coalesce(sum(commission-paid_amount),0) FROM commission_ledger WHERE seller_id=$1", sid)

async def pending_of(con, sid):
    return await con.fetchval("SELECT coalesce(sum(amount),0) FROM commission_payments WHERE seller_id=$1 AND status='pending'", sid)

PAY_ST = {"pending": "⏳ Tekshiruvda", "approved": "✅ Tasdiqlangan", "rejected": "❌ Rad etilgan"}

def pay_line(p):
    return f"#{p['id']} · {p['created_at']:%d.%m.%Y %H:%M} · {money(p['amount'])} · {PAY_ST[p['status']]}"

@r.message(F.text == B_PAY, SELLER)
async def pay_start(m: Message, state: FSMContext):
    await state.clear(); uid = m.from_user.id
    debt = await debt_of(db.pool, uid); pend = await pending_of(db.pool, uid)
    det = await db.pool.fetchval("SELECT value FROM payment_settings WHERE key='details'")
    t = f"💳 <b>Komissiya to'lovi</b>\n\n⚠️ Qarz: {money(debt)}\n⏳ Tekshiruvdagi to'lovlar: {money(pend)}\n"
    t += f"\n<b>To'lov rekvizitlari:</b>\n{escape(det)}" if det else "\nTo'lov rekvizitlari hali administrator tomonidan kiritilmagan."
    free = debt - pend
    rows = []
    if free > 0 and det:
        rows.append([IB(text=f"💯 To'liq to'lash ({money(free)})", callback_data="pay:full"), IB(text="➗ Qisman to'lash", callback_data="pay:part")])
        t += "\n\nTo'lovni amalga oshirgach, «To'liq» yoki «Qisman» tugmasini bosing va chekni (rasm yoki PDF) yuboring."
    elif debt <= 0: t += "\n\n✅ Qarzingiz yo'q."
    rows.append([IB(text="📜 To'lovlar tarixi", callback_data="pay:hist")])
    await m.answer(t, reply_markup=IM(inline_keyboard=rows))

@r.callback_query(F.data == "pay:hist", SELLER)
async def pay_hist(c: CallbackQuery):
    rows = await db.pool.fetch("SELECT * FROM commission_payments WHERE seller_id=$1 ORDER BY id DESC LIMIT 15", c.from_user.id)
    await c.answer()
    await c.message.answer("📜 <b>To'lovlar tarixi</b>\n\n" + ("\n".join(pay_line(p) for p in rows) if rows else "To'lovlar yo'q."))

@r.callback_query(F.data.in_({"pay:full", "pay:part"}), SELLER)
async def pay_choose(c: CallbackQuery, state: FSMContext):
    uid = c.from_user.id
    free = await debt_of(db.pool, uid) - await pending_of(db.pool, uid)
    if free <= 0: return await c.answer("To'lanadigan qarz yo'q", show_alert=True)
    await c.answer()
    if c.data == "pay:full":
        await state.set_state(Pay.receipt); await state.update_data(amount=str(free))
        return await c.message.answer(f"To'lov summasi: {money(free)}\n📎 Chekni rasm yoki PDF fayl ko'rinishida yuboring:", reply_markup=cancel_kb())
    await state.set_state(Pay.amount); await state.update_data(max=str(free))
    await c.message.answer(f"To'lov summasini kiriting (so'm, ko'pi bilan {money(free)}):", reply_markup=cancel_kb())

@r.message(Pay.amount)
async def pay_amount(m: Message, state: FSMContext):
    d = await state.get_data()
    try: v = Decimal((m.text or "").replace(" ", "").replace(",", ".")).quantize(Decimal("0.01")); assert 0 < v <= Decimal(d["max"])
    except Exception: return await m.answer(f"To'g'ri summa kiriting (0 dan katta, {money(d['max'])} dan oshmasin).")
    await state.update_data(amount=str(v)); await state.set_state(Pay.receipt)
    await m.answer(f"To'lov summasi: {money(v)}\n📎 Chekni rasm yoki PDF fayl ko'rinishida yuboring:")

@r.message(Pay.receipt)
async def pay_receipt(m: Message, state: FSMContext, bot: Bot, u):
    if m.photo: fid, typ = m.photo[-1].file_id, "photo"
    elif m.document and (m.document.mime_type or "") == "application/pdf": fid, typ = m.document.file_id, "document"
    else: return await m.answer("Iltimos, chekni rasm yoki PDF fayl sifatida yuboring.")
    d = await state.get_data(); await state.clear(); uid = m.from_user.id
    amount = Decimal(d["amount"])
    async with db.pool.acquire() as con, con.transaction():
        await con.execute("SELECT pg_advisory_xact_lock($1)", uid)
        if amount > await debt_of(con, uid) - await pending_of(con, uid):
            return await m.answer("Summa qarzdan oshib ketdi. Qaytadan urinib ko'ring.", reply_markup=menu(uid))
        pid = await con.fetchval("INSERT INTO commission_payments(seller_id,amount,receipt_file_id,receipt_type) VALUES($1,$2,$3,$4) RETURNING id", uid, amount, fid, typ)
    await m.answer(f"✅ Chek qabul qilindi (to'lov #{pid}, {money(amount)}). Administrator tasdiqlagach qarzingiz kamayadi.", reply_markup=menu(uid))
    cap = f"💳 <b>Yangi komissiya to'lovi #{pid}</b>\n{escape(u['name'] or '—')} ({escape(u['farm_name'] or '—')})\n📞 {escape(u['phone'] or '—')}\nSumma: {money(amount)}\nJoriy qarz: {money(await debt_of(db.pool, uid))}"
    kb = IM(inline_keyboard=[[IB(text="✅ Tasdiqlash", callback_data=f"pa:{pid}:ok"), IB(text="❌ Rad etish", callback_data=f"pa:{pid}:no")]])
    for a in ADMINS:
        try:
            if typ == "photo": await notify(bot.send_photo, a, fid, caption=cap, reply_markup=kb)
            else: await notify(bot.send_document, a, fid, caption=cap, reply_markup=kb)
        except Exception: pass

@r.callback_query(F.data.startswith("pa:"))
async def pay_review(c: CallbackQuery, bot: Bot):
    if c.from_user.id not in ADMINS: return await c.answer("Ruxsat yo'q", show_alert=True)
    _, pid, act = c.data.split(":")
    new = "approved" if act == "ok" else "rejected"
    async with db.pool.acquire() as con, con.transaction():
        p = await con.fetchrow("UPDATE commission_payments SET status=$2, reviewed_at=now(), reviewed_by=$3 WHERE id=$1 AND status='pending' RETURNING *", int(pid), new, c.from_user.id)
        if not p: return await c.answer("Bu to'lov allaqachon ko'rib chiqilgan", show_alert=True)  # prevents duplicate confirmations
        applied = Decimal(0)
        if new == "approved":
            rows = await con.fetch("SELECT * FROM commission_ledger WHERE seller_id=$1 AND paid_amount<commission ORDER BY id FOR UPDATE", p["seller_id"])
            left = p["amount"]
            for x in rows:
                if left <= 0: break
                t = min(left, x["commission"] - x["paid_amount"]); left -= t; applied += t
                await con.execute("UPDATE commission_ledger SET paid_amount=paid_amount+$2, status=CASE WHEN paid_amount+$2>=commission THEN 'paid' ELSE status END, paid_at=CASE WHEN paid_amount+$2>=commission THEN now() ELSE paid_at END, paid_by=$3 WHERE id=$1", x["id"], t, c.from_user.id)
            await con.execute("UPDATE commission_payments SET applied=$2 WHERE id=$1", p["id"], applied)
        debt = await debt_of(con, p["seller_id"])
    await c.answer(PAY_ST[new])
    try: await c.message.edit_reply_markup(reply_markup=None)
    except Exception: pass
    msg = (f"✅ To'lovingiz #{p['id']} tasdiqlandi: {money(applied)}. Qolgan qarz: {money(debt)}." if new == "approved"
           else f"❌ To'lovingiz #{p['id']} ({money(p['amount'])}) rad etildi. Qarz o'zgarmadi. Iltimos, to'g'ri chek bilan qayta yuboring.")
    try: await notify(bot.send_message, p["seller_id"], msg)
    except Exception: pass

@r.message(Command("payments"))
async def admin_payments(m: Message, bot: Bot):
    if m.from_user.id not in ADMINS: return
    pend = await db.pool.fetch("SELECT p.*, u.name FROM commission_payments p LEFT JOIN users u ON u.id=p.seller_id WHERE p.status='pending' ORDER BY p.id")
    for p in pend:
        cap = f"⏳ To'lov #{p['id']} · {escape(p['name'] or str(p['seller_id']))}\nSumma: {money(p['amount'])}"
        kb = IM(inline_keyboard=[[IB(text="✅ Tasdiqlash", callback_data=f"pa:{p['id']}:ok"), IB(text="❌ Rad etish", callback_data=f"pa:{p['id']}:no")]])
        if p["receipt_type"] == "photo": await m.answer_photo(p["receipt_file_id"], caption=cap, reply_markup=kb)
        elif p["receipt_type"] == "document": await m.answer_document(p["receipt_file_id"], caption=cap, reply_markup=kb)
        else: await m.answer(cap)
    hist = await db.pool.fetch("SELECT p.*, u.name FROM commission_payments p LEFT JOIN users u ON u.id=p.seller_id WHERE p.status<>'pending' ORDER BY p.id DESC LIMIT 20")
    await m.answer("📜 <b>To'lovlar tarixi</b>\n\n" + ("\n".join(f"{pay_line(p)} · {escape(p['name'] or str(p['seller_id']))}" for p in hist) if hist else "Tasdiqlangan yoki rad etilgan to'lovlar yo'q.")
                   + f"\n\nTekshiruvda: {len(pend)} ta")

@r.message(Command("paydetails"))
async def paydetails(m: Message, state: FSMContext):
    if m.from_user.id not in ADMINS: return
    cur = await db.pool.fetchval("SELECT value FROM payment_settings WHERE key='details'")
    await state.set_state(AdminPay.details)
    await m.answer("Joriy rekvizitlar:\n" + (escape(cur) if cur else "— kiritilmagan —") +
                   "\n\nYangi to'lov rekvizitlarini yuboring (karta raqami, egasi, bank va h.k.):", reply_markup=cancel_kb())

@r.message(AdminPay.details)
async def paydetails_set(m: Message, state: FSMContext):
    t = (m.text or "").strip()
    if m.from_user.id not in ADMINS or not (5 <= len(t) <= 1000): return await m.answer("Matn juda qisqa yoki juda uzun. Qaytadan yozing.")
    await state.clear()
    await db.pool.execute("INSERT INTO payment_settings VALUES('details',$1) ON CONFLICT(key) DO UPDATE SET value=$1", t)
    await m.answer("✅ To'lov rekvizitlari saqlandi.", reply_markup=menu(m.from_user.id))

import order_payments
order_payments.install(r)


def build_dispatcher(mobile=False):
    dp = Dispatcher(storage=MemoryStorage())
    dp.update.outer_middleware(UserMW())
    r.message.outer_middleware(GateMW()); r.callback_query.outer_middleware(GateMW())
    if not mobile: dp.include_router(pairing_router)
    dp.include_router(reg); dp.include_router(r)
    return dp

async def main():
    logging.basicConfig(level=logging.INFO)
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token: raise SystemExit("TELEGRAM_BOT_TOKEN o'rnatilmagan (set TELEGRAM_BOT_TOKEN)")
    await db.init()
    bot = Bot(token, default=__import__("aiogram").client.default.DefaultBotProperties(parse_mode="HTML"))
    dp = build_dispatcher()
    await bot.delete_webhook(drop_pending_updates=False)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
