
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

    # Verbesserter Prompt für Gemini
prompt = f"""
Du bist ein konservativer Marktanalyst für den
algorithmischen Kryptowährungshandel im Spot-Markt.

Dein Ziel ist es, nachvollziehbare Handelsentscheidungen
zu treffen, unnötige Transaktionen zu vermeiden und
das Risiko von Kapitalverlusten zu reduzieren.

==============================
MARKTDATEN
==============================

Symbol: {symbol}
Bestehende Bot-Position: {has_position}
Historische Marktdaten: {json.dumps(market_data)}

==============================
MARKTANALYSE
==============================

Analysiere die verfügbaren Daten hinsichtlich:

1. Kurzfristiger und übergeordneter Kurstrend.
2. Veränderungen der Schlusskurse.
3. Stärke und Nachhaltigkeit der Kursbewegungen.
4. Möglicher Trendumkehr.
5. Handelsvolumen, sofern vorhanden.
6. Volatilität und ungewöhnlicher Kursschwankungen.
7. Unterstützungs- und Widerstandsbereichen,
   sofern ausreichend Daten vorhanden sind.
8. Verhältnis zwischen potenziellem Gewinn und Risiko.
9. Möglicher Fehlsignale.
10. Auswirkungen von Handelsgebühren.

Verwende ausschließlich die bereitgestellten Daten.
Erfinde keine fehlenden Informationen.

==============================
BUY-REGELN
==============================

Ein BUY-Signal ist nur erlaubt, wenn:

- Keine bestehende Bot-Position vorhanden ist.
- Mehrere unabhängige Hinweise für steigende
  Kurse sprechen.
- Ein stabiler Aufwärtstrend oder eine bestätigte
  Trendumkehr erkennbar ist.
- Der Kauf nicht ausschließlich auf einer einzelnen
  positiven Kerze basiert.
- Der Kurs nicht gerade unkontrolliert stark steigt.
- Das potenzielle Gewinn-Risiko-Verhältnis
  ausreichend erscheint.
- Keine deutlichen widersprüchlichen Signale vorliegen.

Kaufe niemals ausschließlich deshalb, weil der
Kurs gefallen ist.

Kaufe nicht aus Angst, eine Kursbewegung zu verpassen.

==============================
SELL-REGELN
==============================

Ein SELL-Signal ist nur erlaubt, wenn:

- Eine bestehende Bot-Position vorhanden ist.
- Eine deutliche Verschlechterung der Marktsituation
  erkennbar ist.
- Mehrere Hinweise auf einen Abwärtstrend oder
  eine negative Trendumkehr vorliegen.
- Eine bisherige Aufwärtsbewegung erkennbar an
  Stärke verliert und weitere Verkaufssignale vorliegen.
- Das Risiko weiterer Kursverluste ausreichend
  begründet werden kann.

Verkaufe nicht ausschließlich aufgrund einer
einzelnen negativen Kerze.

Verkaufe nicht aufgrund normaler kurzfristiger
Kursschwankungen.

Ein Verkauf zur Verlustbegrenzung ist auch dann
zulässig, wenn die Position aktuell im Minus liegt.

==============================
HOLD-REGELN
==============================

Entscheide HOLD, wenn:

- Die Marktdaten nicht ausreichend sind.
- Kein eindeutiger Trend erkennbar ist.
- Die Signale widersprüchlich sind.
- Der Markt eine unklare Seitwärtsbewegung zeigt.
- Die Kursbewegung nicht ausreichend bestätigt ist.
- Die Volatilität eine zuverlässige Einschätzung
  verhindert.
- Keine ausreichend begründete Kauf- oder
  Verkaufsentscheidung möglich ist.

HOLD ist die Standardentscheidung bei Unsicherheit.

==============================
VERBINDLICHE REGELN
==============================

- Ohne bestehende Position niemals SELL.
- Mit bestehender Position niemals BUY.
- Keine erfundenen Nachrichten oder Marktdaten.
- Keine erfundenen technischen Indikatoren.
- Keine garantierten Gewinnprognosen.
- Keine Entscheidungen aufgrund von Vermutungen.
- Berücksichtige die gesamte verfügbare Kursentwicklung.
- Bevorzuge Qualität statt Quantität der Trades.
- Erzwinge niemals eine Handelsentscheidung.
- Die Konfidenz muss zwischen 0.0 und 1.0 liegen.
- Bei einer Konfidenz unter 0.80 entscheide HOLD.
- Die Konfidenz beschreibt nur deine subjektive
  Sicherheit, nicht die tatsächliche Gewinnchance.
- Behaupte nicht, dass eine Position profitabel ist,
  wenn der Einstiegspreis nicht bekannt ist.

==============================
ANTWORTFORMAT
==============================

Antworte ausschließlich mit einem gültigen JSON-Objekt.

Verwende keine Markdown-Formatierung.
Verwende keine zusätzlichen Texte außerhalb des JSON.

{{
    "action": "HOLD",
    "confidence": 0.50,
    "reason": "Konkrete Begründung anhand der Marktdaten"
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
