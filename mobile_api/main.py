import asyncio
import os
import secrets
from contextlib import asynccontextmanager
from typing import Literal

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.types import BufferedInputFile, Contact
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import bot as market
import common
import db
from pairing import digest
from mobile_api.bridge import MobileSession, event, output, plain, unpack

# Bounded locks serialize a user's wizard and uploads within this single-worker API.
locks = [asyncio.Lock() for _ in range(128)]
LIMIT = 8 * 1024 * 1024
ADMIN_LINKS = {"/admin": "Umumiy ko‘rsatkichlar", "/sellers": "Sotuvchilar", "/products": "Mahsulotlarni boshqarish",
               "/payments": "Cheklar va to‘lovlar", "/orderpaydetails": "Xaridor to‘lov rekvizitlari", "/orderpayments": "Buyurtma cheklari",
               "/commissions": "Komissiya qarzlari", "/paydetails": "To‘lov rekvizitlari"}


@asynccontextmanager
async def lifespan(app):
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("API servisida TELEGRAM_BOT_TOKEN o‘rnatilishi kerak.")
    await db.init()
    app.state.telegram = Bot(token, default=DefaultBotProperties(parse_mode="HTML"))
    app.state.mobile = Bot(token, session=MobileSession(), default=DefaultBotProperties(parse_mode="HTML"))
    app.state.dp = market.build_dispatcher(mobile=True)
    try:
        yield
    finally:
        await app.state.mobile.session.close()
        await app.state.telegram.session.close()
        await app.state.dp.storage.close()
        await db.pool.close()


app = FastAPI(lifespan=lifespan)
from mobile_api.auth_routes import router as auth_router
app.include_router(auth_router)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    if request.url.path.startswith("/auth/"):
        return JSONResponse({"detail":"Kiritilgan ma’lumotlar shakli yoki uzunligini tekshiring."}, status_code=422)
    return await request_validation_exception_handler(request,exc)



@app.get("/health")
async def health():
    return {"ok": await db.pool.fetchval("SELECT 1") == 1}


@app.get("/products")
async def products(q: str = "", category: str = ""):
    if len(q) > 100:
        raise HTTPException(400, "Qidiruv matni juda uzun.")
    rows = await db.pool.fetch("""SELECT p.id,p.name,p.description,p.price,p.unit,p.quantity,p.category
        FROM products p JOIN users u ON u.id=p.seller_id WHERE p.status='approved'
        AND u.seller_status='approved' AND p.quantity>0 AND (p.name ILIKE $1 OR coalesce(p.description,'') ILIKE $1)
        AND ($2='' OR p.category=$2) ORDER BY p.id DESC LIMIT 100""", "%" + q + "%",category)
    return [dict(r) for r in rows]


class Login(BaseModel):
    code: str = Field(min_length=1, max_length=80)


class Action(BaseModel):
    kind: Literal["home", "section", "text", "choice", "button", "contact"]
    value: str = Field(default="", max_length=2000)


@app.post("/session")
async def login(data: Login):
    token = secrets.token_urlsafe(32)
    async with db.pool.acquire() as con, con.transaction():
        user = await con.fetchrow("DELETE FROM mobile_codes WHERE hash=$1 AND expires>now() RETURNING *", digest(data.code.strip()))
        if not user:
            raise HTTPException(401, "Kod eskirgan yoki xato. Botdan yangi kod oling.")
        await con.execute("DELETE FROM mobile_sessions WHERE uid=$1 OR expires<=now()", user["uid"])
        await con.execute("""INSERT INTO mobile_sessions VALUES($1,$2,$3,$4,now()+interval '30 days')""",
                          digest(token), user["uid"], user["phone"], user["username"])
    return {"token": token}


async def account(authorization: str = Header(default="")):
    scheme, _, token = authorization.partition(" ")
    row = None
    if scheme.lower() == "bearer" and 0 < len(token) < 128:
        row = await db.pool.fetchrow("SELECT * FROM mobile_sessions WHERE hash=$1 AND expires>now()", digest(token))
    if not row:
        raise HTTPException(401, "Ilovaga qayta kiring.")
    return row


@app.delete("/session")
async def logout(user=Depends(account)):
    await db.pool.execute("DELETE FROM mobile_sessions WHERE hash=$1", user["hash"])
    return {"ok": True}


def sections(uid, role):
    items = []
    if role:
        items = [b.text for row in common.menu(uid, role).keyboard for b in row if b.text != common.B_ADMIN]
    result = [{"label": x, "value": x} for x in items]
    if role or uid in common.ADMINS:
        result.append({"label": "🔔 Xabarnomalar", "value": "inbox"})
    if uid in common.ADMINS:
        result.extend({"label": label, "value": key} for key, label in ADMIN_LINKS.items())
    return result


def checked(uid, kind, value):
    try:
        return unpack(uid, kind, value)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def context(uid):
    return app.state.dp.fsm.get_context(bot=app.state.mobile, chat_id=uid, user_id=uid)


async def dispatch(user, update):
    uid = user["uid"]
    cards = []
    marker = output.set((uid, cards))
    try:
        await app.state.dp.feed_update(app.state.mobile, update)
    finally:
        output.reset(marker)
    role = await db.pool.fetchval("SELECT role FROM users WHERE id=$1", uid)
    state = await context(uid).get_state()
    links = sections(uid, role)
    for card in cards:
        card["buttons"] = [b for b in card["buttons"] if b["kind"] != "choice" or b["value"] not in
                           {*(x["value"] for x in links), common.B_ADMIN}]
    return {"role": role, "admin": uid in common.ADMINS, "state": state, "cards": cards, "sections": links}


@app.post("/action")
async def action(data: Action, user=Depends(account)):
    uid = user["uid"]
    async with locks[uid % len(locks)]:
        ctx = context(uid)
        state = await ctx.get_state()
        if data.kind == "home":
            update = event(user, text="/start")
        elif data.kind == "section":
            role = await db.pool.fetchval("SELECT role FROM users WHERE id=$1", uid)
            if data.value not in {item["value"] for item in sections(uid, role)}:
                raise HTTPException(403, "Ruxsat yo‘q.")
            await ctx.clear()
            if data.value == "inbox":
                notices = await db.pool.fetch("SELECT body,created_at FROM mobile_notifications WHERE uid=$1 ORDER BY id DESC LIMIT 50", uid)
                cards = [{"text": plain(n["body"]), "buttons": [], "media": None} for n in notices]
                return {"role": role, "admin": uid in common.ADMINS, "state": None, "sections": sections(uid, role),
                        "cards": cards or [{"text": "Hozircha xabarlar yo‘q.", "buttons": [], "media": None}]}
            update = event(user, text=data.value)
        elif data.kind == "button":
            update = event(user, callback=checked(uid, "button", data.value))
        elif data.kind == "contact" and state in ("Reg:phone", "Edit:phone"):
            update = event(user, contact=Contact(phone_number=user["phone"], first_name="Mobil", user_id=uid))
        elif data.kind in ("text", "choice") and state and data.value.strip() and not data.value.startswith("/"):
            update = event(user, text=data.value.strip())
        else:
            raise HTTPException(409, "Bo‘limni qayta oching.")
        return await dispatch(user, update)


@app.post("/attachment")
async def upload(request: Request, user=Depends(account)):
    uid = user["uid"]
    async with locks[uid % len(locks)]:
        state = await context(uid).get_state()
        if state not in ("AddP:photo", "Pay:receipt", "OrderPay:receipt"):
            raise HTTPException(409, "Avval mahsulot yoki to‘lov formasini oching.")
        body = bytearray()
        async for part in request.stream():
            if len(body) + len(part) > LIMIT:
                raise HTTPException(413, "Fayl 8 MB dan katta.")
            body.extend(part)
        if body.startswith(b"%PDF-") and state in ("Pay:receipt", "OrderPay:receipt"):
            msg = await app.state.telegram.send_document(uid, BufferedInputFile(bytes(body), "chek.pdf"))
            update = event(user, document=msg.document)
        elif body.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
            name = "rasm.png" if body.startswith(b"\x89PNG") else "rasm.jpg"
            msg = await app.state.telegram.send_photo(uid, BufferedInputFile(bytes(body), name))
            update = event(user, photo=msg.photo)
        else:
            raise HTTPException(415, "JPG, PNG yoki chek uchun PDF tanlang.")
        return await dispatch(user, update)


@app.get("/media/{key}")
async def media(key: str, user=Depends(account)):
    kind, fid = checked(user["uid"], "media", key)
    file = await app.state.telegram.get_file(fid)
    if (file.file_size or 0) > 20 * 1024 * 1024:
        raise HTTPException(413, "Fayl juda katta.")
    stream = await app.state.telegram.download_file(file.file_path)
    return Response(stream.read(), media_type="application/pdf" if kind == "document" else "image/jpeg",
                    headers={"Cache-Control": "private, no-store"})


@app.get("/.well-known/assetlinks.json")
def android_app_links():
    return [{"relation":["delegate_permission/common.handle_all_urls"],
             "target":{"namespace":"android_app","package_name":"uz.dehqondan.dehqondan_xaridorgacha",
                       "sha256_cert_fingerprints":["DC:9C:78:F7:B4:88:08:12:BC:FC:DD:AF:DB:1C:2F:16:A5:FB:0E:D9:6A:9F:AF:33:BF:8A:FB:67:43:A9:CA:AE"]}}]
