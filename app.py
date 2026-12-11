#!/usr/bin/env python3
"""
Alloy Chart — Compositional control in melting & casting.

Run:   python app.py
Then the program opens in your web browser at  http://127.0.0.1:8765
Works completely offline. Needs only Python 3.8+ (no extra packages).

Front end : static/index.html, static/style.css, static/app.js
Back end  : this server + the calculation engine in engine/
"""

import json
import os
import re
import socket
import sys
import threading
import webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

from engine import calculate, suggest, library_payload, InputError
from engine.library import ALL_ADDITIONS
from engine.calculator import parse_additions

ROOT = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(ROOT, "static")
DATA = os.path.join(ROOT, "data")
CUSTOM_FILE = os.path.join(DATA, "custom_master_alloys.json")
HOST = "127.0.0.1"
PORT = 8765

MIME = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8", ".svg": "image/svg+xml",
        ".png": "image/png", ".ico": "image/x-icon", ".json": "application/json"}

_lock = threading.Lock()


# ---------------------------------------------------------------- custom alloys
def load_custom():
    try:
        with open(CUSTOM_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def save_custom(items):
    os.makedirs(DATA, exist_ok=True)
    tmp = CUSTOM_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2)
    os.replace(tmp, CUSTOM_FILE)


def full_library():
    lib = library_payload()
    custom = load_custom()
    for c in custom:
        c["group"] = "custom"
    lib["additions"] = lib["additions"] + custom
    return lib


# ---------------------------------------------------------------- HTTP handler
class Handler(BaseHTTPRequestHandler):
    server_version = "Alloy Chart/1.0"

    def log_message(self, fmt, *args):   # keep the console tidy
        pass

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 2_000_000:
            raise InputError("Request too large.")
        raw = self.rfile.read(n) if n else b"{}"
        try:
            return json.loads(raw.decode("utf-8"))
        except ValueError:
            raise InputError("Malformed request.")

    # ---- GET
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/library":
            return self._send(200, full_library())
        if path in ("/", ""):
            path = "/index.html"
        fpath = os.path.normpath(os.path.join(STATIC, path.lstrip("/")))
        if not fpath.startswith(STATIC + os.sep) or not os.path.isfile(fpath):
            return self._send(404, {"error": "Not found"})
        with open(fpath, "rb") as f:
            data = f.read()
        self._send(200, data, MIME.get(os.path.splitext(fpath)[1], "application/octet-stream"))

    # ---- POST
    def do_POST(self):
        path = urlparse(self.path).path
        try:
            body = self._json_body()
            if path == "/api/calculate":
                return self._send(200, calculate(body))
            if path == "/api/suggest":
                lib = full_library()["additions"]
                base = body.get("base") or {}
                res = suggest(base.get("element"), body.get("target") or {}, lib,
                              base_payload=base,
                              extra={"recovery": body.get("recovery") or {}})
                return self._send(200, res)
            if path == "/api/custom/save":
                item = body.get("item") or {}
                parse_additions([{**item, "mode": "calc"}])          # validates
                name = str(item.get("name") or "").strip()
                if not name:
                    raise InputError("Give the master alloy a name.")
                with _lock:
                    items = load_custom()
                    cid = item.get("id")
                    if not cid or not str(cid).startswith("custom-"):
                        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "alloy"
                        existing = {c["id"] for c in items} | {a["id"] for a in ALL_ADDITIONS}
                        cid, n = f"custom-{slug}", 2
                        while cid in existing:
                            cid, n = f"custom-{slug}-{n}", n + 1
                    clean = {"id": cid, "name": name, "balance": item["balance"],
                             "composition": {k: float(v) for k, v in (item.get("composition") or {}).items()
                                             if float(v) > 0},
                             "note": str(item.get("note") or "Custom master alloy"), "group": "custom"}
                    items = [c for c in items if c["id"] != cid] + [clean]
                    save_custom(items)
                return self._send(200, {"ok": True, "item": clean})
            if path == "/api/custom/delete":
                cid = body.get("id")
                with _lock:
                    items = [c for c in load_custom() if c["id"] != cid]
                    save_custom(items)
                return self._send(200, {"ok": True})
            return self._send(404, {"error": "Unknown endpoint"})
        except InputError as exc:
            return self._send(200, {"ok": False, "error_type": "input", "message": str(exc)})
        except Exception as exc:  # pragma: no cover - safety net
            return self._send(500, {"ok": False, "error_type": "server",
                                    "message": f"Unexpected error: {exc}"})


def _free_port(start):
    for p in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((HOST, p))
                return p
            except OSError:
                continue
    raise SystemExit("No free port found.")


def main():
    port = _free_port(PORT)
    httpd = ThreadingHTTPServer((HOST, port), Handler)
    url = f"http://{HOST}:{port}/"
    print("=" * 60)
    print("  Alloy Chart — melt charge calculator")
    print(f"  Running at: {url}")
    print("  (Keep this window open. Press Ctrl+C to stop.)")
    print("=" * 60)
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
