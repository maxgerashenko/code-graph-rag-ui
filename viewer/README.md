# Code graph viewer

A standalone web UI on top of `cgr`'s graph export. Lives entirely in this
folder — nothing outside `viewer/` is touched, so it stays out of the way of
the forked `code-graph-rag` code.

It shows PageRank ("god nodes"), Leiden/Louvain communities, and dead-code /
duplicate / security overlays for a target repo (e.g. `prototypeRAG`), as an
interactive Sigma.js graph.

## 1. Set up this repo's `cgr`

From the repo root (not `viewer/`):

```bash
uv sync --extra treesitter-full
```

## 2. Point `cgr` at your prototypeRAG checkout and export the graph

```bash
cd viewer
uv run --project .. cgr start --repo-path /path/to/prototypeRAG --update-graph --clean
uv run --project .. cgr export -o data/graph.json --repo-path /path/to/prototypeRAG
# optional, for the dead-code / duplicate overlays:
uv run --project .. cgr dead-code --repo-path /path/to/prototypeRAG --format json > data/dead-code.json
uv run --project .. cgr duplicates --repo-path /path/to/prototypeRAG --format json > data/duplicates.json
```

## 3. Install the viewer's own dependencies

```bash
cd viewer
uv venv .venv
uv pip install -r requirements.txt --python .venv/bin/python
```

## 4. Compute PageRank + communities

```bash
.venv/bin/python analyze.py
```

Writes `data/analysis.json`. Flags: `--include-tests`, `--resolution 0.3`
(smaller = fewer, bigger communities), `--test-pattern` (repeatable).
Heuristic call edges that point into test files are always dropped; the rest
are kept and tagged `resolution: "heuristic"` for the UI's dashed-edge toggle.

## 5. Run the server

```bash
# optional: lets node detail show a source snippet
export PROTOTYPE_RAG_PATH=/path/to/prototypeRAG
.venv/bin/uvicorn server:app --reload --port 8000
```

Open http://localhost:8000.

## Open it on an iPad (or any device on the same Wi-Fi)

`./run.sh` reindexes prototypeRAG and then runs `cgr view`, the graph server
built into `cgr`, on every network interface (port 8010 by default). This
serves the `cgr view` page, which has the dashboard's values built in: the
Communities and Issues panel on the right, PageRank and community in a node's
details, and the function, community and modularity counts in the header.
The dashboard above still runs on its own with step 5.
`SKIP_INDEX=1 ./run.sh` skips the reindex. It is the same as:

```bash
uv run --project .. cgr view --repo-path /path/to/prototypeRAG --host 0.0.0.0 --port 8010
```

It prints where to open it:

```
Graph view at http://localhost:8010/ (refresh the page to reload the graph)
On another device on this network: http://192.168.1.191:8010/
On another device on this network: http://Maxs-MacBook-Pro.local:8010/
```

`run.sh` also publishes `http://code-graph.local:8010/` over Bonjour while it
runs (set `VIEWER_NAME` for another name), so the link does not depend on what
the Mac is called. It points at the Mac's address when run.sh started, so
restart run.sh after the Mac joins another network.

On the iPad:

1. Open http://code-graph.local:8010/ in Safari (or one of the "another
   device" URLs).
2. Tap Share, then **Add to Home Screen**, then **Add**.
3. Open the new Code Graph icon. It runs full screen, without Safari's
   address bar.

The page reads the graph on every load, so after a reindex (`cgr start`, or
`cgr watch` running in another terminal) pull down or reopen the app to see
it. The layout fits an iPad mini in both orientations: the node details become
a bottom sheet in portrait, controls are finger-sized, and there is no hover
card. Drag to pan, pinch to zoom, tap a node to light up its neighbourhood,
and tap empty space to clear it.

The Mac must stay awake and on the same network. If the iPad cannot connect,
check that macOS's firewall allows incoming connections for Python. There is
no sign-in: anyone on the network can open the page while it runs.

## Re-running after a fix

```bash
uv run --project .. cgr start --repo-path /path/to/prototypeRAG --update-graph
uv run --project .. cgr export -o data/graph.json --repo-path /path/to/prototypeRAG
.venv/bin/python analyze.py
```

Reload the page (the server re-reads `data/` on the next request after a
restart — restart `uvicorn` too, or hit it hard enough; it caches in memory).

## Notes

- Communities default to networkx's built-in Louvain (BSD, no extra
  dependency). To use true Leiden instead, `uv pip install graspologic`
  (MIT) into `viewer/.venv` — `analyze.py` picks it up automatically if
  importable.
- `data/*.json` is gitignored; only this README, the scripts and `web/` are
  meant to be committed.
