"""Shared, transactional Android registration and recovery."""
import asyncio
import hashlib
import hmac
import os
import re
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
import db

HASHER = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
DUMMY = HASHER.hash(secrets.token_urlsafe(32))
WORK = asyncio.Semaphore(3)
REJECT = "Kod yoki so‘rov yaroqsiz. Ma’lumotlarni tekshiring."


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def phone(value):
    digits = re.sub(r"[ ()+-]", "", value)
    if len(digits) == 9:
        digits = "998" + digits
    return "+" + digits if re.fullmatch(r"998[0-9]{9}", digits) else None


def otp_digest(sid, code):
    return hmac.new(os.environ["TELEGRAM_BOT_TOKEN"].encode(),
                    f"android-v22:{sid}:{code}".encode(), hashlib.sha256).hexdigest()


async def password_hash(value):
    async with WORK:
        return await asyncio.to_thread(HASHER.hash, value)


async def matches(encoded, value):
    async with WORK:
        try:
            return await asyncio.to_thread(HASHER.verify, encoded, value)
        except VerifyMismatchError:
            return False


async def limit(con, key, count, seconds):
    hits = await con.fetchval("""INSERT INTO android_auth_limits VALUES($1,1,now()+$2*interval '1 second')
      ON CONFLICT(bucket) DO UPDATE SET hits=CASE WHEN android_auth_limits.until_at<=now() THEN 1 ELSE android_auth_limits.hits+1 END,
      until_at=CASE WHEN android_auth_limits.until_at<=now() THEN excluded.until_at ELSE android_auth_limits.until_at END
      RETURNING hits""",digest(key),float(seconds))
    return hits <= count


async def initiate(purpose, number, password, profile):
    token = secrets.token_urlsafe(32)
    start = secrets.token_urlsafe(24) if purpose == "register" else None
    encoded = await password_hash(password)
    async with db.pool.acquire() as con, con.transaction():
        await con.execute("DELETE FROM android_challenges WHERE expires<=now()")
        await con.execute("DELETE FROM android_auth_limits WHERE until_at<=now()")
        await con.execute("DELETE FROM mobile_sessions WHERE expires<=now()")
        await con.execute("""INSERT INTO android_challenges(sid,link,purpose,phone,secret_hash,full_name,region,district,role)
          VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9)""", digest(token),digest(start) if start else None,purpose,number,encoded,*profile)
    return {"session":token, "start":start}


async def bind(start, uid, username):
    # Atomic one-time claim. A contact must still prove the number.
    return await db.pool.fetchval("""UPDATE android_challenges SET uid=$2,username=$3,link=NULL
      WHERE link=$1 AND purpose='register' AND expires>now() AND uid IS NULL RETURNING sid""",
      digest(start), uid, username)


async def issue(sid, *, uid=None, contact=None, resend=False):
    async with db.pool.acquire() as con, con.transaction():
        c = await con.fetchrow("SELECT * FROM android_challenges WHERE sid=$1 AND expires>now() AND tries<5 FOR UPDATE",sid)
        if not c:
            return None
        if c["purpose"] == "register":
            owner = c["uid"]
            if not owner or (not resend and (owner != uid or phone(contact or "") != c["phone"])):
                return None
            if resend and not c["verified_contact"]:
                return None
            if not resend:
                await con.execute("UPDATE android_challenges SET verified_contact=true WHERE sid=$1",sid)
        else:
            account = await con.fetchrow("SELECT uid,updated_at FROM android_accounts WHERE phone=$1",c["phone"])
            if not account or (c["credential_version"] and c["credential_version"] != account["updated_at"]):
                return None
            owner = account["uid"]
            await con.execute("UPDATE android_challenges SET credential_version=$2 WHERE sid=$1", sid, account["updated_at"])
        if not await limit(con, "send:"+c["phone"],1,60):
            return None
        code = f"{secrets.randbelow(1000000):06d}"
        await con.execute("""UPDATE android_challenges SET uid=$2,verified_contact=true,otp_hash=$3,
          otp_until=now()+interval '5 minutes' WHERE sid=$1""",sid,owner,otp_digest(sid,code))
        return owner, code, c["purpose"]


async def deliver(bot, issued):
    if issued:
        uid, code, purpose = issued
        task = "Parolni tiklash" if purpose == "reset" else "Ilovada ro‘yxatdan o‘tish"
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Ilovaga qaytish",
              url="https://dehqondan-android-production.up.railway.app/auth/return")]])
        await bot.send_message(uid, f"{task} kodi: <code>{code}</code>\n5 daqiqa amal qiladi. Kodni faqat o‘z ilovangizga kiriting.",
                               parse_mode="HTML",reply_markup=kb)


async def token_for(con, uid, number, username):
    token=secrets.token_urlsafe(32)
    await con.execute("INSERT INTO mobile_sessions VALUES($1,$2,$3,$4,now()+interval '30 days')",digest(token),uid,number,username)
    return token


async def complete(token, code):
    sid=digest(token)
    async with db.pool.acquire() as con, con.transaction():
        c=await con.fetchrow("""SELECT *,otp_until>now() AS fresh FROM android_challenges
          WHERE sid=$1 AND expires>now() FOR UPDATE""",sid)
        if not c or not c["verified_contact"] or not c["fresh"] or c["tries"] >= 5:
            return None
        if not hmac.compare_digest(c["otp_hash"],otp_digest(sid,code)):
            await con.execute("UPDATE android_challenges SET tries=tries+1 WHERE sid=$1",sid)
            return None
        uid,number=c["uid"],c["phone"]
        await con.execute("SELECT pg_advisory_xact_lock(hashtextextended($1,85))",number)
        await con.execute("SELECT pg_advisory_xact_lock($1)",uid)
        await con.execute("DELETE FROM android_challenges WHERE sid=$1",sid)
        if c["purpose"]=="reset":
            changed = await con.fetchval("""UPDATE android_accounts SET secret_hash=$1,updated_at=now()
                WHERE uid=$2 AND phone=$3 AND updated_at=$4 RETURNING uid""",c["secret_hash"],uid,number,c["credential_version"])
            if not changed:
                return None
            await con.execute("DELETE FROM mobile_sessions WHERE uid=$1",uid)
            await con.execute("DELETE FROM mobile_codes WHERE uid=$1",uid)
        else:
            if await con.fetchval("SELECT EXISTS(SELECT 1 FROM android_accounts WHERE phone=$1 OR uid=$2)",number,uid):
                return None
            existing = await con.fetchrow("SELECT * FROM users WHERE id=$1 FOR UPDATE",uid)
            if existing and existing["phone"] and phone(existing["phone"])!=number:
                return None
            conflict = await con.fetchval("""SELECT EXISTS(SELECT 1 FROM users WHERE id<>$1
                AND regexp_replace(phone,'[^0-9]','','g')=ANY($2::text[]))""",uid,[number[1:],number[4:]])
            if conflict:
                return None
            await con.execute("""INSERT INTO users(id,name,phone,address,role,roles,registered_at,username)
                VALUES($1,$2,$3,$4,$5::text,ARRAY[$5::text],now(),$6)
                ON CONFLICT(id) DO UPDATE SET phone=excluded.phone,
                name=CASE WHEN users.registered_at IS NULL THEN excluded.name ELSE users.name END,
                address=coalesce(users.address,excluded.address),role=coalesce(users.role,excluded.role),
                roles=CASE WHEN users.registered_at IS NULL THEN excluded.roles ELSE users.roles END,
                registered_at=coalesce(users.registered_at,now()),username=coalesce(excluded.username,users.username)""",
                uid,c["full_name"],number,c["region"]+", "+c["district"],c["role"],c["username"])
            await con.execute("INSERT INTO android_accounts(uid,phone,secret_hash,region,district) VALUES($1,$2,$3,$4,$5)",
                uid,number,c["secret_hash"],c["region"],c["district"])
        username=await con.fetchval("SELECT username FROM users WHERE id=$1",uid)
        return await token_for(con,uid,number,username)


async def login(number, password):
    row=await db.pool.fetchrow("SELECT uid,secret_hash FROM android_accounts WHERE phone=$1",number)
    valid=await matches(row["secret_hash"] if row else DUMMY,password)
    if not (row and valid):
        return None
    async with db.pool.acquire() as con, con.transaction():
        current=await con.fetchrow("""SELECT a.uid,u.username FROM android_accounts a JOIN users u ON u.id=a.uid
           WHERE a.phone=$1 AND a.secret_hash=$2 FOR UPDATE OF a""",number,row["secret_hash"])
        if current:
            return await token_for(con,current["uid"],number,current["username"])
