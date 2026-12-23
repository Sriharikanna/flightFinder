# Flight Finder
One-way economy searches, family pricing in CAD, local SQLite history and optional Telegram alerts.

## Open immediately
Download the repository ZIP, extract it, and double-click **Start.cmd** on Windows or open **index.html** in a browser. No server, Python or keys needed for this page. Enter airport codes, dates and travellers, or choose **Open trip file**. Build searches creates links for every date and route. Click a link to compare on Skyscanner. Prices are not read automatically from those pages.

## Run the watcher
1. Expand Automatic scan settings and review the limits. Click **Save trip file**. Move the resulting trip.json into the extracted project folder, beside watch.py. Keep it private. The public example uses sample data only.
2. Install Python 3.11+ from python.org. Double-click **Watch.cmd** on Windows. It can install tzdata if absent. On other platforms run python3 watch.py with system timezone data installed.
3. Press Enter for an offline demo with fictional quotes. For Duffel sandbox or actual offers choose test or live and enter the corresponding token at the hidden prompt. Obtain API access via https://duffel.com/docs/guides/getting-started-with-flights . Verify account eligibility, CAD billing, usage fees and permission to poll before live use. Each scan can make one offer request per date and route. Try one route and date first.
4. Optional live repeat scans run every six hours while this computer is awake and the window stays open. Stop with Ctrl+C. Restart after changing trip.json. A failed pass stops repetition. Open or refresh live.html for the latest results. No background service is installed.
5. Optional alerts require a Telegram bot you control and a chat ID. Start the bot in your private chat first. The first qualifying fare at or below your family limit and new lows per route/date are sent with itinerary, total and comparison link. Alert records persist across restarts. Reset by moving live.sqlite aside while stopped (this also archives history). Do not share credentials. Environment variables DUFFEL_ACCESS_TOKEN, TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID can replace prompts.

## Limits
Duffel and Skyscanner have different inventory. The comparison links do not reserve or reproduce the quoted price. Confirm connections, minimum transfer times, baggage weight, ticket protection and price before purchase. No purchases are performed. The scanner filters by total price in CAD, maximum journey and connection length. It rejects airport changes, technical stops, expired quotes and (by default) missing or unknown checked baggage on any segment. Same-airport self-transfers may not be identifiable. No currency conversion. Reports, configuration and price history stay local unless you share them. Live queries transmit route, dates, passenger counts and ages to Duffel. Use a private folder outside shared drives.

## Developer commands
    python -m pip install -r requirements.txt
    python -m unittest -v
    python hunter.py demo
    python hunter.py links
    python hunter.py live

The CLI uses trip.example.json for demo and links if trip.json is absent. Never commit personal settings, tokens or generated reports.
