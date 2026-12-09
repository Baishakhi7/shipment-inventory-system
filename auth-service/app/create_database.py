"""
Creates this service's database (e.g. auth_db) if it doesn't exist yet.

The postgres/init script only runs when the database volume is brand
new. This script means a NEW service can be added later without
wiping everyone's data. Runs before the migrations.
"""
import psycopg
from psycopg import sql

from app.database import (
    POSTGRES_DB,
    POSTGRES_HOST,
    POSTGRES_PASSWORD,
    POSTGRES_PORT,
    POSTGRES_USER,
)


def create_database_if_missing() -> None:
    # Connect to the default "postgres" database, which always exists
    with psycopg.connect(
        host=POSTGRES_HOST,
        port=POSTGRES_PORT,
        user=POSTGRES_USER,
        password=POSTGRES_PASSWORD,
        dbname="postgres",
        autocommit=True,   # CREATE DATABASE can't run inside a transaction
    ) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (POSTGRES_DB,)
        ).fetchone()
        if not exists:
            conn.execute(
                sql.SQL("CREATE DATABASE {}").format(sql.Identifier(POSTGRES_DB))
            )
            print(f"Created database {POSTGRES_DB}")


if __name__ == "__main__":
    create_database_if_missing()
