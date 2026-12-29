"""PageRank, call communities and issue lists on the graph page (`cgr view`).

The viewer/ dashboard showed these in its side panels, computed by a separate
script from exported files. The page now carries them itself.
"""

from __future__ import annotations

import json
import re
from unittest.mock import MagicMock, patch

import pytest

from codebase_rag.graph_insights import (
    add_call_analysis,
    add_issues,
    collect_issues,
)
from codebase_rag.graph_view import render_graph_html
from codebase_rag.types_defs import DeadCodeConfig, GraphData, GraphMetadata, ResultRow


def _fn(node_id: int, folder: str, label: str = "Function") -> dict[str, object]:
    return {
        "id": node_id,
        "label": label,
        "name": f"f{node_id}",
        "qn": f"p.{folder}.f{node_id}",
        "path": f"{folder}/m.py",
    }


def _calls(*pairs: tuple[int, int]) -> list[dict[str, object]]:
    return [{"s": s, "t": t, "k": "CALLS"} for s, t in pairs]


# Two triangles joined by one call: two communities.
CLUSTERS = _calls((1, 2), (2, 3), (3, 1), (4, 5), (5, 6), (6, 4), (3, 4))


class TestCallAnalysis:
    def test_pagerank_is_a_distribution_and_ranks_the_callee_of_many_first(
        self,
    ) -> None:
        nodes = [_fn(i, "a") for i in range(1, 5)]
        summary = add_call_analysis(nodes, _calls((1, 4), (2, 4), (3, 4)))
        ranks = {n["id"]: n["pr"] for n in nodes}
        assert sum(ranks.values()) == pytest.approx(1.0, abs=1e-4)
        assert max(ranks, key=lambda i: ranks[i]) == 4
        assert summary["functions"] == 4
        assert summary["call_edges"] == 3

    def test_calling_groups_become_communities_named_by_their_folder(self) -> None:
        nodes = [_fn(i, "src/a" if i <= 3 else "src/b") for i in range(1, 7)]
        summary = add_call_analysis(nodes, CLUSTERS)
        communities = summary["communities"]
        assert isinstance(communities, list)
        assert [c["size"] for c in communities] == [3, 3]
        assert {c["folder"] for c in communities} == {"src/a", "src/b"}
        assert all(c["folder_pct"] == 100 for c in communities)
        by_id = {n["id"]: n["cm"] for n in nodes}
        assert by_id[1] == by_id[2] == by_id[3] != by_id[4] == by_id[5] == by_id[6]
        assert float(str(summary["modularity"])) > 0.3

    def test_a_community_is_named_by_its_app_code_not_its_tests(self) -> None:
        # Tests call what they test and join its community, often outnumbering
        # it; "tests 73%" said nothing about what the community does.
        nodes = [_fn(1, "app/booking"), *(_fn(i, "tests") for i in (2, 3))]
        communities = add_call_analysis(nodes, _calls((2, 1), (3, 1), (2, 3)))[
            "communities"
        ]
        assert isinstance(communities, list)
        assert communities[0]["folder"] == "app/booking"

    def test_a_community_of_only_tests_keeps_its_test_folder(self) -> None:
        nodes = [_fn(i, "tests") for i in (1, 2)]
        communities = add_call_analysis(nodes, _calls((1, 2)))["communities"]
        assert isinstance(communities, list)
        assert communities[0]["folder"] == "tests"

    def test_a_function_without_a_path_takes_its_files(self) -> None:
        nodes = [
            {"id": 10, "label": "Module", "name": "m", "path": "src/x/m.py"},
            *({"id": i, "label": "Function", "name": f"f{i}"} for i in (1, 2)),
        ]
        edges = [
            {"s": 10, "t": 1, "k": "DEFINES"},
            {"s": 10, "t": 2, "k": "DEFINES"},
            *_calls((1, 2)),
        ]
        communities = add_call_analysis(nodes, edges)["communities"]
        assert isinstance(communities, list)
        assert communities[0]["folder"] == "src/x"

    def test_only_functions_and_methods_and_their_calls_count(self) -> None:
        nodes = [_fn(1, "a"), _fn(2, "a", "Method"), _fn(3, "a", "Class")]
        edges = [*_calls((1, 2), (1, 3)), {"s": 2, "t": 1, "k": "IMPORTS"}]
        summary = add_call_analysis(nodes, edges)
        assert summary["functions"] == 2
        assert summary["call_edges"] == 1
        assert "pr" not in nodes[2] and "cm" not in nodes[2]

    def test_the_same_graph_gets_the_same_communities(self) -> None:
        first = [_fn(i, "a") for i in range(1, 7)]
        second = [_fn(i, "a") for i in range(1, 7)]
        add_call_analysis(first, CLUSTERS)
        add_call_analysis(second, CLUSTERS)
        assert first == second

    def test_no_calls_is_no_communities(self) -> None:
        summary = add_call_analysis([_fn(1, "a")], [])
        assert summary["communities"] == []
        assert summary["modularity"] == 0.0


class TestIssues:
    def test_dead_code_and_duplicates_mark_the_drawn_nodes(self) -> None:
        nodes = [_fn(i, "a") for i in range(1, 4)]
        found = add_issues(
            nodes,
            {
                "dead": [{"qn": "p.a.f1", "label": "Function"}, {"qn": "gone"}],
                "duplicates": [
                    {"k": "exact", "members": ["p.a.f2", "p.a.f3"]},
                    # One member left on the page is not a duplicate there.
                    {"k": "similar", "members": ["p.a.f1", "not.drawn"]},
                ],
            },
        )
        assert found == {"dead": [1], "duplicates": [{"k": "exact", "members": [2, 3]}]}
        assert nodes[0]["dead"] is True
        assert nodes[1]["dup"] == nodes[2]["dup"] == 0
        assert "dup" not in nodes[0]

    def test_collect_issues_reads_each_project_and_survives_a_failed_scan(
        self,
    ) -> None:
        dead_rows: dict[str, list[ResultRow]] = {
            "alpha": [{"qualified_name": "alpha.x", "label": "Function"}]
        }

        def dead(
            _ingestor: MagicMock, project: str, _config: DeadCodeConfig
        ) -> list[ResultRow]:
            if project == "beta":
                raise RuntimeError("scan failed")
            return dead_rows[project]

        group = {"kind": "exact", "members": [{"qualified_name": "alpha.y"}]}
        with (
            patch("codebase_rag.graph_insights.collect_dead_code", side_effect=dead),
            patch(
                "codebase_rag.graph_insights.collect_duplicates",
                return_value=[group],
            ),
        ):
            issues = collect_issues(MagicMock(), ["alpha", "beta"])
        assert issues["dead"] == [{"qn": "alpha.x", "label": "Function"}]
        assert issues["duplicates"] == [
            {"k": "exact", "members": ["alpha.y"]},
            {"k": "exact", "members": ["alpha.y"]},
        ]


def _graph() -> GraphData:
    return GraphData(
        nodes=[
            {
                "node_id": i,
                "labels": ["Function"],
                "properties": {"name": f"f{i}", "qualified_name": f"p.f{i}"},
            }
            for i in range(1, 4)
        ],
        relationships=[
            {"from_id": 1, "to_id": 2, "type": "CALLS", "properties": {}},
            {"from_id": 2, "to_id": 3, "type": "CALLS", "properties": {}},
            {"from_id": 3, "to_id": 1, "type": "CALLS", "properties": {}},
        ],
        metadata=GraphMetadata(
            total_nodes=3, total_relationships=3, exported_at="2026-12-29T00:00:00"
        ),
    )


def _data(page: str) -> dict[str, object]:
    match = re.search(
        r'<script id="cgr-data" type="application/json">(.*?)</script>', page, re.S
    )
    assert match
    return json.loads(match.group(1))


class TestPage:
    def test_the_page_carries_the_communities_and_rank(self) -> None:
        data = _data(render_graph_html(_graph()))
        insights = data["insights"]
        assert isinstance(insights, dict)
        assert insights["functions"] == 3
        assert len(insights["communities"]) == 1
        assert "issues" not in insights
        nodes = data["nodes"]
        assert isinstance(nodes, list)
        assert all("pr" in node for node in nodes)

    def test_issues_reach_the_page_when_given(self) -> None:
        page = render_graph_html(
            _graph(), issues={"dead": [{"qn": "p.f1", "label": "Function"}]}
        )
        insights = _data(page)["insights"]
        assert isinstance(insights, dict)
        assert insights["issues"] == {"dead": [1], "duplicates": []}
