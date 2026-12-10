#!/usr/bin/env bash
# Start VenPhish: FastAPI server + optional Cloudflare quick tunnel.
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
ADMIN_HOST="$(env_val ADMIN_HOST)"; ADMIN_HOST="${ADMIN_HOST:-127.0.0.1}"
ADMIN_PORT="$(env_val ADMIN_PORT)"; ADMIN_PORT="${ADMIN_PORT:-1337}"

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

# Public instance: what the tunnel exposes (clone pages + spear link).
uvicorn app.main:public_app --host "$HOST" --port "$PORT" > "$LOG_DIR/server.log" 2>&1 &
echo $! > "$PID_DIR/server.pid"
echo "[start] public server: http://localhost:$PORT (pid $(cat "$PID_DIR/server.pid"))"

# Admin instance: dashboard, /ws, /data. Loopback only, never tunneled.
uvicorn app.main:app --host "$ADMIN_HOST" --port "$ADMIN_PORT" > "$LOG_DIR/admin.log" 2>&1 &
echo $! > "$PID_DIR/admin.pid"
echo "[start] admin server: http://$ADMIN_HOST:$ADMIN_PORT (pid $(cat "$PID_DIR/admin.pid"))"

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

echo "[start] dashboard: http://$ADMIN_HOST:$ADMIN_PORT/dashboard"
echo "[start] Ctrl+C untuk berhenti"
wait
