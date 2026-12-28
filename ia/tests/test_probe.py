"""Tests de la sonde avec un faux serveur local : aucun quota API consommé."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import llm_probe as p

SECRET = "sk-SECRET-123"


class Handler(BaseHTTPRequestHandler):
    behavior = {}

    def log_message(self, *a):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        b = self.behavior
        if b.get("sleep"):
            time.sleep(b["sleep"])
        body = b.get("body", "")
        if isinstance(body, (dict, list)):
            body = json.dumps(body)
        self.send_response(b.get("status", 200))
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        try:
            self.wfile.write(body.encode())
        except BrokenPipeError:  # le client a abandonné (test de timeout)
            pass


@pytest.fixture
def server():
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/v1/chat/completions", Handler
    srv.shutdown()


def ok_body(text="Paris", model="m-x"):
    return {"model": model, "choices": [{"message": {"content": text}}]}


def call(url, key=SECRET, model="m", timeout=5):
    return p.chat(url, key, model, "q", timeout, "test")


def test_success(server):
    url, h = server
    h.behavior = {"status": 200, "body": ok_body("Paris", "m-x")}
    r = call(url)
    assert (r.answer, r.model, r.provider) == ("Paris", "m-x", "test")


def test_missing_key_no_request():
    with pytest.raises(p.ProbeError) as e:
        call("http://127.0.0.1:1/", key=None)
    assert e.value.code == p.MISSING_KEY


@pytest.mark.parametrize("status,code", [
    (401, p.AUTH), (402, p.INSUFFICIENT_CREDITS), (403, p.AUTH), (404, p.MODEL_NOT_FOUND), (429, p.RATE_LIMIT),
    (400, p.BAD_REQUEST), (500, p.PROVIDER_ERROR), (503, p.PROVIDER_ERROR),
])
def test_http_errors(server, status, code):
    url, h = server
    h.behavior = {"status": status, "body": {"error": {"message": "boom"}}}
    with pytest.raises(p.ProbeError) as e:
        call(url)
    assert e.value.code == code


def test_key_never_leaks_in_error(server):
    url, h = server
    h.behavior = {"status": 401, "body": {"error": {"message": f"bad key {SECRET}"}}}
    with pytest.raises(p.ProbeError) as e:
        call(url)
    assert SECRET not in e.value.message


def test_timeout(server):
    url, h = server
    h.behavior = {"status": 200, "body": ok_body(), "sleep": 1.0}
    with pytest.raises(p.ProbeError) as e:
        call(url, timeout=0.2)
    assert e.value.code == p.TIMEOUT


def test_network_error():
    with pytest.raises(p.ProbeError) as e:
        call("http://127.0.0.1:1/v1/chat/completions")  # port fermé
    assert e.value.code == p.NETWORK


@pytest.mark.parametrize("body", ["pas du json", {"choices": []}, {"x": 1},
                                  {"choices": [{"message": {"content": "  "}}]}])
def test_malformed_response(server, body):
    url, h = server
    h.behavior = {"status": 200, "body": body}
    with pytest.raises(p.ProbeError) as e:
        call(url)
    assert e.value.code == p.BAD_RESPONSE
