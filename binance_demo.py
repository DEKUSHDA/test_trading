
"""Binance Spot Demo REST Client.

Verbindet sich ausschließlich mit Binance Spot Demo.
"""

import hashlib
import hmac
import os
import time

from decimal import Decimal, ROUND_DOWN
from urllib.parse import urlencode

import requests


BASE_URL = "https://demo-api.binance.com"


class BinanceError(RuntimeError):
    pass


class BinanceDemo:

    def __init__(self):
        self.key = os.getenv("BINANCE_DEMO_API_KEY", "")
        self.secret = os.getenv("BINANCE_DEMO_SECRET", "")

        if not self.key or not self.secret:
            raise BinanceError(
                "BINANCE_DEMO_API_KEY / BINANCE_DEMO_SECRET "
                "fehlen in .env"
            )

        self.session = requests.Session()
        self.session.headers.update({
            "X-MBX-APIKEY": self.key
        })

    def request(self, method, endpoint, params=None, signed=False):
        params = dict(params or {})

        if signed:
            try:
                server = self.session.get(
                    BASE_URL + "/api/v3/time",
                    timeout=12
                )
                server.raise_for_status()
                server_time = server.json()["serverTime"]

            except requests.RequestException as exc:
                raise BinanceError(
                    "Binance-Serverzeit konnte nicht geladen werden"
                ) from exc

            params["timestamp"] = int(server_time)
            params["recvWindow"] = 5000

            payload = urlencode(params)

            params["signature"] = hmac.new(
                self.secret.encode(),
                payload.encode(),
                hashlib.sha256
            ).hexdigest()

        try:
            response = self.session.request(
                method,
                BASE_URL + endpoint,
                params=params,
                timeout=15
            )

            response.raise_for_status()
            return response.json()

        except requests.RequestException as exc:
            detail = getattr(
                getattr(exc, "response", None),
                "text",
                ""
            )

            raise BinanceError(
                f"{method} {endpoint} fehlgeschlagen: "
                f"{detail[:300] or type(exc).__name__}"
            ) from exc

    # ----------------------------------------
    # Kontoinformationen
    # ----------------------------------------

    def account(self):
        return self.request(
            "GET",
            "/api/v3/account",
            signed=True
        )

    def balances(self):
        return {
            item["asset"]: {
                "free": Decimal(item["free"]),
                "locked": Decimal(item["locked"])
            }
            for item in self.account()["balances"]
        }

    # ----------------------------------------
    # Aktueller Marktpreis
    # ----------------------------------------

    def ticker(self, symbol):
        result = self.request(
            "GET",
            "/api/v3/ticker/price",
            {"symbol": symbol}
        )

        return Decimal(result["price"])

    # ----------------------------------------
    # Allgemeiner Kerzenabruf
    # ----------------------------------------

    def klines(self, symbol, interval="1h", limit=120):
        """Lädt historische Kerzen von Binance Spot Demo."""

        if not 1 <= limit <= 1000:
            raise ValueError(
                "limit muss zwischen 1 und 1000 liegen"
            )

        return self.request(
            "GET",
            "/api/v3/klines",
            {
                "symbol": symbol,
                "interval": interval,
                "limit": limit
            }
        )

    # ----------------------------------------
    # Abgeschlossene Tageskerzen
    # ----------------------------------------

    def closed_daily_candles(self, symbol, limit=120):
        """Lädt ausschließlich abgeschlossene Tageskerzen."""

        rows = self.klines(
            symbol,
            interval="1d",
            limit=limit
        )

        now_ms = int(time.time() * 1000)

        return [
            row
            for row in rows
            if int(row[6]) < now_ms
        ]

    # ----------------------------------------
    # Abgeschlossene Minutenkerzen
    # ----------------------------------------

    def closed_minute_candles(self, symbol, limit=200):
        """Lädt ausschließlich abgeschlossene 1-Minuten-Kerzen."""

        rows = self.klines(
            symbol,
            interval="1h",
            limit=limit + 1
        )

        # Die letzte Kerze kann noch offen sein.
        # Deshalb wird anhand der Schlusszeit gefiltert.
        now_ms = int(time.time() * 1000)

        closed_rows = [
            row
            for row in rows
            if int(row[6]) < now_ms
        ]

        return closed_rows[-limit:]

    # ----------------------------------------
    # Binance-Handelsregeln
    # ----------------------------------------

    def rules(self, symbol):
        info = self.request(
            "GET",
            "/api/v3/exchangeInfo",
            {"symbol": symbol}
        )["symbols"][0]

        if (
            info.get("status") != "TRADING"
            or not info.get("isSpotTradingAllowed", False)
        ):
            raise BinanceError(
                f"{symbol} ist nicht für Spot-Handel freigegeben"
            )

        return {
            item["filterType"]: item
            for item in info["filters"]
        }

    # ----------------------------------------
    # Kauf validieren
    # ----------------------------------------

    def validate_buy(self, symbol, usdt):
        filters = self.rules(symbol)

        minimum = Decimal(
            filters.get(
                "NOTIONAL",
                filters.get("MIN_NOTIONAL", {})
            ).get("minNotional", "0")
        )

        if usdt < minimum:
            raise BinanceError(
                f"Kaufbetrag {usdt} USDT kleiner "
                f"als Mindestwert {minimum}"
            )

    # ----------------------------------------
    # Verkaufsmenge berechnen
    # ----------------------------------------

    def sell_quantity(self, symbol, quantity, price):
        filters = self.rules(symbol)

        lot = filters.get("MARKET_LOT_SIZE", {})

        if Decimal(lot.get("stepSize", "0")) == 0:
            lot = filters.get("LOT_SIZE", {})

        step = Decimal(lot.get("stepSize", "0"))

        if step:
            qty = (
                quantity / step
            ).to_integral_value(
                rounding=ROUND_DOWN
            ) * step
        else:
            qty = quantity

        min_qty = Decimal(
            lot.get("minQty", "0")
        )

        max_qty = Decimal(
            lot.get("maxQty", "999999999")
        )

        minimum = Decimal(
            filters.get(
                "NOTIONAL",
                filters.get("MIN_NOTIONAL", {})
            ).get("minNotional", "0")
        )

        if (
            qty <= 0
            or qty < min_qty
            or qty > max_qty
            or qty * price < minimum
        ):
            raise BinanceError(
                f"Verkauf nicht möglich: Menge {qty}, "
                f"geschätzter Wert {qty * price} USDT. "
                "Börsenfilter beachten."
            )

        return qty

    # ----------------------------------------
    # Market-Order senden
    # ----------------------------------------

    def place_market(
        self,
        symbol,
        side,
        client_id,
        quote_usdt=None,
        quantity=None
    ):
        if side not in ("BUY", "SELL"):
            raise ValueError("Ungültige Orderrichtung")

        params = {
            "symbol": symbol,
            "side": side,
            "type": "MARKET",
            "newClientOrderId": client_id,
            "newOrderRespType": "FULL"
        }

        if side == "BUY":
            if quote_usdt is None:
                raise ValueError("BUY benötigt quote_usdt")

            params["quoteOrderQty"] = str(quote_usdt)

        else:
            if quantity is None:
                raise ValueError("SELL benötigt quantity")

            params["quantity"] = format(
                Decimal(str(quantity)),
                "f"
            )

        return self.request(
            "POST",
            "/api/v3/order",
            params,
            signed=True
        )

    # ----------------------------------------
    # Orderstatus prüfen
    # ----------------------------------------

    def order_by_client_id(self, symbol, client_id):
        return self.request(
            "GET",
            "/api/v3/order",
            {
                "symbol": symbol,
                "origClientOrderId": client_id
            },
            signed=True
        )
