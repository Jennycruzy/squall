#!/bin/bash
# Copy the small receipts of each run into evidence/ and write the sha256 list. Usage: evidence.sh <run_id>...
set -eu
cd /root/squall/app
PY=/root/squall/.venv/bin/python
set -a; . /root/squall/.env; set +a
$VASTAI --api-key $VAST_API_KEY show invoices --raw > /root/squall/invoices.json 2>/dev/null
$PY -c "
import json, sys
from squall.receipts import bill_from_invoices
print(json.dumps(bill_from_invoices(json.load(open('/root/squall/invoices.json')), ['/root/squall/runs/' + r for r in sys.argv[1:]])))" "$@"
for R in "$@"; do
  SRC=/root/squall/runs/$R; DST=evidence/runs/$R
  mkdir -p $DST/gpu
  cp $SRC/manifest.json $SRC/events.jsonl $DST/
  [ -e $SRC/bill.json ] && cp $SRC/bill.json $DST/
  [ -e $SRC/scores.json ] && cp $SRC/scores.json $DST/
  cp $SRC/hosts/*.gpu.csv $DST/gpu/ 2>/dev/null || true
  ( cd $SRC/raw && sha256sum * ) > $DST/outputs.sha256 2>/dev/null || true
done
[ -e /root/squall/runs/record/scores.json ] && mkdir -p evidence/record && cp /root/squall/runs/record/scores.json evidence/record/scores.json
$PY -c "
import json, glob, os
from squall.receipts import busy_hours, write_manifest
runs = sorted(d for d in glob.glob('/root/squall/runs/*') if os.path.isdir(d) and os.path.exists(d + '/manifest.json'))
json.dump(busy_hours(runs), open('evidence/gpu_busy.json', 'w'), indent=1)
write_manifest('evidence')
"
$PY -m squall.cli verify --evidence evidence
