#!/usr/bin/env bash
# Idempotent: start the tracker publish loop if it is not running. Safe to run any time (daily routine, after a box restart).
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
PIDF=tracker_loop.pid
if [ -f $PIDF ] && kill -0 "$(cat $PIDF)" 2>/dev/null; then echo "tracker loop running pid $(cat $PIDF)"; exit 0; fi
pkill -f "betting-streamlit/tracker_loop.sh" 2>/dev/null
nohup bash /workspace/betting-streamlit/tracker_loop.sh >/dev/null 2>&1 < /dev/null &
echo $! > $PIDF; echo "started tracker loop pid $!"
