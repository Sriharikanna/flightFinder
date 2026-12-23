"""Interactive local scanner. Keeps tokens in process memory only."""
import getpass
import json
import os
import time
import webbrowser
from datetime import date, datetime, timezone, timedelta
from hunter import ROOT, routes, scan


def main():
    path = ROOT / 'trip.json'
    if not path.exists():
        raise SystemExit('Open index.html, save your trip, then move trip.json beside watch.py.')
    config = json.loads(path.read_text(encoding='utf8'))
    count = len(list(routes(config)))
    print(f'{count} one-way searches per pass. Live API usage can incur fees.')
    mode = input('Enter demo, test or live [demo]: ').strip().lower() or 'demo'
    if mode not in ('demo','test','live'):
        raise SystemExit('Unknown mode')
    if mode != 'demo' and not os.getenv('DUFFEL_ACCESS_TOKEN'):
        os.environ['DUFFEL_ACCESS_TOKEN'] = getpass.getpass('Duffel access token (hidden): ').strip()
    repeat = notify = False
    if mode == 'live':
        repeat = input('Repeat every 6 hours while open? [y/N] ').lower() == 'y'
        notify = input('Send price alerts to your Telegram chat? [y/N] ').lower() == 'y'
        if notify:
            for name in ('TELEGRAM_BOT_TOKEN','TELEGRAM_CHAT_ID'):
                if not os.getenv(name):
                    os.environ[name] = getpass.getpass(name+' (hidden): ').strip()
    first = True
    while True:
        if mode != 'demo' and date.fromisoformat(config['end']) < datetime.now(timezone.utc).date()-timedelta(days=1):
            raise SystemExit('Travel window ended.')
        failures = scan(config, mode, notify)
        if first:
            webbrowser.open((ROOT / (mode+'.html')).as_uri())
            first = False
        if not repeat or failures:
            return int(bool(failures))
        print('Next scan in six hours. Refresh live.html for updates. Ctrl+C stops the watcher.')
        time.sleep(21600)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print('Stopped.')
