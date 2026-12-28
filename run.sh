#!/usr/bin/env bash
# RISE — Rapid Image Similarity Engine (Linux & macOS launcher)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

export PYTHONDONTWRITEBYTECODE=1

echo "============================================"
echo "  RISE - Rapid Image Similarity Engine"
echo "  http://127.0.0.1:${PORT:-6243}"
echo "============================================"

if command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
elif command -v python >/dev/null 2>&1; then
    PYTHON_BIN="python"
else
    echo "[ERROR] Python 3.10+ not found. Please install Python 3 first."
    exit 1
fi

# Prefer local .venv if present
if [ -x "$SCRIPT_DIR/.venv/bin/python" ]; then
    PYTHON_BIN="$SCRIPT_DIR/.venv/bin/python"
fi

if ! "$PYTHON_BIN" -B -c "import flask, flask_cors, PIL, imagehash, numpy" >/dev/null 2>&1; then
    echo "Installing dependencies from requirements.txt..."
    "$PYTHON_BIN" -m pip install -r requirements.txt --quiet
fi

echo
echo "Starting server... (Press Ctrl+C to stop)"
exec "$PYTHON_BIN" -B app.py
