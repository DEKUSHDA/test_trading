from contextlib import nullcontext
import json
from types import SimpleNamespace

import pytest

import ai_strategy
from bot_state import State

def test_ai_check_is_per_position_state(tmp_path):
    state = State(tmp_path / "test.sqlite3")
    assert state.last_ai_check("BTCUSDT", False) == -1
    state.mark_ai_check("BTCUSDT", False, 123, "BUY")
    assert state.last_ai_check("BTCUSDT", False) == 123
    assert state.last_ai_check("BTCUSDT", True) == -1
    state.mark_ai_check("BTCUSDT", True, 123, "HOLD")
    assert state.last_ai_check("BTCUSDT", True) == 123


@pytest.mark.parametrize(("has_position", "action", "confidence", "expected"), [
    (False, "BUY", 0.649, "HOLD"),
    (False, "BUY", 0.65, "BUY"),
    (True, "SELL", 0.65, "SELL"),
    (True, "BUY", 0.90, "HOLD"),
    (False, "HOLD", 0.90, "HOLD"),
])
def test_gemini_signal_respects_confidence_and_position(
    monkeypatch, has_position, action, confidence, expected
):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "")
    candidate = "SELL" if has_position else "BUY"

    def generate_content(**kwargs):
        schema = kwargs["config"].response_schema
        assert schema["properties"]["action"]["enum"] == [candidate]
        return SimpleNamespace(text=json.dumps({
            "action": action, "confidence": confidence, "reason": "Testsignal",
        }))

    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    monkeypatch.setattr(ai_strategy.genai, "Client", lambda **kwargs: nullcontext(client))
    candles = [SimpleNamespace(close=10, high=12, low=8, volume=1.5)] * 200

    decision = ai_strategy.analyze_market("BTCUSDT", candles, has_position)

    assert decision["action"] == expected
    if action != candidate:
        assert decision["confidence"] == 0
        assert "Ungültige" in decision["reason"]
    else:
        assert decision["confidence"] == confidence
