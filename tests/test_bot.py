from decimal import Decimal
import db
from common import ROLES, BTYPES, B_PROD, B_ADD, B_STATS, B_PROFILE, B_ROLE, B_CART

SELLER, BUYER, BIZ, ADMIN = 101, 102, 103, 999


async def register(h, uid, role, **kw):
    await h.say(uid, "/start")
    await h.say(uid, ROLES[role])
    await h.say(uid, kw.get("name", "Alisher Karimov"))
    await h.contact(uid, "998901234567")
    await h.say(uid, kw.get("address", "Toshkent, Chilonzor 5"))
    if role == "seller": await h.say(uid, "Karimov fermasi")
    if role == "business": await h.say(uid, "Navro'z"); await h.say(uid, BTYPES["restaurant"])


async def test_unregistered_start_asks_role(h):
    await h.say(SELLER, "/start")
    assert h.buttons(SELLER) == list(ROLES.values())


async def test_unregistered_is_gated(h):
    await h.say(SELLER, B_PROD)
    assert "/start" in h.last(SELLER).text
    await h.say(SELLER, "/admin")  # silently ignored for non-admins (no crash)


async def test_seller_registration_saves_profile(h):
    await register(h, SELLER, "seller")
    u = await db.pool.fetchrow("SELECT * FROM users WHERE id=$1", SELLER)
    assert (u["name"], u["phone"], u["address"], u["role"], u["roles"], u["farm_name"]) == \
        ("Alisher Karimov", "+998901234567", "Toshkent, Chilonzor 5", "seller", ["seller"], "Karimov fermasi")
    assert u["registered_at"]
    assert B_ADD in h.buttons(SELLER) and B_STATS in h.buttons(SELLER) and B_CART not in h.buttons(SELLER)


async def test_buyer_and_business_menus(h):
    await register(h, BUYER, "buyer")
    assert B_PROD in h.buttons(BUYER) and B_CART in h.buttons(BUYER) and B_ADD not in h.buttons(BUYER)
    await register(h, BIZ, "business")
    u = await db.pool.fetchrow("SELECT * FROM users WHERE id=$1", BIZ)
    assert (u["role"], u["business_name"], u["business_type"]) == ("business", "Navro'z", "restaurant")
    assert B_CART in h.buttons(BIZ)


async def test_registration_validation(h):
    await h.say(SELLER, "/start"); await h.say(SELLER, ROLES["buyer"])
    await h.say(SELLER, "Alisher")                      # one word -> rejected
    assert "to'liq" in h.last(SELLER).text
    await h.say(SELLER, "Alisher Karimov")
    await h.say(SELLER, "+998901234567")                # typed number -> rejected
    assert "tugmasi" in h.last(SELLER).text
    await h.contact(SELLER, owner=555)                  # someone else's contact -> rejected
    assert "tugmasi" in h.last(SELLER).text
    assert await db.pool.fetchval("SELECT registered_at FROM users WHERE id=$1", SELLER) is None
    await h.contact(SELLER); await h.say(SELLER, "x")   # too short address
    assert "qisqa" in h.last(SELLER).text
    await h.say(SELLER, "Toshkent, Yunusobod 1")
    assert await db.pool.fetchval("SELECT role FROM users WHERE id=$1", SELLER) == "buyer"


async def test_cancel_registration(h):
    await h.say(SELLER, "/start"); await h.say(SELLER, ROLES["buyer"]); await h.say(SELLER, "❌ Bekor qilish")
    assert "/start" in h.last(SELLER).text
    assert await db.pool.fetchval("SELECT registered_at FROM users WHERE id=$1", SELLER) is None


async def test_start_when_registered_shows_menu_not_registration(h):
    await register(h, BUYER, "buyer"); await h.say(BUYER, "/start")
    assert B_PROD in h.buttons(BUYER)


async def test_profile_edit(h):
    await register(h, BUYER, "buyer")
    await h.say(BUYER, B_PROFILE); assert "Alisher Karimov" in h.last(BUYER).text
    await h.click(BUYER, "pf:name"); await h.say(BUYER, "Bobur Aliyev")
    await h.click(BUYER, "pf:address"); await h.say(BUYER, "Samarqand, Registon 7")
    await h.click(BUYER, "pf:phone"); await h.contact(BUYER, "998935556677")
    u = await db.pool.fetchrow("SELECT * FROM users WHERE id=$1", BUYER)
    assert (u["name"], u["address"], u["phone"]) == ("Bobur Aliyev", "Samarqand, Registon 7", "+998935556677")


async def test_role_switching_and_adding_role(h):
    await register(h, SELLER, "seller")
    await h.say(SELLER, B_ROLE)
    await h.click(SELLER, "role:buyer")       # new role, no extra details -> added immediately
    u = await db.pool.fetchrow("SELECT * FROM users WHERE id=$1", SELLER)
    assert u["role"] == "buyer" and set(u["roles"]) == {"seller", "buyer"} and B_PROD in h.buttons(SELLER)
    await h.click(SELLER, "role:seller")      # switch back, keeps profile
    assert await db.pool.fetchval("SELECT role FROM users WHERE id=$1", SELLER) == "seller"
    assert B_ADD in h.buttons(SELLER)
    await h.click(SELLER, "role:business")    # needs business details
    await h.say(SELLER, "Navro'z"); await h.say(SELLER, BTYPES["retail"])
    u = await db.pool.fetchrow("SELECT * FROM users WHERE id=$1", SELLER)
    assert u["role"] == "business" and u["business_type"] == "retail" and u["name"] == "Alisher Karimov"
    # role-specific handlers are blocked for the wrong role
    n = len(h.s.sent); await h.say(SELLER, B_ADD)
    assert len(h.s.sent) == n


async def test_full_order_flow_with_commission_stats_and_approval(h):
    await register(h, SELLER, "seller"); await register(h, BUYER, "buyer")
    await h.click(ADMIN, f"sv:{SELLER}:approve")
    # verified seller adds product -> published immediately
    await h.say(SELLER, B_ADD); await h.say(SELLER, "Pomidor"); await h.say(SELLER, "Yangi uzilgan")
    await h.say(SELLER, "10000"); await h.say(SELLER, "kg"); await h.say(SELLER, "50"); await h.photo(SELLER)
    pid = await db.pool.fetchval("SELECT id FROM products")
    assert await db.pool.fetchval("SELECT status FROM products") == "approved"
    await h.say(BUYER, B_PROD); assert "Pomidor" in (h.last(BUYER).caption or h.last(BUYER).text or "")
    # search + cart + checkout with profile data
    await h.say(BUYER, "🔍 Qidirish"); await h.say(BUYER, "pomid")
    await h.click(BUYER, f"add:{pid}"); await h.say(BUYER, "3")
    await h.say(BUYER, B_CART); assert "30 000" in h.last(BUYER).text
    await h.click(BUYER, "checkout")
    await h.say(BUYER, "📍 Profildagi manzildan foydalanish")
    o = await db.pool.fetchrow("SELECT * FROM orders")
    assert o["total"] == Decimal("30000") and o["commission"] == 0   # no surcharge; charged on delivery
    assert o["phone"] == "+998901234567" and o["address"] == "Toshkent, Chilonzor 5"
    assert await db.pool.fetchval("SELECT quantity FROM products") == Decimal("47")
    assert any("Yangi buyurtma" in (t or "") for t in h.texts(SELLER))                 # seller receives order
    # seller confirms and delivers, then sees statistics
    await h.click(SELLER, f"os:{o['id']}:confirmed"); await h.click(SELLER, f"os:{o['id']}:delivered")
    assert await db.pool.fetchval("SELECT status FROM orders") == "delivered"
    L = await db.pool.fetchrow("SELECT * FROM commission_ledger")
    assert (L["sale_amount"], L["commission"], L["status"]) == (Decimal("30000"), Decimal("1500.00"), "due")
    await h.say(SELLER, B_STATS)
    t = h.last(SELLER).text
    assert "30 000" in t and "1 500" in t and "28 500" in t and "Pomidor" in t and "Qarz" in t
    # seller manages the product
    await h.click(SELLER, f"pe:{pid}:price"); await h.say(SELLER, "12000")
    await h.click(SELLER, f"pe:{pid}:qty"); await h.say(SELLER, "20")
    p = await db.pool.fetchrow("SELECT * FROM products")
    assert (p["price"], p["quantity"], p["status"]) == (Decimal("12000"), Decimal("20"), "approved")
    # another seller cannot edit it
    await register(h, 104, "seller")
    await h.click(104, f"pe:{pid}:price")
    assert await db.pool.fetchval("SELECT price FROM products") == Decimal("12000")


async def test_legacy_user_can_use_bot_after_migration(h):
    await db.pool.execute("INSERT INTO users(id,name) VALUES (200,'Old')")
    await db.pool.execute("INSERT INTO products(seller_id,name,price,quantity) VALUES (200,'X',1,1)")
    # simulate re-running v2 backfill on that row
    await db.pool.execute("UPDATE users SET roles='{seller}', role='seller', registered_at=now() WHERE id=200")
    await h.say(200, "/start"); assert B_ADD in h.buttons(200)


from common import SSTATUS


async def test_seller_verification_flow(h):
    await register(h, SELLER, "seller")
    # admin is notified with approve / reject buttons
    assert any(x.chat_id == ADMIN and "Yangi sotuvchi" in x.text for x in h.s.sent)
    assert h.buttons(ADMIN) == ["✅ Tasdiqlash", "❌ Rad etish"]
    # unverified seller cannot publish
    await h.say(SELLER, B_ADD)
    assert "tasdiqlanmagan" in h.last(SELLER).text
    assert await db.pool.fetchval("SELECT count(*) FROM products") == 0
    # non-admin cannot approve
    await h.click(BUYER, f"sv:{SELLER}:approve")
    assert await db.pool.fetchval("SELECT seller_status FROM users WHERE id=$1", SELLER) == "pending"
    # reject -> seller notified, still can't publish; then approve
    await h.click(ADMIN, f"sv:{SELLER}:reject")
    assert "rad etildi" in h.last(SELLER).text
    await h.say(SELLER, B_ADD); assert "rad etilgan" in h.last(SELLER).text
    await h.click(ADMIN, f"sv:{SELLER}:approve")
    assert "tasdiqlandi" in h.last(SELLER).text
    await h.say(SELLER, B_ADD); assert "Mahsulot nomi" in h.last(SELLER).text


async def test_buyer_and_business_need_no_approval(h):
    await register(h, BUYER, "buyer"); await register(h, BIZ, "business")
    assert B_PROD in h.buttons(BUYER) and B_PROD in h.buttons(BIZ)
    assert not any(x.chat_id == ADMIN for x in h.s.sent)


async def _publish(h, name="Pomidor"):
    await h.say(SELLER, B_ADD); await h.say(SELLER, name); await h.say(SELLER, "t")
    await h.say(SELLER, "10000"); await h.say(SELLER, "kg"); await h.say(SELLER, "50"); await h.photo(SELLER)
    return await db.pool.fetchval("SELECT max(id) FROM products")


async def test_block_hides_products_report_remove_edit_delete(h):
    await register(h, SELLER, "seller"); await register(h, BUYER, "buyer")
    await h.click(ADMIN, f"sv:{SELLER}:approve")
    pid = await _publish(h)
    # seller edits name/description and deletes own product
    await h.click(SELLER, f"pe:{pid}:name"); await h.say(SELLER, "Cherry")
    await h.click(SELLER, f"pe:{pid}:desc"); await h.say(SELLER, "Shirin")
    p = await db.pool.fetchrow("SELECT * FROM products WHERE id=$1", pid)
    assert (p["name"], p["description"]) == ("Cherry", "Shirin")
    # block hides, unblock restores
    await h.click(ADMIN, f"sv:{SELLER}:block")
    await h.say(BUYER, B_PROD); assert h.last(BUYER).text == "Mahsulot topilmadi."
    await h.click(ADMIN, f"sv:{SELLER}:unblock")
    await h.say(BUYER, B_PROD); assert "Shikoyat" in h.buttons(BUYER)[-1]
    # buyer reports -> admin notified, duplicate ignored
    await h.click(BUYER, f"rp:{pid}")
    assert any(x.chat_id == ADMIN and "shikoyat" in (getattr(x, "caption", None) or x.text or "").lower() for x in h.s.sent)
    await h.click(BUYER, f"rp:{pid}")
    assert await db.pool.fetchval("SELECT count(*) FROM product_reports") == 1
    # non-admin cannot remove; admin can; seller notified
    await h.click(BUYER, f"ar:{pid}")
    assert await db.pool.fetchval("SELECT status FROM products") == "approved"
    await h.click(ADMIN, f"ar:{pid}")
    assert await db.pool.fetchval("SELECT status FROM products") == "removed"
    assert "olib tashlandi" in h.last(SELLER).text
    await h.say(BUYER, B_PROD); assert h.last(BUYER).text == "Mahsulot topilmadi."
    # seller delete
    pid2 = await _publish(h, "Olma")
    await h.click(SELLER, f"pd:{pid2}")
    assert await db.pool.fetchval("SELECT status FROM products WHERE id=$1", pid2) == "rejected"


async def test_admin_reviews_legacy_pending_products(h):
    await register(h, SELLER, "seller")
    await db.pool.execute("INSERT INTO products(seller_id,name,price,quantity) VALUES ($1,'Eski',1,1)", SELLER)
    await h.say(ADMIN, "/admin")
    assert any("Eski" in (getattr(x, "text", None) or getattr(x, "caption", None) or "") and x.chat_id == ADMIN for x in h.s.sent)
    pid = await db.pool.fetchval("SELECT id FROM products")
    await h.click(ADMIN, f"ap:{pid}:approved")
    assert await db.pool.fetchval("SELECT status FROM products") == "approved"


async def _order(h, buyer, qty="1"):
    pid = await db.pool.fetchval("SELECT max(id) FROM products")
    await h.click(buyer, f"add:{pid}"); await h.say(buyer, qty)
    await h.click(buyer, "checkout"); await h.say(buyer, "Toshkent, Chilonzor")
    return await db.pool.fetchval("SELECT max(id) FROM orders")


async def test_commission_only_on_delivered_no_duplicates_and_admin_tracking(h):
    await register(h, SELLER, "seller"); await register(h, BUYER, "buyer")
    await h.click(ADMIN, f"sv:{SELLER}:approve"); await _publish(h)
    o1 = await _order(h, BUYER, "2")            # 20 000
    assert "qo'shimcha xizmat haqi yo'q" in h.last(BUYER).text
    o2 = await _order(h, BUYER, "1")            # cancelled
    await h.click(SELLER, f"os:{o2}:cancelled")
    await h.click(SELLER, f"os:{o1}:confirmed")
    assert await db.pool.fetchval("SELECT count(*) FROM commission_ledger") == 0   # nothing before delivery
    await h.click(SELLER, f"os:{o1}:delivered"); await h.click(SELLER, f"os:{o1}:delivered")
    rows = await db.pool.fetch("SELECT * FROM commission_ledger")
    assert len(rows) == 1 and rows[0]["commission"] == Decimal("1000.00") and rows[0]["status"] == "due"
    await h.say(SELLER, B_STATS); t = h.last(SELLER).text
    assert "20 000" in t and "1 000" in t and "19 000" in t
    # admin tracking: not paid until admin marks it, and only once
    await h.say(ADMIN, "/commissions"); assert "1 000" in " ".join(h.texts(ADMIN))
    await h.click(BUYER, f"cp:{SELLER}")
    assert await db.pool.fetchval("SELECT status FROM commission_ledger") == "due"
    await h.click(ADMIN, f"cp:{SELLER}"); await h.click(ADMIN, f"cp:{SELLER}")
    assert await db.pool.fetchval("SELECT status FROM commission_ledger") == "paid"
    assert any("qabul qilindi" in x for x in h.texts(SELLER))
    await h.say(SELLER, B_STATS); assert "Qarz (to'lanmagan): 0 so'm" in h.last(SELLER).text


from common import B_PAY


async def test_manual_commission_payments(h):
    await register(h, SELLER, "seller"); await register(h, BUYER, "buyer")
    await h.click(ADMIN, f"sv:{SELLER}:approve"); await _publish(h)
    o = await _order(h, BUYER, "10")   # 100 000 -> commission 5 000
    await h.click(SELLER, f"os:{o}:confirmed"); await h.click(SELLER, f"os:{o}:delivered")
    # no details yet -> cannot pay
    await h.say(SELLER, B_PAY); assert "kiritilmagan" in h.last(SELLER).text and "5 000" in h.last(SELLER).text
    # admin configures details in the bot; non-admin ignored
    await h.say(BUYER, "/paydetails")
    await h.say(ADMIN, "/paydetails"); await h.say(ADMIN, "Karta 8600 1234 5678 9012, A. Karimov")
    await h.say(SELLER, B_PAY)
    assert "8600 1234" in h.last(SELLER).text and "To'liq" in " ".join(h.buttons(SELLER))
    # partial payment 2 000 with a photo receipt; debt unchanged until approval
    await h.click(SELLER, "pay:part"); await h.say(SELLER, "9999999"); assert "To'g'ri summa" in h.last(SELLER).text
    await h.say(SELLER, "2000"); await h.say(SELLER, "chek"); assert "rasm yoki PDF" in h.last(SELLER).text
    await h.photo(SELLER)
    pid = await db.pool.fetchval("SELECT id FROM commission_payments")
    assert any(x.chat_id == ADMIN and "to'lovi" in (getattr(x, "caption", "") or "") for x in h.s.sent)
    assert await db.pool.fetchval("SELECT sum(paid_amount) FROM commission_ledger") == 0
    # non-admin cannot approve; admin approves once, duplicate ignored
    await h.click(SELLER, f"pa:{pid}:ok")
    assert await db.pool.fetchval("SELECT status FROM commission_payments") == "pending"
    await h.click(ADMIN, f"pa:{pid}:ok"); await h.click(ADMIN, f"pa:{pid}:ok"); await h.click(ADMIN, f"pa:{pid}:no")
    assert await db.pool.fetchval("SELECT sum(paid_amount) FROM commission_ledger") == Decimal("2000")
    assert any("tasdiqlandi" in x and "3 000" in x for x in h.texts(SELLER))
    # full payment with a PDF, rejected -> debt unchanged; wrong mime refused
    await h.say(SELLER, B_PAY); await h.click(SELLER, "pay:full")
    await h.doc(SELLER, "image/gif"); assert "rasm yoki PDF" in h.last(SELLER).text
    await h.doc(SELLER)
    pid2 = await db.pool.fetchval("SELECT max(id) FROM commission_payments")
    assert await db.pool.fetchval("SELECT amount FROM commission_payments WHERE id=$1", pid2) == Decimal("3000")
    await h.click(ADMIN, f"pa:{pid2}:no")
    assert "rad etildi" in h.last(SELLER).text
    assert await db.pool.fetchval("SELECT sum(paid_amount) FROM commission_ledger") == Decimal("2000")
    # pay the rest, debt becomes zero and ledger row is paid
    await h.say(SELLER, B_PAY); await h.click(SELLER, "pay:full"); await h.photo(SELLER)
    pid3 = await db.pool.fetchval("SELECT max(id) FROM commission_payments")
    await h.click(ADMIN, f"pa:{pid3}:ok")
    assert await db.pool.fetchval("SELECT status FROM commission_ledger") == "paid"
    await h.say(SELLER, B_STATS); assert "Qarz (to'lanmagan): 0 so'm" in h.last(SELLER).text
    # history for seller and admin
    await h.click(SELLER, "pay:hist"); t = h.last(SELLER).text
    assert t.count("#") == 3 and "Rad etilgan" in t
    await h.say(ADMIN, "/payments"); assert "To'lovlar tarixi" in h.last(ADMIN).text
    # commission is still 5% seller-only
    assert await db.pool.fetchval("SELECT commission FROM commission_ledger") == Decimal("5000.00")
