#!/bin/bash
# Live run: start the recorder, run 50 members on ~10 GPUs, mirror the coordinator's status to the page every 3 s,
# destroy one GPU on purpose mid-run, then publish. Usage: live.sh <date> <run_id> <budget>
set -u
D=$1; RUN=$2; BUDGET=${3:-1.50}
cd /root/squall/app && set -a && . /root/squall/.env && set +a
PY=/root/squall/.venv/bin/python
WWW=/var/www/squall/data
mkdir -p /root/squall/rec/$RUN
( while true; do
    [ -e /root/squall/runs/$RUN/status.json ] && cp /root/squall/runs/$RUN/status.json $WWW/live-status.tmp && mv $WWW/live-status.tmp $WWW/live-status.json
    grep -q '"ev": "manifest"' /root/squall/runs/$RUN.out 2>/dev/null && break
    sleep 3
  done ) &
SYNC=$!
PW=${PW:-playwright} nohup node deploy/record.js https://squall.38-49-216-59.sslip.io/ /root/squall/rec/$RUN 60 > /root/squall/rec/$RUN/record.log 2>&1 &
REC=$!
sleep 8
$PY -u -m squall.cli run --date $D --members 50 --gpus ${GPUS:-8} --budget $BUDGET --max-minutes 45 --max-dph 0.30 \
  --kill-after 20 --prep-dir /var/www/squall/files/prep --towns-ij /root/squall/towns/towns_ij.npy --run-id $RUN --out /root/squall/runs > /root/squall/runs/$RUN.out 2>&1
wait $SYNC
echo $RUN > /root/squall/LIVE_RUN
deploy/publish.sh
wait $REC
cat /root/squall/rec/$RUN/record.log
echo LIVE_DONE
