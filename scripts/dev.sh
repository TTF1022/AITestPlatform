#!/usr/bin/env bash
# 本机开发：同时启动后端 API、Celery Worker、前端 Vite。Ctrl+C 一并停止。
# 用法: ./scripts/dev.sh [--beat]
# MySQL / Redis / Milvus 需事先在 deploy/ 执行 docker compose up -d。

set -euo pipefail
set -m

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WITH_BEAT=0
PIDS=()
TAGS=()
STOPPING=0

usage() {
  cat <<'EOF'
用法: ./scripts/dev.sh [--beat]

同时启动后端 API (http://127.0.0.1:8000)、Celery Worker、前端 Vite (http://127.0.0.1:5173)。
Ctrl+C 会一并停止。--beat 额外启动 Celery Beat。

MySQL / Redis / Milvus 需事先在 deploy/ 执行 docker compose up -d。
EOF
}

for arg in "$@"; do
  case "$arg" in
    --beat) WITH_BEAT=1 ;;
    -h|--help) usage; exit 0 ;;
    *)
      echo "未知参数: $arg" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if ! command -v uv >/dev/null 2>&1; then
  echo "未找到 uv，请先安装: https://docs.astral.sh/uv/" >&2
  exit 1
fi
if ! command -v npm >/dev/null 2>&1; then
  echo "未找到 npm，请先安装 Node.js" >&2
  exit 1
fi
if [[ ! -f "$ROOT/backend/.env" ]]; then
  echo "缺少 backend/.env，请先执行: cp backend/.env.example backend/.env" >&2
  exit 1
fi

stop_all() {
  if [[ "$STOPPING" -eq 1 ]]; then
    return
  fi
  STOPPING=1
  if [[ ${#PIDS[@]} -eq 0 ]]; then
    return
  fi
  local pid
  for pid in "${PIDS[@]}"; do
    kill -TERM "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
  done
  sleep 1
  for pid in "${PIDS[@]}"; do
    kill -KILL "-$pid" 2>/dev/null || true
  done
}

on_signal() {
  echo
  echo "正在停止..."
  stop_all
}

trap on_signal INT TERM
trap stop_all EXIT

start_proc() {
  local tag="$1"
  local dir="$2"
  shift 2
  (
    cd "$dir"
    export PYTHONUNBUFFERED=1
    "$@" 2>&1 | while IFS= read -r line || [[ -n "$line" ]]; do
      printf '[%s] %s\n' "$tag" "$line"
    done
  ) &
  PIDS+=("$!")
  TAGS+=("$tag")
  disown "$!" 2>/dev/null || true
}

start_proc api "$ROOT/backend" uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
start_proc worker "$ROOT/backend" uv run celery -A app.tasks.celery_app worker -l info -Q ui,celery
if [[ "$WITH_BEAT" -eq 1 ]]; then
  start_proc beat "$ROOT/backend" uv run celery -A app.tasks.celery_app beat -l info
fi
start_proc web "$ROOT/frontend" npm run dev

echo "已启动。前端 http://127.0.0.1:5173  API http://127.0.0.1:8000  Ctrl+C 停止。"

while true; do
  if [[ "$STOPPING" -eq 1 ]]; then
    for pid in "${PIDS[@]}"; do
      wait "$pid" 2>/dev/null || true
    done
    exit 0
  else
    for i in "${!PIDS[@]}"; do
      pid="${PIDS[$i]}"
      if ! kill -0 "$pid" 2>/dev/null; then
        code=0
        wait "$pid" || code=$?
        echo "[${TAGS[$i]}] 已退出 (code ${code})，正在停止其余进程..." >&2
        stop_all
        for pid in "${PIDS[@]}"; do
          wait "$pid" 2>/dev/null || true
        done
        if [[ "$code" -eq 0 ]]; then
          code=1
        fi
        exit "$code"
      fi
    done
  fi
  sleep 0.4 || true
done
