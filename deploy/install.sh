#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $EUID == 0 ]] || { echo "Run with sudo"; exit 1; }
/usr/bin/python3 -c 'import sys, zoneinfo; assert sys.version_info >= (3,10); zoneinfo.ZoneInfo("America/New_York")'
systemctl --version >/dev/null
test -d /run/systemd/system
umask 077
if [[ ! -e /etc/fiancegym.env ]]; then
  printf 'NOTION_ROOT=\nNOTION_TOKEN=\n' > /etc/fiancegym.env
  echo "Fill /etc/fiancegym.env locally on the server, then rerun."
  exit 1
fi
chmod 600 /etc/fiancegym.env
for key in NOTION_ROOT NOTION_TOKEN; do
  grep -q "^$key=." /etc/fiancegym.env || { echo "Missing $key"; exit 1; }
done
if ! id fiancegym >/dev/null 2>&1; then
  useradd --system --user-group --home-dir /var/lib/fiancegym --shell /usr/sbin/nologin fiancegym
fi
install -d -m 755 /opt/fiancegym
release=$(mktemp -d /opt/fiancegym/release.XXXXXXXX)
chmod 755 "$release"
install -m 644 analyst.py dot.py ledger.py market.py notion_sync.py research.py engine.js paper.js ui.js research.js index.html "$release/"
install -m 644 deploy/fiancegym.service /etc/systemd/system/fiancegym.service
ln -s "$release" "$release.next"
mv -Tf "$release.next" /opt/fiancegym/current
systemctl daemon-reload
systemctl enable fiancegym.service
systemctl restart fiancegym.service
systemctl is-active fiancegym.service
