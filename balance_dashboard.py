
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from binance_demo import BalanceValuationError, BinanceDemo

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

DB = ROOT / "balance_history.db"


def connect():
    con = sqlite3.connect(DB)
    con.execute("""
        CREATE TABLE IF NOT EXISTS balance_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            balance_usdt REAL NOT NULL
        )
    """)
    con.commit()
    return con


def get_total_balance(api):
    try:
        return float(api.balance_value_usdt(api.balances()))
    except BalanceValuationError as exc:
        st.warning(str(exc))
        return None


st.title("Trading Bot Dashboard")
st.caption("Binance Spot Demo | Kontoverlauf")

connect().close()


@st.fragment(run_every="60s")
def dashboard():
    try:
        api = BinanceDemo()
        balance = get_total_balance(api)

        if balance is not None:
            with connect() as con:
                con.execute(
                    """
                    INSERT INTO balance_history
                    (timestamp, balance_usdt)
                    VALUES (?, ?)
                    """,
                    (
                        datetime.now(timezone.utc).isoformat(),
                        balance
                    )
                )
                con.commit()

    except Exception as exc:
        st.error(f"Binance-Abfrage fehlgeschlagen: {exc}")

    with connect() as con:
        df = pd.read_sql_query(
            """
            SELECT timestamp, balance_usdt
            FROM balance_history
            ORDER BY id
            """,
            con
        )

    if df.empty:
        st.info("Noch keine Kontostände gespeichert.")
        return

    df["timestamp"] = pd.to_datetime(
        df["timestamp"], utc=True
    )

    first = df["balance_usdt"].iloc[0]
    latest = df["balance_usdt"].iloc[-1]
    change = latest - first

    st.metric(
        "Gesamtkontostand",
        f"{latest:,.2f} USDT",
        f"{change:+,.2f} USDT"
    )

    st.line_chart(
        df.set_index("timestamp")["balance_usdt"],
        y_label="Kontostand (USDT)"
    )

    st.subheader("Gespeicherte Kontostände")
    st.dataframe(df.tail(20), hide_index=True)


dashboard()
