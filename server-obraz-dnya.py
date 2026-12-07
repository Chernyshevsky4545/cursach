#!/usr/bin/env python3
"""Local web server for Obraz Dnya; keeps the Pollinations secret key server-side."""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from pathlib import Path
import os

BASE = Path(__file__).resolve().parent
HTML_FILE = BASE / "obraz-dnya-pollinations-local.html"

class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.path = "/" + HTML_FILE.name
            return super().do_GET()
        if parsed.path == "/api/image":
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
    if not os.environ.get("POLLINATIONS_API_KEY"):
        raise SystemExit("Set POLLINATIONS_API_KEY to your NEW secret key before starting.")
    print("Open http://127.0.0.1:8000")
    ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
