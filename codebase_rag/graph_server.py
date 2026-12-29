"""Serve the HTML graph view over HTTP, rebuilt from the graph on every load.

`cgr view` runs this: the page is the one `cgr export -o graph.html` writes,
but each request reads the graph again, so a refresh in the browser shows what
the latest `cgr start` or `cgr watch` wrote, with no file to re-export.
"""

from __future__ import annotations

import html
import socket
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from loguru import logger

from . import constants as cs

PageRenderer = Callable[[], str]

_ASSET_DIR = Path(__file__).parent / "viewer"


def make_handler(render: PageRenderer) -> type[BaseHTTPRequestHandler]:
    class GraphViewHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self._respond(send_body=True)

        def do_HEAD(self) -> None:
            self._respond(send_body=False)

        def _respond(self, send_body: bool) -> None:
            path = urlsplit(self.path).path
            if asset := cs.VIEWER_SERVER_ASSETS.get(path):
                name, content_type = asset
                body = (_ASSET_DIR / name).read_bytes()
                self._send_bytes(HTTPStatus.OK, body, content_type, send_body)
                return
            if path not in cs.VIEWER_SERVER_PAGE_PATHS:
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
                    cs.VIEWER_SERVER_ERROR_PAGE.format(message=html.escape(message)),
                    send_body,
                )
                return
            self._send(HTTPStatus.OK, page, send_body)

        def _send(self, status: HTTPStatus, page: str, send_body: bool) -> None:
            self._send_bytes(
                status,
                page.encode(cs.ENCODING_UTF8),
                cs.VIEWER_SERVER_CONTENT_TYPE,
                send_body,
            )

        def _send_bytes(
            self, status: HTTPStatus, body: bytes, content_type: str, send_body: bool
        ) -> None:
            self.send_response(status)
            self.send_header(cs.VIEWER_SERVER_HEADER_CONTENT_TYPE, content_type)
            self.send_header(cs.VIEWER_SERVER_HEADER_CONTENT_LENGTH, str(len(body)))
            # Every load must read the graph again, not a cached copy.
            self.send_header(
                cs.VIEWER_SERVER_HEADER_CACHE_CONTROL, cs.VIEWER_SERVER_NO_STORE
            )
            self.end_headers()
            if send_body:
                self.wfile.write(body)

        def log_message(self, format: str, *args: str | int) -> None:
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
    # A server on every interface answers on loopback too, and the browser on
    # this machine cannot open 0.0.0.0 everywhere.
    local = cs.VIEWER_SERVER_LOOPBACK | cs.VIEWER_SERVER_ANY_HOST
    shown = cs.VIEWER_SERVER_LOCALHOST if host in local else host
    if ":" in shown:
        shown = cs.VIEWER_SERVER_IPV6_HOST.format(host=shown)
    return cs.VIEWER_SERVER_URL.format(host=shown, port=port)


def lan_urls(server: HTTPServer) -> list[str]:
    """Where another device on the network opens the page, when the server
    listens on every interface: the machine's LAN address, which can change,
    and its Bonjour name, which survives that."""
    address, port = server.server_address[:2]
    if str(address) not in cs.VIEWER_SERVER_ANY_HOST:
        return []
    urls: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(cs.VIEWER_SERVER_ROUTE_PROBE)
            lan_ip = probe.getsockname()[0]
        urls.append(cs.VIEWER_SERVER_URL.format(host=lan_ip, port=port))
    except OSError:
        # No route (offline): there is no LAN address to show.
        pass
    if name := socket.gethostname().split(".")[0]:
        host = name + cs.VIEWER_SERVER_MDNS_SUFFIX
        urls.append(cs.VIEWER_SERVER_URL.format(host=host, port=port))
    return urls
