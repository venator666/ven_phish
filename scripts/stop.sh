#!/usr/bin/env bash
# Stop processes recorded in .pids/ (server + tunnel). Data is never deleted.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_DIR="$ROOT/.pids"

shopt -s nullglob
pids=()
for f in "$PID_DIR"/*.pid; do
  pids+=("$(cat "$f")")
  rm -f "$f"
done

if [ ${#pids[@]} -eq 0 ]; then
  echo "[stop] tidak ada pidfile"
  exit 0
fi

for pid in "${pids[@]}"; do
  kill "$pid" 2>/dev/null || true
done

for ((i = 0; i < 10; i++)); do
  alive=0
  for pid in "${pids[@]}"; do
    kill -0 "$pid" 2>/dev/null && alive=1
  done
  [ "$alive" -eq 0 ] && break
  sleep 0.5
done

for pid in "${pids[@]}"; do
  kill -9 "$pid" 2>/dev/null || true
done
echo "[stop] done"
