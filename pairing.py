"""Pair a private Telegram identity with an Android installation."""
import hashlib
import secrets

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup, ReplyKeyboardRemove
import db

router = Router()


def digest(secret):
    return hashlib.sha256(secret.encode()).hexdigest()


class Pairing(StatesGroup):
    contact = State()


@router.message(Command("mobile"), F.chat.type == "private")
async def begin(message: Message, state: FSMContext):
    await state.set_state(Pairing.contact)
    keyboard = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="Telefonimni tasdiqlash", request_contact=True)]], resize_keyboard=True)
    await message.answer("Android ilovasiga kirish uchun telefoningizni tasdiqlang. Chiqish uchun /start.", reply_markup=keyboard)


@router.message(Pairing.contact, F.contact, F.chat.type == "private")
async def issue(message: Message, state: FSMContext):
    user = message.from_user
    if message.contact.user_id != user.id:
        return await message.answer("O‘zingizning kontaktingizni yuboring.")
    code = secrets.token_urlsafe(12)
    await db.pool.execute("""INSERT INTO mobile_codes(uid,hash,phone,username,expires)
        VALUES($1,$2,$3,$4,now()+interval '5 minutes') ON CONFLICT(uid) DO UPDATE SET
        hash=excluded.hash,phone=excluded.phone,username=excluded.username,expires=excluded.expires""",
        user.id, digest(code), message.contact.phone_number, user.username)
    await state.clear()
    await message.answer(f"Ilovaga kirish kodi (5 daqiqa):\n<code>{code}</code>\nKodni faqat o‘z ilovangizga kiriting.", reply_markup=ReplyKeyboardRemove())


class AppRegistration(StatesGroup):
    contact = State()


@router.message(Command("start"), F.text.regexp(r"^/start(?:@\w+)? v22_[A-Za-z0-9_-]{32}$"), F.chat.type == "private")
async def app_start(message: Message, state: FSMContext):
    import android_auth
    sid = await android_auth.bind(message.text.split()[1][4:], message.from_user.id, message.from_user.username)
    if not sid:
        return await message.answer("Havola ishlatilgan yoki eskirgan. Ilovadagi joriy tasdiqlashni davom ettiring.")
    await state.set_state(AppRegistration.contact)
    await state.set_data({"sid":sid})
    kb=ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="Telefonimni tasdiqlash",request_contact=True)]],resize_keyboard=True)
    await message.answer("Android ilovasida kiritgan raqamingizni tasdiqlash uchun o‘z kontaktingizni yuboring.",reply_markup=kb)


@router.message(AppRegistration.contact,F.contact,F.chat.type=="private")
async def app_contact(message: Message,state:FSMContext):
    import android_auth
    if message.contact.user_id != message.from_user.id:
        return await message.answer("O‘z telefon kontaktingizni yuboring.")
    sid=(await state.get_data())["sid"]
    issued=await android_auth.issue(sid,uid=message.from_user.id,contact=message.contact.phone_number)
    if not issued:
        return await message.answer("Raqam va so‘rovni tekshiring. Kodlar oralig‘i kamida 60 soniya.")
    await android_auth.deliver(message.bot,issued)
    await state.clear()
    await message.answer("Kodni Android ilovasiga kiriting.",reply_markup=ReplyKeyboardRemove())
