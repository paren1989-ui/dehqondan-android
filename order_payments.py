"""Optional buyer bank transfers, independent of seller commissions."""
from html import escape
from aiogram import F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram import Bot
from common import ADMINS, BUYING, Role, cancel_kb, menu, money, notify
import db


class OrderPay(StatesGroup):
    receipt = State()
    details = State()


def review_buttons(pid):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=title, callback_data=f"buyerreview:{pid}:{status}")
        for title, status in (("✅ Tasdiqlash", "approved"), ("❌ Rad etish", "rejected"))]])


async def details(message: Message, state: FSMContext):
    if message.from_user.id not in ADMINS:
        return
    current = await db.pool.fetchval("SELECT value FROM payment_settings WHERE key='buyer_details'")
    await state.set_state(OrderPay.details)
    await message.answer("Xaridorlarning buyurtma to‘lovi uchun rekvizitlar:\n" + escape(current or "Kiritilmagan") +
                         "\nYangi rekvizitlarni kiriting. Qabul qilishni yopish uchun «yopish» deb yozing.", reply_markup=cancel_kb())


async def save_details(message: Message, state: FSMContext):
    value = (message.text or "").strip()
    if message.from_user.id not in ADMINS:
        return
    if not 5 <= len(value) <= 1000:
        return await message.answer("5–1000 belgi kiriting.")
    if value.lower() == "yopish":
        await db.pool.execute("DELETE FROM payment_settings WHERE key='buyer_details'")
    else:
        await db.pool.execute("INSERT INTO payment_settings VALUES('buyer_details',$1) ON CONFLICT(key) DO UPDATE SET value=$1", value)
    await state.clear()
    await message.answer("Buyurtma to‘lovi sozlamalari saqlandi.", reply_markup=menu(message.from_user.id))


async def start(query: CallbackQuery, state: FSMContext):
    oid = int(query.data.split(":")[1])
    row = await db.pool.fetchrow("""SELECT o.total,s.value FROM orders o JOIN payment_settings s ON s.key='buyer_details'
       WHERE o.id=$1 AND buyer_id=$2 AND o.status IN ('confirmed','delivered') AND NOT EXISTS
       (SELECT 1 FROM buyer_payments p WHERE p.order_id=o.id AND p.status!='rejected')""", oid, query.from_user.id)
    if not row:
        return await query.answer("Hozir bu buyurtmaga to‘lov yuborib bo‘lmaydi.", show_alert=True)
    await state.set_state(OrderPay.receipt)
    await state.update_data(order_id=oid)
    await query.message.answer(f"Buyurtma #{oid} · {money(row['total'])}\n{escape(row['value'])}\nO‘tkazmadan keyin chekni rasm yoki PDF shaklida yuboring.", reply_markup=cancel_kb())
    await query.answer()


async def submit(message: Message, state: FSMContext, bot: Bot):
    uid = message.from_user.id
    if message.photo:
        kind, fid = "photo", message.photo[-1].file_id
    elif message.document and message.document.mime_type == "application/pdf":
        kind, fid = "document", message.document.file_id
    else:
        return await message.answer("Rasm yoki PDF chek yuboring.")
    oid = (await state.get_data())["order_id"]
    async with db.pool.acquire() as conn, conn.transaction():
        order = await conn.fetchrow("SELECT total,status FROM orders WHERE id=$1 AND buyer_id=$2 FOR UPDATE", oid, uid)
        pid = None
        if order and order["status"] in ("confirmed","delivered"):
            pid = await conn.fetchval("""INSERT INTO buyer_payments(order_id,amount,file_kind,file_id)
                VALUES($1,$2,$3,$4) ON CONFLICT DO NOTHING RETURNING id""", oid, order["total"], kind, fid)
    await state.clear()
    if not pid:
        return await message.answer("Buyurtma holati o‘zgargan. Buyurtmalar bo‘limini yangilang.", reply_markup=menu(uid))
    await message.answer("Chek tekshiruvga yuborildi.", reply_markup=menu(uid))
    for admin in ADMINS:
        try:
            await notify(bot.send_photo if kind == "photo" else bot.send_document, admin, fid,
                         caption=f"Buyurtma #{oid} uchun chek · {money(order['total'])}", reply_markup=review_buttons(pid))
        except Exception:
            pass


async def reviews(message: Message):
    if message.from_user.id not in ADMINS:
        return
    rows = await db.pool.fetch("SELECT * FROM buyer_payments WHERE status='pending' ORDER BY id LIMIT 30")
    if not rows:
        await message.answer("Tekshiruvda buyurtma cheklari yo‘q.")
    for row in rows:
        send = message.answer_photo if row["file_kind"] == "photo" else message.answer_document
        await send(row["file_id"], caption=f"Buyurtma #{row['order_id']} · {money(row['amount'])}", reply_markup=review_buttons(row["id"]))


async def review(query: CallbackQuery, bot: Bot):
    if query.from_user.id not in ADMINS:
        return await query.answer("Ruxsat yo‘q.")
    _, pid, status = query.data.split(":")
    if status not in ("approved","rejected"):
        return await query.answer("Noto‘g‘ri holat.")
    row = await db.pool.fetchrow("""UPDATE buyer_payments p SET status=$2, reviewed_by=$3, reviewed_at=now()
        FROM orders o WHERE p.id=$1 AND p.status='pending' AND o.id=p.order_id RETURNING o.buyer_id,o.id""",
        int(pid), status, query.from_user.id)
    if not row:
        return await query.answer("Chek avval tekshirilgan.")
    label = "tasdiqlandi" if status == "approved" else "rad etildi"
    await query.answer(f"Chek {label}.")
    try:
        await notify(bot.send_message, row["buyer_id"], f"Buyurtma #{row['id']} bo‘yicha to‘lov cheki {label}.")
    except Exception:
        pass


def install(router):
    router.message.register(details, Command("orderpaydetails"))
    router.message.register(save_details, OrderPay.details)
    router.callback_query.register(start, F.data.startswith("buyerpay:"), Role(*BUYING))
    router.message.register(submit, OrderPay.receipt, Role(*BUYING))
    router.message.register(reviews, Command("orderpayments"))
    router.callback_query.register(review, F.data.startswith("buyerreview:"))
