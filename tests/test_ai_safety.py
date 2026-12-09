from bot_state import State

def test_ai_check_is_per_position_state(tmp_path):
    state = State(tmp_path / "test.sqlite3")
    assert state.last_ai_check("BTCUSDT", False) == -1
    state.mark_ai_check("BTCUSDT", False, 123, "BUY")
    assert state.last_ai_check("BTCUSDT", False) == 123
    assert state.last_ai_check("BTCUSDT", True) == -1
    state.mark_ai_check("BTCUSDT", True, 123, "HOLD")
    assert state.last_ai_check("BTCUSDT", True) == 123
