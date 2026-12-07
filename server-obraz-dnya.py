#!/usr/bin/env python3
"""Local web server for Obraz Dnya; keeps the Pollinations secret key server-side."""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from pathlib import Path
import os
import time
from threading import Lock

BASE = Path(__file__).resolve().parent
HTML_FILE = BASE / "obraz-dnya-pollinations-local.html"
os.chdir(BASE)  # Serve the HTML file from the repository directory

# Simple per-IP cooldown to reduce accidental API-credit abuse on a public site.
_last_request = {}
_rate_lock = Lock()
COOLDOWN_SECONDS = 12

class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.path = "/" + HTML_FILE.name
            return super().do_GET()
        if parsed.path == "/healthz":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"ok")
            return
        if parsed.path == "/api/image":
            client_ip = self.client_address[0]
            now = time.time()
            with _rate_lock:
                previous = _last_request.get(client_ip, 0)
                if now - previous < COOLDOWN_SECONDS:
                    self.send_error(429, "Please wait before generating another image")
                    return
                _last_request[client_ip] = now
            key = os.environ.get("POLLINATIONS_API_KEY", "").strip()
            if not key:
                self.send_error(503, "Set POLLINATIONS_API_KEY before starting the server")
                return
            params = parse_qs(parsed.query)
            prompt = params.get("prompt", [""])[0][:1800]
            seed = params.get("seed", ["1"])[0]
            if not prompt:
                self.send_error(400, "Missing prompt")
                return
            url = "https://gen.pollinations.ai/image/" + quote(prompt, safe="")
            url += "?width=768&height=960&seed=" + quote(seed, safe="") + "&model=black-forest-labs/flux.1-schnell&nologo=true"
            req = Request(url, headers={"Authorization": "Bearer " + key, "Accept": "image/*"})
            try:
                with urlopen(req, timeout=120) as response:
                    data = response.read()
                    content_type = response.headers.get("Content-Type", "image/jpeg")
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
            except HTTPError as e:
                detail = e.read(500).decode("utf-8", "replace")
                print(f"Pollinations HTTP {e.code}: {detail}")
                self.send_error(e.code, "Pollinations request failed; check key, permissions and balance")
            except (URLError, TimeoutError) as e:
                print(f"Pollinations connection error: {e}")
                self.send_error(502, "Could not connect to Pollinations")
            return
        return super().do_GET()

    def log_message(self, fmt, *args):
        # Do not log query strings, which include prompts.
        print("%s - %s" % (self.address_string(), fmt % args))

if __name__ == "__main__":
    if not HTML_FILE.exists():
        raise SystemExit(f"Missing {HTML_FILE.name}")
    host = "0.0.0.0"
    port = int(os.environ.get("PORT", "8000"))
    if not os.environ.get("POLLINATIONS_API_KEY", "").strip():
        print("WARNING: POLLINATIONS_API_KEY is not set; the website will load, but image generation will return HTTP 503.", flush=True)
    print(f"Starting web server on {host}:{port}", flush=True)
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Web server is listening on {host}:{port}", flush=True)
    server.serve_forever()
