#!/usr/bin/env python3
"""Copy master-betting's live tracker latest.json to tracker_data/live_tracker.json (atomic).
Exit 0 = wrote a new version, 3 = nothing worth publishing, 1 = refused (bad/secret-looking data)."""
import json, os, re, sys, time, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
SRC = Path(os.environ.get('TRACKER_SRC', '/workspace/master-betting/research/live_tracker/latest.json'))
OUT = HERE / 'tracker_data' / 'live_tracker.json'
SECRETY = re.compile(r'(api[_-]?key|secret|passw|bearer|private[_-]?key|authorization|BEGIN [A-Z ]*PRIVATE|\.secret|/t/[A-Za-z0-9_-]{16,})', re.I)
VOLATILE = {'generated_at'}
d = None
for _ in range(5):
    try:
        d = json.loads(SRC.read_text()); break
    except (OSError, ValueError):
        time.sleep(0.5)
if not isinstance(d, dict) or not isinstance(d.get('page_slot'), dict) or 'rows' not in d['page_slot']:
    print('source missing or malformed'); sys.exit(1)
text = json.dumps(d, ensure_ascii=False, separators=(',', ':'))
if SECRETY.search(text):
    print('refusing: secret-looking text in tracker data:', SECRETY.search(text).group(0)); sys.exit(1)
old = None
try: old = json.loads(OUT.read_text())
except (OSError, ValueError): pass
strip = lambda x: {k: v for k, v in x.items() if k not in VOLATILE}
if old and not os.environ.get('TRACKER_FORCE'):
    try:
        og, ng = dt.datetime.fromisoformat(old['generated_at']), dt.datetime.fromisoformat(d['generated_at'])
    except Exception:
        og = ng = None
    if og and ng and ng <= og:
        print('source not newer than published'); sys.exit(3)
    # identical numbers (apart from the clock) and published under 60 min ago: don't spam commits
    ps = lambda x: {k: v for k, v in x.items() if k != 'updated'}
    same = json.dumps(ps(old.get('page_slot', {})), sort_keys=True) == json.dumps(ps(d.get('page_slot', {})), sort_keys=True)
    if same and og and ng and (ng - og).total_seconds() < 3600:
        print('no change in numbers'); sys.exit(3)
OUT.parent.mkdir(exist_ok=True)
tmp = OUT.with_suffix('.tmp')
tmp.write_text(text + '\n'); os.replace(tmp, OUT)
sys.path.insert(0, str(HERE))
import tracker_view
btmp = OUT.parent / 'tracker_body.tmp'
btmp.write_text(json.dumps(tracker_view.static_payload(d), ensure_ascii=False, separators=(',', ':')) + '\n'); os.replace(btmp, OUT.parent / 'tracker_body.json')
print('wrote', OUT, d.get('generated_at'))
