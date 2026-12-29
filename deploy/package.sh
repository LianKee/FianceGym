#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
out=$(mktemp --suffix=.tar.gz)
tar -czf "$out" analyst.py dot.py ledger.py market.py notion_sync.py research.py engine.js paper.js ui.js research.js index.html deploy/{install.sh,fiancegym.service,README.md}
echo "$out"
