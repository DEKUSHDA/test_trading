
"""Binance Spot Demo Trading Bot mit Gemini-KI.

Standard: Dry-Run ohne Orderausführung.
"""

import argparse
import json
import time
import uuid

from order_history import save_order
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

from ai_strategy import analyze_market
from binance_demo import BinanceDemo
from bot_state import State
from strategy.models import Candle
from strategy.rules import generate_signals
from telegram_alerts import send_alert


ROOT = Path(__file__).resolve().parent

SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT")

BUY_USDT = Decimal("15")
STOP_LOSS = Decimal("0.03")
TAKE_PROFIT = Decimal("0.06")

INTERVAL_SECONDS = 600
MIN_AI_CONFIDENCE = Decimal("0.80")
AI_CANDLE_COUNT = 200
AI_CANDLE_INTERVAL = "5m"  # Zwei Kerzen ergeben 10 Minuten
last_ai_analysis = {}


def fmt(value):
    return format(Decimal(str(value)), "f")


def to_candles(rows, symbol):
    return [
        Candle(
            symbol=symbol,
            timestamp=datetime.fromtimestamp(
                int(row[6]) / 1000,
                tz=timezone.utc
            ),
            open=float(row[1]),
            high=float(row[2]),
            low=float(row[3]),
            close=float(row[4]),
            volume=float(row[5]),
        )
        for row in rows
    ]


def aggregate_10m(rows, now_ms):
    """Nur vollständige, UTC-ausgerichtete 10-Minuten-Kerzen."""
    groups = {}
    for row in rows:
        start = int(row[0])
        if int(row[6]) < now_ms:
            groups.setdefault(start // 600000 * 600000, {})[start] = row
    result = []
    for start, group in sorted(groups.items()):
        if start not in group or start + 300000 not in group:
            continue
        a, b = group[start], group[start + 300000]
        if int(a[6]) != start + 299999 or int(b[6]) != start + 599999:
            continue
        result.append([
            start, a[1], str(max(Decimal(a[2]), Decimal(b[2]))),
            str(min(Decimal(a[3]), Decimal(b[3]))), b[4],
            str(Decimal(a[5]) + Decimal(b[5])), int(b[6]),
        ])
    return result


def summary(api):
    balances = api.balances()
    parts = []

    for asset in ("USDT", "BTC", "ETH", "SOL"):
        item = balances.get(asset)

        if item:
            parts.append(
                f'{asset}: frei {fmt(item["free"])} '
                f'| gesperrt {fmt(item["locked"])}'
            )

    return "\n".join(parts)


def execution_details(order, side, symbol):
    qty = Decimal(order.get("executedQty", "0"))
    quote = Decimal(order.get("cummulativeQuoteQty", "0"))

    if qty <= 0 or order.get("status") != "FILLED":
        raise RuntimeError(
            f'Order nicht vollständig ausgeführt: '
            f'{order.get("status")}'
        )

    base = symbol.removesuffix("USDT")

    fees_base = sum(
        (
            Decimal(fill["commission"])
            for fill in order.get("fills", [])
            if fill.get("commissionAsset") == base
        ),
        Decimal("0"),
    )

    net_qty = qty - fees_base if side == "BUY" else qty

    if net_qty <= 0:
        raise RuntimeError(
            "Ausgeführte Menge nach Gebühren ungültig"
        )

    return net_qty, quote, quote / qty


def notify_fill(api, side, symbol, order, qty, quote, price):
    icon = "🟢" if side == "BUY" else "🔴"

    msg = (
        f"{icon} {side} {symbol} (Binance Spot Demo)\n"
        f'Order-ID: {order.get("orderId")}\n'
        f"Menge: {fmt(qty)}\n"
        f"Durchschnittspreis: {fmt(price)} USDT\n"
        f"Orderwert: {fmt(quote)} USDT\n"
    )

    try:
        msg += "\nKontobestand nach Order:\n"
        msg += summary(api)

    except Exception:
        msg += "\nKontostand konnte nicht geladen werden."

    print(msg)

    try:
        send_alert(msg)
    except Exception as exc:
        print(f"Telegram-Fehler: {exc}")


def trade(api, state, symbol, side, execute):
    """Prüft und führt eine Binance-Demo-Order aus."""

    if state.pending():
        raise RuntimeError(
            "Ungeklärte Order vorhanden. "
            "Zuerst Binance-Orderstatus prüfen."
        )

    current = state.position(symbol)

    if side == "BUY":
        if current:
            print(f"{symbol}: Position existiert bereits.")
            return False

        api.validate_buy(symbol, BUY_USDT)

        available = Decimal(
            str(
                api.balances()
                .get("USDT", {})
                .get("free", "0")
            )
        )

        if available < BUY_USDT:
            print(f"{symbol}: Nicht genügend USDT.")
            return False

        print(
            f"{symbol}: BUY {BUY_USDT} USDT "
            f"| execute={execute}"
        )

        qty = None

    elif side == "SELL":
        if not current:
            print(f"{symbol}: Keine Bot-Position vorhanden.")
            return False

        owned = Decimal(str(current[0]))

        available = Decimal(
            str(
                api.balances()
                .get(symbol.removesuffix("USDT"), {})
                .get("free", "0")
            )
        )

        qty = api.sell_quantity(
            symbol,
            min(owned, available),
            api.ticker(symbol)
        )

        print(
            f"{symbol}: SELL {qty} "
            f"| execute={execute}"
        )

    else:
        raise ValueError(f"Unbekannte Aktion: {side}")

    if not execute:
        print(f"{symbol}: DRY-RUN – keine Order gesendet.")
        return False

    client_id = "stg" + uuid.uuid4().hex[:24]

    state.begin_order(client_id, symbol, side)

    try:
        order = api.place_market(
            symbol,
            side,
            client_id,
            quote_usdt=BUY_USDT if side == "BUY" else None,
            quantity=qty if side == "SELL" else None,
        )

    except Exception as exc:
        state.update_order(client_id, "UNKNOWN")

        raise RuntimeError(
            f"Orderstatus unklar: {client_id}. "
            "Binance prüfen, nicht erneut senden."
        ) from exc

    status = order.get("status", "UNKNOWN")

    state.update_order(
        client_id,
        status,
        json.dumps(order)
    )

    if status != "FILLED":
        raise RuntimeError(
            f"Order {client_id}: Status {status}. "
            "Vor weiteren Orders manuell prüfen."
        )

    net_qty, quote, price = execution_details(
        order,
        side,
        symbol
    )

    if side == "BUY":
        state.set_position(symbol, net_qty, price)

    else:
        remaining = (
            Decimal(str(current[0]))
            - Decimal(str(order["executedQty"]))
        )

        if remaining <= Decimal("0.000000000001"):
            state.clear_position(symbol)
        else:
            state.set_position(
                symbol,
                remaining,
                Decimal(str(current[1]))
            )

    notify_fill(
        api,
        side,
        symbol,
        order,
        net_qty,
        quote,
        price
    )

    return True


def check_risk(api, state, symbol, execute):
    """Stop-Loss und Take-Profit unabhängig von Gemini."""

    position = state.position(symbol)

    if not position:
        return False

    price = api.ticker(symbol)
    entry = Decimal(str(position[1]))

    if price <= entry * (1 - STOP_LOSS):
        print(f"{symbol}: STOP-LOSS bei {price}")
        trade(api, state, symbol, "SELL", execute)
        return True

    if price >= entry * (1 + TAKE_PROFIT):
        print(f"{symbol}: TAKE-PROFIT bei {price}")
        trade(api, state, symbol, "SELL", execute)
        return True

    return False


def cycle_ai(api, state, execute):
    """Gemini-KI analysiert und entscheidet über Orders."""

    if state.pending():
        print("STOP: Ungeklärte Binance-Orders.")
        return

    for symbol in SYMBOLS:
        if state.pending():
            print("STOP: Ungeklärte Order.")
            return

        try:
            print(f"\n===== KI-Analyse: {symbol} =====")

            # Sicherheitsregeln zuerst
            if check_risk(api, state, symbol, execute):
                continue

            position = state.position(symbol)

            # 403 Fünfminutenkerzen für 200 vollständige Zehnminutenkerzen.
            now_ms = api.server_time()
            raw_rows = api.klines(
                symbol, interval=AI_CANDLE_INTERVAL,
                limit=AI_CANDLE_COUNT * 2 + 3,
            )
            rows = aggregate_10m(raw_rows, now_ms)[-AI_CANDLE_COUNT:]
            if any(int(b[0]) - int(a[0]) != 600000
                   for a, b in zip(rows, rows[1:])):
                print(f"{symbol}: Lücken in historischen Kerzen.")
                continue
            if rows and int(rows[-1][6]) != now_ms // 600000 * 600000 - 1:
                print(f"{symbol}: Neueste 10-Minuten-Kerze fehlt.")
                continue

            if len(rows) < AI_CANDLE_COUNT:
                print(f"{symbol}: Zu wenige Kerzen: {len(rows)}/{AI_CANDLE_COUNT}")
                continue

            last_closed = int(rows[-1][6])
            analysis_key = (last_closed, bool(position))
            if last_ai_analysis.get(symbol) == analysis_key:
                print(f"{symbol}: 10-Minuten-Kerze bereits analysiert.")
                continue

            candles = to_candles(rows, symbol)

            decision = analyze_market(
                symbol=symbol,
                candles=candles,
                has_position=bool(position),
            )

            action = decision["action"]
            confidence = decision["confidence"]
            reason = decision["reason"]

            # Nur verwertbare KI-Antworten für diese Kerze merken.
            if confidence > 0:
                last_ai_analysis[symbol] = analysis_key
                state.mark_ai_check(symbol, bool(position), last_closed, action)

            print(
                f"{symbol}: KI={action} "
                f"| Konfidenz={confidence:.2f}"
            )
            print(f"Grund: {reason}")

            if action == "HOLD":
                print(f"{symbol}: Keine Order.")
                continue

            # KI-Konfidenz ist kein statistisch kalibrierter Gewinnindikator.
            # Niedrige Werte werden vorsichtshalber verworfen.
            if Decimal(str(confidence)) < MIN_AI_CONFIDENCE:
                print(f"{symbol}: Konfidenz unter {MIN_AI_CONFIDENCE}, keine Order.")
                continue

            if action == "SELL":
                if position:
                    trade(
                        api,
                        state,
                        symbol,
                        "SELL",
                        execute
                    )
                continue

            if action == "BUY":
                if position:
                    continue

                last_closed = int(rows[-1][6])
                last_bought = state.last_signal(symbol)

                if last_closed <= last_bought:
                    print(
                        f"{symbol}: BUY für diese "
                        "10-Minuten-Kerze bereits verarbeitet."
                    )
                    continue

                success = trade(
                    api,
                    state,
                    symbol,
                    "BUY",
                    execute
                )

                # Nur erfolgreiche Orders markieren
                if success:
                    state.mark_signal(symbol, last_closed)

        except Exception as exc:
            print(f"FEHLER {symbol}: {exc}")

            if state.pending():
                print(
                    "STOP: Ungeklärte Order. "
                    "Handel wird angehalten."
                )
                return


def cycle(api, state, execute):
    """Bisherige Strategie: fünf fallende Tages-Schlusskurse."""

    if state.pending():
        print("STOP: Ungeklärte Orders vorhanden.")
        return

    for symbol in SYMBOLS:
        if state.pending():
            return

        try:
            if check_risk(api, state, symbol, execute):
                continue

            if state.position(symbol):
                continue

            rows = api.closed_daily_candles(symbol)

            if len(rows) < 6:
                print(f"{symbol}: Zu wenige Tageskerzen.")
                continue

            last_closed = int(rows[-1][6])
            last_checked = state.last_signal(symbol)

            if last_checked < 0:
                state.mark_signal(symbol, last_closed)
                print(
                    f"{symbol}: Initialisiert. "
                    "Warte auf nächste Tageskerze."
                )
                continue

            if last_closed <= last_checked:
                continue

            candles = to_candles(rows, symbol)
            signals = generate_signals(candles)

            new_signal = bool(
                signals
                and signals[-1].timestamp
                == candles[-1].timestamp
            )

            state.mark_signal(symbol, last_closed)

            if new_signal:
                print(f"{symbol}: Neues BUY-Signal.")

                trade(
                    api,
                    state,
                    symbol,
                    "BUY",
                    execute
                )
            else:
                print(f"{symbol}: Kein BUY-Signal.")

        except Exception as exc:
            print(f"FEHLER {symbol}: {exc}")

            if state.pending():
                print("STOP: Ungeklärte Order.")
                return


def main():
    parser = argparse.ArgumentParser(
        description="Binance Spot Demo Trading Bot mit Gemini"
    )

    parser.add_argument(
        "command",
        choices=["once", "run", "balance", "pending", "inspect-orders"]
    )

    parser.add_argument(
        "--ai",
        action="store_true",
        help="Gemini-KI für Handelsentscheidungen"
    )

    parser.add_argument(
        "--execute-demo",
        action="store_true",
        help="Binance Spot Demo Orders erlauben"
    )

    args = parser.parse_args()

    load_dotenv(ROOT / ".env")

    state = State(
        ROOT / "bot_data" / "state.sqlite3"
    )

    if args.command == "pending":
        print("Ungeklärte Orders:", state.pending())
        return

    api = BinanceDemo()

    if args.command == "inspect-orders":
        # Read-only: nichts automatisch als FILLED markieren.
        unresolved = state.unresolved_orders()
        if not unresolved:
            print("Keine ungeklärten Orders in SQLite.")
        for client_id, symbol, side, local_status in unresolved:
            try:
                remote = api.order_by_client_id(symbol, client_id)
                print(f"{symbol} {side}: lokal={local_status}, "
                      f"Binance={remote.get('status')}, "
                      f"executedQty={remote.get('executedQty')}, "
                      f"client_id={client_id}")
            except Exception as exc:
                print(f"{symbol} {client_id}: Abfrage fehlgeschlagen: {exc}")
        print("Nur Diagnose: Positionen und Orders vor manueller Freigabe abgleichen.")
        return

    if args.command == "balance":
        msg = (
            "📊 Binance Spot Demo Kontostand\n"
            + summary(api)
        )

        print(msg)

        try:
            send_alert(msg)
        except Exception as exc:
            print(f"Telegram-Fehler: {exc}")

        return

    print("\n===================================")
    print("BINANCE SPOT DEMO TRADING BOT")
    print("===================================")

    print(
        "Strategie:",
        "GEMINI KI" if args.ai else "5-TAGE-STRATEGIE"
    )

    print(
        "Modus:",
        "DEMO-ORDERS AKTIV"
        if args.execute_demo
        else "DRY-RUN"
    )

    print(f"Intervall: {INTERVAL_SECONDS} Sekunden")

    selected_cycle = cycle_ai if args.ai else cycle

    if args.command == "once":
        selected_cycle(
            api,
            state,
            args.execute_demo
        )

    else:
        print("Bot gestartet. Abbruch mit Strg+C.")

        try:
            while True:
                selected_cycle(
                    api,
                    state,
                    args.execute_demo
                )

                time.sleep(INTERVAL_SECONDS)

        except KeyboardInterrupt:
            print("\nBot beendet.")


if __name__ == "__main__":
    main()