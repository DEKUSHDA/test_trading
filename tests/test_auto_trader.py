from decimal import Decimal
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

import auto_trader
from auto_trader import execution_details, to_candles
from binance_demo import BinanceDemo, BinanceError
from bot_state import State


def test_summary_values_all_balances_but_only_shows_free_bot_assets():
    client = object.__new__(BinanceDemo)
    client.balances = lambda: {
        "USDT": {"free": Decimal("100"), "locked": Decimal("5")},
        "BTC": {"free": Decimal("0.001"), "locked": Decimal("0.001")},
        "BNB": {"free": Decimal("0.25"), "locked": Decimal("0")},
        "ETH": {"free": Decimal("0"), "locked": Decimal("0")},
    }
    prices = {"BTCUSDT": Decimal("50000"), "BNBUSDT": Decimal("50.04")}
    client.ticker = prices.__getitem__

    assert auto_trader.summary(client).splitlines() == [
        "USDT: 100",
        "BTC: 0.001",
        "ETH: 0",
        "Gesamtkontostand: ca. 217.51 USDT",
    ]


def test_summary_keeps_free_balances_if_total_cannot_be_valued():
    client = object.__new__(BinanceDemo)
    client.balances = lambda: {
        "USDT": {"free": Decimal("100"), "locked": Decimal("0")},
        "BTC": {"free": Decimal("0.001"), "locked": Decimal("0")},
    }

    def missing_price(symbol):
        raise BinanceError("Kurs nicht verfügbar.")

    client.ticker = missing_price

    assert auto_trader.summary(client).splitlines() == [
        "USDT: 100",
        "BTC: 0.001",
        "Gesamtkontostand: nicht verfügbar (BTC konnte nicht in USDT bewertet werden.)",
    ]


def test_filled_buy_fee_in_base():
    order = {'status': 'FILLED', 'executedQty': '0.01', 'cummulativeQuoteQty': '100',
             'fills': [{'commissionAsset': 'BTC', 'commission': '0.00001'}]}
    qty, quote, price = execution_details(order, 'BUY', 'BTCUSDT')
    assert qty == Decimal('0.00999')
    assert quote == Decimal('100')
    assert price == Decimal('10000')


def test_market_sell_quantity_rounds_down():
    client = object.__new__(BinanceDemo)
    client.rules = lambda symbol: {'MARKET_LOT_SIZE': {'stepSize': '0.001', 'minQty': '0.001', 'maxQty': '100'},
                                   'NOTIONAL': {'minNotional': '5'}}
    assert client.sell_quantity('SOLUSDT', Decimal('0.1239'), Decimal('100')) == Decimal('0.123')


def test_state_prevents_duplicate_signals(tmp_path):
    state = State(tmp_path / 'state.sqlite3')
    assert state.last_signal('BTCUSDT') == -1
    state.mark_signal('BTCUSDT', 12345)
    assert state.last_signal('BTCUSDT') == 12345
    state.mark_signal('BTCUSDT', 12345)
    assert state.last_signal('BTCUSDT') == 12345


def test_pending_blocks_until_terminal(tmp_path):
    state = State(tmp_path / 'state.sqlite3')
    state.begin_order('id1', 'BTCUSDT', 'BUY')
    assert state.pending()
    state.update_order('id1', 'NEW')
    assert state.pending()
    state.update_order('id1', 'FILLED')
    assert not state.pending()


def test_converts_closed_candles():
    row = [1764547200000, '10', '12', '9', '11', '100', 1764633599999]
    result = to_candles([row], 'BTCUSDT')
    assert len(result) == 1
    assert result[0].close == 11
    assert result[0].timestamp.tzinfo == timezone.utc


@pytest.mark.parametrize("offset_ms", [0, 300_000])
def test_loads_only_complete_aligned_ten_minute_candles(monkeypatch, offset_ms):
    end = 120_000_000
    monkeypatch.setattr(auto_trader.time, "time", lambda: (end + offset_ms) / 1000)

    def klines(symbol, *, interval, limit):
        assert interval == "5m"
        latest_open = end + offset_ms
        rows = []
        for start in range(latest_open, latest_open - limit * 300_000, -300_000):
            ohlcv = (
                ["10", "12", "8", "11", "1.25"] if start % 600_000 == 0
                else ["11", "14", "9", "13", "2.5"]
            )
            rows.append([start, *ohlcv, start + 299_999])
        return rows

    api = SimpleNamespace(klines=klines)
    candles = auto_trader.load_ai_candles(api, "BTCUSDT")
    assert len(candles) == 200
    assert int(round(candles[0].timestamp.timestamp() * 1000)) == 599_999
    latest = candles[-1]
    assert latest.timestamp == datetime.fromtimestamp((end - 1) / 1000, tz=timezone.utc)
    assert (latest.open, latest.high, latest.low, latest.close, latest.volume) == (
        10, 14, 8, 13, 3.75
    )

    api.klines = lambda symbol, **kwargs: [
        row for row in klines(symbol, **kwargs) if row[0] != end - 300_000
    ]
    with pytest.raises(ValueError, match="Unvollständige Zehnminutenkerze"):
        auto_trader.load_ai_candles(api, "BTCUSDT")


def test_cycle_passes_signal_at_confidence_boundary(monkeypatch, tmp_path):
    state = State(tmp_path / "state.sqlite3")
    monkeypatch.setattr(auto_trader, "SYMBOLS", ("BTCUSDT",))
    monkeypatch.setattr(auto_trader, "last_ai_analysis", {})
    monkeypatch.setattr(auto_trader, "load_ai_candles", lambda api, symbol: [
        SimpleNamespace(timestamp=datetime.fromtimestamp(599.999, tz=timezone.utc))
    ])
    monkeypatch.setattr(auto_trader, "analyze_market", lambda **kwargs: {
        "action": "BUY", "confidence": 0.65, "reason": "Signal"
    })
    trades = []
    monkeypatch.setattr(auto_trader, "trade", lambda *args: trades.append(args) or True)

    api = object()
    auto_trader.cycle_ai(api, state, False)

    assert trades == [(api, state, "BTCUSDT", "BUY", False)]
    assert state.last_signal("BTCUSDT") == 599_999
