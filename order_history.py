import sqlite3
from pathlib import Path
from datetime import datetime, timezone

DB_PATH = Path(__file__).resolve().parent / "order_history.db"


def init_database():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                order_id INTEGER UNIQUE NOT NULL,
                symbol TEXT NOT NULL,
                side TEXT NOT NULL,
                quantity REAL NOT NULL,
                price REAL NOT NULL,
                total_usdt REAL NOT NULL,
                source TEXT NOT NULL
            )
        """)


def save_order(order_id, symbol, side, quantity, price, source="GEMINI"):
    init_database()

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            INSERT OR IGNORE INTO orders (
                timestamp, order_id, symbol, side,
                quantity, price, total_usdt, source
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            datetime.now(timezone.utc).isoformat(),
            int(order_id),
            symbol,
            side,
            float(quantity),
            float(price),
            float(quantity) * float(price),
            source
        ))

    print(f"Order gespeichert: {side} {symbol}")