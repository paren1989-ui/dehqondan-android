import os, sys, itertools, uuid
from datetime import datetime
import asyncpg, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
os.environ.setdefault("ADMIN_IDS", "999")
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.types import (Update, Message, Chat, User, Contact, MessageEntity, CallbackQuery, PhotoSize, Document)

ADMIN_DSN = os.getenv("TEST_PG", "postgresql://postgres:pass@localhost:5432/postgres")

_ids = itertools.count(1)


class FakeSession(BaseSession):
    def __init__(self): super().__init__(); self.sent = []
    async def close(self): pass
    async def stream_content(self, *a, **k): yield b""
    async def make_request(self, bot, method, timeout=None):
        name = type(method).__name__
        if name.startswith("Send"):
            self.sent.append(method)
            return Message(message_id=next(_ids), date=datetime.now(), chat=Chat(id=method.chat_id, type="private"),
                           text=getattr(method, "text", None) or getattr(method, "caption", None))
        return True


class Harness:
    def __init__(self, dp, bot, session): self.dp, self.bot, self.s = dp, bot, session

    def _msg(self, uid, **kw):
        return Message(message_id=next(_ids), date=datetime.now(), chat=Chat(id=uid, type="private"),
                       from_user=User(id=uid, is_bot=False, first_name="Test", username=f"u{uid}"), **kw)

    async def _feed(self, **kw):
        await self.dp.feed_update(self.bot, Update(update_id=next(_ids), **kw))

    async def say(self, uid, text):
        ents = [MessageEntity(type="bot_command", offset=0, length=len(text.split()[0]))] if text.startswith("/") else None
        await self._feed(message=self._msg(uid, text=text, entities=ents))

    async def contact(self, uid, phone="998901234567", owner=None):
        await self._feed(message=self._msg(uid, contact=Contact(phone_number=phone, first_name="T", user_id=owner or uid)))

    async def photo(self, uid):
        await self._feed(message=self._msg(uid, photo=[PhotoSize(file_id="f", file_unique_id="u", width=1, height=1)]))

    async def doc(self, uid, mime="application/pdf"):
        await self._feed(message=self._msg(uid, document=Document(file_id="d", file_unique_id="du", mime_type=mime)))

    async def click(self, uid, data):
        m = Message(message_id=next(_ids), date=datetime.now(), chat=Chat(id=uid, type="private"),
                    from_user=User(id=1, is_bot=True, first_name="bot"), text="x")
        await self._feed(callback_query=CallbackQuery(id=str(next(_ids)), from_user=User(id=uid, is_bot=False, first_name="Test"),
                                                      chat_instance="c", data=data, message=m))

    def last(self, uid=None):
        xs = [x for x in self.s.sent if uid is None or x.chat_id == uid]
        return xs[-1]

    def texts(self, uid):
        return [x.text for x in self.s.sent if x.chat_id == uid and getattr(x, "text", None)]

    def buttons(self, uid):
        kb = self.last(uid).reply_markup
        rows = getattr(kb, "keyboard", None) or getattr(kb, "inline_keyboard", [])
        return [b.text for row in rows for b in row]


@pytest.fixture
async def pool():
    adm = await asyncpg.connect(ADMIN_DSN)
    name = "dehqondan_test_" + uuid.uuid4().hex
    await adm.execute(f"CREATE DATABASE {name}")
    p = await asyncpg.create_pool(ADMIN_DSN.rsplit("/", 1)[0] + "/" + name, min_size=1, max_size=4)
    try:
        yield p
    finally:
        await p.close()
        await adm.execute(f"DROP DATABASE {name}")
        await adm.close()


@pytest.fixture
async def h(pool):
    import importlib, db, common, registration, pairing, bot as botmod
    for mod in (common, registration, pairing, botmod): importlib.reload(mod)  # fresh routers per test
    async with pool.acquire() as c: await db.migrate(c)
    db.pool = pool
    s = FakeSession()
    yield Harness(botmod.build_dispatcher(), Bot("123:abc", session=s), s)
