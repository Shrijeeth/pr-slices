import os

import psycopg

with psycopg.connect(os.environ["DATABASE_URL"]) as db:
    db.execute("CREATE TABLE IF NOT EXISTS orders (id int PRIMARY KEY GENERATED ALWAYS AS IDENTITY, item text UNIQUE)")
    db.execute("INSERT INTO orders (item) VALUES ('Sample melon') ON CONFLICT DO NOTHING")
