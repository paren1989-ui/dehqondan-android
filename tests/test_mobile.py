"""Exercise the Android HTTP contract against migrated PostgreSQL."""
import importlib
from io import BytesIO
from types import SimpleNamespace
import httpx
from aiogram import Bot
from aiogram.types import PhotoSize, Document
import pytest

import bot
import common
import db
import pairing
import registration
from mobile_api import main as api
from mobile_api.bridge import MobileSession
from tests.conftest import FakeSession, Harness


@pytest.fixture
async def client(pool, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:fake")
    for mod in (common, registration, pairing, bot):
        importlib.reload(mod)
    db.pool = pool
    async with pool.acquire() as conn:
        await db.migrate(conn)
    app = api.app
    app.state.dp = bot.build_dispatcher(mobile=True)
    app.state.mobile = Bot("123:fake", session=MobileSession())

    async def send_photo(uid, file):
        return SimpleNamespace(photo=[PhotoSize(file_id="photo",file_unique_id="photo",width=10,height=10)])

    async def send_document(uid, file):
        return SimpleNamespace(document=Document(file_id="receipt",file_unique_id="receipt",mime_type="application/pdf"))

    async def get_file(fid):
        return SimpleNamespace(file_size=9,file_path="receipt.pdf")

    async def download(path):
        return BytesIO(b"%PDF-test")

    app.state.telegram = SimpleNamespace(send_photo=send_photo, send_document=send_document, get_file=get_file, download_file=download)
    # Stub only outbound Telegram notifications. Mobile answers use the actual adapter.
    async def outbound(self, bot, method, timeout=None):
        return True
    monkeypatch.setattr(MobileSession.__bases__[0], "make_request", outbound)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c
    await app.state.mobile.session.close()


async def session(client, uid):
    code = f"test-code-{uid}"
    await db.pool.execute("INSERT INTO mobile_codes VALUES($1,$2,'998901234567','tester',now()+interval '5 minutes')",uid,pairing.digest(code))
    response = await client.post("/session",json={"code":code})
    assert response.status_code == 200
    assert (await client.post("/session",json={"code":code})).status_code == 401
    return {"Authorization":"Bearer " + response.json()["token"]}


async def act(client, auth, kind, value=""):
    response = await client.post("/action", headers=auth, json={"kind":kind,"value":value})
    assert response.status_code == 200, response.text
    return response.json()


def button(view, label):
    return next(b["value"] for c in view["cards"] for b in c["buttons"] if label in b["label"])


async def test_mobile_pairing_in_private_chat(h):
    await h.say(44,"/mobile")
    await h.contact(44,owner=45)
    assert await db.pool.fetchval("SELECT count(*) FROM mobile_codes")==0
    await h.contact(44)
    assert await db.pool.fetchval("SELECT uid FROM mobile_codes")==44


async def test_mobile_sale_and_partial_payment(client):
    buyer, seller, admin = [await session(client, uid) for uid in (10,20,999)]
    for auth,role in ((buyer,"buyer"),(seller,"seller")):
        assert (await act(client,auth,"home"))["state"] == "Reg:role"
        await act(client,auth,"choice",common.ROLES[role])
        await act(client,auth,"text","Alisher Karimov")
        await act(client,auth,"contact")
        view=await act(client,auth,"text","Termiz, Yangi ko‘cha 12")
        if role=="seller": view=await act(client,auth,"text","Surxon bog‘i")
        assert view["role"]==role
    assert (await client.post("/action",headers=buyer,json={"kind":"section","value":"/payments"})).status_code==403
    panel=await act(client,admin,"section","/sellers")
    approve=button(panel,"Tasdiqlash")
    assert (await client.post("/action",headers=buyer,json={"kind":"button","value":approve})).status_code==400
    await act(client,admin,"button",approve)
    await act(client,seller,"section",common.B_ADD)
    for value in ("Pomidor","Yangi hosil","10000","kg","15"):
        await act(client,seller,"text",value)
    photo=await client.post("/attachment",headers=seller,content=b"\xff\xd8\xffexample")
    assert photo.status_code==200
    assert (await client.get("/products")).json()[0]["name"]=="Pomidor"
    catalog=await act(client,buyer,"section",common.B_PROD)
    await act(client,buyer,"button",button(catalog,"Savatga"))
    await act(client,buyer,"text","2")
    cart=await act(client,buyer,"section",common.B_CART)
    await act(client,buyer,"button",button(cart,"Buyurtma berish"))
    await act(client,buyer,"choice",bot.B_USEADDR)
    for label in ("Tasdiqlash","Yetkazildi"):
        sales=await act(client,seller,"section",common.B_SALES)
        await act(client,seller,"button",button(sales,label))
    await act(client,admin,"section","/orderpaydetails")
    await act(client,admin,"text","Sinov buyurtma rekvizitlari")
    orders=await act(client,buyer,"section",common.B_ORDERS)
    await act(client,buyer,"button",button(orders,"Buyurtmani to‘lash"))
    assert (await client.post("/attachment",headers=buyer,content=b"%PDF-order")).status_code==200
    order_review=await act(client,admin,"section","/orderpayments")
    await act(client,admin,"button",button(order_review,"Tasdiqlash"))
    orders=await act(client,buyer,"section",common.B_ORDERS)
    assert any("To‘lov tasdiqlangan" in c["text"] for c in orders["cards"])
    assert await db.pool.fetchval("SELECT amount FROM buyer_payments WHERE status='approved'")==20000
    assert await bot.debt_of(db.pool,20)==1000
    await act(client,admin,"section","/paydetails")
    await act(client,admin,"text","Sinov rekvizitlari")
    pay=await act(client,seller,"section",common.B_PAY)
    await act(client,seller,"button",button(pay,"Qisman"))
    await act(client,seller,"text","400")
    assert (await client.post("/attachment",headers=seller,content=b"wrong")).status_code==415
    receipt=await client.post("/attachment",headers=seller,content=b"%PDF-test")
    assert receipt.status_code==200
    review=await act(client,admin,"section","/payments")
    media=next(c["media"]["key"] for c in review["cards"] if c["media"])
    assert (await client.get("/media/"+media,headers=admin)).content==b"%PDF-test"
    assert (await client.get("/media/"+media,headers=buyer)).status_code==400
    confirm=button(review,"Tasdiqlash")
    await act(client,admin,"button",confirm)
    await act(client,admin,"button",confirm)
    assert await bot.debt_of(db.pool,20)==600
    pay=await act(client,seller,"section",common.B_PAY)
    await act(client,seller,"button",button(pay,"To'liq"))
    assert (await client.post("/attachment",headers=seller,content=b"\xff\xd8\xffreceipt")).status_code==200
    review=await act(client,admin,"section","/payments")
    await act(client,admin,"button",button(review,"Tasdiqlash"))
    assert await bot.debt_of(db.pool,20)==0
    inbox = await act(client,seller,"section","inbox")
    assert any("tasdiqlandi" in c["text"] for c in inbox["cards"])
    await client.delete("/session",headers=buyer)
    assert (await client.post("/action",headers=buyer,json={"kind":"home"})).status_code==401
