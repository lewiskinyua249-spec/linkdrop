import json
import os
import re
import secrets
import sqlite3
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parent
DATABASE = Path(os.environ.get("SHORTENER_DB", ROOT / "data.sqlite3"))
PORT = int(os.environ.get("PORT", "8080"))
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
CODE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{2,31}$")


def validate_public_base_url():
    if not PUBLIC_BASE_URL:
        return
    try:
        parsed = urlparse(PUBLIC_BASE_URL)
        parsed.port
    except ValueError as error:
        raise ValueError("PUBLIC_BASE_URL must be a valid http or https origin.") from error
    if (
        parsed.scheme.lower() not in ("http", "https")
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("PUBLIC_BASE_URL must be a valid http or https origin.")


def connect_db():
    connection = sqlite3.connect(DATABASE, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_db():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with connect_db() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS links (
                code TEXT PRIMARY KEY,
                destination TEXT NOT NULL,
                created_at TEXT NOT NULL,
                clicks INTEGER NOT NULL DEFAULT 0
            )
            """
        )


class ShortenerHandler(BaseHTTPRequestHandler):
    server_version = "Linkdrop/1.0"

    def send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        super().end_headers()

    def do_GET(self):
        if self.path == "/":
            return self.serve_asset("index.html", "text/html; charset=utf-8")
        if self.path == "/styles.css":
            return self.serve_asset("styles.css", "text/css; charset=utf-8")
        if self.path == "/app.js":
            return self.serve_asset("app.js", "text/javascript; charset=utf-8")
        if self.path == "/healthz":
            try:
                with connect_db() as connection:
                    connection.execute("SELECT 1")
            except sqlite3.Error:
                return self.send_json(503, {"status": "unavailable"})
            return self.send_json(200, {"status": "ok"})
        if self.path == "/api/links":
            with connect_db() as connection:
                links = connection.execute(
                    """
                    SELECT code, destination, created_at, clicks
                    FROM links ORDER BY created_at DESC LIMIT 100
                    """
                ).fetchall()
            return self.send_json(200, [dict(link) for link in links])

        code = self.path.lstrip("/")
        if not code or "/" in code:
            return self.send_json(404, {"error": "Short link not found."})
        with connect_db() as connection:
            link = connection.execute(
                "SELECT destination FROM links WHERE code = ?", (code,)
            ).fetchone()
            if link is None:
                return self.send_json(404, {"error": "Short link not found."})
            connection.execute(
                "UPDATE links SET clicks = clicks + 1 WHERE code = ?", (code,)
            )
        self.send_response(302)
        self.send_header("Location", link["destination"])
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def do_POST(self):
        if self.path != "/api/links":
            return self.send_json(404, {"error": "Route not found."})
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length <= 0 or content_length > 16_384:
                return self.send_json(400, {"error": "Request body is missing or too large."})
            payload = json.loads(self.rfile.read(content_length))
        except (ValueError, json.JSONDecodeError):
            return self.send_json(400, {"error": "Send a valid JSON request."})
        if not isinstance(payload, dict):
            return self.send_json(400, {"error": "Send a JSON object."})

        destination = payload.get("url")
        if not isinstance(destination, str):
            return self.send_json(400, {"error": "Enter a valid http or https URL."})
        destination = destination.strip()
        try:
            parsed = urlparse(destination)
            parsed.port
        except ValueError:
            return self.send_json(400, {"error": "Enter a valid http or https URL."})
        if (
            parsed.scheme.lower() not in ("http", "https")
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or any(character.isspace() for character in destination)
        ):
            return self.send_json(400, {"error": "Enter a valid http or https URL."})

        requested_code = payload.get("alias", "")
        if not isinstance(requested_code, str):
            return self.send_json(400, {"error": "Custom aliases must be text."})
        requested_code = requested_code.strip()
        if requested_code and not CODE_PATTERN.fullmatch(requested_code):
            return self.send_json(
                400,
                {"error": "Aliases must be 3–32 characters: letters, numbers, - or _."},
            )

        code = requested_code or secrets.token_urlsafe(5)
        created_at = datetime.now(timezone.utc).isoformat()
        with connect_db() as connection:
            if requested_code:
                try:
                    connection.execute(
                        "INSERT INTO links (code, destination, created_at) VALUES (?, ?, ?)",
                        (code, destination, created_at),
                    )
                except sqlite3.IntegrityError:
                    return self.send_json(409, {"error": "That alias is already taken."})
            else:
                for _ in range(5):
                    try:
                        connection.execute(
                            "INSERT INTO links (code, destination, created_at) VALUES (?, ?, ?)",
                            (code, destination, created_at),
                        )
                        break
                    except sqlite3.IntegrityError:
                        code = secrets.token_urlsafe(5)
                else:
                    return self.send_json(500, {"error": "Could not generate a unique link. Try again."})

        return self.send_json(
            201,
            {
                "code": code,
                "destination": destination,
                "short_url": PUBLIC_BASE_URL + "/" + code
                if PUBLIC_BASE_URL
                else "{}://{}/{}".format(
                    "https" if self.headers.get("X-Forwarded-Proto") == "https" else "http",
                    self.headers.get("Host", "localhost:{}".format(PORT)),
                    code,
                ),
                "created_at": created_at,
                "clicks": 0,
            },
        )

    def serve_asset(self, filename, content_type):
        body = (ROOT / filename).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format_string, *args):
        super().log_message(format_string, *args)


def run():
    validate_public_base_url()
    initialize_db()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), ShortenerHandler)
    print("Linkdrop is running at http://localhost:{}".format(PORT), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Linkdrop.", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    run()
