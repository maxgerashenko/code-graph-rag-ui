"""PageRank, call communities and issue lists for the HTML graph view.

The viewer/ dashboard computed these from exported files with a separate
script; the page `cgr view` serves computes them from the graph it is about
to draw, so every refresh shows them for the current graph. PageRank and the
communities come from the CALLS edges between functions and methods; the
issue lists come from the same collectors as `cgr dead-code` and
`cgr duplicates`.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import PurePosixPath

import networkx as nx
from loguru import logger

from . import constants as cs
from .dead_code import collect_dead_code
from .duplicates import collect_duplicates, default_duplicates_config
from .types_defs import DeadCodeConfig, GraphQueryClient

ViewNode = dict[str, object]
ViewEdge = Mapping[str, object]

# What `cgr dead-code` reports with no options.
_DEAD_CODE_DEFAULTS = DeadCodeConfig(
    include_tests=True,
    include_classes=False,
    root_decorators=frozenset(d.lower() for d in cs.DEFAULT_ROOT_DECORATORS),
    entry_points=(),
)


def _pagerank(
    node_ids: Sequence[object], calls: Sequence[tuple[object, object]]
) -> dict[object, float]:
    # Power iteration by hand: networkx's pagerank needs scipy, which cgr
    # does not otherwise install. Dangling functions (calling nothing) spread
    # their rank evenly, as in networkx.
    count = len(node_ids)
    if not count:
        return {}
    out: dict[object, list[object]] = defaultdict(list)
    for source, target in calls:
        out[source].append(target)
    rank = dict.fromkeys(node_ids, 1.0 / count)
    damping = cs.VIEWER_PAGERANK_DAMPING
    for _ in range(cs.VIEWER_PAGERANK_MAX_ITERATIONS):
        dangling = sum(rank[node] for node in node_ids if node not in out)
        base = (1.0 - damping) / count + damping * dangling / count
        nxt = dict.fromkeys(node_ids, base)
        for source, targets in out.items():
            share = damping * rank[source] / len(targets)
            for target in targets:
                nxt[target] += share
        delta = sum(abs(nxt[node] - rank[node]) for node in node_ids)
        rank = nxt
        if delta < cs.VIEWER_PAGERANK_TOLERANCE * count:
            break
    return rank


def _top_folder(paths: Iterable[str]) -> tuple[str, int]:
    # Tests call the code they test, so they land in its community and can
    # outnumber it; the folder that names a community is its app code's,
    # unless the community is nothing but tests.
    paths = list(paths)
    app = [path for path in paths if not _is_test_path(path)]
    paths = app or paths
    folders = [
        str(PurePosixPath(path).parent) if "/" in path else cs.VIEWER_ROOT_FOLDER
        for path in paths
    ]
    if not folders:
        return cs.VIEWER_ROOT_FOLDER, 0
    folder, hits = Counter(folders).most_common(1)[0]
    return folder, round(100 * hits / len(folders))


def _is_test_path(path: str) -> bool:
    parts = PurePosixPath(path).parts
    name = parts[-1] if parts else ""
    return bool(
        set(parts[:-1]) & cs.VIEWER_TEST_DIRS
        or name.startswith(cs.VIEWER_TEST_FILE_PREFIX)
        or any(marker in name for marker in cs.VIEWER_TEST_FILE_MARKERS)
    )


def _paths_by_owner(
    nodes: Sequence[ViewNode], edges: Sequence[ViewEdge]
) -> dict[object, str]:
    # A function or method often carries no path of its own; it lives in
    # the file or class that DEFINES it, so its path is found up that chain.
    own = {
        node[cs.VIEWER_KEY_ID]: str(node.get(cs.VIEWER_KEY_PATH) or "")
        for node in nodes
    }
    parent = {
        edge[cs.VIEWER_KEY_TARGET]: edge[cs.VIEWER_KEY_SOURCE]
        for edge in edges
        if edge[cs.VIEWER_KEY_KIND] in cs.VIEWER_DEFINES_EDGES
    }
    resolved: dict[object, str] = {}
    for node_id in own:
        current: object = node_id
        for _ in range(cs.VIEWER_PATH_OWNER_DEPTH):
            if own.get(current):
                resolved[node_id] = own[current]
                break
            if current not in parent:
                break
            current = parent[current]
    return resolved


def add_call_analysis(
    nodes: Sequence[ViewNode], edges: Sequence[ViewEdge]
) -> dict[str, object]:
    """Tag each function and method among `nodes` with its PageRank and call
    community, and return the page's summary of them."""
    functions = {
        node[cs.VIEWER_KEY_ID]: node
        for node in nodes
        if node.get(cs.VIEWER_KEY_LABEL) in cs.VIEWER_FUNCTION_LABELS
    }
    calls = list(
        dict.fromkeys(
            (edge[cs.VIEWER_KEY_SOURCE], edge[cs.VIEWER_KEY_TARGET])
            for edge in edges
            if edge[cs.VIEWER_KEY_KIND] == cs.VIEWER_CALLS
            and edge[cs.VIEWER_KEY_SOURCE] in functions
            and edge[cs.VIEWER_KEY_TARGET] in functions
        )
    )
    ids = list(functions)
    paths = _paths_by_owner(nodes, edges)
    for node_id, value in _pagerank(ids, calls).items():
        functions[node_id][cs.VIEWER_KEY_PAGERANK] = round(value, 6)

    graph = nx.Graph()
    graph.add_nodes_from(ids)
    graph.add_edges_from((s, t) for s, t in calls if s != t)
    found = (
        nx.community.louvain_communities(graph, seed=cs.VIEWER_COMMUNITY_SEED)
        if graph.number_of_edges()
        else []
    )
    # Only groups that call each other are communities; a lone function is
    # its own group of one and would only bury the list.
    groups = sorted(
        (sorted(group, key=str) for group in found if len(group) > 1),
        key=lambda group: (-len(group), str(group[0])),
    )
    communities: list[dict[str, object]] = []
    for index, members in enumerate(groups):
        folder, share = _top_folder(paths.get(m, "") for m in members)
        for member in members:
            functions[member][cs.VIEWER_KEY_COMMUNITY] = index
        communities.append(
            {
                cs.VIEWER_KEY_ID: index,
                cs.VIEWER_KEY_SIZE: len(members),
                cs.VIEWER_KEY_FOLDER: folder,
                cs.VIEWER_KEY_FOLDER_SHARE: share,
            }
        )
    modularity = (
        round(nx.community.modularity(graph, found), 3)
        if graph.number_of_edges()
        else 0.0
    )
    return {
        cs.VIEWER_KEY_FUNCTIONS: len(ids),
        cs.VIEWER_KEY_CALL_EDGES: len(calls),
        cs.VIEWER_KEY_MODULARITY: modularity,
        cs.VIEWER_KEY_COMMUNITIES: communities,
    }


def collect_issues(
    ingestor: GraphQueryClient, projects: Sequence[str]
) -> dict[str, list[dict[str, object]]]:
    """Dead code and duplicate groups, as `cgr dead-code` and
    `cgr duplicates` report them with their defaults, by qualified name."""
    dead: list[dict[str, object]] = []
    duplicates: list[dict[str, object]] = []
    for project in projects:
        # One project's failed scan leaves its lists empty; it must not take
        # the whole page down with it.
        try:
            dead.extend(
                {
                    cs.VIEWER_KEY_QN: str(row.get(cs.KEY_QUALIFIED_NAME) or ""),
                    cs.VIEWER_KEY_LABEL: str(row.get(cs.KEY_LABEL) or ""),
                }
                for row in collect_dead_code(ingestor, project, _DEAD_CODE_DEFAULTS)
            )
        except Exception as error:
            logger.debug(cs.VIEWER_ISSUES_FAILED.format(project=project, error=error))
        try:
            duplicates.extend(
                {
                    cs.VIEWER_KEY_KIND: group["kind"],
                    cs.VIEWER_KEY_MEMBERS: [
                        member["qualified_name"] for member in group["members"]
                    ],
                }
                for group in collect_duplicates(
                    ingestor, project, default_duplicates_config()
                )
            )
        except Exception as error:
            logger.debug(cs.VIEWER_ISSUES_FAILED.format(project=project, error=error))
    return {cs.VIEWER_KEY_DEAD: dead, cs.VIEWER_KEY_DUPLICATES: duplicates}


def add_issues(
    nodes: Sequence[ViewNode], issues: Mapping[str, list[dict[str, object]]]
) -> dict[str, list[object]]:
    """Resolve the issue lists to the nodes the page draws, and mark them."""
    by_qn = {node[cs.VIEWER_KEY_QN]: node for node in nodes if cs.VIEWER_KEY_QN in node}
    dead_ids: list[object] = []
    for row in issues.get(cs.VIEWER_KEY_DEAD, []):
        if (node := by_qn.get(row[cs.VIEWER_KEY_QN])) is not None:
            node[cs.VIEWER_KEY_DEAD] = True
            dead_ids.append(node[cs.VIEWER_KEY_ID])
    groups: list[object] = []
    for group in issues.get(cs.VIEWER_KEY_DUPLICATES, []):
        members = group[cs.VIEWER_KEY_MEMBERS]
        names = members if isinstance(members, list) else []
        # A member the page does not draw (a truncated view) is left out; a
        # group with one member left is no longer a duplicate on the page.
        drawn = [by_qn[qn] for qn in names if qn in by_qn]
        if len(drawn) < 2:
            continue
        for node in drawn:
            node[cs.VIEWER_KEY_DUPLICATE] = len(groups)
        groups.append(
            {
                cs.VIEWER_KEY_KIND: group[cs.VIEWER_KEY_KIND],
                cs.VIEWER_KEY_MEMBERS: [node[cs.VIEWER_KEY_ID] for node in drawn],
            }
        )
    return {cs.VIEWER_KEY_DEAD: dead_ids, cs.VIEWER_KEY_DUPLICATES: groups}
