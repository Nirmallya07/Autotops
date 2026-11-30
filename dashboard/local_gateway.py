#!/usr/bin/env python3
import hmac
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

HOST = "127.0.0.1"
PORT = int(os.environ.get("GATEWAY_PORT", "8765"))
UPSTREAM = os.environ.get("DASHBOARD_INTERNAL_URL", "http://127.0.0.1:8000")
TOKEN = os.environ.get("AUTOTOPS_GATEWAY_TOKEN", "")

if len(TOKEN) < 32:
    raise SystemExit("AUTOTOPS_GATEWAY_TOKEN must contain at least 32 characters.")

def allowed_path(method, path):
    if method == "GET":
        return (
            path in ("/api/status", "/api/health")
            or re.fullmatch(r"/api/incidents/INC-[A-Za-z0-9_-]+", path)
        )
    if method == "POST":
        return path in ("/api/demo/crash", "/api/demo/oom")
    return False

class Handler(BaseHTTPRequestHandler):
    def reply(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_request(self):
        supplied = self.headers.get("Authorization", "")
        if not hmac.compare_digest(supplied, "Bearer " + TOKEN):
            return self.reply(401, {"ok": False, "message": "Unauthorized"})

        parsed = urlsplit(self.path)
        if parsed.query or not allowed_path(self.command, parsed.path):
            return self.reply(404, {"ok": False, "message": "Not found"})

        body = b""
        if self.command == "POST":
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return self.reply(400, {"ok": False, "message": "Invalid content length"})
            if size > 1024 * 1024:
                return self.reply(413, {"ok": False, "message": "Request too large"})
            body = self.rfile.read(size) if size else b""

        request = Request(
            UPSTREAM.rstrip("/") + parsed.path,
            data=body if self.command == "POST" else None,
            headers={"Content-Type": "application/json"},
            method=self.command,
        )
        try:
            with urlopen(request, timeout=120) as response:
                result = response.read()
                self.send_response(response.status)
                self.send_header("Content-Type", response.headers.get("Content-Type", "application/json"))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(result)))
                self.end_headers()
                self.wfile.write(result)
        except HTTPError as error:
            result = error.read()
            self.send_response(error.code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(result)))
            self.end_headers()
            self.wfile.write(result)
        except (URLError, TimeoutError) as error:
            self.reply(502, {"ok": False, "message": "Local dashboard unavailable", "detail": str(error)})

    do_GET = handle_request
    do_POST = handle_request

    def log_message(self, fmt, *args):
        pass

if __name__ == "__main__":
    print(f"Authenticated AutoTops gateway listening on {HOST}:{PORT}")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
