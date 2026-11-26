#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"
export PATH="${SCRIPT_DIR}/bin:${PATH}"

PORT="${PORT:-8120}"
HOST="${HOST:-127.0.0.1}"

if [[ "${1:-}" == "--test" ]]; then
  echo "Running AiLabs verification suite..."
  python3 -m unittest discover -s tests -v
  exit 0
fi

if [[ "${1:-}" == "--cli" ]]; then
  shift
  python3 cli.py "$@"
  exit 0
fi

echo "Starting AiLabs Agentic IDE on http://${HOST}:${PORT} ..."
exec python3 "${SCRIPT_DIR}/server.py" --host "${HOST}" --port "${PORT}" "$@"
