#!/usr/bin/env bash
# Serve prototypeRAG's code graph with `cgr view`, for this Mac and an iPad.
# Usage: ./run.sh [port]                 reindex, then serve (default port 8010)
#        SKIP_INDEX=1 ./run.sh [port]    serve the graph already indexed
# `cgr view` listens on every interface here and prints the "local network"
# URLs; open one in Safari on the iPad and Add to Home Screen. The graph is
# read again on every page load, so after a reindex just refresh.
set -euo pipefail

VIEWER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$VIEWER_DIR")"
PROTOTYPE_RAG_PATH="${PROTOTYPE_RAG_PATH:-/Users/max/Documents/GitHub/prototypeRAG}"
PORT="${1:-8010}"

if [ "${SKIP_INDEX:-}" != "1" ]; then
  echo "== indexing prototypeRAG =="
  uv run --project "$REPO_DIR" cgr start --repo-path "$PROTOTYPE_RAG_PATH" --update-graph --clean
fi

exec uv run --project "$REPO_DIR" cgr view --repo-path "$PROTOTYPE_RAG_PATH" \
  --host 0.0.0.0 --port "$PORT"
