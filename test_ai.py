
from pathlib import Path
from dotenv import load_dotenv

from binance_demo import BinanceDemo
from auto_trader import to_candles
from ai_strategy import analyze_market

load_dotenv(Path(__file__).resolve().parent / ".env")

print("=== KI-Trading-Bot-Test gestartet ===", flush=True)

api = BinanceDemo()

for symbol in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
    print(f"\nPrüfe {symbol} ...", flush=True)

    try:
        print("Lade Binance-Marktdaten ...", flush=True)
        rows = api.closed_daily_candles(symbol)
        candles = to_candles(rows, symbol)

        print(f"{len(candles)} Kerzen geladen.", flush=True)
        print("Sende Daten an Gemini ...", flush=True)

        decision = analyze_market(symbol, candles)

        print("KI-Entscheidung:", decision["action"], flush=True)
        print("Konfidenz:", decision["confidence"], flush=True)
        print("Begründung:", decision["reason"], flush=True)

    except Exception as exc:
        print(f"FEHLER bei {symbol}: {exc}", flush=True)

print("\n=== Test beendet ===", flush=True)
