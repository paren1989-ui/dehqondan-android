import asyncio
import re
import httpx
import pytest

import android_auth as auth
import db
from mobile_api.main import app

NUMBER="+998901234567"
PASSWORD="Sinov-paroli-238!"
UID=701


@pytest.fixture
async def http(h,monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN","123:test-only")
    app.state.telegram=h.bot
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://local.test") as c:
        yield c


async def begin(c,purpose="register",number=NUMBER,password=PASSWORD):
    resp=await c.post("/auth/begin",json={"purpose":purpose,"phone":number,"password":password,
                        "role":"seller","name":"Ali Valiyev","region":"Surxondaryo","district":"Termiz"})
    assert resp.status_code==200,resp.text
    return resp.json()


def codes(h,uid=UID):
    return [m for m in h.s.sent if m.chat_id==uid and re.search(r"<code>[0-9]{6}</code>",getattr(m,"text","") or "")]


async def activate(h,http,uid=UID,number=NUMBER):
    req=await begin(http,number=number)
    await h.say(uid,"/start v22_"+req["start"])
    await h.contact(uid,number)
    msg=codes(h,uid)[-1]
    assert msg.reply_markup.inline_keyboard[0][0].url.endswith("/auth/return")
    return req["session"],re.search(r"<code>([0-9]{6})",msg.text)[1]


async def confirm(http,sid,code):
    return await http.post("/auth/confirm",json={"session":sid,"code":code})


async def test_register_login_reset_and_revoke(h,http):
    sid,code=await activate(h,http)
    res=await confirm(http,sid,code)
    assert res.status_code==200,res.text
    token=res.json()["token"]
    assert (await confirm(http,sid,code)).status_code==400
    row=await db.pool.fetchrow("SELECT * FROM android_accounts")
    assert row["uid"]==UID and row["secret_hash"].startswith("$argon2id$") and row["phone"]==NUMBER
    assert (await http.post("/auth/login",json={"phone":"90 123 45 67","password":PASSWORD})).status_code==200
    assert (await http.post("/auth/login",json={"phone":NUMBER,"password":"wrong"})).json()==(await http.post("/auth/login",json={"phone":"+998900000000","password":"wrong"})).json()
    await h.say(UID,"👤 Profil")
    assert any("Ali Valiyev" in t for t in h.texts(UID))
    await db.pool.execute("UPDATE android_auth_limits SET until_at=now()-interval '1 minute'")
    reset=await begin(http,"reset",password="Yangi-parol-88")
    assert reset["start"] is None
    code=re.search(r"<code>([0-9]{6})",codes(h)[-1].text)[1]
    assert (await confirm(http,reset["session"],code)).status_code==200
    assert not await db.pool.fetchval("SELECT uid FROM mobile_sessions WHERE hash=$1",auth.digest(token))
    assert (await http.post("/auth/login",json={"phone":NUMBER,"password":PASSWORD})).status_code==401
    assert (await http.post("/auth/login",json={"phone":NUMBER,"password":"Yangi-parol-88"})).status_code==200


async def test_start_contact_resend_and_attempt_limit(h,http):
    req=await begin(http)
    await h.say(UID,"/start v22_"+req["start"])
    await h.say(702,"/start v22_"+req["start"])
    assert 'eskirgan' in h.last(702).text
    await h.contact(UID,NUMBER,owner=702)
    await h.contact(UID,"+998901111111")
    assert not codes(h)
    await h.contact(UID,NUMBER)
    assert len(codes(h))==1
    await http.post("/auth/resend",json={"session":req["session"]})
    assert len(codes(h))==1
    await db.pool.execute("UPDATE android_auth_limits SET until_at=now()-interval '1 second'")
    await http.post("/auth/resend",json={"session":req["session"]})
    assert len(codes(h))==2
    code=re.search(r"<code>([0-9]{6})",codes(h)[-1].text)[1]
    wrong="000001" if code=="000000" else "000000"
    for _ in range(5):
        assert (await confirm(http,req["session"],wrong)).status_code==400
    assert (await confirm(http,req["session"],code)).status_code==400


async def test_expiry_and_unknown_reset(h,http):
    sid,code=await activate(h,http)
    await db.pool.execute("UPDATE android_challenges SET otp_until=now()-interval '1 second'")
    assert (await confirm(http,sid,code)).status_code==400
    await begin(http,"reset",number="+998900000000")
    assert len(codes(h))==1
    req=await begin(http,number="+998901112233")
    await db.pool.execute("UPDATE android_challenges SET expires=now()-interval '1 second'")
    await h.say(UID,"/start v22_"+req["start"])
    assert "eskirgan" in h.last(UID).text


async def test_legacy_link_separate_identity_and_duplicate(h,http):
    await db.pool.execute("""INSERT INTO users(id,name,phone,role,roles,registered_at,seller_status)
        VALUES($1,'Eski sotuvchi',$2,'seller','{seller}',now(),'approved')""",UID,NUMBER)
    await db.pool.execute("INSERT INTO products(seller_id,name,price,quantity,status) VALUES($1,'Olma',5000,6,'approved')",UID)
    sid,code=await activate(h,http,702)
    assert (await confirm(http,sid,code)).status_code==400
    assert not await db.pool.fetchval("SELECT id FROM users WHERE id=702")
    await db.pool.execute("UPDATE android_auth_limits SET until_at=now()-interval '1 second'")
    sid,code=await activate(h,http)
    a,b=await asyncio.gather(confirm(http,sid,code),confirm(http,sid,code))
    assert sorted([a.status_code,b.status_code])==[200,400]
    assert await db.pool.fetchval("SELECT count(*) FROM users")==1
    assert await db.pool.fetchval("SELECT seller_id FROM products")==UID
    assert await db.pool.fetchval("SELECT seller_status FROM users")=="approved"
    await db.pool.execute("UPDATE android_auth_limits SET until_at=now()-interval '1 second'")
    sid,code=await activate(h,http)
    assert (await confirm(http,sid,code)).status_code==400


async def test_category_selection_and_storefront(h,http):
    await db.pool.execute("""INSERT INTO users(id,name,role,roles,registered_at,seller_status) VALUES
        (701,'Sotuvchi','seller','{seller}',now(),'approved'),(702,'Xaridor','buyer','{buyer}',now(),'pending');
        INSERT INTO products(seller_id,name,price,quantity,status) VALUES(701,'Pomidor',4500,10,'approved')""")
    await h.click(701,"setcat:1:0")
    assert await db.pool.fetchval("SELECT category FROM products")=="Sabzavot"
    assert len((await http.get("/products?category=Sabzavot")).json())==1
    assert (await http.get("/products?category=Meva")).json()==[]
    await h.click(702,"cat:0")
    assert "Pomidor" in h.last(702).text
    await h.click(702,"setcat:1:1")
    assert await db.pool.fetchval("SELECT category FROM products")=="Sabzavot"


async def test_invalid_role_and_rate_limit(h,http):
    body={"purpose":"register","phone":NUMBER,"password":PASSWORD,"name":"Ali Valiyev","region":"Surxon","district":"Termiz","role":"admin"}
    assert (await http.post("/auth/begin",json=body)).status_code==422
    for i in range(10):
        assert (await http.post("/auth/login",json={"phone":NUMBER,"password":PASSWORD})).status_code==401
    assert (await http.post("/auth/login",json={"phone":NUMBER,"password":PASSWORD})).status_code==429
