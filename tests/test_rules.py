from datetime import datetime, timedelta
from pathlib import Path

import pytest

from strategy.loader import load_candles_from_json
from strategy.models import ACTION_BUY, Candle
from strategy.rules import count_falling_days, generate_signals

DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "sample_candles.json"


def build_candles(closes):
    base = datetime(2026, 10, 1, 22, 0, 0)
    candles = []
    for index, close in enumerate(closes):
        candles.append(
            Candle(
                symbol="TEST",
                timestamp=base + timedelta(days=index),
                open=float(close),
                high=float(close) + 1.0,
                low=float(close) - 1.0,
                close=float(close),
                volume=1000,
            )
        )
    return candles


def test_buy_signal_after_five_falling_days():
    candles = build_candles([110, 109, 108, 107, 106, 105])
    signals = generate_signals(candles)

    assert len(signals) == 1
    assert signals[0].action == ACTION_BUY
    assert signals[0].symbol == "TEST"
    assert signals[0].timestamp == candles[5].timestamp


def test_no_signal_when_fewer_than_five_falling_days():
    candles = build_candles([110, 109, 108, 107, 106, 107])
    signals = generate_signals(candles)

    assert signals == []


def test_no_duplicate_signal_while_streak_continues():
    candles = build_candles([110, 109, 108, 107, 106, 105, 104, 103])
    signals = generate_signals(candles)

    assert len(signals) == 1


def test_streak_resets_after_rising_close():
    candles = build_candles([110, 109, 108, 120, 119, 118, 117, 116, 115])
    signals = generate_signals(candles)

    assert len(signals) == 1
    assert signals[0].timestamp == candles[8].timestamp


def test_count_falling_days_on_flat_prices():
    candles = build_candles([100, 100, 100, 100])

    assert count_falling_days(candles, 3) == 0


def test_empty_input_returns_no_signals():
    assert generate_signals([]) == []


def test_invalid_parameter_raises():
    with pytest.raises(ValueError):
        generate_signals(build_candles([100, 99]), falling_days=0)


def test_sample_file_contains_thirty_candles():
    candles = load_candles_from_json(DATA_FILE)

    assert len(candles) == 30


def test_sample_file_produces_expected_signals():
    candles = load_candles_from_json(DATA_FILE)
    signals = generate_signals(candles)

    assert len(signals) == 2
    assert all(signal.action == ACTION_BUY for signal in signals)
    assert signals[0].timestamp == candles[10].timestamp
    assert signals[1].timestamp == candles[26].timestamp
