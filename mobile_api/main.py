import os
from contextlib import asynccontextmanager
import asyncpg
from fastapi import FastAPI, HTTPException

@asynccontextmanager
async def lifespan(app):
    app.state.pool = await asyncpg.create_pool(os.environ['DATABASE_URL'], min_size=1, max_size=3)
    yield
    await app.state.pool.close()

app = FastAPI(lifespan=lifespan)
@app.get('/health')
async def health():
    return {'ok': await app.state.pool.fetchval('SELECT 1') == 1}

@app.get('/products')
async def products(q: str = ''):
    if len(q)>100: raise HTTPException(400, 'Search too long')
    rows = await app.state.pool.fetch('''SELECT p.id,p.name,p.description,p.price,p.unit,p.quantity
      FROM products p JOIN users u ON u.id=p.seller_id
      WHERE p.status='approved' AND u.seller_status='approved' AND p.quantity>0
      AND (p.name ILIKE $1 OR coalesce(p.description,'') ILIKE $1)
      ORDER BY p.id DESC LIMIT 100''', '%'+q+'%')
    return [dict(r) for r in rows]
