import asyncpg, db
from tests.conftest import ADMIN_DSN


async def test_upgrade_from_legacy_schema_keeps_data(pool):
    # 1. a database exactly as the pre-registration bot left it (no schema_migrations table)
    async with pool.acquire() as c:
        await c.execute(db.V1)
        await c.execute("""
          INSERT INTO users(id,name) VALUES (1,'Seller Old'),(2,'Buyer Old'),(3,'Idle'),(4,'Pending Seller');
          INSERT INTO products(seller_id,name,price,quantity,status) VALUES (1,'Pomidor',5000,10,'approved'),(4,'Olma',3000,5,'pending');
          INSERT INTO orders(buyer_id,total,commission,phone,address,status) VALUES (2,10000,500,'+998901112233','Toshkent, Chilonzor','new');
          INSERT INTO order_items(order_id,product_id,seller_id,name,price,qty,unit) VALUES (1,1,1,'Pomidor',5000,2,'kg');
        """)
        # 2. upgrade
        await db.migrate(c)
        rows = {r["id"]: r for r in await c.fetch("SELECT * FROM users")}
        assert rows[1]["role"] == "seller" and rows[1]["roles"] == ["seller"] and rows[1]["registered_at"]
        assert rows[2]["role"] == "buyer" and rows[2]["phone"] == "+998901112233" and rows[2]["address"] == "Toshkent, Chilonzor"
        assert rows[3]["role"] is None and rows[3]["roles"] == [] and rows[3]["registered_at"] is None  # must register
        assert rows[1]["seller_status"] == "approved"      # had an admin-approved product -> already verified
        assert rows[4]["seller_status"] == "pending"       # only a pending product -> needs review
        assert await c.fetchval("SELECT status FROM products WHERE seller_id=4") == "pending"
        # existing business data untouched
        assert await c.fetchval("SELECT count(*) FROM products") == 2
        assert await c.fetchval("SELECT total FROM orders") == 10000
        assert [r["version"] for r in await c.fetch("SELECT version FROM schema_migrations ORDER BY 1")] == [1, 2, 3, 4, 5, 6, 7]
        # delivered legacy orders are backfilled as unpaid debt only
        assert await c.fetchval("SELECT count(*) FROM commission_ledger") == 0
        # 3. idempotent
        await db.migrate(c)
        assert await c.fetchval("SELECT count(*) FROM schema_migrations") == 7


async def test_fresh_database_and_role_constraint(pool):
    async with pool.acquire() as c:
        await db.migrate(c)
        await c.execute("INSERT INTO users(id,name,role,roles) VALUES (1,'A','seller','{seller}')")
        try:
            await c.execute("INSERT INTO users(id,name,role) VALUES (2,'B','hacker')")
            assert False, "constraint missing"
        except asyncpg.CheckViolationError: pass


async def test_v4_backfills_delivered_orders_as_unpaid(pool):
    async with pool.acquire() as c:
        await c.execute(db.V1)
        await c.execute("""
          INSERT INTO users(id,name) VALUES (1,'S'),(2,'B');
          INSERT INTO orders(buyer_id,total,commission,status) VALUES (2,10000,500,'delivered'),(2,5000,250,'cancelled');
          INSERT INTO order_items(order_id,product_id,seller_id,name,price,qty,unit) VALUES (1,1,1,'P',5000,2,'kg'),(2,1,1,'P',5000,1,'kg');""")
        await db.migrate(c); await db.migrate(c)
        rows = await c.fetch("SELECT * FROM commission_ledger")
        assert len(rows) == 1 and rows[0]["commission"] == 500 and rows[0]["status"] == "due"
        assert await c.fetchval("SELECT commission FROM orders WHERE id=1") == 500   # history kept


async def test_v6_adopts_existing_v5_financial_data(pool):
    async with pool.acquire() as conn:
        await conn.execute("CREATE TABLE schema_migrations(version INT PRIMARY KEY, applied_at TIMESTAMPTZ DEFAULT now())")
        for version, sql in db.MIGRATIONS[:5]:
            await conn.execute(sql)
            await conn.execute("INSERT INTO schema_migrations(version) VALUES($1)",version)
        await conn.execute("""
            INSERT INTO users(id,name,role,roles,seller_status) VALUES(21,'Bog‘bon','seller','{seller}','approved');
            INSERT INTO products(id,seller_id,name,quantity,price,status) VALUES(15,21,'Olma',6,12000,'approved');
            INSERT INTO orders(id,buyer_id,total,commission,status) VALUES(81,21,48000,2400,'delivered');
            INSERT INTO cart_items VALUES(21,15,2);
            INSERT INTO commission_ledger(order_id,seller_id,sale_amount,commission,paid_amount) VALUES(81,21,48000,2400,900);
            INSERT INTO commission_payments(seller_id,amount,status,receipt_file_id) VALUES(21,900,'approved','old-receipt');
            INSERT INTO payment_settings VALUES('details','Eski rekvizitlar');
        """)
        tables = ['users','products','orders','cart_items','commission_ledger','commission_payments','payment_settings']
        before = {t:await conn.fetch(f"SELECT * FROM {t}") for t in tables}
        await db.migrate(conn)
        await db.migrate(conn)
        for table in tables:
            old_columns = ", ".join(before[table][0].keys())
            assert await conn.fetch(f"SELECT {old_columns} FROM {table}") == before[table]
        assert await conn.fetchval("SELECT category FROM products WHERE id=15") == "Boshqa"


async def test_v7_preserves_v21_sessions_and_receipts(pool):
    async with pool.acquire() as conn:
        await conn.execute("CREATE TABLE schema_migrations(version int PRIMARY KEY,applied_at timestamptz DEFAULT now())")
        for version,sql in db.MIGRATIONS[:6]:
            await conn.execute(sql)
            await conn.execute("INSERT INTO schema_migrations(version) VALUES($1)",version)
        await conn.execute("""
            INSERT INTO users(id,name) VALUES(83,'Old profile');
            INSERT INTO orders(id,buyer_id,total) VALUES (91,83,16000);
            INSERT INTO buyer_payments(order_id,amount,file_kind,file_id,status) VALUES(91,16000,'document','existing-file','approved');
            INSERT INTO mobile_sessions VALUES('existing-session',83,'+998901111111','old',now()+interval '1 day');
        """)
        old = await conn.fetchrow("SELECT * FROM buyer_payments")
        for _ in range(2):
            await db.migrate(conn)
        assert await conn.fetchrow("SELECT * FROM buyer_payments")==old
        assert await conn.fetchval("SELECT uid FROM mobile_sessions WHERE hash='existing-session'")==83
        assert await conn.fetchval("SELECT count(*) FROM android_accounts")==0


async def test_concurrent_service_start(pool):
    import asyncio
    import db
    async with pool.acquire() as bot_connection, pool.acquire() as api_connection:
        await asyncio.gather(db.migrate(bot_connection), db.migrate(api_connection))
        versions = await bot_connection.fetch("SELECT version FROM schema_migrations ORDER BY version")
        assert [row["version"] for row in versions] == list(range(1, 8))
        await db.migrate(api_connection)
