# Flight Finder · free edition

One-way family searches in CAD. No subscriptions, payment code, Duffel integration, cloud hosting or automatic purchases.

## Two ways to use it
* **Manual, no account:** Extract the ZIP. Open index.html (or Start.cmd on Windows), enter dates and airport codes, and build searches. Each link opens Skyscanner. The planner runs locally, with no automatic price retrieval.
* **Automatic:** Save trip.json from the planner beside watch.py. Install Python 3.11+ (standard library only). Use Watch.cmd on Windows or run python3 watch.py. Choose demo for invented offers, links for manual comparisons, or live for Skyscanner results via SerpApi. The public repo contains sample airports only. Keep personal trip.json, reports, credentials and databases private.

## Free scans
Use a [SerpApi Free account](https://serpapi.com/pricing) and copy your [private API key](https://serpapi.com/manage-api-key) into the hidden local prompt. It stays in process memory. Alternatively set SERPAPI_KEY in the local environment. Never enter credentials into GitHub or chat. Do not add paid credits or subscribe. ChatGPT's Skyscanner connection does not supply this key.

The watcher checks the [account endpoint](https://serpapi.com/account-api) before each search. It refuses unknown or paid plans, extra credits, missing quota information and passes that exceed remaining hourly or monthly quota. No payment fallback. Use only one watcher per account. Keep the computer awake for optional 36-hour repeats. Refresh live.html for updates, Ctrl+C to stop. Restart to change the trip. If quota is insufficient, wait for reset or reduce dates. Skipped past dates use the computer's local day.

Each origin/destination/day costs at most one search plus a one-time Skyscanner airport lookup per new airport, cached in live.sqlite. For 2 origins x 2 destinations x 7 days the first run needs up to 32 credits, then 28 per full scan. With 250 unused credits that's eight full passes, not unlimited monitoring. A response may be cached by SerpApi for up to an hour. Each live search sends trip parameters including child ages to SerpApi.

## Results and alerts
The report ranks the lowest listed single-seller candidate for each route/day by family price. It excludes flagged self-transfers (including protected ones), split tickets, airport changes and connections over your limit. Check minimum connection times yourself. No results guarantee full coverage. Comparison links repeat the route search and may show different prices. Check baggage fees and current availability before buying. See [response schema](https://serpapi.com/skyscanner-flights-api).

Baggage allowance is not verified. With checked bags required, results are shown for manual review and Telegram is disabled. If you accept unverified fares, uncheck that requirement, save trip.json again and opt in at launch. The bot sends the itinerary and comparison link to your chat for the first fare within budget per route/date and passenger mix, then new lows. Use your own Telegram bot and private chat ID in the hidden prompts or TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID. No messages are sent in demo mode. History is in live.sqlite. Run in a fresh folder if upgrading from another fare provider.

## Test locally
    python -m unittest -v
    python hunter.py demo
    python hunter.py links

Tests use synthetic data with no external requests. The command line uses trip.example.json for demo and links when trip.json is missing. For unattended single scans use python hunter.py live with your local SERPAPI_KEY. Add --notify only for configured Telegram alerts.
