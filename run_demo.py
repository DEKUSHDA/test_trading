from pathlib import Path

from strategy.loader import load_candles_from_json
from strategy.rules import generate_signals

DATA_FILE = Path(__file__).resolve().parent / "data" / "sample_candles.json"


def main() -> None:
    candles = load_candles_from_json(DATA_FILE)
    signals = generate_signals(candles)
    print(f"candles: {len(candles)}")
    print(f"signals: {len(signals)}")
    for signal in signals:
        print(f"{signal.timestamp.date()} {signal.symbol} {signal.action} ({signal.reason})")


if __name__ == "__main__":
    main()
