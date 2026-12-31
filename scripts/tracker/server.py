"""Loopback HTTP boundary for one developer and their local CLI clients."""
import json
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from store import Problem, Store

HERE = Path(__file__).resolve().parent
WEB = HERE / "web"
HOST = "127.0.0.1"
APP = "ForeignWordsReader/Tracker/1"
LIMIT = 2 * 1024 * 1024
MIME = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml"}
USER_ACTIONS = {"create", "edit", "approve", "revise", "release", "accept", "return",
                "feature-accept", "feature-reject"}
AGENT_ACTIONS = {"create", "edit", "show", "claim", "progress", "propose", "submit",
                 "feature-propose", "feature-edit", "import"}


class Handler(BaseHTTPRequestHandler):
    def version_string(self):
        return "Tracker"

    def log_message(self, fmt, *args):
        # No user content or request logs. Unexpected errors go to stderr.
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def send(self, code, payload, mime="application/json"):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; "
                         "img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(payload)

    def error(self, code, message):
        self.send(code, {"error": message})

    def valid_host(self):
        if self.headers.get("Host") != self.server.authority:
            self.error(403, "Откройте доску по адресу " + self.server.url)
            return False
        return True

    def do_GET(self):
        if not self.valid_host():
            return
        path = self.path.partition("?")[0]
        if path == "/api/health":
            self.send(200, {"service": APP, "pid": os.getpid(), "url": self.server.url,
                            "db": str(self.server.store.path)})
        elif path == "/api/state":
            self.dispatch("state", {}, False)
        else:
            file = (WEB / ("index.html" if path == "/" else path.lstrip("/"))).resolve()
            if WEB not in file.parents or file.suffix not in MIME or not file.is_file():
                return self.error(404, "Страница не найдена")
            self.send(200, file.read_bytes(), MIME[file.suffix])

    def do_POST(self):
        if not self.valid_host():
            return
        ui = self.path.startswith("/api/ui/")
        origin = self.headers.get("Origin")
        if ui:
            if origin != self.server.url or self.headers.get("X-Tracker-UI") != "1":
                return self.error(403, "Обновите вкладку доски и повторите действие.")
        elif origin is not None or self.headers.get("X-Tracker-Client") != "cli":
            return self.error(403, "Команда доступна локальному клиенту.")
        action = self.path.removeprefix("/api/ui/" if ui else "/api/")
        if self.headers.get_content_type() != "application/json":
            return self.error(415, "Ожидается JSON.")
        try:
            n = int(self.headers.get("Content-Length", "-1"))
            if not 0 <= n <= LIMIT:
                return self.error(413, "Допустимый размер запроса до 2 МБ.")
            data = json.loads(self.rfile.read(n))
            if not isinstance(data, dict):
                raise ValueError()
        except (ValueError, RecursionError):
            return self.error(400, "Ожидается объект JSON.")
        if not ui and self.path == "/api/stop":
            if data.get("service") != APP:
                return self.error(400, "Неизвестный сервис.")
            self.send(200, {"stopped": True})
            self.server.shutdown()
            return
        if not self.path.startswith("/api/") or action not in (USER_ACTIONS if ui else AGENT_ACTIONS):
            return self.error(403, "Действие недоступно для этой роли.")
        self.dispatch(action, data, ui)

    def dispatch(self, action, data, human):
        try:
            result = self.server.store.run(action, data, human=human)
        except Problem as exc:
            return self.error(exc.status, str(exc))
        except sqlite3.Error:
            return self.error(503, "Ошибка доступа к SQLite. Проверьте путь и права записи.")
        except Exception:
            self.error(500, "Ошибка обработки запроса.")
            raise
        self.send(200, result)


class Board(ThreadingHTTPServer):
    def __init__(self, path, port, seed=True):
        super().__init__((HOST, port), Handler)
        self.authority = f"{HOST}:{self.server_port}"
        self.url = "http://" + self.authority
        try:
            path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            self.store = Store(path)
            if seed:
                self.store.seed_catalog(json.loads((HERE / "catalog.json").read_text(encoding="utf-8")))
        except BaseException:
            self.server_close()
            raise


def serve(path, port, seed):
    os.umask(0o077)
    with Board(path, port, seed) as server:
        print(json.dumps({"url": server.url, "db": str(path), "pid": os.getpid()}), flush=True)
        try:
            server.serve_forever(poll_interval=0.15)
        except KeyboardInterrupt:
            pass
