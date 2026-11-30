#!/usr/bin/env bash
# ABC 전체 실행: Next(3000) + 실시간 서버(8765) + Caddy 프록시(8080) + (옵션) cloudflared 빠른 HTTPS 터널
# usage: scripts/start-all.sh [--tunnel]
set -u
APP=/workspace/abc-app; SF=${SHOTFORM_DIR:-/workspace/shotform-demo}; BIN=${ABC_BIN:-/workspace/abc-tools/bin}; LOG=/workspace/abc-logs
mkdir -p $LOG
up() { curl -s -o /dev/null -m 2 "$1"; }
if ! up http://127.0.0.1:3000/; then
  (cd $APP && PORT=3000 nohup npx next start -p 3000 > $LOG/next.log 2>&1 &)
fi
if ! up http://127.0.0.1:8765/live/health; then
  (cd $SF && nohup venv/bin/python -u live/server.py > $LOG/live.log 2>&1 &)
fi
if ! up http://127.0.0.1:8080/live/health; then
  (nohup $BIN/caddy run --config $APP/scripts/Caddyfile --adapter caddyfile > $LOG/caddy.log 2>&1 &)
fi
if [ "${1:-}" = "--tunnel" ]; then
  pkill -f "cloudflared tunnel" 2>/dev/null; sleep 1
  (nohup $BIN/cloudflared tunnel --no-autoupdate --protocol http2 --url http://127.0.0.1:8080 > $LOG/tunnel.log 2>&1 &)
  for i in $(seq 1 60); do
    U=$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' $LOG/tunnel.log | head -1)
    [ -n "$U" ] && { echo "$U" > $LOG/tunnel_url.txt; echo "HTTPS: $U"; break; }
    sleep 1
  done
fi
