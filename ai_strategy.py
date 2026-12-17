import json
import os
import time
import re
import math

from dotenv import load_dotenv
from google import genai
from google.genai import types, errors

# Umgebungsvariablen laden
load_dotenv()

# ==========================================
# KONFIGURATION
# ==========================================

ALLOWED_ACTIONS = {"BUY", "SELL", "HOLD"}

MIN_CONFIDENCE = 0.65

# Anzahl historischer Kerzen
CANDLE_COUNT = 200

# Vorübergehend gesperrte Gemini-Modelle
blocked_models = {}


# ==========================================
# HOLD-ENTSCHEIDUNG
# ==========================================

def hold_response(reason):
    return {
        "action": "HOLD",
        "confidence": 0.0,
        "reason": reason[:300],
    }


# ==========================================
# API-WARTEZEIT ERMITTELN
# ==========================================

def get_retry_delay(exc):
    error_text = str(exc)

    match = re.search(
        r"retryDelay['\"]?\s*:\s*['\"](\d+(?:\.\d+)?)s",
        error_text
    )

    if match:
        return max(60, math.ceil(float(match.group(1))))

    # Standardwert: 60 Minuten
    return 3600


# ==========================================
# KI-MARKTANALYSE
# ==========================================

def analyze_market(symbol, candles, has_position=False):
    """Gemini analysiert historische Kryptowährungsdaten."""

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY fehlt in .env"
        )

    # ======================================
    # MARKTDATEN VORBEREITEN
    # ======================================

    market_data = [
        {
             "open": float(c.open),
            "close": float(c.close),
            "high": float(c.high),
            "low": float(c.low),
            "volume": float(c.volume),
        }
        for c in candles[-CANDLE_COUNT:]
    ]

    if len(market_data) < CANDLE_COUNT:
        return hold_response(
            f"Zu wenige Kerzen: "
            f"{len(market_data)}/{CANDLE_COUNT}"
        )

    if any(
        not math.isfinite(value)
        for candle in market_data
        for value in candle.values()
    ):
        return hold_response("Ungültige Marktdaten.")

    if any(
        candle["low"] <= 0
        or candle["high"] < candle["low"]
        or not candle["low"] <= candle["close"] <= candle["high"]
        or candle["volume"] < 0
        for candle in market_data
    ):
        return hold_response("Unplausible Marktdaten.")

    # ======================================
    # ZUSÄTZLICHE MARKTINFORMATIONEN
    # ======================================

    closes = [c["close"] for c in market_data]

    current_price = closes[-1]
    first_price = closes[0]

    price_change = (
        (current_price - first_price)
        / first_price
    ) * 100

    sma_20 = sum(closes[-20:]) / 20
    sma_50 = sum(closes[-50:]) / 50
    sma_200 = sum(closes[-200:]) / 200

    highest_price = max(
        c["high"] for c in market_data
    )

    lowest_price = min(
        c["low"] for c in market_data
    )

    average_volume = sum(
        c["volume"] for c in market_data
    ) / len(market_data)

    recent_volume = sum(
        c["volume"] for c in market_data[-10:]
    ) / 10

    market_summary = {
        "current_price": current_price,
        "price_change_percent": round(price_change, 4),
        "sma_20": sma_20,
        "sma_50": sma_50,
        "sma_200": sma_200,
        "highest_price": highest_price,
        "lowest_price": lowest_price,
        "average_volume": average_volume,
        "recent_volume": recent_volume,
    }

    print(
        f"{symbol}: Analyse von "
        f"{len(market_data)} Kerzen",
        flush=True,
    )

    # ======================================
    # PROMPT FÜR GEMINI
    # ======================================

    prompt = f"""
    Du bist ein aktiver, chancenorientierter Marktanalyst für
    algorithmischen Kryptowährungshandel in Binance Spot Demo.
    Suche bei jeder Analyse nachvollziehbare Handelsmöglichkeiten.
    Es gibt keine maximale Haltedauer und keine Pflicht zu handeln.

    MARKTDATEN
    Symbol: {symbol}
    Bestehende Bot-Position: {has_position}
    Anzahl abgeschlossener Fünfminutenkerzen: {len(market_data)}
    Berechnete Marktindikatoren: {json.dumps(market_summary)}
    Historische Marktdaten: {json.dumps(market_data)}
    Die Kerzen sind chronologisch sortiert; die letzte ist die
    aktuellste abgeschlossene Kerze.

    MARKTANALYSE
    Prüfe insbesondere die letzten 3, 6, 12 und 24 Kerzen
    (15 Minuten, 30 Minuten, 1 Stunde und 2 Stunden).
    Analysiere Momentum, Volumen, höhere oder niedrigere Hochs
    und Tiefs, Unterstützung, Widerstand, Ausbrüche, Erholungen,
    Volatilität und mögliche Fehlsignale.
    SMA 20, 50 und 200 dienen als Kontext, nicht als Pflichtfilter.
    Ein übergeordneter Abwärtstrend oder Seitwärtsmarkt allein
    ist kein Grund für HOLD. Prüfe auch kurzfristige Chancen.

    BUY
    Nur ohne bestehende Bot-Position erlaubt.
    Bevorzuge BUY bei nachvollziehbaren positiven Signalen:
    - Zunehmendes positives Momentum.
    - Erholung nach einem Rückgang mit erkennbarer Stabilisierung.
    - Abprall an einer Unterstützung mit positiver Kursreaktion.
    - Plausibler Ausbruch oder Fortsetzung eines Aufwärtstrends.
    Ein Einstieg unter den gleitenden Durchschnitten oder im
    übergeordneten Abwärtstrend ist bei positiven Signalen erlaubt.
    Warte nicht zwingend auf eine vollständige Trendumkehr.
    Nicht alle Indikatoren müssen gleichzeitig positiv sein.
    Kaufe nicht allein aufgrund eines gefallenen Kurses oder
    ohne nachvollziehbares positives Signal.

    SELL
    Nur mit bestehender Bot-Position erlaubt.
    Bevorzuge SELL bei erkennbarer Verschlechterung, etwa
    negativem Momentum, scheiterndem Ausbruch, Bruch einer
    Unterstützung oder nachlassendem Aufwärtstrend mit Umkehrsignalen.
    Warte nicht zwingend auf einen bestätigten langfristigen Abwärtstrend.
    Normale kleine Schwankungen allein rechtfertigen keinen Verkauf.
    Ein Verkauf zur Verlustbegrenzung ist zulässig.
    Der Einstiegspreis ist unbekannt. Behaupte daher keinen Gewinn
    oder Verlust der Position.

    HOLD
    Halte bestehende Positionen, solange die Marktdaten dafür sprechen.
    Wähle HOLD, wenn keine nachvollziehbare Chance besteht,
    Risiken überwiegen oder die Konfidenz unter {MIN_CONFIDENCE} liegt.
    Erzwinge keine Transaktion und erfinde keine Signale.

    VERBINDLICHE REGELN
    Ohne Position niemals SELL, mit Position niemals BUY.
    Verwende ausschließlich die bereitgestellten Marktdaten.
    Erfinde keine Nachrichten, Indikatoren oder Gebührenwerte.
    Berücksichtige mögliche Gebühren und Verlustrisiken.
    Konfidenz zwischen 0.0 und 1.0; sie ist eine subjektive
    Einschätzung, keine nachgewiesene Gewinnwahrscheinlichkeit.
    Begründe die Entscheidung konkret und knapp anhand der Daten.

    ANTWORTFORMAT
    Antworte ausschließlich als gültiges JSON ohne Markdown:
    {{
        "action": "HOLD",
        "confidence": 0.50,
        "reason": "Konkrete Begründung anhand der Marktdaten"
    }}
    """

    # ======================================
    # GEMINI-MODELLE
    # ======================================

    models = [
        os.getenv(
            "GEMINI_MODEL",
            "gemini-3.1-flash-lite"
        ).strip(),

        os.getenv(
            "GEMINI_FALLBACK_MODEL",
            ""
        ).strip(),
    ]

    response = None

    # ======================================
    # GEMINI-ANFRAGE
    # ======================================

    with genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=15000
        ),
    ) as client:

        for model in dict.fromkeys(filter(None, models)):

            # API-Wartezeit überprüfen
            remaining = (
                blocked_models.get(model, 0)
                - time.monotonic()
            )

            if remaining > 0:

                print(
                    f"{model}: Noch "
                    f"{math.ceil(remaining / 60)} Minuten "
                    f"API-Wartezeit.",
                    flush=True,
                )

                continue

            try:

                print(
                    f"Versuche Gemini-Modell: {model}",
                    flush=True,
                )

                response = client.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.1,
                    ),
                )

                if not response.text:
                    response = None
                    continue

                print(
                    f"Antwort von {model} erhalten.",
                    flush=True,
                )

                break

            except errors.ClientError as exc:

                response = None

                if exc.code == 429:

                    retry_delay = get_retry_delay(exc)

                    blocked_models[model] = (
                        time.monotonic() + retry_delay
                    )

                    print(
                        f"{model}: API-Limit erreicht. "
                        f"Wartezeit: "
                        f"{math.ceil(retry_delay / 60)} Minuten.",
                        flush=True,
                    )

                    continue

                raise

            except errors.ServerError as exc:

                response = None

                if exc.code not in (500, 502, 503, 504):
                    raise

                print(
                    f"{model} momentan nicht erreichbar: "
                    f"{exc.code}",
                    flush=True,
                )

    # ======================================
    # KEINE KI-ANTWORT
    # ======================================

    if response is None:
        return hold_response(
            "Keine Gemini-Analyse verfügbar."
        )

    # ======================================
    # JSON VERARBEITEN
    # ======================================

    try:

        result = json.loads(response.text)

    except json.JSONDecodeError:

        return hold_response(
            "Ungültige JSON-Antwort von Gemini."
        )

    if not isinstance(result, dict):

        return hold_response(
            "Ungültiges Antwortformat."
        )

    # ======================================
    # HANDELSSIGNAL VALIDIEREN
    # ======================================

    action = str(
        result.get("action", "HOLD")
    ).strip().upper()

    reason = str(
        result.get("reason", "")
    ).strip()

    if action not in ALLOWED_ACTIONS:

        return hold_response(
            "Ungültige KI-Entscheidung."
        )

    try:

        confidence = float(
            result.get("confidence", 0)
        )

    except (TypeError, ValueError):

        confidence = 0.0

    if not math.isfinite(confidence):
        confidence = 0.0

    if not 0 <= confidence <= 1:
        confidence = 0.0

    # ======================================
    # SICHERHEITSREGELN
    # ======================================

    if confidence < MIN_CONFIDENCE:

        action = "HOLD"

        reason = (
            "Konfidenz zu niedrig: " + reason
        )

    if action == "SELL" and not has_position:

        action = "HOLD"

        reason = (
            "Keine bestehende Position vorhanden."
        )

    if action == "BUY" and has_position:

        action = "HOLD"

        reason = (
            "Eine Position ist bereits vorhanden."
        )

    # ======================================
    # ERGEBNIS
    # ======================================

    print(
        f"{symbol}: "
        f"KI={action} | "
        f"Konfidenz={confidence:.2f} | "
        f"Begründung={reason}",
        flush=True,
    )

    return {
        "action": action,
        "confidence": confidence,
        "reason": reason[:300],
    }
