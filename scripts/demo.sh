#!/usr/bin/env bash
# One command from a fresh checkout to the running prototype on http://localhost:8000
# (Windows 11 + Git Bash, Linux, macOS). Re-runnable: it only installs or builds what is missing.
#
#   scripts/demo.sh                 # set up if needed, then start
#   scripts/demo.sh --rebuild       # also reinstall packages and rebuild the frontend
#   DSP_PORT=8010 scripts/demo.sh   # another port
#
# The demo users eng1 (engineer) and appr1 (approver) share one password, which you choose on the
# first run (prompted, or DSP_NEW_PASSWORD). There are no default passwords.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${DSP_PORT:-8000}"
REBUILD=0
[[ "${1:-}" == "--rebuild" ]] && REBUILD=1

say() { printf '\n==> %s\n' "$*"; }
die() { printf '\nError: %s\n' "$*" >&2; exit 1; }

# --- Python 3.12 virtual environment ---------------------------------------------------------
VENV="$ROOT/backend/.venv"
if [[ -x "$VENV/Scripts/python.exe" ]]; then PY="$VENV/Scripts/python.exe"
elif [[ -x "$VENV/bin/python" ]]; then PY="$VENV/bin/python"
else
  say "Creating the Python 3.12 virtual environment (backend/.venv)"
  if command -v py >/dev/null 2>&1; then py -3.12 -m venv "$VENV"
  elif command -v python3.12 >/dev/null 2>&1; then python3.12 -m venv "$VENV"
  else die "Python 3.12 not found. Install it from python.org, then re-run."
  fi
  if [[ -x "$VENV/Scripts/python.exe" ]]; then PY="$VENV/Scripts/python.exe"; else PY="$VENV/bin/python"; fi
  REBUILD=1
fi
if [[ $REBUILD == 1 ]] || ! "$PY" -c "import app" >/dev/null 2>&1; then
  say "Installing backend packages"
  "$PY" -m pip install --quiet --upgrade pip
  "$PY" -m pip install --quiet -e "$ROOT/backend[dev]"
fi

# --- Frontend build (served by the backend on the same port) ----------------------------------
command -v npm >/dev/null 2>&1 || die "npm not found. Install Node.js 22 or later, then re-run."
if [[ $REBUILD == 1 || ! -f "$ROOT/frontend/dist/index.html" ]]; then
  say "Building the frontend"
  (cd "$ROOT/frontend" && { [[ -d node_modules && $REBUILD == 0 ]] || npm ci --no-audit --no-fund; } \
    && npm run build)
fi

# --- Database, demo users and the empty DSP-DEMO project --------------------------------------
cd "$ROOT/backend"
say "Preparing the database and demo users"
"$PY" -m app.cli setup-demo

# --- Run --------------------------------------------------------------------------------------
say "DataSheet Pilot is starting on http://localhost:$PORT  (Ctrl+C to stop)"
echo "    Sign in as eng1 (engineer) or appr1 (approver). Demo files: datasets/synthetic/v1/"
echo "    Demo script: docs/JUDGES-README.md, section 3."
exec "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT"
