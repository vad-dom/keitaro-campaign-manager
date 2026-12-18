#!/bin/sh
set -eu

LOCK_SHA="$(sha256sum package-lock.json | awk '{ print $1 }')"
MARKER="node_modules/.package-lock.sha256"

if [ -d node_modules ] && [ -f "$MARKER" ] && [ "$(cat "$MARKER")" = "$LOCK_SHA" ]; then
  echo "node_modules matches package-lock.json; skipping npm ci"
else
  echo "Installing frontend dependencies with npm ci..."
  npm ci
  mkdir -p node_modules
  printf '%s' "$LOCK_SHA" >"$MARKER"
fi

exec npm run dev -- --host 0.0.0.0 --port 5173