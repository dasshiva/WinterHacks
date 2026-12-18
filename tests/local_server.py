"""
Run the whole app locally: the web app + the real Lambda handler, with an
in-memory fake instead of DynamoDB. No AWS, no cost, data vanishes on exit.

Run from the project folder:
    python3 -m tests.local_server            # empty, start from the Welcome screen
    python3 -m tests.local_server --demo     # plus GEY-DEMO, planned for ~10 min from now

Then open http://localhost:8787
"""

import argparse
import datetime as dt
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from api import handler
from tests.fake_store import FakeStore
from tests.seed_demo import DEMO_CODE, RESIDENTS, default_switch_on, seed

WEB = Path(__file__).resolve().parent.parent / "web"
PORT = 8787

# The app normally calls the real function URL; locally, call ourselves.
LOCAL_CONFIG = b'export const API_URL = "";\n'


def seed_demo(store, switch_on=None):
    """The same GEY-DEMO group tests.seed_demo makes on AWS, but in memory."""
    switch_on = switch_on or default_switch_on()
    seed(store, switch_on, dt.datetime.now(handler.IST).date(), temp_c=6)
    return DEMO_CODE, switch_on


class Handler(BaseHTTPRequestHandler):
    def _api(self, method):
        url = urlsplit(self.path)
        length = int(self.headers.get("content-length") or 0)
        event = {
            "rawPath": url.path,
            "requestContext": {"http": {"method": method}},
            "queryStringParameters": dict(parse_qsl(url.query)) or None,
            "body": self.rfile.read(length).decode() if length else None,
            "isBase64Encoded": False,
        }
        resp = handler.lambda_handler(event, None)
        body = resp["body"].encode()
        self.send_response(resp["statusCode"])
        for k, v in resp["headers"].items():
            self.send_header(k, v)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _static(self, path):
        if path == "/js/config.js":
            body, ctype = LOCAL_CONFIG, "text/javascript"
        else:
            file = (WEB / path.lstrip("/")).resolve()
            if path == "/":
                file = WEB / "index.html"
            if WEB not in file.parents and file != WEB / "index.html" or not file.is_file():
                return False
            body = file.read_bytes()
            ctype = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            if file.suffix == ".js":
                ctype = "text/javascript"
        self.send_response(200)
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(body)))
        self.send_header("cache-control", "no-store")
        self.end_headers()
        self.wfile.write(body)
        return True

    def do_GET(self):
        path = urlsplit(self.path).path
        if path.startswith("/groups"):
            self._api("GET")
        elif not self._static(path):
            self.send_error(404)

    def do_POST(self):
        self._api("POST")

    def log_message(self, fmt, *args):
        if "/groups" in self.path:   # keep the log to API calls
            print(f"  {self.command} {self.path} -> {args[1] if len(args) > 1 else ''}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="add a demo group with a week of history")
    parser.add_argument("--switch-on", help="HH:MM the demo geyser switches on (default: ~10 min from now)")
    args = parser.parse_args()

    handler.store = FakeStore()
    print(f"Geyser Roster running locally at http://localhost:{PORT}  (Ctrl+C to stop)")
    if args.demo:
        code, switch_on = seed_demo(handler.store, args.switch_on)
        print(f"Demo group {code} planned, geyser on at {switch_on}. Open one window per person:")
        for name in RESIDENTS:
            print(f"  http://localhost:{PORT}/?demo&code={code}&as={name}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
