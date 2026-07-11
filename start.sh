#!/usr/bin/env bash
#
# FlipFinder dev launcher — boots the FastAPI backend and the Vite frontend
# together, and stops both cleanly on Ctrl+C.
#
#   ./start.sh
#
# On first run it creates the backend virtualenv, installs Python + npm deps,
# and reminds you to set GROQ_API_KEY. Re-runs skip setup that's already done.

set -euo pipefail

# --- resolve project root (so the script works from any directory) ---
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"
BACKEND_PORT=8000
FRONTEND_PORT=5173

info()  { printf "\033[1;36m▸ %s\033[0m\n" "$1"; }
warn()  { printf "\033[1;33m! %s\033[0m\n" "$1"; }
ok()    { printf "\033[1;32m✓ %s\033[0m\n" "$1"; }
die()   { printf "\033[1;31m✗ %s\033[0m\n" "$1" >&2; exit 1; }

# --- prerequisite checks ---
command -v python3 >/dev/null 2>&1 || die "python3 not found. Install Python 3.10+."
command -v node    >/dev/null 2>&1 || die "node not found. Install Node.js 18+."
command -v npm     >/dev/null 2>&1 || die "npm not found. Install Node.js 18+ (includes npm)."

# --- free the ports if a stale server is still holding them ---
for port in "$BACKEND_PORT" "$FRONTEND_PORT"; do
  if lsof -ti ":$port" >/dev/null 2>&1; then
    warn "Port $port in use — stopping the stale process."
    lsof -ti ":$port" | xargs kill -9 2>/dev/null || true
  fi
done

# --- backend setup ---
info "Setting up backend…"
cd "$BACKEND"
if [ ! -d ".venv" ]; then
  info "Creating virtualenv (.venv) and installing dependencies (first run may take a few minutes)…"
  python3 -m venv .venv
  # shellcheck disable=SC1091
  source .venv/bin/activate
  pip install --quiet --upgrade pip
  pip install --quiet -r requirements.txt
  ok "Backend dependencies installed."
else
  # shellcheck disable=SC1091
  source .venv/bin/activate
  ok "Backend virtualenv found."
fi

# --- GROQ_API_KEY reminder (app still boots without it, just no AI) ---
if [ -z "${GROQ_API_KEY:-}" ] && [ ! -f "$BACKEND/.env" ]; then
  warn "No GROQ_API_KEY set and no backend/.env found."
  warn "AI features need a key — copy backend/.env.example to backend/.env and add yours."
fi

# --- frontend setup ---
info "Setting up frontend…"
cd "$FRONTEND"
if [ ! -d "node_modules" ]; then
  info "Installing npm dependencies (first run)…"
  npm install --silent
  ok "Frontend dependencies installed."
else
  ok "Frontend dependencies found."
fi

# --- start both servers ---
BACK_PID=""
FRONT_PID=""

cleanup() {
  echo
  info "Shutting down…"
  [ -n "$FRONT_PID" ] && kill "$FRONT_PID" 2>/dev/null || true
  [ -n "$BACK_PID" ]  && kill "$BACK_PID"  2>/dev/null || true
  # Also clear the ports in case of orphaned children.
  lsof -ti ":$BACKEND_PORT"  2>/dev/null | xargs kill -9 2>/dev/null || true
  lsof -ti ":$FRONTEND_PORT" 2>/dev/null | xargs kill -9 2>/dev/null || true
  ok "Stopped."
}
trap cleanup INT TERM EXIT

info "Starting backend on http://localhost:$BACKEND_PORT"
cd "$BACKEND"
uvicorn main:app --reload --port "$BACKEND_PORT" &
BACK_PID=$!

info "Starting frontend on http://localhost:$FRONTEND_PORT"
cd "$FRONTEND"
npm run dev &
FRONT_PID=$!

echo
ok "FlipFinder is starting up."
printf "\033[1;35m  → Open http://localhost:%s\033[0m\n" "$FRONTEND_PORT"
printf "  (Press Ctrl+C to stop both servers.)\n\n"

# Wait until either process exits (portable to macOS bash 3.2 — no `wait -n`).
# When one dies, the loop ends and the EXIT trap runs cleanup() to stop the other.
while kill -0 "$BACK_PID" 2>/dev/null && kill -0 "$FRONT_PID" 2>/dev/null; do
  sleep 1
done
