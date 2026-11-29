#!/bin/bash
# Daily Squall run (cron, after ECMWF's 00 UTC data is on the mirror). Stops by itself after STOP_AFTER.
set -u
STOP_AFTER=${STOP_AFTER:-2026-12-04}
TODAY=$(date -u +%F); YDAY=$(date -u -d yesterday +%F)
[[ "$TODAY" > "$STOP_AFTER" ]] && exit 0
cd /root/squall/app && set -a && . /root/squall/.env && set +a
PY=/root/squall/.venv/bin/python
CREDIT=$($PY -c "from squall import vast; print(vast.credit())")
$PY -c "import sys; sys.exit(0 if $CREDIT >= 1.0 else 1)" || { echo "$(date -u) credit $CREDIT < 1.00, not running" >> /root/squall/daily.log; exit 0; }
RUN=daily-$TODAY
[ -e /root/squall/runs/$RUN/manifest.json ] && exit 0
$PY -u -m squall.cli run --date $TODAY --members 50 --gpus 2 --budget 0.30 --max-minutes 45 --max-dph 0.30 \
  --ref-dates $YDAY --prep-dir /var/www/squall/files/prep --towns-ij /root/squall/towns/towns_ij.npy --run-id $RUN --out /root/squall/runs >> /root/squall/runs/$RUN.out 2>&1
# yesterday's run gets its ECMWF numbers (day 1 truth is in today's reference file)
PREV=daily-$YDAY; [ -d /root/squall/runs/$PREV ] || PREV=live-$YDAY
[ -e /root/squall/runs/$RUN/raw/r_$YDAY.npz ] && [ -d /root/squall/runs/$PREV/raw ] && cp /root/squall/runs/$RUN/raw/r_$YDAY.npz /root/squall/runs/$PREV/raw/
# today's run becomes the page's forecast once all its members are in
python3 -c "import json,sys; m=json.load(open('/root/squall/runs/$RUN/manifest.json')); sys.exit(0 if m['jobs_done'] >= 51 else 1)" 2>/dev/null && echo $RUN > /root/squall/LIVE_RUN
VASTAI=/root/squall/.venv/bin/vastai /root/squall/app/deploy/evidence.sh $RUN > /dev/null 2>&1 || true
/root/squall/app/deploy/publish.sh >> /root/squall/daily.log 2>&1
