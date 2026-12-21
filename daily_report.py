import json
import sqlite3
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from telegram_alerts import send_alert


def report_for_day(state, day, timezone):
    start = int(datetime.combine(day, time.min, timezone).timestamp()) * 1000
    end = int(datetime.combine(day + timedelta(days=1), time.min, timezone).timestamp()) * 1000
    positions = {}
    total = Decimal("0")
    counted = 0
    excluded = set()

    for symbol, side, raw in state.filled_orders():
        order = json.loads(raw)
        timestamp = int(order["transactTime"])
        if timestamp >= end:
            continue

        quantity = Decimal(order["executedQty"])
        quote = Decimal(order["cummulativeQuoteQty"])
        fills = order["fills"]
        if not symbol.endswith("USDT") or quantity <= 0 or quote <= 0 or not fills:
            raise ValueError(f"{symbol}: unvollständige Ausführungsdaten.")

        base = symbol.removesuffix("USDT")
        base_fee = Decimal("0")
        quote_fee = Decimal("0")
        other_fees = set()
        for fill in fills:
            fee = Decimal(fill["commission"])
            asset = fill["commissionAsset"]
            if asset == base:
                base_fee += fee
            elif asset == "USDT":
                quote_fee += fee
            elif fee:
                other_fees.add(asset)

        held, cost, buy_fees = positions.get(symbol, (Decimal("0"), Decimal("0"), set()))
        if side == "BUY":
            net = quantity - base_fee
            if net <= 0:
                raise ValueError(f"{symbol}: ungültige Nettokaufmenge.")
            positions[symbol] = (held + net, cost + quote + quote_fee, buy_fees | other_fees)
            continue
        if side != "SELL":
            raise ValueError(f"{symbol}: unbekannte Orderrichtung.")

        removed = quantity + base_fee
        if removed > held:
            positions.pop(symbol, None)
            if timestamp >= start:
                excluded.add(f"{symbol}: Einstandsdaten fehlen")
            continue

        allocated_cost = cost * removed / held
        if removed == held:
            positions.pop(symbol, None)
        else:
            positions[symbol] = (held - removed, cost - allocated_cost, buy_fees)

        if timestamp >= start:
            fees = buy_fees | other_fees
            if fees:
                currencies = ", ".join(sorted(fees))
                excluded.add(f"{symbol}: Gebühren in {currencies} nicht in USDT bewertet")
            else:
                total += quote - quote_fee - allocated_cost
                counted += 1

    lines = [f"📊 Tagesbericht – {day:%d.%m.%Y} (Europe/Berlin)"]
    if excluded:
        if counted:
            lines.append(f"Teilergebnis nach Gebühren: {total:+.2f} USDT ({counted} Verkäufe)")
        else:
            lines.append("Tagesergebnis nach Gebühren: nicht berechenbar.")
        lines.extend(sorted(excluded))
    else:
        lines.append(f"Realisiertes Ergebnis nach Gebühren: {total:+.2f} USDT")
        lines.append(f"Ausgewertete Verkäufe: {counted}")

    return "\n".join(lines)


def send_due_daily_report(state, now):
    timezone = ZoneInfo("Europe/Berlin")
    local_now = now.astimezone(timezone)
    if local_now.time() < time(0, 5):
        return

    day = local_now.date() - timedelta(days=1)
    try:
        if state.daily_report_sent(day):
            return
        try:
            message = report_for_day(state, day, timezone)
        except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
            print(f"Tagesbericht {day}: Ausführungsdaten nicht auswertbar ({exc}).")
            message = f"📊 Tagesbericht – {day:%d.%m.%Y}\nNicht berechenbar: Ausführungsdaten fehlerhaft."
        if send_alert(message):
            state.mark_daily_report_sent(day)
    except sqlite3.Error as exc:
        print(f"Tagesbericht {day}: Datenbankfehler ({exc}).")
