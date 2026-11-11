"""A tiny local static file server: the render browser loads the project over http (ES modules need it)."""
from __future__ import annotations

import functools
import http.server
import threading
from pathlib import Path


class _Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")      # always serve the latest scene.js
        super().end_headers()


class StaticServer:
    """Serve one folder on 127.0.0.1 at a free port, in a background thread.

        with StaticServer(project_dir) as srv:
            page.goto(srv.url("index.html"))
    """

    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self._httpd: http.server.ThreadingHTTPServer | None = None

    def start(self) -> "StaticServer":
        if self._httpd is None:
            handler = functools.partial(_Handler, directory=str(self.root))
            self._httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
            threading.Thread(target=self._httpd.serve_forever, daemon=True).start()
        return self

    @property
    def port(self) -> int:
        if self._httpd is None:
            raise RuntimeError("server not started")
        return self._httpd.server_address[1]

    def url(self, path: str = "index.html") -> str:
        return f"http://127.0.0.1:{self.port}/{Path(path).as_posix()}"

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()
