# Teilaufgabe 2: Strategie und Tests

Dieses Modul nimmt eine Liste von Candle-Datensaetzen entgegen und gibt eine Liste von Signal-Objekten zurueck. Es greift auf keinen anderen Projektteil zu und benoetigt keine Datenbank, keine Broker-API und keinen Telegram-Bot.

## Inhalt

| Datei | Zweck |
| --- | --- |
| `strategy/models.py` | Datenvertraege Candle und Signal |
| `strategy/rules.py` | Handelsregel und Signalerzeugung |
| `strategy/loader.py` | Einlesen der Beispieldaten aus JSON oder CSV |
| `data/sample_candles.json` | 30 manuell erstellte Candle-Datensaetze |
| `data/sample_candles.csv` | dieselben Daten als CSV |
| `tests/test_rules.py` | Unit-Tests |
| `run_demo.py` | Demo-Ausgabe fuer die Praesentation |

## Handelsregel

Ein Kaufsignal entsteht, wenn der Schlusskurs an fuenf aufeinanderfolgenden Handelstagen gegenueber dem jeweiligen Vortag gefallen ist. Massgeblich sind damit sechs Schlusskurse: fuenf Rueckgaenge in Folge.

Das Signal wird nur an dem Tag erzeugt, an dem die Bedingung erstmals erfuellt ist. Faellt der Kurs danach weiter, entsteht kein zusaetzliches Signal, solange dieselbe Abwaertsserie andauert. Ein steigender oder unveraenderter Schlusskurs setzt die Serie zurueck.

Die Anzahl der benoetigten Tage ist ueber den Parameter `falling_days` einstellbar. Der Standardwert ist 5.

## Beispieldaten

Die Datei enthaelt 30 Handelstage fuer das Symbol AAPL. Sie ist so aufgebaut, dass zwei Kaufsignale entstehen, am 11. und am 27. Datensatz, und dass mehrere kuerzere Abwaertsphasen bewusst kein Signal ausloesen. Damit sind sowohl das Kauf- als auch das Halte-Szenario abgedeckt.

## Ausfuehren

```
pip install -r requirements.txt
python -m pytest
python run_demo.py
```

## Tests

Neun Tests, unter anderem:

- Kaufsignal nach fuenf fallenden Tagen
- kein Signal bei nur vier fallenden Tagen
- kein doppeltes Signal bei laengerer Abwaertsserie
- Zuruecksetzen der Serie nach steigendem Schlusskurs
- Pruefung der Beispieldatei auf 30 Datensaetze und zwei erwartete Signale

## Schnittstelle zu den anderen Teilaufgaben

Eingabe ist eine Liste von `Candle`, Ausgabe eine Liste von `Signal`. Beide Strukturen entsprechen den gemeinsam festgelegten Datenvertraegen. Teilaufgabe 1 liefert spaeter die echten Candle-Daten, Teilaufgabe 3 verarbeitet die Signale weiter. Dafuer ist keine Aenderung an diesem Modul notwendig.

## Erweiterung: automatischer Binance Spot Demo Bot

Die bisherige Strategie, die 30 Beispieldaten, `run_demo.py` und die Unit-Tests bleiben erhalten. `auto_trader.py` nutzt die vorhandene `generate_signals`-Funktion und echte **abgeschlossene** Binance-Spot-Demo-Tageskerzen.

### Einrichtung (Windows / VS Code)

1. `.env.example` nach `.env` kopieren. Nur **Binance Spot Demo** API-Key/Secret und Telegram Bot-Token/Chat-ID eintragen. Keine Zugangsdaten veröffentlichen.
2. `python -m pip install -r requirements.txt`
3. `python -m pytest -v`
4. `python auto_trader.py balance` – Kontostand abrufen und an Telegram senden.
5. `python auto_trader.py once` – ein sicherer Durchlauf **ohne Orders**.
6. `python auto_trader.py run` – alle 60 Sekunden prüfen, weiterhin **ohne Orders**.
7. **Nur nach Prüfung und mit ausdrücklicher Absicht** `python auto_trader.py run --execute-demo` – tatsächliche Binance-Spot-Demo-Market-Orders erlauben.
8. `Strg+C` beendet den Bot. Der Computer und das Terminal müssen zum Überwachen eingeschaltet bleiben.

### Handelsregeln

- Symbole: BTCUSDT, ETHUSDT, SOLUSDT; Kauf: 15 virtuelle USDT pro Signal.
- BUY: 5 aufeinanderfolgende Rückgänge im **täglichen Schlusskurs**, genau beim erstmaligen Erreichen der Bedingung; nur nach abgeschlossener Tageskerze.
- Nur eine vom Bot verwaltete Position pro Symbol.
- SELL: bei -3 % Stop-Loss oder +6 % Take-Profit relativ zum erfassten Einstiegspreis.
- Der Bot legt **keine börsenseitigen Stop-Orders** an; Stop-Loss wird nur bei laufendem Prozess alle 60 Sekunden geprüft. Kurslücken und Slippage sind möglich.
- Beim ersten Start wird die jüngste abgeschlossene Tageskerze als verarbeitet markiert, um keine historischen Signale nachzuhandeln.
- Einmal gesendete BUY-Signale werden in `bot_data/state.sqlite3` gespeichert, sodass ein Neustart nicht erneut kauft.
- Kauf-/Verkaufsbestätigung und aktuelle freie/gesperrte Bestände werden an Telegram geschickt, sofern Telegram konfiguriert ist.

### Grenzen und wichtige Sicherheitshinweise

- **Nur Demo**: Die URL ist fest auf `https://demo-api.binance.com` eingestellt. Keine Live-Keys verwenden.
- **Nicht mit anderen Bots auf demselben Demo-Konto parallel handeln.** Vorhandene Bestände und Orders anderer Bots werden nicht importiert; der Bot verkauft nur selbst erfasste Positionen.
- Bei einer unklaren Orderantwort blockiert die Anwendung neue Orders. `python auto_trader.py pending` zeigt ungeklärte Orders. Vor Fortsetzung Binance-Orderhistorie anhand der Client-Order-ID prüfen; **nicht** einfach die SQLite-Datei löschen.
- Binance kann eine Order in mehrere Fills aufteilen. Bei bestimmten Gebührenarten oder teilweisen Ausführungen kann die lokale Menge vom tatsächlichen verfügbaren Bestand abweichen; vor produktiver Nutzung sind zusätzliche Reconciliation-Tests erforderlich.
- Der angezeigte Kontostand ist eine Aufstellung von Beständen, **kein** in USDT umgerechneter Gesamtportfoliowert.
- Demo-Orders können Börsen-Mindestmengen und Mindestnotional-Regeln unterliegen; 15 USDT ist nicht für jedes Handelspaar garantiert ausreichend.
- Kein Produktionssystem: keine serverseitigen Stop-Orders, keine vollständige Wiederherstellung aus Binance-Trades, kein Backtest mit Gebühren und keine Ausführungsgarantie.
- `.env`, `.venv` und `bot_data` nicht auf GitHub hochladen.

## 30-Sekunden-Ordertest (Binance Spot Demo)

Der separate `order_stress_test.py` sendet abwechselnd BUY und SELL im Binance-Spot-Demo-Konto. Die bestehende Strategie bleibt unverändert. **Standard ist DRY RUN**, maximal fünf BUY/SELL-Paare je Start. Der Kaufbetrag stammt aus `BUY_USDT` in `auto_trader.py` (15 USDT). Nach jeder bestätigten Ausführung versendet `trade()` eine Telegram-Nachricht inklusive Binance-Demo-Beständen.

```powershell
python order_stress_test.py --symbol BTCUSDT
python order_stress_test.py --symbol BTCUSDT --pairs 1 --execute-demo --confirm DEMO
```

Für drei Paare `--pairs 3` verwenden. Zwischen BUY und SELL sowie zwischen SELL und nächstem BUY liegen jeweils 30 Sekunden. Das Programm stoppt bei unklaren Orders, offenen Restpositionen und Fehlern. `bot_data/state.sqlite3` ist dieselbe Zustandsdatei wie beim normalen Bot: **niemals beide Programme parallel starten**. Wenn bereits eine Position existiert, wird der Test nicht gestartet. Bei Netzwerkfehlern niemals blind wiederholen, zuerst die Binance-Demo-Orderhistorie und `python auto_trader.py pending` prüfen. Gebühren, Rundung und Kursbewegungen können Verluste und nicht verkaufbare Restbeträge verursachen; eine Verkaufsausführung ist nicht garantiert. Nur Demo-Schlüssel verwenden.
