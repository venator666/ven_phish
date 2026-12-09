#!/usr/bin/env bash
# Start CamPhish Plus: FastAPI server + optional Cloudflare quick tunnel.
# Ctrl+C stops every child process. PIDs live in .pids/, logs in data/logs/.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PID_DIR="$ROOT/.pids"
LOG_DIR="$ROOT/data/logs"
mkdir -p "$PID_DIR" "$LOG_DIR"

env_val() { [ -f .env ] && sed -n "s/^$1=//p" .env | tail -n1; }
HOST="$(env_val APP_HOST)"; HOST="${HOST:-0.0.0.0}"
PORT="$(env_val APP_PORT)"; PORT="${PORT:-8080}"

cleanup() {
  trap - INT TERM EXIT
  for f in "$PID_DIR"/*.pid; do
    [ -e "$f" ] || continue
    kill "$(cat "$f")" 2>/dev/null || true
    rm -f "$f"
  done
  wait 2>/dev/null || true
  echo "[start] stopped"
}
trap cleanup INT TERM EXIT

if [ -f "$ROOT/venv/bin/activate" ]; then
  # shellcheck disable=SC1091
  source "$ROOT/venv/bin/activate"
fi

uvicorn app.main:app --host "$HOST" --port "$PORT" > "$LOG_DIR/server.log" 2>&1 &
echo $! > "$PID_DIR/server.pid"
echo "[start] server: http://localhost:$PORT (pid $(cat "$PID_DIR/server.pid"))"

TUNNEL_URL=""
if command -v cloudflared >/dev/null 2>&1; then
  cloudflared tunnel --url "http://localhost:$PORT" > "$LOG_DIR/tunnel.log" 2>&1 &
  echo $! > "$PID_DIR/tunnel.pid"
  for ((i = 0; i < 30; i++)); do
    TUNNEL_URL="$(grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' "$LOG_DIR/tunnel.log" | head -n1 || true)"
    [ -n "$TUNNEL_URL" ] && break
    sleep 1
  done
  echo "[start] tunnel: ${TUNNEL_URL:-lihat data/logs/tunnel.log}"
else
  echo "[start] cloudflared tidak ditemukan, hanya server lokal"
fi

echo "[start] dashboard: http://localhost:$PORT/dashboard"
echo "[start] Ctrl+C untuk berhenti"
wait
