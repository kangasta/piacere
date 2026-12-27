"""Local preview server."""

import socket
import sys
import tempfile
import threading
from collections.abc import Callable
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from piacere.config import ConfigError, load_site
from piacere.generator import build_site


class _PreviewHandler(SimpleHTTPRequestHandler):
    """Serve the built site, rebuilding it whenever the page is loaded."""

    def __init__(self, *args, rebuild: Callable[[], None], **kwargs):
        self._rebuild = rebuild
        super().__init__(*args, **kwargs)

    def send_head(self):
        if urlsplit(self.path).path in ("/", "/index.html"):
            try:
                self._rebuild()
            except (ConfigError, OSError) as error:
                print(f"error: {error}", file=sys.stderr)
                self.send_error(500, "Build failed", str(error))
                return None
        return super().send_head()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def create_server(
    config: Path, output_dir: Path, bind: str, port: int
) -> ThreadingHTTPServer:
    """Build the site to output_dir and return a server for previewing it."""
    lock = threading.Lock()

    def rebuild() -> None:
        with lock:
            # Taking a screenshot on every page load would be slow
            build_site(
                load_site(config), config.parent, output_dir, screenshot=False
            )

    rebuild()

    # Resolve the address first to support both IPv4 and IPv6.
    family, _, _, _, address = socket.getaddrinfo(
        bind, port, type=socket.SOCK_STREAM, flags=socket.AI_PASSIVE
    )[0]

    class Server(ThreadingHTTPServer):
        address_family = family

    handler = partial(
        _PreviewHandler, directory=str(output_dir), rebuild=rebuild
    )
    return Server(address[:2], handler)


def serve(config: Path, bind: str, port: int) -> None:
    """Preview the site until interrupted."""
    with tempfile.TemporaryDirectory(prefix="piacere-") as output_dir:
        with create_server(config, Path(output_dir), bind, port) as server:
            host, actual_port = server.server_address[:2]
            host = f"[{host}]" if ":" in host else host
            print(
                f"Previewing {config} at http://{host}:{actual_port}/\n"
                "Refresh the page to see changes. Press Ctrl+C to stop.",
                flush=True,
            )
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print()
