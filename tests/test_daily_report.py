import json
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import daily_report
from bot_state import State


def store_fill(state, side, at, quantity, quote, fee, asset, symbol="ETHUSDT"):
    client_id = f"{symbol}-{at}"
    state.begin_order(client_id, symbol, side)
    state.update_order(client_id, "FILLED", json.dumps({
        "transactTime": int(datetime.fromisoformat(at).timestamp()) * 1000,
        "executedQty": quantity,
        "cummulativeQuoteQty": quote,
        "fills": [{"commission": fee, "commissionAsset": asset}],
    }))


def test_daily_report_allocates_buy_cost_and_fees_to_the_sell_day(tmp_path):
    state = State(tmp_path / "state.sqlite3")
    store_fill(state, "BUY", "2026-03-28T22:00:00+00:00", "2", "100", "0.1", "ETH")
    store_fill(state, "SELL", "2026-03-28T23:30:00+00:00", "0.95", "48", "1", "USDT")
    store_fill(state, "SELL", "2026-03-29T22:00:00+00:00", "0.95", "60", "1", "USDT")

    report = daily_report.report_for_day(state, date(2026, 3, 29), ZoneInfo("Europe/Berlin"))

    assert "Realisiertes Ergebnis nach Gebühren: -3.00 USDT" in report
    assert "Ausgewertete Verkäufe: 1" in report


def test_report_does_not_pass_off_unvalued_fees_as_a_net_result(tmp_path):
    state = State(tmp_path / "state.sqlite3")
    store_fill(state, "BUY", "2026-12-20T12:00:00+00:00", "1", "100", "0.1", "BNB")
    store_fill(state, "SELL", "2026-12-21T12:00:00+00:00", "1", "120", "0", "USDT")
    store_fill(state, "SELL", "2026-12-21T12:00:00+00:00", "1", "80", "0", "USDT", "SOLUSDT")

    report = daily_report.report_for_day(state, date(2026, 12, 21), ZoneInfo("Europe/Berlin"))

    assert "Tagesergebnis nach Gebühren: nicht berechenbar." in report
    assert "ETHUSDT: Gebühren in BNB nicht in USDT bewertet" in report
    assert "SOLUSDT: Einstandsdaten fehlen" in report


def test_telegram_waits_for_berlin_cutoff_and_records_only_success(tmp_path, monkeypatch):
    path = tmp_path / "state.sqlite3"
    state = State(path)
    attempts = []

    def send(message):
        attempts.append(message)
        return len(attempts) >= 2

    monkeypatch.setattr(daily_report, "send_alert", send)
    early = datetime(2026, 12, 21, 23, 4, tzinfo=timezone.utc)
    due = datetime(2026, 12, 21, 23, 5, tzinfo=timezone.utc)

    daily_report.send_due_daily_report(state, early)
    assert attempts == []

    daily_report.send_due_daily_report(state, due)
    assert not state.daily_report_sent(date(2026, 12, 21))
    daily_report.send_due_daily_report(state, due)
    daily_report.send_due_daily_report(State(path), due)

    assert len(attempts) == 2
    assert "Tagesbericht – 21.12.2026" in attempts[1]
    assert "Ausgewertete Verkäufe: 0" in attempts[1]
