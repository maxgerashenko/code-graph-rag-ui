"""Serve the HTML graph view over HTTP, rebuilt from the graph on every load.

`cgr view` runs this: the page is the one `cgr export -o graph.html` writes,
but each request reads the graph again, so a refresh in the browser shows what
the latest `cgr start` or `cgr watch` wrote, with no file to re-export.
"""

from __future__ import annotations

import html
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit

from loguru import logger

from . import constants as cs

PageRenderer = Callable[[], str]


def make_handler(render: PageRenderer) -> type[BaseHTTPRequestHandler]:
    class GraphViewHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self._respond(send_body=True)

        def do_HEAD(self) -> None:
            self._respond(send_body=False)

        def _respond(self, send_body: bool) -> None:
            if urlsplit(self.path).path not in cs.VIEWER_SERVER_PAGE_PATHS:
                self._send(HTTPStatus.NOT_FOUND, cs.VIEWER_SERVER_NOT_FOUND, send_body)
                return
            try:
                page = render()
            except Exception as error:
                # The browser shows the one line; the traceback is for debugging.
                logger.opt(exception=error).debug(
                    cs.VIEWER_SERVER_RENDER_FAILED.format(error=error)
                )
                message = cs.VIEWER_SERVER_RENDER_FAILED.format(error=error)
                self._send(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    f"<p>{html.escape(message)}</p>",
                    send_body,
                )
                return
            self._send(HTTPStatus.OK, page, send_body)

        def _send(self, status: HTTPStatus, page: str, send_body: bool) -> None:
            body = page.encode(cs.ENCODING_UTF8)
            self.send_response(status)
            self.send_header("Content-Type", cs.VIEWER_SERVER_CONTENT_TYPE)
            self.send_header("Content-Length", str(len(body)))
            # Every load must read the graph again, not a cached copy.
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if send_body:
                self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            # http.server writes each request to stderr; that would interleave
            # with the console output, so requests go to the debug log only.
            logger.debug(format % args)

    return GraphViewHandler


def create_server(host: str, port: int, render: PageRenderer) -> HTTPServer:
    # One request at a time: each one reads the whole graph, and a burst of
    # refreshes should queue rather than open many Memgraph sessions at once.
    return HTTPServer((host, port), make_handler(render))


def server_url(server: HTTPServer) -> str:
    address, port = server.server_address[:2]
    host = address.decode() if isinstance(address, bytes | bytearray) else str(address)
    shown = cs.VIEWER_SERVER_LOCALHOST if host in cs.VIEWER_SERVER_LOOPBACK else host
    if ":" in shown:
        shown = f"[{shown}]"
    return f"http://{shown}:{port}/"
