"""`cgr view`: the HTML graph view served locally, rebuilt on every load.

`cgr export -o graph.html` writes a snapshot; after the next index it is
stale until exported again. `cgr view` serves the same page and reads the
graph per request, so a browser refresh is enough.
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from click.testing import Result
from loguru import logger
from rich.console import Console
from typer.testing import CliRunner

from codebase_rag import cli
from codebase_rag import constants as cs
from codebase_rag.cli import app
from codebase_rag.config import settings
from codebase_rag.graph_server import (
    PageRenderer,
    create_server,
    lan_urls,
    server_url,
)
from codebase_rag.types_defs import GraphData, GraphMetadata


def _graph(name: str) -> GraphData:
    return GraphData(
        nodes=[{"node_id": 1, "labels": ["Project"], "properties": {"name": name}}],
        relationships=[],
        metadata=GraphMetadata(
            total_nodes=1, total_relationships=0, exported_at="2026-12-29T00:00:00"
        ),
    )


@contextmanager
def _serving(render: PageRenderer) -> Iterator[HTTPServer]:
    server = create_server("127.0.0.1", 0, render)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _get(server: HTTPServer, path: str = "/") -> tuple[int, dict[str, str], str]:
    url = server_url(server).rstrip("/") + path
    # Straight to loopback, whatever proxy the environment sets.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=5) as response:
            return (
                response.status,
                dict(response.headers),
                response.read().decode(cs.ENCODING_UTF8),
            )
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), error.read().decode(cs.ENCODING_UTF8)


def _raw_get(server: HTTPServer, path: str) -> tuple[int, dict[str, str], bytes]:
    url = server_url(server).rstrip("/") + path
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=5) as response:
        return response.status, dict(response.headers), response.read()


class TestServer:
    def test_each_load_renders_the_page_again(self) -> None:
        pages = iter(["<p>first</p>", "<p>second</p>"])
        with _serving(lambda: next(pages)) as server:
            first = _get(server)
            second = _get(server)
        assert first[0] == second[0] == 200
        assert first[2] == "<p>first</p>"
        assert second[2] == "<p>second</p>"

    def test_the_page_is_never_cached(self) -> None:
        with _serving(lambda: "<p>page</p>") as server:
            _, headers, _ = _get(server)
        assert headers["Cache-Control"] == "no-store"
        assert headers["Content-Type"] == cs.VIEWER_SERVER_CONTENT_TYPE

    def test_index_html_and_a_query_string_serve_the_page(self) -> None:
        with _serving(lambda: "<p>page</p>") as server:
            assert _get(server, "/index.html")[2] == "<p>page</p>"
            assert _get(server, "/?t=1")[2] == "<p>page</p>"

    def test_other_paths_are_not_found_and_do_not_read_the_graph(self) -> None:
        render = MagicMock(return_value="<p>page</p>")
        with _serving(render) as server:
            status, _, _ = _get(server, "/favicon.ico")
        assert status == 404
        render.assert_not_called()

    def test_a_failed_read_is_an_escaped_error_page(self) -> None:
        def render() -> str:
            raise RuntimeError("<b>memgraph down</b>")

        with _serving(render) as server:
            status, _, body = _get(server)
        assert status == 500
        assert "&lt;b&gt;memgraph down&lt;/b&gt;" in body
        assert "<b>" not in body

    def test_the_server_stays_up_after_a_failed_read(self) -> None:
        results: Iterator[str | Exception] = iter([RuntimeError("down"), "<p>ok</p>"])

        def render() -> str:
            result = next(results)
            if isinstance(result, Exception):
                raise result
            return result

        with _serving(render) as server:
            assert _get(server)[0] == 500
            status, _, body = _get(server)
        assert (status, body) == (200, "<p>ok</p>")


class TestHomeScreenAssets:
    @pytest.mark.parametrize("path", sorted(cs.VIEWER_SERVER_ASSETS))
    def test_each_asset_is_served_with_its_type_and_without_a_graph_read(
        self, path: str
    ) -> None:
        render = MagicMock(return_value="<p>page</p>")
        with _serving(render) as server:
            status, headers, _ = _raw_get(server, path)
        assert status == 200
        assert headers["Content-Type"] == cs.VIEWER_SERVER_ASSETS[path][1]
        render.assert_not_called()

    def test_the_manifest_names_icons_the_server_has(self) -> None:
        with _serving(lambda: "") as server:
            _, _, body = _get(server, "/manifest.webmanifest")
        icons = json.loads(body)["icons"]
        assert icons
        assert {"/" + icon["src"] for icon in icons} <= set(cs.VIEWER_SERVER_ASSETS)


class TestServerUrl:
    @pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "0.0.0.0"])
    def test_loopback_is_shown_as_localhost(self, host: str) -> None:
        server = create_server(host, 0, lambda: "")
        try:
            port = server.server_address[1]
            assert server_url(server) == f"http://localhost:{port}/"
        finally:
            server.server_close()


class TestLanUrls:
    def test_a_loopback_server_has_none(self) -> None:
        server = create_server("127.0.0.1", 0, lambda: "")
        try:
            assert lan_urls(server) == []
        finally:
            server.server_close()

    def test_every_interface_gives_the_lan_address_and_local_name(self) -> None:
        server = create_server("0.0.0.0", 0, lambda: "")
        port = server.server_address[1]
        try:
            with (
                patch("codebase_rag.graph_server.socket.socket") as sock,
                patch(
                    "codebase_rag.graph_server.socket.gethostname",
                    return_value="Maxs-MacBook-Pro.lan",
                ),
            ):
                probe = sock.return_value.__enter__.return_value
                probe.getsockname.return_value = ("192.168.1.191", 50000)
                urls = lan_urls(server)
        finally:
            server.server_close()
        assert urls == [
            f"http://192.168.1.191:{port}/",
            f"http://Maxs-MacBook-Pro.local:{port}/",
        ]

    def test_no_route_still_gives_the_local_name(self) -> None:
        server = create_server("0.0.0.0", 0, lambda: "")
        try:
            with (
                patch(
                    "codebase_rag.graph_server.socket.socket",
                    side_effect=OSError("unreachable"),
                ),
                patch(
                    "codebase_rag.graph_server.socket.gethostname",
                    return_value="mac",
                ),
            ):
                urls = lan_urls(server)
        finally:
            server.server_close()
        assert urls == [f"http://mac.local:{server.server_address[1]}/"]


# --- the CLI command -------------------------------------------------------


@pytest.fixture(autouse=True)
def _isolated_output(monkeypatch: pytest.MonkeyPatch) -> Generator[None, None, None]:
    monkeypatch.setattr(cli.app_context, "console", Console(width=1000))
    monkeypatch.setattr(settings, "QUIET", settings.QUIET)
    yield
    logger.remove()


@pytest.fixture
def ingestor() -> Generator[MagicMock, None, None]:
    graph = MagicMock()
    graph.list_projects.return_value = ["alpha", "beta"]
    graph.export_graph_to_dict.return_value = _graph("alpha")
    with (
        patch("codebase_rag.cli.connect_memgraph") as connect,
        patch(
            "codebase_rag.graph_insights.collect_issues",
            return_value={"dead": [], "duplicates": []},
        ) as issues,
    ):
        connect.return_value.__enter__ = MagicMock(return_value=graph)
        connect.return_value.__exit__ = MagicMock(return_value=False)
        graph.collect_issues = issues
        yield graph


@pytest.fixture
def server() -> Generator[MagicMock, None, None]:
    # The command's own server, captured instead of run: the test calls its
    # renderer as a request would.
    fake = MagicMock()
    fake.__enter__ = MagicMock(return_value=fake)
    fake.__exit__ = MagicMock(return_value=False)
    with (
        patch("codebase_rag.graph_server.create_server", return_value=fake) as create,
        patch(
            "codebase_rag.graph_server.server_url",
            return_value="http://localhost:8765/",
        ),
        patch("codebase_rag.graph_server.lan_urls", return_value=[]),
    ):
        fake.create = create
        yield fake


def _run(args: list[str]) -> Result:
    return CliRunner().invoke(app, ["view", *args])


def _renderer(server: MagicMock) -> PageRenderer:
    return server.create.call_args.args[2]


class TestViewCommand:
    def test_prints_the_url_and_serves_until_stopped(
        self, ingestor: MagicMock, server: MagicMock
    ) -> None:
        result = _run([])
        assert result.exit_code == 0, result.output
        assert "http://localhost:8765/" in result.output
        server.serve_forever.assert_called_once()
        host, port = server.create.call_args.args[:2]
        assert (host, port) == (
            cs.VIEWER_SERVER_DEFAULT_HOST,
            cs.VIEWER_SERVER_DEFAULT_PORT,
        )

    def test_port_and_host_options_reach_the_server(
        self, ingestor: MagicMock, server: MagicMock
    ) -> None:
        result = _run(["--port", "9001", "--host", "127.0.0.1"])
        assert result.exit_code == 0, result.output
        assert server.create.call_args.args[:2] == ("127.0.0.1", 9001)

    def test_each_render_reads_the_graph_again(
        self, ingestor: MagicMock, server: MagicMock
    ) -> None:
        assert _run([]).exit_code == 0
        render = _renderer(server)
        ingestor.export_graph_to_dict.return_value = _graph("before")
        first = render()
        ingestor.export_graph_to_dict.return_value = _graph("after")
        second = render()
        assert ingestor.export_graph_to_dict.call_count == 2
        assert "<title>before" in first
        assert "<title>after" in second
        # The served page is the one an iPad can add to its Home Screen.
        assert cs.VIEWER_APP_HEAD in second

    def test_the_whole_repository_is_drawn_past_the_export_cap(
        self, ingestor: MagicMock, server: MagicMock
    ) -> None:
        # A cut graph loses the edges to every node it leaves out.
        assert cs.VIEWER_SERVER_MAX_NODES > cs.VIEWER_MAX_NODES
        with patch("codebase_rag.graph_view.build_view_data") as build:
            build.return_value = {"nodes": [], "edges": []}
            assert _run([]).exit_code == 0
            _renderer(server)()
        assert build.call_args.args[2] == cs.VIEWER_SERVER_MAX_NODES

    def test_max_nodes_cuts_the_drawn_graph(
        self, ingestor: MagicMock, server: MagicMock
    ) -> None:
        graph = _graph("alpha")
        graph["nodes"] = [
            {"node_id": i, "labels": ["Function"], "properties": {"name": f"f{i}"}}
            for i in range(3)
        ]
        ingestor.export_graph_to_dict.return_value = graph
        assert _run(["--max-nodes", "2"]).exit_code == 0
        page = _renderer(server)()
        assert '"truncated":true' in page
        assert '"shown_nodes":2' in page

    def test_repo_path_scopes_the_view_to_its_project(
        self, ingestor: MagicMock, server: MagicMock, tmp_path: Path
    ) -> None:
        with patch("codebase_rag.cli.derive_project_name", return_value="alpha"):
            result = _run(["--repo-path", str(tmp_path)])
        assert result.exit_code == 0, result.output
        _renderer(server)()
        ingestor.export_graph_to_dict.assert_called_with(["alpha"])
        ingestor.collect_issues.assert_called_with(ingestor, ["alpha"])

    def test_the_whole_graph_scans_every_indexed_project_for_issues(
        self, ingestor: MagicMock, server: MagicMock
    ) -> None:
        assert _run([]).exit_code == 0
        _renderer(server)()
        ingestor.collect_issues.assert_called_with(ingestor, ["alpha", "beta"])

    def test_an_unindexed_project_fails_before_serving(
        self, ingestor: MagicMock, server: MagicMock
    ) -> None:
        result = _run(["--project", "nope"])
        assert result.exit_code == 1
        assert "nope" in result.output
        server.create.assert_not_called()

    def test_an_empty_project_name_is_refused(
        self, ingestor: MagicMock, server: MagicMock
    ) -> None:
        result = _run(["--project", " "])
        assert result.exit_code == 1
        assert cs.CLI_ERR_VIEW_EMPTY_SCOPE in result.output
        server.create.assert_not_called()

    def test_a_port_in_use_is_one_line_not_a_traceback(
        self, ingestor: MagicMock, server: MagicMock
    ) -> None:
        server.create.side_effect = OSError(98, "Address already in use")
        result = _run(["--port", "9002"])
        assert result.exit_code == 1
        assert "cannot serve on 127.0.0.1:9002" in result.output
        assert "Traceback" not in result.output

    def test_a_network_host_warns(self, ingestor: MagicMock, server: MagicMock) -> None:
        result = _run(["--host", "0.0.0.0"])
        assert result.exit_code == 0, result.output
        assert "Warning: --host 0.0.0.0" in result.output

    def test_a_network_host_prints_where_other_devices_open_it(
        self, ingestor: MagicMock, server: MagicMock
    ) -> None:
        with patch(
            "codebase_rag.graph_server.lan_urls",
            return_value=["http://192.168.1.191:8765/"],
        ):
            result = _run(["--host", "0.0.0.0"])
        assert result.exit_code == 0, result.output
        assert "On another device on this network: http://192.168.1.191:8765/" in (
            result.output
        )

    def test_ctrl_c_stops_cleanly(self, ingestor: MagicMock, server: MagicMock) -> None:
        server.serve_forever.side_effect = KeyboardInterrupt
        result = _run([])
        assert result.exit_code == 0, result.output
        assert "Graph view stopped." in result.output
