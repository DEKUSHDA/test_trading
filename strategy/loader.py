import csv
import json
from datetime import datetime
from pathlib import Path
from typing import List

from .models import Candle


def _to_candle(row: dict) -> Candle:
    return Candle(
        symbol=row["symbol"],
        timestamp=datetime.fromisoformat(row["timestamp"]),
        open=float(row["open"]),
        high=float(row["high"]),
        low=float(row["low"]),
        close=float(row["close"]),
        volume=int(row["volume"]),
    )


def load_candles_from_json(path: Path) -> List[Candle]:
    with open(path, encoding="utf-8") as handle:
        rows = json.load(handle)
    return [_to_candle(row) for row in rows]


def load_candles_from_csv(path: Path) -> List[Candle]:
    with open(path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    return [_to_candle(row) for row in rows]
