"""Loopback browser fixture: real HTML policy, in-memory entries, no DB or mail."""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from django.core.exceptions import ValidationError
from guestbook.content import display_html, prepare_greeting

entries = []
admin_mode = False


def pending_count():
    return sum(entry.status == "PENDING" for entry in entries)


def rows(admin=False):
    result = []
    for entry in entries:
        if not admin and entry.status != "PUBLISHED":
            continue
        row = {"id": entry.id, "username": "Guest", "text": display_html(entry),
               "created_at": "2026-12-06T12:00:00Z", "is_pinned": False}
        if admin:
            row.update(status=entry.status, pin_slot=None, pin_expires_on=None)
        result.append(row)
    return result


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, value, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Set-Cookie", "csrftoken=browser-fixture; Path=/; SameSite=Lax")
        self.end_headers()
        self.wfile.write(json.dumps(value).encode())

    def do_GET(self):
        if self.path.startswith("/api/auth/status/"):
            return self.send({"is_authenticated": True, "username": "test-visitor", "groups": [], "is_superuser": admin_mode})
        if self.path.startswith("/api/guestbook/admin/"):
            if not admin_mode:
                return self.send({"error": "forbidden"}, 403)
            if self.path.startswith("/api/guestbook/admin/pending-count/"):
                return self.send({"pending_count": pending_count()})
            filtered = rows(admin=True)
            status = parse_qs(urlsplit(self.path).query).get("status", ["ALL"])[0]
            if status != "ALL":
                filtered = [row for row in filtered if row["status"] == status]
            return self.send({"entries": filtered, "page": 1, "pages": 1, "pending_count": pending_count()})
        if self.path.startswith("/api/guestbook/entries/"):
            return self.send({"entries": rows(), "page": 1, "pages": 1})
        if self.path.startswith("/api/auth/user-group-counts/"):
            return self.send({key: 0 for key in ("total", "ordinary", "superusers", "webmasters", "teachers", "students", "band_leaders", "press")})
        for path, key in (("/api/auth/users/", "users"), ("/api/courses/locations/", "locations"), ("/api/bands/admin/bands/", "bands")):
            if self.path.startswith(path):
                return self.send({key: []})
        return self.send({})

    def do_POST(self):
        global admin_mode
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        if self.path == "/__reset/":
            entries.clear()
            admin_mode = body.get("admin", False)
            for entry in body.get("entries", []):
                entries.append(SimpleNamespace(id=str(uuid4()), status=entry.get("status", "PUBLISHED"),
                                               text=entry["text"], text_is_html=entry["text_is_html"]))
            return self.send({"ok": True})
        if self.path.startswith("/api/guestbook/admin/"):
            if not admin_mode:
                return self.send({"error": "forbidden"}, 403)
            entry_id = self.path.rstrip("/").split("/")[-1]
            entry = next(entry for entry in entries if entry.id == entry_id)
            if body["action"] == "delete":
                entries.remove(entry)
            else:
                entry.status = "PUBLISHED" if body["action"] == "publish" else "PENDING"
            return self.send({"ok": True, "pending_count": pending_count()})
        if self.path.startswith("/api/guestbook/entries/"):
            try:
                html = prepare_greeting(body["text"])
            except ValidationError:
                return self.send({"error": "invalid_text"}, 400)
            entries.append(SimpleNamespace(id=str(uuid4()), status="PENDING", text=html, text_is_html=True))
            return self.send({"ok": True, "status": "PENDING"}, 201)
        return self.send({}, 404)


ThreadingHTTPServer(("127.0.0.1", 8205), Handler).serve_forever()
