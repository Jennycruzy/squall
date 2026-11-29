#!/bin/bash
# Run once at the judging cutoff (Mon 30 Nov 00:00 PT = 08:00 UTC): freeze a copy of the page at /as-submitted/.
set -eu
[ -d /var/www/squall/as-submitted ] && exit 0
T=/root/squall/as-submitted.tmp; rm -rf $T; mkdir -p $T
cp -a /var/www/squall/index.html /var/www/squall/app.js /var/www/squall/style.css /var/www/squall/data $T/
rm -f $T/data/live-status.json; echo '{"t":0}' > $T/data/live-status.json
sed -i 's|<div class="brand">Squall</div>|<div class="brand">Squall <span class="muted" style="font-weight:400">· as submitted, 30 Nov 2026 00:00 PT · <a href="/">today'"'"'s page</a></span></div>|' $T/index.html
mv $T /var/www/squall/as-submitted
echo "$(date -u) frozen"
