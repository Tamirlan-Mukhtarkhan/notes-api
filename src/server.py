import os
import json
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

NOTES = ["buy milk", "walk the dog", "write code"]
GREETING = os.environ.get("GREETING", "notes api")

REQUESTS = Counter(
    "http_requests_total", "HTTP requests served", ["method", "route", "code"]
)
DURATION = Histogram(
    "http_request_duration_seconds", "HTTP request duration in seconds", ["method", "route"]
)

KNOWN_ROUTES = {"/healthz", "/", "/notes", "/notes/count", "/metrics"}


class Handler(BaseHTTPRequestHandler):
    code = 500

    def _route(self):
        # the route, not the URL: /notes/42 and /notes/43 are the same route
        path = self.path.split("?", 1)[0]
        if path in KNOWN_ROUTES:
            return path
        if path.startswith("/notes/"):
            return "/notes/{id}"
        return "unmatched"

    def _timed(self, handler):
        start = time.perf_counter()
        self.code = 500
        try:
            handler()
        finally:
            route = self._route()
            REQUESTS.labels(self.command, route, str(self.code)).inc()
            DURATION.labels(self.command, route).observe(time.perf_counter() - start)

    def do_GET(self):
        self._timed(self._get)

    def do_POST(self):
        self._timed(self._post)

    def do_DELETE(self):
        self._timed(self._delete)

    def _get(self):
        if self.path == "/healthz":
            self._send(200, b"ok")
        elif self.path == "/":
            self._send(200, GREETING.encode())
        elif self.path == "/notes":
            self._send(200, json.dumps(NOTES).encode())
        elif self.path == "/notes/count":
            self._send(200, str(len(NOTES)).encode())
        elif self.path == "/metrics":
            self._send(200, generate_latest(), CONTENT_TYPE_LATEST)
        else:
            self._send(404, b"not found")

    def _post(self):
        if self.path == "/notes":
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw)
                text = data.get("text", "").strip()
            except Exception:
                text = ""
            if not text:
                self._send(400, b"text required")
                return
            NOTES.append(text)
            self._send(201, json.dumps(NOTES).encode())
        else:
            self._send(404, b"not found")

    def _delete(self):
        if self.path.startswith("/notes/"):
            try:
                idx = int(self.path.split("/notes/")[1])
            except ValueError:
                self._send(400, b"invalid index")
                return
            if 0 <= idx < len(NOTES):
                NOTES.pop(idx)
                self._send(200, json.dumps(NOTES).encode())
            else:
                self._send(404, b"note not found")
        else:
            self._send(404, b"not found")

    def _send(self, code, body, ctype="application/json"):
        self.code = code
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def make_server(port):
    return HTTPServer(("0.0.0.0", port), Handler)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    make_server(port).serve_forever()
