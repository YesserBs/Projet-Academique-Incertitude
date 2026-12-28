import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

# Permet `import backend...` depuis la racine du dépôt
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


class FakeServer:
    """Faux fournisseur HTTP : comportement réglable, dernière requête mémorisée."""

    def __init__(self):
        self.behavior = {}
        self.last = None
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _handle(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
                try:
                    body = json.loads(raw) if raw else None
                except ValueError:
                    body = None
                outer.last = {"method": self.command, "path": self.path, "body": body,
                              "headers": {k.lower(): v for k, v in self.headers.items()}}
                b = outer.behavior
                if b.get("sleep"):
                    time.sleep(b["sleep"])
                payload = b.get("body", "")
                if isinstance(payload, (dict, list)):
                    payload = json.dumps(payload)
                self.send_response(b.get("status", 200))
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                try:
                    self.wfile.write(payload.encode())
                except BrokenPipeError:
                    pass

            do_POST = _handle
            do_GET = _handle

        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_port}/v1/chat/completions"
        self.base = f"http://127.0.0.1:{self.httpd.server_port}"

    def set(self, status=200, body="", sleep=0):
        self.behavior = {"status": status, "body": body, "sleep": sleep}


@pytest.fixture
def server():
    s = FakeServer()
    yield s
    s.httpd.shutdown()
