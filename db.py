from pathlib import Path
import os
import asyncpg

pool: asyncpg.Pool = None

# v1 is the original schema (idempotent, so databases created before
# migrations existed are adopted safely).
V1 = """
CREATE TABLE IF NOT EXISTS users(
  id BIGINT PRIMARY KEY, name TEXT, phone TEXT, created_at TIMESTAMPTZ DEFAULT now());
CREATE TABLE IF NOT EXISTS products(
  id SERIAL PRIMARY KEY, seller_id BIGINT REFERENCES users(id),
  name TEXT NOT NULL, description TEXT, price NUMERIC(14,2) NOT NULL,
  unit TEXT DEFAULT 'kg', quantity NUMERIC(12,2) NOT NULL, photo_id TEXT,
  status TEXT DEFAULT 'pending', created_at TIMESTAMPTZ DEFAULT now());
CREATE TABLE IF NOT EXISTS cart_items(
  user_id BIGINT, product_id INT REFERENCES products(id) ON DELETE CASCADE,
  qty NUMERIC(12,2) NOT NULL, PRIMARY KEY(user_id, product_id));
CREATE TABLE IF NOT EXISTS orders(
  id SERIAL PRIMARY KEY, buyer_id BIGINT REFERENCES users(id),
  total NUMERIC(14,2), commission NUMERIC(14,2), phone TEXT, address TEXT,
  status TEXT DEFAULT 'new', created_at TIMESTAMPTZ DEFAULT now());
CREATE TABLE IF NOT EXISTS order_items(
  id SERIAL PRIMARY KEY, order_id INT REFERENCES orders(id) ON DELETE CASCADE,
  product_id INT, seller_id BIGINT, name TEXT, price NUMERIC(14,2), qty NUMERIC(12,2), unit TEXT);
"""

# v2: registration profiles and roles.
#   role  = active role, roles = every role the user has registered
#   farm_name (seller), business_name/business_type (restaurant/retail)
V2 = """
ALTER TABLE users
  ADD COLUMN IF NOT EXISTS username TEXT,
  ADD COLUMN IF NOT EXISTS address TEXT,
  ADD COLUMN IF NOT EXISTS role TEXT,
  ADD COLUMN IF NOT EXISTS roles TEXT[] NOT NULL DEFAULT '{}',
  ADD COLUMN IF NOT EXISTS farm_name TEXT,
  ADD COLUMN IF NOT EXISTS business_name TEXT,
  ADD COLUMN IF NOT EXISTS business_type TEXT,
  ADD COLUMN IF NOT EXISTS registered_at TIMESTAMPTZ;
ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_chk;
ALTER TABLE users ADD CONSTRAINT users_role_chk
  CHECK (role IS NULL OR role IN ('seller','buyer','business'));
CREATE INDEX IF NOT EXISTS products_seller_idx ON products(seller_id);
CREATE INDEX IF NOT EXISTS order_items_seller_idx ON order_items(seller_id);
CREATE INDEX IF NOT EXISTS orders_buyer_idx ON orders(buyer_id);

-- Keep existing users working: derive roles from past activity.
UPDATE users u SET
  roles = ARRAY(SELECT r FROM (VALUES ('seller', EXISTS(SELECT 1 FROM products p WHERE p.seller_id=u.id)),
                                      ('buyer',  EXISTS(SELECT 1 FROM orders o WHERE o.buyer_id=u.id))) t(r, ok) WHERE ok),
  phone = COALESCE(u.phone, (SELECT o.phone FROM orders o WHERE o.buyer_id=u.id ORDER BY o.id DESC LIMIT 1)),
  address = (SELECT o.address FROM orders o WHERE o.buyer_id=u.id ORDER BY o.id DESC LIMIT 1)
WHERE EXISTS(SELECT 1 FROM products p WHERE p.seller_id=u.id)
   OR EXISTS(SELECT 1 FROM orders o WHERE o.buyer_id=u.id);
UPDATE users SET
  role = CASE WHEN 'seller' = ANY(roles) THEN 'seller' ELSE 'buyer' END,
  registered_at = now()
WHERE cardinality(roles) > 0 AND role IS NULL;
"""

# v3: seller verification (additive only; the only data change is marking sellers who
# already have admin-approved products as verified) and product reports.
V3 = """
ALTER TABLE users ADD COLUMN IF NOT EXISTS seller_status TEXT NOT NULL DEFAULT 'pending';
ALTER TABLE users DROP CONSTRAINT IF EXISTS users_seller_status_chk;
ALTER TABLE users ADD CONSTRAINT users_seller_status_chk
  CHECK (seller_status IN ('pending','approved','rejected','blocked'));
UPDATE users u SET seller_status='approved'
  WHERE EXISTS(SELECT 1 FROM products p WHERE p.seller_id=u.id AND p.status='approved');
CREATE TABLE IF NOT EXISTS product_reports(
  id SERIAL PRIMARY KEY, product_id INT REFERENCES products(id) ON DELETE CASCADE,
  reporter_id BIGINT, status TEXT NOT NULL DEFAULT 'open', created_at TIMESTAMPTZ DEFAULT now(),
  UNIQUE(product_id, reporter_id));
"""

# v4: seller-only commission ledger. One row per (order, seller), created only when the
# order is delivered; UNIQUE prevents double charging. Existing delivered orders are backfilled
# as 'due' (never as paid). orders.commission is kept for history.
V4 = """
CREATE TABLE IF NOT EXISTS commission_ledger(
  id SERIAL PRIMARY KEY, order_id INT REFERENCES orders(id), seller_id BIGINT,
  sale_amount NUMERIC(14,2) NOT NULL, commission NUMERIC(14,2) NOT NULL,
  status TEXT NOT NULL DEFAULT 'due' CHECK (status IN ('due','paid')),
  created_at TIMESTAMPTZ DEFAULT now(), paid_at TIMESTAMPTZ, paid_by BIGINT,
  UNIQUE(order_id, seller_id));
CREATE INDEX IF NOT EXISTS commission_ledger_seller_idx ON commission_ledger(seller_id);
INSERT INTO commission_ledger(order_id, seller_id, sale_amount, commission)
  SELECT i.order_id, i.seller_id, sum(i.price*i.qty), round(sum(i.price*i.qty)*0.05, 2)
  FROM order_items i JOIN orders o ON o.id=i.order_id
  WHERE o.status='delivered' AND i.seller_id IS NOT NULL
  GROUP BY i.order_id, i.seller_id
  ON CONFLICT (order_id, seller_id) DO NOTHING;
"""

# v5: manual commission payments (additive). paid_amount lets one payment cover part of
# a ledger row; rows already marked paid keep their meaning (paid_amount = commission).
V5 = """
ALTER TABLE commission_ledger ADD COLUMN IF NOT EXISTS paid_amount NUMERIC(14,2) NOT NULL DEFAULT 0;
UPDATE commission_ledger SET paid_amount=commission WHERE status='paid' AND paid_amount=0;
CREATE TABLE IF NOT EXISTS payment_settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS commission_payments(
  id SERIAL PRIMARY KEY, seller_id BIGINT NOT NULL, amount NUMERIC(14,2) NOT NULL CHECK (amount > 0),
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
  receipt_file_id TEXT, receipt_type TEXT, applied NUMERIC(14,2),
  created_at TIMESTAMPTZ DEFAULT now(), reviewed_at TIMESTAMPTZ, reviewed_by BIGINT);
CREATE INDEX IF NOT EXISTS commission_payments_seller_idx ON commission_payments(seller_id);
"""

V6 = """
CREATE TABLE IF NOT EXISTS buyer_payments(
    id BIGSERIAL PRIMARY KEY, order_id INT NOT NULL REFERENCES orders(id),
    amount NUMERIC(14,2) NOT NULL, file_kind TEXT NOT NULL, file_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(), reviewed_by BIGINT, reviewed_at TIMESTAMPTZ);
CREATE UNIQUE INDEX IF NOT EXISTS buyer_payment_active ON buyer_payments(order_id) WHERE status!='rejected';
CREATE TABLE IF NOT EXISTS mobile_notifications(
    id BIGSERIAL PRIMARY KEY, uid BIGINT NOT NULL, body TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS mobile_notifications_uid_idx ON mobile_notifications(uid,id DESC);
CREATE TABLE IF NOT EXISTS mobile_codes(
    uid BIGINT PRIMARY KEY, hash TEXT UNIQUE NOT NULL, phone TEXT NOT NULL, username TEXT, expires TIMESTAMPTZ NOT NULL);
CREATE TABLE IF NOT EXISTS mobile_sessions(
    hash TEXT PRIMARY KEY, uid BIGINT NOT NULL, phone TEXT NOT NULL, username TEXT, expires TIMESTAMPTZ NOT NULL);
"""

MIGRATIONS = [(1, V1), (2, V2), (3, V3), (4, V4), (5, V5), (6, V6), (7, (Path(__file__).parent / "migrations/007_android_accounts.sql").read_text())]


async def migrate(con):
    """Apply pending migrations in order, serialized by an advisory lock."""
    await con.execute("SELECT pg_advisory_lock(727401)")
    try:
        await con.execute("CREATE TABLE IF NOT EXISTS schema_migrations(version INT PRIMARY KEY, applied_at TIMESTAMPTZ DEFAULT now())")
        done = {r["version"] for r in await con.fetch("SELECT version FROM schema_migrations")}
        for v, sql in MIGRATIONS:
            if v in done: continue
            async with con.transaction():
                await con.execute(sql)
                await con.execute("INSERT INTO schema_migrations(version) VALUES($1)", v)
    finally:
        await con.execute("SELECT pg_advisory_unlock(727401)")


async def init():
    global pool
    url = os.environ["DATABASE_URL"]
    pool = await asyncpg.create_pool(url, min_size=1, max_size=5)
    async with pool.acquire() as c:
        await migrate(c)
