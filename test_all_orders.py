
"""BUY/SELL-Integrationstest für Binance Spot Demo.

Sendet nur mit --execute-demo Orders.
Verwendet keine KI-Signale.
"""

import argparse
import time
import uuid
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

from binance_demo import BinanceDemo

ROOT = Path(__file__).resolve().parent

SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT")
BUY_USDT = Decimal("15")


def show_balance(api):
    balances = api.balances()

    print("\n===== BINANCE DEMO KONTO =====")

    for asset in ("USDT", "BTC", "ETH", "SOL"):
        item = balances.get(asset)

        if item:
            print(
                f"{asset}: "
                f"frei={item['free']} "
                f"gesperrt={item['locked']}"
            )


def send_order(api, symbol, side, **kwargs):
    client_id = "tst" + uuid.uuid4().hex[:24]

    print(f"\n{symbol}: Sende {side}-Order ...")

    try:
        order = api.place_market(
            symbol,
            side,
            client_id,
            **kwargs
        )

    except Exception as exc:
        print(f"FEHLER: {exc}")
        print(
            f"Orderstatus möglicherweise unklar. "
            f"Client-ID: {client_id}"
        )
        raise

    print(f"Order-ID: {order.get('orderId')}")
    print(f"Status: {order.get('status')}")
    print(f"Menge: {order.get('executedQty')}")
    print(f"Orderwert: {order.get('cummulativeQuoteQty')} USDT")

    if order.get("status") != "FILLED":
        raise RuntimeError(
            f"Order nicht vollständig ausgeführt: "
            f"{order.get('status')}. "
            f"Client-ID: {client_id}"
        )

    return order


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--execute-demo",
        action="store_true",
        help="Demo-Orders tatsächlich senden"
    )

    args = parser.parse_args()

    load_dotenv(ROOT / ".env")

    api = BinanceDemo()

    print("====================================")
    print("BINANCE SPOT DEMO ORDER-TEST")
    print("====================================")

    show_balance(api)

    if not args.execute_demo:
        print(
            "\nDRY-RUN: Keine Orders gesendet.\n"
            "Für den echten Demo-Test:\n"
            "python test_all_orders.py --execute-demo"
        )
        return

    print("\nDemo-Orderausführung aktiviert.")

    for symbol in SYMBOLS:
        print(f"\n========== {symbol} ==========")

        try:
            api.validate_buy(symbol, BUY_USDT)

            base_asset = symbol.removesuffix("USDT")

            before = api.balances()
            before_qty = before.get(
                base_asset, {}
            ).get("free", Decimal("0"))

            # BUY
            buy_order = send_order(
                api,
                symbol,
                "BUY",
                quote_usdt=BUY_USDT
            )

            # Gebühren in Basiswährung berücksichtigen
            executed_qty = Decimal(
                buy_order["executedQty"]
            )

            fees_base = sum(
                (
                    Decimal(fill["commission"])
                    for fill in buy_order.get("fills", [])
                    if fill.get("commissionAsset") == base_asset
                ),
                Decimal("0")
            )

            net_qty = executed_qty - fees_base

            print(f"Netto-Kaufmenge: {net_qty}")

            time.sleep(2)

            # Nur die zusätzlich gekaufte Menge verwenden
            after = api.balances()
            after_qty = after.get(
                base_asset, {}
            ).get("free", Decimal("0"))

            acquired_qty = min(
                net_qty,
                max(Decimal("0"), after_qty - before_qty)
            )

            if acquired_qty <= 0:
                print(
                    "Keine neue frei verfügbare Menge. "
                    "SELL wird übersprungen."
                )
                continue

            price = api.ticker(symbol)

            sell_qty = api.sell_quantity(
                symbol,
                acquired_qty,
                price
            )

            # SELL
            send_order(
                api,
                symbol,
                "SELL",
                quantity=sell_qty
            )

            print(f"{symbol}: BUY/SELL-Test abgeschlossen.")

        except Exception as exc:
            print(f"{symbol}: Test fehlgeschlagen: {exc}")
            print(
                "Weitere Orders werden aus Sicherheitsgründen "
                "nicht gesendet."
            )
            break

    show_balance(api)

    print("\nTest beendet.")


if __name__ == "__main__":
    main()
