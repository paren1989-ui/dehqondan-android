"""Apply tracked PostgreSQL migrations using the same lock as both services."""
import asyncio
import os

import asyncpg
import db


async def main():
    connection = await asyncpg.connect(os.environ["DATABASE_URL"])
    try:
        await db.migrate(connection)
        print("Schema version:", await connection.fetchval("SELECT max(version) FROM schema_migrations"))
    finally:
        await connection.close()


if __name__ == "__main__":
    asyncio.run(main())
