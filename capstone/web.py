"""Web page for the Parking Pass Assistant.

    .venv/bin/python capstone/web.py
    then open http://localhost:8000

A small server on this computer serves the page (static/index.html) and calls Claude.
The API key stays here, in this process: it is never sent to the browser. The server
only accepts connections from this computer.

Requests sent from the page are real use, so they are logged to runs/log.jsonl, the
same as the command line. Changes are saved to the data folder.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import anthropic

from parking import DEFAULT_DATA, LOG_FILE, ParkingError, handle_request, load_api_key
from passes import Desk, Store, nice, parse_date

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_REQUEST_CHARS = 2000


class App:
    """What the request handler needs: the data folder and one Claude client."""

    def __init__(self, data_dir: Path, client: anthropic.Anthropic | None):
        self.data_dir = data_dir
        self.client = client

    def people(self) -> dict:
        return Store.load(self.data_dir).people

    def schedule(self, user: str, today: date) -> dict:
        """The booking window, day by day, as seen by one user. Reads the data only; no Claude call."""
        store = Store.load(self.data_dir)
        if user not in store.people:
            raise ValueError(f"{user!r} is not in people.json.")
        desk = Desk(store, user, today)
        start, end = desk.window()
        weeks, d = [], start
        while d <= end:
            week = []
            for i in range(1, 6):  # Monday to Friday of this Sunday-start week
                day = d + timedelta(days=i)
                key = day.isoformat()
                taken = store.passes.get(key, [])
                waiting = store.waitlist.get(key, [])
                week.append({
                    "date": key,
                    "label": f"{day:%a} {day:%b} {day.day}",
                    "past": day < today,
                    "problem": desk.day_problem(day),
                    "taken": len(taken),
                    "slots": store.slots,
                    "mine": user in taken,
                    "waitlisted": any(e["name"] == user for e in waiting),
                    "waitlist_length": len(waiting),
                })
            weeks.append(week)
            d += timedelta(weeks=1)
        mine = desk.my_passes()
        return {"window": f"{nice(start)} to {nice(end)}", "weeks": weeks,
                "role": mine["role"], "passes": mine["passes"], "waitlist": mine["waitlist"],
                "denials": mine["denials"]}

    def ask(self, user: str, today: date, request: str) -> dict:
        if self.client is None:
            self.client = anthropic.Anthropic(api_key=load_api_key())
        return handle_request(request, user, today, self.data_dir, self.client, log_file=LOG_FILE)


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # keep the terminal quiet except for errors
            pass

        def send_json(self, status: int, body: dict) -> None:
            data = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            url = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                if url.path in ("/", "/index.html"):
                    page = (STATIC_DIR / "index.html").read_bytes()
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(page)))
                    self.end_headers()
                    self.wfile.write(page)
                elif url.path == "/api/people":
                    self.send_json(HTTPStatus.OK, app.people())
                elif url.path == "/api/schedule":
                    self.send_json(HTTPStatus.OK, app.schedule(q.get("user", ""), parse_date(q.get("today", ""))))
                else:
                    self.send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})
            except ValueError as e:
                self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(e)})

        def do_POST(self):
            if urlparse(self.path).path != "/api/request":
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})
                return
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(min(length, 20000)) or b"{}")
                user = str(body.get("user", ""))
                request = str(body.get("request", "")).strip()
                today = parse_date(str(body.get("today", "")))
                if user not in app.people():
                    raise ValueError(f"{user!r} is not in people.json.")
                if not request:
                    raise ValueError("Type a request first.")
                if len(request) > MAX_REQUEST_CHARS:
                    raise ValueError(f"Please keep requests under {MAX_REQUEST_CHARS} characters.")
            except (ValueError, json.JSONDecodeError) as e:
                self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(e)})
                return
            try:
                result = app.ask(user, today, request)
            except ParkingError as e:
                self.send_json(HTTPStatus.BAD_GATEWAY, {"error": str(e)})
                return
            self.send_json(HTTPStatus.OK, result)

    return Handler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Web page for the Parking Pass Assistant.")
    parser.add_argument("--port", type=int, default=8000, help="Port to serve on (default: 8000).")
    parser.add_argument("--data", default=str(DEFAULT_DATA), help="Folder of data files (default: capstone/data).")
    args = parser.parse_args(argv)

    data_dir = Path(args.data)
    if not data_dir.is_dir():
        print(f"Error: data folder not found: {data_dir}", file=sys.stderr)
        return 1
    try:
        client = anthropic.Anthropic(api_key=load_api_key())  # fail now, not on the first request
    except ParkingError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    # 127.0.0.1: only this computer can connect. One request at a time, so the data
    # files are never written by two requests at once.
    server = HTTPServer(("127.0.0.1", args.port), make_handler(App(data_dir, client)))
    print(f"Parking Pass Assistant: open http://localhost:{args.port}  (Ctrl-C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
