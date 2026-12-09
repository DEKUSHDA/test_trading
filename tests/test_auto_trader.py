from decimal import Decimal
from datetime import datetime, timezone

from auto_trader import execution_details, to_candles
from binance_demo import BinanceDemo, BinanceError
from bot_state import State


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
