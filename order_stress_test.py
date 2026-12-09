"""Finite alternating BUY/SELL integration test, Binance Spot Demo only.

Dry-run by default. Never calls the live Binance API.
"""
import argparse
import time
from pathlib import Path

from dotenv import load_dotenv

from auto_trader import trade, summary
from binance_demo import BinanceDemo
from bot_state import State
from telegram_alerts import send_alert

ROOT = Path(__file__).resolve().parent
SYMBOLS = ('BTCUSDT', 'ETHUSDT', 'SOLUSDT')


def main():
    parser = argparse.ArgumentParser(description='30-Sekunden-BUY/SELL-Test nur für Binance Spot Demo')
    parser.add_argument('--symbol', choices=SYMBOLS, default='BTCUSDT')
    parser.add_argument('--pairs', type=int, default=1, help='BUY/SELL-Paare (1 bis 5, Standard: 1)')
    parser.add_argument('--execute-demo', action='store_true', help='Demo-Orders tatsächlich senden')
    parser.add_argument('--confirm', default='', help='Für Ausführung: --confirm DEMO')
    args = parser.parse_args()

    if not 1 <= args.pairs <= 5:
        parser.error('--pairs muss zwischen 1 und 5 liegen')
    if args.execute_demo and args.confirm != 'DEMO':
        parser.error('Demo-Orders erfordern --execute-demo --confirm DEMO')

    load_dotenv(ROOT / '.env')
    state = State(ROOT / 'bot_data' / 'state.sqlite3')
    api = BinanceDemo()
    if state.pending():
        raise SystemExit('STOP: ungeklärte Orders in SQLite. Erst Binance-Orderstatus abgleichen.')
    if state.position(args.symbol):
        raise SystemExit('STOP: Für diesen Coin existiert bereits eine Bot-Position. Test abgebrochen.')

    execute = args.execute_demo
    print(f'Modus: {"BINANCE DEMO ORDERS" if execute else "DRY RUN"}; Symbol: {args.symbol}; Paare: {args.pairs}')
    print('Kaufbetrag: 15 USDT (aus auto_trader.py); Abstand zwischen Orders: 30 Sekunden')
    print('Bei einem Fehler wird der Test beendet; keine automatische Wiederholung.')
    print('Anfangsbestand:\n' + summary(api))

    for number in range(1, args.pairs + 1):
        print(f'\nPaar {number}/{args.pairs}: BUY')
        try:
            trade(api, state, args.symbol, 'BUY', execute)
        except Exception as exc:
            raise SystemExit(f'STOP nach BUY: {exc}') from exc
        if execute and not state.position(args.symbol):
            raise SystemExit('STOP: BUY nicht als Position gespeichert; kein SELL möglich.')
        print('30 Sekunden bis SELL ... (Strg+C zum Abbrechen)')
        time.sleep(30)
        print(f'Paar {number}/{args.pairs}: SELL')
        try:
            trade(api, state, args.symbol, 'SELL', execute)
        except Exception as exc:
            raise SystemExit(f'STOP nach SELL: {exc}') from exc
        if execute and state.position(args.symbol):
            raise SystemExit('STOP: Restposition vorhanden (z. B. Rundung/Filter). Kein weiterer BUY.')
        if number < args.pairs:
            print('30 Sekunden bis zum nächsten BUY ...')
            time.sleep(30)

    message = f'🧪 Binance Spot Demo Test abgeschlossen: {args.pairs} BUY/SELL-Paar(e), {args.symbol}, {"ausgeführt" if execute else "nur Vorschau"}.\n' + summary(api)
    print('\n' + message)
    if execute:
        send_alert(message)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\nTest abgebrochen. Offene Positionen und Binance-Orderhistorie prüfen.')
