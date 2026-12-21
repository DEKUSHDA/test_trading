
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


class BalanceValuationError(BinanceError):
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

    # ========================================
    # API-ANFRAGEN
    # ========================================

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

    # ========================================
    # KONTOINFORMATIONEN
    # ========================================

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

    def balance_value_usdt(self, balances) -> Decimal:
        total = Decimal("0")
        for asset, amounts in balances.items():
            quantity = amounts["free"] + amounts["locked"]
            if quantity <= 0:
                continue
            if asset == "USDT":
                total += quantity
                continue

            try:
                total += quantity * self.ticker(f"{asset}USDT")
            except BinanceError as exc:
                raise BalanceValuationError(f"{asset} konnte nicht in USDT bewertet werden.") from exc

        return total

    # ========================================
    # AKTUELLER MARKTPREIS
    # ========================================

    def ticker(self, symbol):

        result = self.request(
            "GET",
            "/api/v3/ticker/price",
            {"symbol": symbol}
        )

        return Decimal(result["price"])

    # ========================================
    # BINANCE-SERVERZEIT
    # ========================================

    def server_time(self):

        result = self.request(
            "GET",
            "/api/v3/time"
        )

        return int(result["serverTime"])

    # ========================================
    # ALLGEMEINER KERZENABRUF
    # ========================================

    def klines(self, symbol, interval="1h", limit=201):

        """Lädt historische Kerzen von Binance Spot Demo."""

        allowed_intervals = {
            "1s",
            "1m",
            "3m",
            "5m",
            "15m",
            "30m",
            "1h",
            "2h",
            "4h",
            "6h",
            "8h",
            "12h",
            "1d",
            "3d",
            "1w",
            "1M",
        }

        if interval not in allowed_intervals:

            raise ValueError(
                f"Ungültiges Kerzenintervall: {interval}"
            )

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

    # ========================================
    # ABGESCHLOSSENE KERZEN
    # ========================================

    def closed_candles(
        self,
        symbol,
        interval="1h",
        limit=200
    ):

        """Lädt ausschließlich abgeschlossene Kerzen."""

        if not 1 <= limit <= 999:

            raise ValueError(
                "limit muss zwischen 1 und 999 liegen"
            )

        # Serverzeit vor dem Kerzenabruf ermitteln.
        now_ms = self.server_time()

        # Eine zusätzliche Kerze abrufen, da die
        # aktuellste Kerze noch geöffnet sein kann.
        rows = self.klines(
            symbol,
            interval=interval,
            limit=limit + 1
        )

        # Noch nicht abgeschlossene Kerzen entfernen.
        closed_rows = [
            row
            for row in rows
            if int(row[6]) < now_ms
        ]

        # Chronologische Reihenfolge sicherstellen.
        closed_rows.sort(
            key=lambda row: int(row[6])
        )

        # Nur die gewünschte Anzahl zurückgeben.
        closed_rows = closed_rows[-limit:]

        print(
            f"{symbol}: {len(closed_rows)} "
            f"abgeschlossene Kerzen geladen "
            f"| Intervall: {interval}",
            flush=True
        )

        return closed_rows

    # ========================================
    # ABGESCHLOSSENE STUNDENKERZEN
    # ========================================

    def closed_hourly_candles(self, symbol, limit=200):

        """Lädt 200 abgeschlossene Stundenkerzen."""

        return self.closed_candles(
            symbol,
            interval="1h",
            limit=limit
        )

    # ========================================
    # ABGESCHLOSSENE MINUTENKERZEN
    # ========================================

    def closed_minute_candles(self, symbol, limit=30):

        """Lädt abgeschlossene Minutenkerzen."""

        return self.closed_candles(
            symbol,
            interval="1m",
            limit=limit
        )

    # ========================================
    # ABGESCHLOSSENE TAGESKERZEN
    # ========================================

    def closed_daily_candles(self, symbol, limit=120):

        """Lädt abgeschlossene Tageskerzen."""

        return self.closed_candles(
            symbol,
            interval="1d",
            limit=limit
        )

    # ========================================
    # ABGESCHLOSSENE 4-STUNDEN-KERZEN
    # ========================================

    def closed_four_hour_candles(self, symbol, limit=200):

        """Lädt abgeschlossene 4-Stunden-Kerzen."""

        return self.closed_candles(
            symbol,
            interval="4h",
            limit=limit
        )

    # ========================================
    # BINANCE-HANDELSREGELN
    # ========================================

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

    # ========================================
    # KAUF VALIDIEREN
    # ========================================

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

    # ========================================
    # VERKAUFSMENGE BERECHNEN
    # ========================================

    def sell_quantity(self, symbol, quantity, price):

        filters = self.rules(symbol)

        lot = filters.get("MARKET_LOT_SIZE", {})

        if Decimal(lot.get("stepSize", "0")) == 0:

            lot = filters.get("LOT_SIZE", {})

        step = Decimal(
            lot.get("stepSize", "0")
        )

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

    # ========================================
    # MARKET-ORDER SENDEN
    # ========================================

    def place_market(
        self,
        symbol,
        side,
        client_id,
        quote_usdt=None,
        quantity=None
    ):

        if side not in ("BUY", "SELL"):

            raise ValueError(
                "Ungültige Orderrichtung"
            )

        params = {
            "symbol": symbol,
            "side": side,
            "type": "MARKET",
            "newClientOrderId": client_id,
            "newOrderRespType": "FULL"
        }

        if side == "BUY":

            if quote_usdt is None:

                raise ValueError(
                    "BUY benötigt quote_usdt"
                )

            params["quoteOrderQty"] = str(quote_usdt)

        else:

            if quantity is None:

                raise ValueError(
                    "SELL benötigt quantity"
                )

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

    # ========================================
    # ORDERSTATUS PRÜFEN
    # ========================================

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
