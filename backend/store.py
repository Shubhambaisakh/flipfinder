"""Storage abstraction for products + embeddings.

One `Store` interface, two backends chosen by environment at startup:

- PgVectorStore  — used when DATABASE_URL is set (Postgres + pgvector).
- SqliteStore    — zero-config default (SQLite + in-process numpy cosine search).
                   Lets Hugging Face Spaces run with only GROQ_API_KEY.

Both return plain product dicts (without the embedding) from `all()`/`search()`,
so the rest of the app is backend-agnostic. Aggregates are computed elsewhere in
Python over `all()`, so there is no backend-specific query logic here.
"""

import json
import os

import numpy as np

from embeddings import EMBED_DIM

PRODUCT_FIELDS = [
    "name", "category", "price", "supplier",
    "shipping_days", "margin_percent", "stock", "description",
]


def _row_to_product(row):
    return {
        "id": row[0],
        "name": row[1],
        "category": row[2],
        "price": float(row[3]),
        "supplier": row[4],
        "shipping_days": int(row[5]),
        "margin_percent": int(row[6]),
        "stock": int(row[7]),
        "description": row[8],
    }


# --------------------------------------------------------------------------- #
# SQLite backend (default / Hugging Face-friendly)
# --------------------------------------------------------------------------- #
class SqliteStore:
    backend = "sqlite"

    def __init__(self, path=None):
        import sqlite3

        if path is None:
            path = os.environ.get("SQLITE_PATH")
        if path is None:
            # Prefer HF persistent storage at /data when available.
            base = "/data" if os.path.isdir("/data") else "."
            path = os.path.join(base, "flipfinder.db")
        self._path = path
        self._sqlite3 = sqlite3
        self.init()

    def _conn(self):
        return self._sqlite3.connect(self._path)

    def init(self):
        with self._conn() as c:
            c.execute(
                """
                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    category TEXT,
                    price REAL,
                    supplier TEXT,
                    shipping_days INTEGER,
                    margin_percent INTEGER,
                    stock INTEGER,
                    description TEXT,
                    embedding TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def upsert(self, products):
        """products: dicts with all PRODUCT_FIELDS + 'embedding' (list[float])."""
        with self._conn() as c:
            for p in products:
                c.execute(
                    """
                    INSERT INTO products
                        (name, category, price, supplier, shipping_days,
                         margin_percent, stock, description, embedding)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(name) DO UPDATE SET
                        category=excluded.category, price=excluded.price,
                        supplier=excluded.supplier, shipping_days=excluded.shipping_days,
                        margin_percent=excluded.margin_percent, stock=excluded.stock,
                        description=excluded.description, embedding=excluded.embedding
                    """,
                    (
                        p["name"], p["category"], p["price"], p["supplier"],
                        p["shipping_days"], p["margin_percent"], p["stock"],
                        p["description"], json.dumps(p["embedding"]),
                    ),
                )

    def all(self):
        with self._conn() as c:
            rows = c.execute(
                """SELECT id, name, category, price, supplier, shipping_days,
                          margin_percent, stock, description
                   FROM products ORDER BY id"""
            ).fetchall()
        return [_row_to_product(r) for r in rows]

    def count(self):
        with self._conn() as c:
            return c.execute("SELECT COUNT(*) FROM products").fetchone()[0]

    def search(self, query_vec, k=5):
        with self._conn() as c:
            rows = c.execute(
                """SELECT id, name, category, price, supplier, shipping_days,
                          margin_percent, stock, description, embedding
                   FROM products"""
            ).fetchall()
        if not rows:
            return []
        q = np.asarray(query_vec, dtype=np.float32)
        mat = np.asarray([json.loads(r[9]) for r in rows], dtype=np.float32)
        scores = mat @ q  # embeddings are normalized -> dot product == cosine
        top = np.argsort(-scores)[:k]
        out = []
        for i in top:
            p = _row_to_product(rows[i][:9])
            p["score"] = float(scores[i])
            out.append(p)
        return out

    def clear(self):
        with self._conn() as c:
            n = c.execute("SELECT COUNT(*) FROM products").fetchone()[0]
            c.execute("DELETE FROM products")
        return n


# --------------------------------------------------------------------------- #
# Postgres + pgvector backend (used when DATABASE_URL is set)
# --------------------------------------------------------------------------- #
class PgVectorStore:
    backend = "pgvector"

    def __init__(self, url):
        import psycopg
        from pgvector.psycopg import register_vector

        self._psycopg = psycopg
        self._register_vector = register_vector
        # psycopg3 uses postgresql:// ; normalize a common alias.
        self._url = url.replace("postgres://", "postgresql://", 1)
        self.init()

    def _conn(self):
        conn = self._psycopg.connect(self._url, autocommit=True)
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        self._register_vector(conn)
        return conn

    def init(self):
        with self._conn() as c:
            c.execute(
                f"""
                CREATE TABLE IF NOT EXISTS products (
                    id SERIAL PRIMARY KEY,
                    name TEXT UNIQUE NOT NULL,
                    category TEXT,
                    price NUMERIC(10,2),
                    supplier TEXT,
                    shipping_days INTEGER,
                    margin_percent INTEGER,
                    stock INTEGER,
                    description TEXT,
                    embedding vector({EMBED_DIM}),
                    created_at TIMESTAMPTZ DEFAULT now()
                )
                """
            )

    def upsert(self, products):
        with self._conn() as c:
            for p in products:
                c.execute(
                    """
                    INSERT INTO products
                        (name, category, price, supplier, shipping_days,
                         margin_percent, stock, description, embedding)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (name) DO UPDATE SET
                        category=EXCLUDED.category, price=EXCLUDED.price,
                        supplier=EXCLUDED.supplier, shipping_days=EXCLUDED.shipping_days,
                        margin_percent=EXCLUDED.margin_percent, stock=EXCLUDED.stock,
                        description=EXCLUDED.description, embedding=EXCLUDED.embedding
                    """,
                    (
                        p["name"], p["category"], p["price"], p["supplier"],
                        p["shipping_days"], p["margin_percent"], p["stock"],
                        p["description"], np.asarray(p["embedding"], dtype=np.float32),
                    ),
                )

    def all(self):
        with self._conn() as c:
            rows = c.execute(
                """SELECT id, name, category, price, supplier, shipping_days,
                          margin_percent, stock, description
                   FROM products ORDER BY id"""
            ).fetchall()
        return [_row_to_product(r) for r in rows]

    def count(self):
        with self._conn() as c:
            return c.execute("SELECT COUNT(*) FROM products").fetchone()[0]

    def search(self, query_vec, k=5):
        vec = np.asarray(query_vec, dtype=np.float32)
        with self._conn() as c:
            rows = c.execute(
                """SELECT id, name, category, price, supplier, shipping_days,
                          margin_percent, stock, description,
                          1 - (embedding <=> %s) AS score
                   FROM products ORDER BY embedding <=> %s LIMIT %s""",
                (vec, vec, k),
            ).fetchall()
        out = []
        for r in rows:
            p = _row_to_product(r[:9])
            p["score"] = float(r[9])
            out.append(p)
        return out

    def clear(self):
        with self._conn() as c:
            n = c.execute("SELECT COUNT(*) FROM products").fetchone()[0]
            c.execute("DELETE FROM products")
        return n


# --------------------------------------------------------------------------- #
# Factory
# --------------------------------------------------------------------------- #
_store = None


def get_store():
    global _store
    if _store is None:
        url = os.environ.get("DATABASE_URL", "").strip()
        _store = PgVectorStore(url) if url else SqliteStore()
    return _store
