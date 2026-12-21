"""Durable state; pending orders block new trading until reconciliation."""
import sqlite3
from pathlib import Path


class State:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('CREATE TABLE IF NOT EXISTS positions (symbol TEXT PRIMARY KEY, qty TEXT NOT NULL, entry TEXT NOT NULL)')
        self.db.execute('CREATE TABLE IF NOT EXISTS processed (symbol TEXT PRIMARY KEY, candle_time INTEGER NOT NULL)')
        self.db.execute('CREATE TABLE IF NOT EXISTS ai_checks (symbol TEXT NOT NULL, has_position INTEGER NOT NULL, candle_time INTEGER NOT NULL, action TEXT NOT NULL, PRIMARY KEY(symbol, has_position))')
        self.db.execute('CREATE TABLE IF NOT EXISTS orders (client_id TEXT PRIMARY KEY, symbol TEXT NOT NULL, side TEXT NOT NULL, status TEXT NOT NULL, response TEXT)')
        self.db.execute('CREATE TABLE IF NOT EXISTS daily_reports (day TEXT PRIMARY KEY)')
        self.db.commit()

    def position(self, symbol):
        return self.db.execute('SELECT qty,entry FROM positions WHERE symbol=?', (symbol,)).fetchone()

    def last_signal(self, symbol):
        row = self.db.execute('SELECT candle_time FROM processed WHERE symbol=?', (symbol,)).fetchone()
        return row[0] if row else -1

    def mark_signal(self, symbol, timestamp):
        self.db.execute('INSERT INTO processed VALUES (?,?) ON CONFLICT(symbol) DO UPDATE SET candle_time=excluded.candle_time', (symbol, timestamp))
        self.db.commit()

    def pending(self):
        return self.db.execute("SELECT client_id,symbol,side FROM orders WHERE status NOT IN ('FILLED','CANCELED','REJECTED','EXPIRED')").fetchall()

    def begin_order(self, client_id, symbol, side):
        self.db.execute('INSERT INTO orders(client_id,symbol,side,status) VALUES (?,?,?,?)', (client_id, symbol, side, 'PENDING'))
        self.db.commit()

    def update_order(self, client_id, status, response=''):
        self.db.execute('UPDATE orders SET status=?,response=? WHERE client_id=?', (status, response, client_id))
        self.db.commit()

    def set_position(self, symbol, qty, entry):
        self.db.execute('INSERT INTO positions VALUES (?,?,?) ON CONFLICT(symbol) DO UPDATE SET qty=excluded.qty,entry=excluded.entry', (symbol, str(qty), str(entry)))
        self.db.commit()

    def clear_position(self, symbol):
        self.db.execute('DELETE FROM positions WHERE symbol=?', (symbol,))
        self.db.commit()

    def last_ai_check(self, symbol, has_position):
        row = self.db.execute(
            'SELECT candle_time FROM ai_checks WHERE symbol=? AND has_position=?',
            (symbol, int(has_position)),
        ).fetchone()
        return row[0] if row else -1

    def mark_ai_check(self, symbol, has_position, candle_time, action):
        self.db.execute(
            'INSERT INTO ai_checks(symbol,has_position,candle_time,action) VALUES (?,?,?,?) '
            'ON CONFLICT(symbol,has_position) DO UPDATE SET candle_time=excluded.candle_time, action=excluded.action',
            (symbol, int(has_position), candle_time, action),
        )
        self.db.commit()

    def unresolved_orders(self):
        return self.db.execute(
            "SELECT client_id,symbol,side,status FROM orders WHERE status NOT IN ('FILLED','CANCELED','REJECTED','EXPIRED')"
        ).fetchall()

    def filled_orders(self):
        return self.db.execute(
            "SELECT symbol, side, response FROM orders WHERE status = 'FILLED' ORDER BY rowid"
        )

    def daily_report_sent(self, day):
        return self.db.execute(
            'SELECT 1 FROM daily_reports WHERE day = ?', (day.isoformat(),)
        ).fetchone() is not None

    def mark_daily_report_sent(self, day):
        with self.db:
            self.db.execute('INSERT INTO daily_reports VALUES (?)', (day.isoformat(),))
