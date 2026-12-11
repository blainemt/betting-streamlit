#!/usr/bin/env bash
# Background loop: every ~10 min recompute (if latest.json is >8 min old or from a previous PT day) and publish.
# Check cadence 60 s, so a new day is picked up quickly. Run via ensure_tracker.sh (nohup).
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
SRC=/workspace/master-betting/research/live_tracker
LOG=/workspace/betting-streamlit/tracker_loop.log
last=0
age_and_day() { python3 - <<PY
import json,time,datetime as dt
from zoneinfo import ZoneInfo
try:
    d=json.load(open("$SRC/latest.json")); age=(time.time()-dt.datetime.fromisoformat(d["generated_at"]).timestamp())/60
    day=d.get("date")==dt.datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")
except Exception: age,day=9999,False
print(int(age), 1 if day else 0)
PY
}
while true; do
  now=$(date +%s)
  read age sameday < <(age_and_day)
  if [ "$sameday" = 0 ] || [ $((now-last)) -ge 540 ]; then
    if [ "$sameday" = 0 ] || [ "$age" -gt 8 ]; then
      echo "$(date '+%F %T') compute (age ${age}m sameday=$sameday)" >> "$LOG"
      (cd /workspace/master-betting && timeout 300 python3 research/live_tracker/compute.py >> "$LOG" 2>&1) || echo "$(date '+%F %T') compute failed rc=$?" >> "$LOG"
    fi
    echo "$(date '+%F %T') publish" >> "$LOG"
    bash /workspace/betting-streamlit/publish_tracker.sh >> "$LOG" 2>&1
    last=$(date +%s)
  fi
  sleep 60
done
