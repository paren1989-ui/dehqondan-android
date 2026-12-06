import re
from typing import Literal
from aiogram.exceptions import TelegramAPIError
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, SecretStr
import db
import android_auth as auth

router=APIRouter(prefix="/auth")


class Credentials(BaseModel):
    phone: str=Field(max_length=24)
    password: SecretStr=Field(min_length=1,max_length=128)


class Begin(Credentials):
    purpose: Literal["register","reset"]
    name: str=Field(default="",max_length=100)
    region: str=Field(default="",max_length=80)
    district: str=Field(default="",max_length=80)
    role: Literal["buyer","seller"]="buyer"


class Session(BaseModel):
    session: str=Field(min_length=32,max_length=80)


class Confirm(Session):
    code: str=Field(pattern=r"^[0-9]{6}$")


async def throttle(request,number,action,count):
    peer=request.client.host if request.client else "local"
    if not await auth.limit(db.pool,action+":ip:"+peer,120,300) or not await auth.limit(db.pool,action+":phone:"+number,count,300):
        raise HTTPException(429,"Urinishlar ko‘paydi. Birozdan keyin qayta urining.")


async def send_code(bot,sid):
    try:
        await auth.deliver(bot,await auth.issue(sid,resend=True))
    except TelegramAPIError:
        pass  # Never expose Telegram delivery/account status in the public response.


@router.post("/begin")
async def begin(data:Begin, request:Request, background:BackgroundTasks):
    number=auth.phone(data.phone)
    password=data.password.get_secret_value()
    if not number or len(password)<8:
        raise HTTPException(400,"+998 telefon raqami va kamida 8 belgili parol kiriting.")
    profile=[data.name.strip(),data.region.strip(),data.district.strip(),data.role]
    if data.purpose=="register" and (len(profile[0].split())<2 or not all(profile[1:3])):
        raise HTTPException(400,"Ism-familiya, viloyat va tumanni kiriting.")
    await throttle(request,number,"begin",5)
    result=await auth.initiate(data.purpose,number,password,profile)
    if data.purpose=="reset":
        background.add_task(send_code,request.app.state.telegram,auth.digest(result["session"]))
    return result


@router.post("/resend")
async def resend(data:Session,request:Request,background:BackgroundTasks):
    await throttle(request,auth.digest(data.session),"resend",8)
    background.add_task(send_code,request.app.state.telegram,auth.digest(data.session))
    return {"ok":True}


@router.post("/confirm")
async def confirm(data:Confirm):
    token=await auth.complete(data.session,data.code)
    if not token:
        raise HTTPException(400,auth.REJECT)
    return {"token":token}


@router.post("/login")
async def login(data:Credentials,request:Request):
    number=auth.phone(data.phone) or ""
    await throttle(request,number,"login",10)
    token=await auth.login(number,data.password.get_secret_value())
    if not token:
        raise HTTPException(401,"Telefon raqami yoki parol xato.")
    return {"token":token}


@router.get("/return",response_class=HTMLResponse)
def return_page():
    return """<!doctype html><html lang="uz"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ilovaga qaytish</title>
    <body style="font:18px system-ui;padding:24px;color:#14583f"><h1>Dehqondan Xaridorgacha</h1><p>Ilovaga qaytib, Telegramdagi kodni kiriting.</p>
    <a href="dehqondan://auth/return">Android ilovasini ochish</a><p>Havola ochilmasa, oxirgi ilovalar ro‘yxatidan Dehqondan Xaridorgacha’ni tanlang.</p></body></html>"""
