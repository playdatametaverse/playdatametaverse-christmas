"""Check the app connection using only read-only SQL."""
import os

import psycopg

with psycopg.connect(
    host=os.environ["POSTGRES_HOST"],
    port=os.environ["POSTGRES_PORT"],
    dbname=os.environ["POSTGRES_DB"],
    user=os.environ["POSTGRES_USER"],
    password=os.environ["POSTGRES_PASSWORD"],
    connect_timeout=6,
) as db:
    if db.execute("SELECT 1").fetchone() != (1,):
        raise SystemExit("Unexpected database response")
