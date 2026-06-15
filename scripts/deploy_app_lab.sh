#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

SOURCE_FILE="${APP_LAB_SOURCE_FILE:-app_lab/pigeon_servo_app/main.py}"
LOCAL_SOURCE="$REPO_ROOT/$SOURCE_FILE"

if [[ -z "${UNO_Q_HOST:-}" ]]; then
  echo "UNO_Q_HOST is required, e.g. arduino@192.168.1.50" >&2
  exit 2
fi

if [[ -z "${APP_LAB_REMOTE_DIR:-}" ]]; then
  echo "APP_LAB_REMOTE_DIR is required, e.g. /path/to/app-lab/app" >&2
  exit 2
fi

if [[ ! -f "$LOCAL_SOURCE" ]]; then
  echo "Source file not found: $LOCAL_SOURCE" >&2
  exit 2
fi

REMOTE_MAIN="$APP_LAB_REMOTE_DIR/main.py"

echo "Deploying $LOCAL_SOURCE to $UNO_Q_HOST:$REMOTE_MAIN"
ssh "$UNO_Q_HOST" "mkdir -p '$APP_LAB_REMOTE_DIR'"
scp "$LOCAL_SOURCE" "$UNO_Q_HOST:$REMOTE_MAIN"

if [[ -n "${APP_LAB_RESTART_CMD:-}" ]]; then
  echo "Running restart command on $UNO_Q_HOST"
  ssh "$UNO_Q_HOST" "$APP_LAB_RESTART_CMD"
else
  echo "Deploy complete. No restart command was provided."
fi
