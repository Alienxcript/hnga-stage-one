import os
import asyncpg

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://postgres:password@localhost:5432/profiles_db")


async def get_db_pool():
    return await asyncpg.create_pool(DATABASE_URL, min_size=2, max_size=10)


async def init_db():
    conn = await asyncpg.connect(DATABASE_URL)
    try:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS profiles (
                id                 TEXT PRIMARY KEY,
                name               TEXT NOT NULL,
                gender             TEXT NOT NULL,
                gender_probability DOUBLE PRECISION NOT NULL,
                sample_size        INTEGER NOT NULL,
                age                INTEGER NOT NULL,
                age_group          TEXT NOT NULL,
                country_id         TEXT NOT NULL,
                country_probability DOUBLE PRECISION NOT NULL,
                created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)
        # Index for fast duplicate detection
        await conn.execute("""
            CREATE INDEX IF NOT EXISTS profiles_name_lower_idx
            ON profiles (LOWER(name))
        """)
    finally:
        await conn.close()
