#!/bin/bash
# Rebuild the page data from the runs on this machine and publish it (static files, nginx serves /var/www/squall).
set -eu
cd /root/squall/app
PY=/root/squall/.venv/bin/python
RUNS=/root/squall/runs
LIVE=$(cat /root/squall/LIVE_RUN 2>/dev/null || true)
DAILY=$(cat /root/squall/PAGE_RUNS 2>/dev/null || ls -d $RUNS/daily-*/ 2>/dev/null | xargs -r -n1 basename | paste -sd, -)
for d in $(echo "$DAILY" | tr , ' '); do [ -e $RUNS/$d/raw/r_${d#*-}.npz ] && $PY -m squall.cli score $d --out $RUNS > /dev/null || true; done
STAGE=/root/squall/www-stage
rm -rf $STAGE && mkdir -p $STAGE
TOWNS_RUN=$(cat /root/squall/TOWNS_RUN 2>/dev/null || true)
$PY -m squall.cli page --www $STAGE --out $RUNS --record ${RECORD:-record} ${LIVE:+--live $LIVE} ${DAILY:+--daily $DAILY} \
  ${TOWNS_RUN:+--towns-run $TOWNS_RUN} --speed evidence/speed.json \
  --butterfly evidence/butterfly/butterfly.json --towns /root/squall/towns/towns.json
echo "{\"t\":0}" > $STAGE/data/live-status.json
mkdir -p $STAGE/files && ln -f /var/www/squall/files/pangu_24.onnx $STAGE/files/pangu_24.onnx
[ -d /var/www/squall/files/prep ] && cp -al /var/www/squall/files/prep $STAGE/files/
[ -e /var/www/squall/files/squall-demo.mp4 ] && ln -f /var/www/squall/files/squall-demo.mp4 $STAGE/files/squall-demo.mp4
[ -d /var/www/squall/as-submitted ] && cp -a /var/www/squall/as-submitted $STAGE/
rm -rf /var/www/squall.old && mv /var/www/squall /var/www/squall.old && mv $STAGE /var/www/squall && rm -rf /var/www/squall.old
echo "$(date -u) published live=${LIVE:-none} daily=${DAILY:-none}"
