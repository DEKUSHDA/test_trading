import os
import requests


def send_alert(message):
    token = os.getenv('TELEGRAM_BOT_TOKEN', '')
    chat_id = os.getenv('TELEGRAM_CHAT_ID', '')
    if not token or not chat_id:
        print('Telegram nicht konfiguriert; Nachricht nur in Konsole:', message)
        return False
    try:
        r = requests.post(f'https://api.telegram.org/bot{token}/sendMessage',
                          json={'chat_id': chat_id, 'text': message}, timeout=12)
        r.raise_for_status()
        if not r.json().get('ok'):
            raise RuntimeError('Telegram antwortete mit ok=false')
        return True
    except (requests.RequestException, ValueError, RuntimeError) as exc:
        print('Telegram-Benachrichtigung fehlgeschlagen:', type(exc).__name__)
        return False
