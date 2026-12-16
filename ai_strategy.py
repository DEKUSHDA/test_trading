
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

MIN_CONFIDENCE = 0.80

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
    Du bist ein konservativer Marktanalyst für den
    algorithmischen Kryptowährungshandel im Spot-Markt.

    Dein Ziel ist es, nachvollziehbare Handelsentscheidungen
    zu treffen, unnötige Transaktionen zu vermeiden und
    Risiken zu reduzieren.

    ==================================
    MARKTDATEN
    ==================================

    Symbol: {symbol}

    Bestehende Bot-Position: {has_position}

    Anzahl historischer Kerzen: {len(market_data)}

    Berechnete Marktindikatoren:
    {json.dumps(market_summary)}

    Historische Marktdaten:
    {json.dumps(market_data)}

    Die Kerzen sind chronologisch sortiert.
    Die letzte Kerze ist die aktuellste abgeschlossene Kerze.

    ==================================
    MARKTANALYSE
    ==================================

    Analysiere:

    1. Den kurzfristigen Kurstrend.
    2. Den übergeordneten Trend im verfügbaren Zeitraum.
    3. Veränderungen der Schlusskurse.
    4. Stärke und Nachhaltigkeit der Kursbewegungen.
    5. Mögliche positive oder negative Trendumkehr.
    6. Entwicklung des Handelsvolumens.
    7. Volatilität und ungewöhnliche Kursschwankungen.
    8. Mögliche Unterstützungs- und Widerstandsbereiche.
    9. Verhältnis zwischen SMA 20, SMA 50 und SMA 200.
    10. Mögliche Fehlsignale.
    11. Potenzielle Risiken eines Einstiegs oder Ausstiegs.
    12. Bestätigung von Trends durch mehrere Kerzen.

    Verwende ausschließlich die bereitgestellten Daten.
    Erfinde keine fehlenden Informationen.

    ==================================
    BUY-REGELN
    ==================================

    BUY ist nur erlaubt, wenn keine bestehende
    Bot-Position vorhanden ist.

    Bevorzuge BUY, wenn:

    - Ein bestätigter Aufwärtstrend vorliegt.
    - Mehrere Kerzen eine positive Entwicklung zeigen.
    - Höhere Hochs und höhere Tiefs erkennbar sind.
    - Der kurzfristige Trend den übergeordneten
      Trend unterstützt.
    - Die gleitenden Durchschnitte eine positive
      Entwicklung bestätigen.
    - Das Handelsvolumen die Kursbewegung unterstützt.
    - Eine positive Trendumkehr ausreichend bestätigt ist.
    - Keine deutlichen widersprüchlichen Signale vorliegen.

    Vermeide BUY, wenn:

    - Der Kurs bereits ungewöhnlich stark gestiegen ist.
    - Ein deutlicher Abwärtstrend vorliegt.
    - Nur eine einzelne positive Kerze vorliegt.
    - Der Kurs nahe einem starken Widerstand liegt.
    - Ein möglicher Ausbruch nicht bestätigt wurde.
    - Die Marktsituation unklar ist.
    - Der Kauf ausschließlich auf einem Preisrückgang basiert.

    Kaufe niemals ausschließlich deshalb,
    weil der Kurs gefallen ist.

    ==================================
    SELL-REGELN
    ==================================

    SELL ist nur erlaubt, wenn eine bestehende
    Bot-Position vorhanden ist.

    Bevorzuge SELL, wenn:

    - Ein bestätigter Abwärtstrend erkennbar ist.
    - Eine negative Trendumkehr vorliegt.
    - Mehrere Kerzen eine negative Entwicklung zeigen.
    - Niedrigere Hochs und niedrigere Tiefs entstehen.
    - Ein bisheriger Aufwärtstrend deutlich an Stärke verliert.
    - Ein wichtiger Unterstützungsbereich unterschritten wird.
    - Die gleitenden Durchschnitte eine negative
      Entwicklung bestätigen.
    - Das Handelsvolumen eine negative Bewegung unterstützt.

    Vermeide SELL, wenn:

    - Nur eine einzelne negative Kerze vorliegt.
    - Es sich um normale kurzfristige Schwankungen handelt.
    - Der übergeordnete Aufwärtstrend weiterhin stabil ist.
    - Keine negative Trendumkehr bestätigt wurde.

    Ein Verkauf zur Verlustbegrenzung ist auch
    bei einer Position im Minus zulässig.

    Der Einstiegspreis ist nicht bekannt.
    Behaupte deshalb nicht, dass die Position
    aktuell profitabel oder unprofitabel ist.

    ==================================
    HOLD-REGELN
    ==================================

    Entscheide HOLD, wenn:

    - Kein eindeutiger Trend erkennbar ist.
    - Die Signale widersprüchlich sind.
    - Der Markt eine Seitwärtsbewegung zeigt.
    - Die Kursbewegung nicht bestätigt wurde.
    - Die Volatilität ungewöhnlich hoch ist.
    - Das Risiko nicht ausreichend eingeschätzt werden kann.
    - Keine nachvollziehbare Handelsentscheidung möglich ist.
    - Die Konfidenz unter {MIN_CONFIDENCE} liegt.

    HOLD ist die Standardentscheidung bei Unsicherheit.

    ==================================
    VERBINDLICHE REGELN
    ==================================

    - Ohne bestehende Position niemals SELL.
    - Mit bestehender Position niemals BUY.
    - Keine erfundenen Nachrichten.
    - Keine erfundenen Marktdaten.
    - Keine erfundenen technischen Indikatoren.
    - Keine garantierten Gewinnprognosen.
    - Bevorzuge Qualität statt Quantität der Trades.
    - Erzwinge niemals eine Handelsentscheidung.
    - Konfidenz muss zwischen 0.0 und 1.0 liegen.
    - Konfidenz ist eine subjektive Einschätzung
      und keine tatsächliche Gewinnwahrscheinlichkeit.
    - Berücksichtige mögliche Handelsgebühren,
      ohne konkrete Gebührenwerte zu erfinden.
    - Behaupte keinen Trend außerhalb des
      bereitgestellten historischen Zeitraums.

    ==================================
    ANTWORTFORMAT
    ==================================

    Antworte ausschließlich als gültiges JSON.
    Verwende keine Markdown-Formatierung.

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
