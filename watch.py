"""Local price watcher. No key is written to disk."""
import getpass
import json
import os
import time
import webbrowser
from free import StopScan
from hunter import ROOT, routes, scan


def main():
    path = ROOT / 'trip.json'
    if not path.exists():
        raise StopScan('Open index.html, save a trip and move trip.json beside watch.py.')
    config = json.loads(path.read_text(encoding='utf8'))
    print(f'{len(list(routes(config)))} date/route pairs. Free SerpApi plan only.')
    mode = input('Choose links, demo or live [links]: ').strip().lower() or 'links'
    if mode not in ('links','demo','live'):
        raise StopScan('Unknown mode.')
    repeat = notify = False
    if mode == 'live':
        if not os.getenv('SERPAPI_KEY'):
            os.environ['SERPAPI_KEY'] = getpass.getpass('Free SerpApi key (hidden): ').strip()
        repeat = input('Repeat every 36 hours while open? [y/N] ').lower() == 'y'
        if config.get('require_checked_bag_each', True):
            print('Bag fees unknown. Review candidates manually. Telegram is disabled.')
        else:
            notify = input('Telegram alerts for unverified fares? [y/N] ').lower() == 'y'
        if notify:
            for name in ('TELEGRAM_BOT_TOKEN','TELEGRAM_CHAT_ID'):
                if not os.getenv(name):
                    os.environ[name] = getpass.getpass(name+' (hidden): ').strip()
    first = True
    while True:
        failures = scan(config, mode, notify)
        if first:
            webbrowser.open((ROOT / (mode+'.html')).as_uri())
            first = False
        if not repeat or failures:
            return int(bool(failures))
        print('Next pass in 36 hours. Refresh live.html for updates. Ctrl+C stops.')
        time.sleep(36*3600)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print('Stopped.')
    except (StopScan,ValueError,KeyError,OSError) as err:
        raise SystemExit(str(err))
