#!/usr/bin/env python3
"""Serve the mapping UI with disk-backed reservation and geocoding caches."""

from __future__ import annotations

import json
import os
import sqlite3
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse
from urllib.request import Request, urlopen


ROOT = Path(__file__).parent
DATABASE = ROOT / "cache.sqlite3"
POR_ENDPOINT = "http://operations-node-red.captain.hart.local/reservations/{start}/{end}"
NOMINATIM_ENDPOINT = "https://nominatim.openstreetmap.org/search?q={query}&format=jsonv2&limit=1&countrycodes=us"


def connection() -> sqlite3.Connection:
    database = sqlite3.connect(DATABASE)
    database.execute("CREATE TABLE IF NOT EXISTS reservations (range_key TEXT PRIMARY KEY, response TEXT NOT NULL)")
    database.execute("CREATE TABLE IF NOT EXISTS geocodes (query TEXT PRIMARY KEY, response TEXT)")
    return database


def cached_response(table: str, key: str, url: str) -> tuple[object, bool]:
    column = "range_key" if table == "reservations" else "query"
    with connection() as database:
        row = database.execute(f"SELECT response FROM {table} WHERE {column} = ?", (key,)).fetchone()
        if row is not None:
            return (json.loads(row[0]) if row[0] else None), True
        request = Request(url, headers={"User-Agent": "Rental-Res-Mapping/1.0 (internal analytics)"})
        with urlopen(request, timeout=60) as response:
            payload = json.load(response)
        database.execute(f"INSERT INTO {table} ({column}, response) VALUES (?, ?)", (key, json.dumps(payload)))
        return payload, False


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        parameters = parse_qs(parsed.query)
        try:
            if parsed.path == "/api/reservations":
                start, end = parameters.get("start", [""])[0], parameters.get("end", [""])[0]
                if not start or not end:
                    self.send_error(400, "start and end are required")
                    return
                payload, cache_hit = cached_response("reservations", f"{start}:{end}", POR_ENDPOINT.format(start=start, end=end))
                self.send_json(payload, cache_hit)
                return
            if parsed.path == "/api/geocode":
                query = parameters.get("q", [""])[0].strip().upper()
                if not query:
                    self.send_error(400, "q is required")
                    return
                payload, cache_hit = cached_response("geocodes", query, NOMINATIM_ENDPOINT.format(query=quote(query)))
                self.send_json(payload, cache_hit)
                return
        except Exception as error:
            self.send_error(502, str(error))
            return
        super().do_GET()

    def send_json(self, payload: object, cache_hit: bool) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Cache", "HIT" if cache_hit else "MISS")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    ThreadingHTTPServer(("", port), Handler).serve_forever()