"""Render the shared marketplaces' handler responses as native mobile cards."""
import base64
import hashlib
import hmac
import itertools
import json
import os
import re
import time
from contextvars import ContextVar
from datetime import datetime, timezone
from html import unescape

from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.types import CallbackQuery, Chat, Message, MessageEntity, Update, User

output = ContextVar("mobile_output", default=None)
ids = itertools.count(1)


def ticket(uid, kind, value):
    data = json.dumps([uid, kind, value, int(time.time()) + 1800], separators=(",", ":")).encode()
    sig = hmac.digest(os.environ["TELEGRAM_BOT_TOKEN"].encode(), data, hashlib.sha256)
    return base64.urlsafe_b64encode(sig + data).decode()


def unpack(uid, kind, encoded):
    try:
        raw = base64.b64decode(encoded, altchars=b"-_", validate=True)
        sig, data = raw[:32], raw[32:]
        if not hmac.compare_digest(sig, hmac.digest(os.environ["TELEGRAM_BOT_TOKEN"].encode(), data, hashlib.sha256)):
            raise ValueError
        owner, purpose, value, expiry = json.loads(data)
        if owner == uid and purpose == kind and expiry >= time.time():
            return value
    except (ValueError, TypeError):
        pass
    raise ValueError("Tugma muddati tugagan. Bo‘limni qayta oching.")


def plain(value):
    return unescape(re.sub(r"</?(?:b|i|code)>", "", value or ""))


def render(uid, method):
    markup = getattr(method, "reply_markup", None)
    buttons = []
    for row in getattr(markup, "inline_keyboard", []) or []:
        for b in row:
            buttons.append({"label": b.text, "kind": "button", "value": ticket(uid, "button", b.callback_data)})
    for row in getattr(markup, "keyboard", []) or []:
        for b in row:
            buttons.append({"label": b.text, "kind": "contact" if b.request_contact else "choice", "value": b.text})
    media = None
    for field in ("photo", "document"):
        fid = getattr(method, field, None)
        if fid:
            media = {"kind": field, "key": ticket(uid, "media", [field, fid])}
    return {"text": plain(getattr(method, "text", None) or getattr(method, "caption", None)), "buttons": buttons, "media": media}


class MobileSession(AiohttpSession):
    async def make_request(self, bot, method, timeout=None):
        active = output.get()
        if active is None:
            return await super().make_request(bot, method, timeout)
        uid, cards = active
        name = type(method).__name__
        if name == "AnswerCallbackQuery":
            if method.text:
                cards.append(render(uid, method))
            return True
        if getattr(method, "chat_id", None) != uid:
            return await super().make_request(bot, method, timeout)
        if name in {"SendMessage", "SendDocument", "SendPhoto", "EditMessageText"}:
            cards.append(render(uid, method))
            return Message(message_id=next(ids), date=datetime.now(timezone.utc), chat=Chat(id=uid, type="private"))
        if name in {"DeleteMessage", "EditMessageReplyMarkup"}:
            return True
        return await super().make_request(bot, method, timeout)


def event(account, callback=None, **fields):
    uid = account["uid"]
    user = User(id=uid, first_name="Mobil", username=account["username"], is_bot=False)
    if fields.get("text", "").startswith("/"):
        fields["entities"] = [MessageEntity(type="bot_command", offset=0, length=len(fields["text"].split()[0]))]
    msg = Message(message_id=next(ids), date=datetime.now(timezone.utc), chat=Chat(id=uid, type="private"), from_user=user, **fields)
    if callback is None:
        return Update(update_id=next(ids), message=msg)
    query = CallbackQuery(id=str(next(ids)), from_user=user, message=msg, data=callback, chat_instance=str(uid))
    return Update(update_id=next(ids), callback_query=query)
