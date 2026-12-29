#!/usr/bin/env bash
# Serve prototypeRAG's code graph with `cgr view`, for this Mac and an iPad.
# Usage: ./run.sh [port]                 reindex, then serve (default port 8010)
#        SKIP_INDEX=1 ./run.sh [port]    serve the graph already indexed
# `cgr view` listens on every interface here and prints the "local network"
# URLs; open one in Safari on the iPad and Add to Home Screen. The graph is
# read again on every page load, so after a reindex just refresh.
# On macOS it also publishes http://code-graph.local:<port>/ over Bonjour
# (VIEWER_NAME=other-name changes it), so the iPad link does not depend on
# the Mac's own name. The name goes away when this script stops.
set -euo pipefail

VIEWER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$VIEWER_DIR")"
PROTOTYPE_RAG_PATH="${PROTOTYPE_RAG_PATH:-/Users/max/Documents/GitHub/prototypeRAG}"
PORT="${1:-8010}"

if [ "${SKIP_INDEX:-}" != "1" ]; then
  echo "== indexing prototypeRAG =="
  uv run --project "$REPO_DIR" cgr start --repo-path "$PROTOTYPE_RAG_PATH" --update-graph --clean
fi

VIEWER_NAME="${VIEWER_NAME:-code-graph}"
LAN_IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true)"
DNS_SD_PID=""
if command -v dns-sd >/dev/null 2>&1 && [ -n "$LAN_IP" ]; then
  # -P registers a host name for an address as well as the service, which a
  # plain -R cannot; it lasts as long as this process does.
  dns-sd -P "Code Graph" _http._tcp local "$PORT" "$VIEWER_NAME.local" "$LAN_IP" path=/ \
    >/dev/null 2>&1 &
  DNS_SD_PID=$!
  trap 'kill "$DNS_SD_PID" 2>/dev/null || true' EXIT
  echo "== also at http://$VIEWER_NAME.local:$PORT/ (use this one on the iPad) =="
fi

uv run --project "$REPO_DIR" cgr view --repo-path "$PROTOTYPE_RAG_PATH" \
  --host 0.0.0.0 --port "$PORT"
