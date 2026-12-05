#!/usr/bin/env bash
# Seeds a throw-away demo DB, starts the server, runs the headless-Chrome frontend test, stops the server.
rm -rf /tmp/fxchrome; set -e; cd "$(dirname "$0")/.."; D=$(mktemp -d); PW='Demo-Pass-9x!Qz'
export FINEXIS_ENV=demo FINEXIS_DATA_DIR=$D FINEXIS_DEMO_PASSWORD=$PW FINEXIS_PORT=8765
python3 -m scripts.seed_demo >/dev/null; python3 -m finexis.app >$D/server.log 2>&1 & SP=$!
trap "kill $SP 2>/dev/null; pkill -f fxchrome 2>/dev/null || true" EXIT; sleep 3
node tests/frontend_cdp.js http://127.0.0.1:8765 "$PW" "${1:-/tmp/fx_shots}"
