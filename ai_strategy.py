
import json
import os

from dotenv import load_dotenv
from google import genai
from google.genai import types, errors

# API-Schlüssel und Modelle aus .env laden
load_dotenv()

ALLOWED_ACTIONS = {"BUY", "SELL", "HOLD"}


def analyze_market(symbol, candles, has_position=False):
    """Gemini analysiert Marktdaten und liefert BUY/SELL/HOLD."""

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError("GEMINI_API_KEY fehlt in .env")

    # Timeout: 15 Sekunden pro Anfrage
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=15000),
    )

    # Letzte 30 Kerzen vorbereiten
    market_data = [
        {
            "close": c.close,
            "high": c.high,
            "low": c.low,
            "volume": c.volume,
        }
        for c in candles[-30:]
    ]

    if len(market_data) < 10:
        raise ValueError("Zu wenige Kerzen für die KI-Analyse")

    # Prompt für Gemini
    prompt = f"""
    Analysiere diese historischen Kryptowährungs-Marktdaten.

    Symbol: {symbol}
    Bereits eine Bot-Position vorhanden: {has_position}
    Daten: {json.dumps(market_data)}

    Entscheide BUY, SELL oder HOLD.

    Regeln:
    - Ohne bestehende Position niemals SELL.
    - Mit bestehender Position niemals BUY.
    - Bei unsicherer Datenlage HOLD.
    - Keine Behauptungen über aktuelle Nachrichten oder
      Indikatoren, die nicht aus den Daten ableitbar sind.

    Antworte ausschließlich als JSON:
    {{
        "action": "HOLD",
        "confidence": 0.50,
        "reason": "Kurze Begründung"
    }}
    """

    # Hauptmodell und Ersatzmodell
    models = [
        os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite"),
        os.getenv("GEMINI_FALLBACK_MODEL", "").strip(),
    ]

    response = None

    # Modelle nacheinander ausprobieren
    for model in dict.fromkeys(filter(None, models)):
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
                raise RuntimeError(
                    f"{model} hat eine leere Antwort geliefert."
                )

            print(
                f"Antwort von {model} erhalten.",
                flush=True,
            )

            break

        except errors.ServerError as exc:
            if exc.code not in (500, 502, 503, 504):
                raise

            print(
                f"{model} momentan nicht erreichbar: {exc.code}",
                flush=True,
            )

    if response is None:
        raise RuntimeError(
            "Alle konfigurierten Gemini-Modelle sind "
            "momentan nicht erreichbar. Keine Handelsentscheidung."
        )

    # JSON-Antwort verarbeiten
    try:
        result = json.loads(response.text)

    except json.JSONDecodeError as exc:
        raise RuntimeError(
            "Gemini hat kein gültiges JSON zurückgegeben."
        ) from exc

    if not isinstance(result, dict):
        raise ValueError(
            "Gemini-Antwort muss ein JSON-Objekt sein."
        )

    # Handelsentscheidung validieren
    action = result.get("action", "HOLD")

    if action not in ALLOWED_ACTIONS:
        raise ValueError(
            f"Ungültige KI-Entscheidung: {action}"
        )

    try:
        confidence = float(result.get("confidence", 0))
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "Ungültiger Konfidenzwert."
        ) from exc

    if not 0 <= confidence <= 1:
        raise ValueError(
            "Konfidenzwert muss zwischen 0 und 1 liegen."
        )

    # Sicherheitsregeln
    if action == "SELL" and not has_position:
        action = "HOLD"

    if action == "BUY" and has_position:
        action = "HOLD"

    return {
        "action": action,
        "confidence": confidence,
        "reason": str(result.get("reason", ""))[:300],
    }
