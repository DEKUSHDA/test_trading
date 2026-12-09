# Verbesserungen (Demo-Version)

- Gemini analysiert jede abgeschlossene Tageskerze pro Symbol/Positionsstatus höchstens einmal. SQLite speichert auch HOLD.
- Softwareseitige Stop-Loss-/Take-Profit-Prüfung läuft weiterhin alle 30 Sekunden, solange der Bot läuft.
- KI-BUY/SELL wird nur bei gemeldeter Konfidenz >= 0.70 ausgeführt; die KI-Konfidenz ist keine Gewinnwahrscheinlichkeit.
- `python auto_trader.py inspect-orders` zeigt ungeklärte Orders und fragt deren Status read-only bei Binance ab. Es löst diese NICHT automatisch auf.
- `python auto_trader.py once --ai` testet ohne Orders. `--execute-demo` erlaubt Demo-Orders.
- Die bestehende klassische Strategie ist unverändert.

## Noch offen vor unbeaufsichtigtem Betrieb

1. Sichere automatische Order-Reconciliation: Binance-Orderstatus, Fills, Gebühren und SQLite atomar abgleichen; auch Abstürze zwischen FILLED und Positionsupdate behandeln.
2. Konto-/Positionsabgleich vor jedem Handel; mehrere Bot-Instanzen per Lock ausschließen.
3. Exchange-seitige Schutzorders prüfen (Stop-Loss im Python-Prozess greift nicht, wenn dieser offline ist).
4. 1m/5m-Kerzen nur mit Backtesting, Spread, Gebühren und Slippage statt blind 30-Sekunden-Trades.
5. Einheitliche Retry-/Rate-Limit-Strategie, Logs, Alarme und kontrollierter Shutdown.

## Sicherheit

Diese ZIP enthält absichtlich **keine .env, keine API-Schlüssel, keine SQLite-Datenbank**. Kopiere deine .env lokal aus deinem alten Projekt. Teile sie nicht öffentlich. Da das hochgeladene Originalarchiv eine .env enthält, sollten die darin enthaltenen Zugangsdaten bei möglicher Weitergabe rotiert werden.
