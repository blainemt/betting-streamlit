# Live slip tracker

Two places show it (same data):
1. **GitHub Pages (works with no sign-in): https://blainemt.github.io/betting-streamlit/**  (`docs/index.html`, served from main /docs). The page fetches `tracker_data/tracker_body.json` (pre-rendered cards) from raw.githubusercontent.com with a cache-buster, every 10 min, on tab focus, and on the Refresh button, and shows the age of the numbers. Pages itself only needs to rebuild when index.html changes.
2. First tab ("Live tracker") of the Streamlit app. Its streamlit.app address was not reachable without a Streamlit sign-in (see report); the repo webhook to share.streamlit.io exists, so an app is deployed, but its real URL is only visible to the owner.

Shows today's open Kalshi tickets and Dabble slips (cards, chance to hit, alive/busted, Hedge tiers, duplicate buys, settled/sold). Read-only.

## How it updates
1. `master-betting/research/live_tracker/compute.py` writes `latest.json` (live prices -> chances).
2. `tracker_loop.sh` (background, checks every 60 s): every ~10 min it runs compute.py if latest.json is >8 min old or from a previous PT day (new day = immediate), then runs `publish_tracker.sh`.
3. `publish_tracker.sh` -> `tracker_prepare.py` copies latest.json to `tracker_data/live_tracker.json` and writes `tracker_data/tracker_body.json` for the Pages copy (atomic; refuses malformed or secret-looking data; skips when the numbers are unchanged for <60 min), commits only that file (`git commit --only`), pushes `HEAD:main` (never force; on rejection `pull --rebase --autostash` then retry). It takes `/tmp/betting-streamlit-git.lock` so it cannot collide with itself. `publish.sh` (daily snapshot of `data/`) is untouched and uses a different folder.
4. The page (`tracker_view.py`, tab "Live tracker") re-checks every 60 s and picks the newer of the deployed file and `raw.githubusercontent.com/.../tracker_data/live_tracker.json` (cache-busted), so a push shows up in about a minute or less, even before Streamlit Cloud re-checks out.

## Refresh button
Reloads the newest *published* numbers right then (clears the page cache, re-fetches from GitHub). It cannot start a recompute: Streamlit Cloud has no path to this box. So a tap shows numbers up to ~10 min old (plus ≤1 min push lag); the "computed ... (N min ago)" line says exactly how old.

## Run / restart
- `./ensure_tracker.sh` starts the loop if it is not running (idempotent; use it from the daily routine and after a box restart). PID in `tracker_loop.pid`, log in `tracker_loop.log`.
- Manual publish once: `./publish_tracker.sh`. Stop loop: `kill $(cat tracker_loop.pid)`.
- Local preview: `streamlit run streamlit_app.py --server.port 8621` (any free port except 8787).

## Notes
- Real tickets and stakes are public on this app (Blaine accepted that, Dec 10 2026).
- Do not put webapp/.secret, API keys or tunnel URLs in tracker_data; tracker_prepare.py blocks obvious ones.
- If the app shows a sign-in page on Streamlit Cloud, that is the app's sharing setting (owner only changes it in share.streamlit.io).
