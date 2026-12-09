
import os
import time
import hmac
import hashlib
from urllib.parse import urlencode

import requests
from dotenv import load_dotenv

load_dotenv()

BINANCE_URL = "https://demo-api.binance.com"
TELEGRAM_URL = "https://api.telegram.org"


def test_binance():
    print("1. Binance Demo wird getestet ...")

    api_key = os.getenv("BINANCE_DEMO_API_KEY")
    secret = os.getenv("BINANCE_DEMO_SECRET")

    if not api_key or not secret:
        raise ValueError("Binance API-Key oder Secret fehlt!")

    # Serverzeit abrufen, um Zeitabweichungen zu vermeiden
    time_response = requests.get(
        f"{BINANCE_URL}/api/v3/time",
        timeout=10
    )
    time_response.raise_for_status()

    server_time = time_response.json()["serverTime"]

    params = {
        "timestamp": server_time,
        "recvWindow": 5000,
    }

    query = urlencode(params)

    signature = hmac.new(
        secret.encode("utf-8"),
        query.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()

    params["signature"] = signature

    response = requests.get(
        f"{BINANCE_URL}/api/v3/account",
        headers={"X-MBX-APIKEY": api_key},
        params=params,
        timeout=15,
    )

    response.raise_for_status()
    account = response.json()

    balances = [
        balance
        for balance in account.get("balances", [])
        if float(balance["free"]) > 0
        or float(balance["locked"]) > 0
    ]

    print("✅ Binance Demo API funktioniert!")
    print(f"Assets mit Bestand: {len(balances)}")
    print("\n=== BINANCE DEMO KONTO ===")

    for balance in balances:
        print(
            f"{balance['asset']}: "
            f"Verfügbar = {balance['free']}, "
            f"Gesperrt = {balance['locked']}"
        )


    return (
        "✅ Binance Demo API: Verbunden\n"
        f"Assets mit Bestand: {len(balances)}"
    )


def test_telegram(message):
    print("2. Telegram wird getestet ...")

    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not token or not chat_id:
        raise ValueError(
            "Telegram Bot Token oder Chat-ID fehlt!"
        )

    response = requests.post(
        f"{TELEGRAM_URL}/bot{token}/sendMessage",
        json={
            "chat_id": chat_id,
            "text": message,
        },
        timeout=15,
    )

    response.raise_for_status()

    if not response.json().get("ok"):
        raise RuntimeError("Telegram meldet einen Fehler")

    print("✅ Telegram-Nachricht gesendet!")


def main():
    print("=== Trading Bot Schnittstellentest ===")

    try:
        binance_result = test_binance()
    except Exception as error:
        print(f"❌ Binance-Test fehlgeschlagen: {error}")
        binance_result = (
            "❌ Binance Demo API: Verbindung fehlgeschlagen"
        )

    message = (
        "🤖 TRADING BOT – SCHNITTSTELLENTEST\n\n"
        f"{binance_result}\n\n"
        "📊 Strategie: 5 fallende Schlusskurse\n"
        "🧪 Testmodus: Keine Orders ausgeführt\n\n"
        "Schnittstellentest abgeschlossen."
    )

    try:
        test_telegram(message)
    except Exception as error:
        print(f"❌ Telegram-Test fehlgeschlagen: {error}")

    print("=== Test beendet ===")


if __name__ == "__main__":
    main()
