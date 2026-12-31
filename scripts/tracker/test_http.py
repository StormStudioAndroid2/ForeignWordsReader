"""Exercise the browser and agent protocols against an isolated loopback board."""

import json
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Thread

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
try:
    from server import APP, Board
finally:
    sys.path.pop(0)


def versioned(item):
    return {"id": item["id"], "version": item["version"]}


class BoardHTTPTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "tracker.sqlite"

    @contextmanager
    def running(self, *, seed=False):
        with Board(self.db, 0, seed=seed) as board:
            self.board = board
            thread = Thread(target=board.serve_forever, kwargs={"poll_interval": 0.02})
            thread.start()
            try:
                yield
            finally:
                board.shutdown()
                thread.join(timeout=5)
                self.assertFalse(thread.is_alive())

    def request(self, path, body=None, **headers):
        with closing(HTTPConnection("127.0.0.1", self.board.server_port, timeout=10)) as conn:
            conn.request("GET" if body is None else "POST", path, body=body, headers=headers)
            response = conn.getresponse()
            return response.status, response.headers, response.read()

    def get(self, path="/api/state"):
        status, _, body = self.request(path)
        self.assertEqual(status, 200, body)
        return json.loads(body)

    def post(self, action, data, *, ui=False, expected=200, **extra_headers):
        headers = {"Content-Type": "application/json"}
        if ui:
            headers.update({"Origin": self.board.url, "X-Tracker-UI": "1"})
        else:
            headers["X-Tracker-Client"] = "cli"
        headers.update(extra_headers)
        path = ("/api/ui/" if ui else "/api/") + action
        status, _, body = self.request(path, json.dumps(data).encode(), **headers)
        payload = json.loads(body)
        self.assertEqual(status, expected, payload)
        if status >= 400:
            self.assertTrue(payload["error"])
        return payload

    def test_static_files_and_api_use_loopback_authority(self):
        with self.running():
            health = self.get("/api/health")
            self.assertEqual(health["service"], APP)
            self.assertEqual(health["url"], self.board.url)
            self.assertFalse(self.get()["drafts"])
            for path, name, mime in [
                ("/", "index.html", "text/html"),
                ("/app.js", "app.js", "text/javascript"),
                ("/style.css", "style.css", "text/css"),
            ]:
                with self.subTest(path=path):
                    status, headers, body = self.request(path)
                    self.assertEqual(status, 200)
                    self.assertEqual(headers.get_content_type(), mime)
                    self.assertEqual(body, (HERE / "web" / name).read_bytes())
            self.assertEqual(self.request("/api/state", Host="example.invalid")[0], 403)
            self.assertEqual(self.request("/../server.py")[0], 404)
            self.assertEqual(self.request("/catalog.json")[0], 404)

    def test_bad_requests_do_not_create_tasks(self):
        with self.running():
            self.assertEqual(self.request("/api/create", b"{}")[0], 403)
            headers = {"X-Tracker-Client": "cli"}
            self.assertEqual(self.request("/api/create", b"{}", **headers)[0], 415)
            headers["Content-Type"] = "application/json"
            for body in (b"{", b"[]", b"null"):
                self.assertEqual(self.request("/api/create", body, **headers)[0], 400)
            self.post("create", {"title": "Задача"}, Origin=self.board.url, expected=403)
            self.assertEqual(self.get()["tasks"], [])

    def test_stale_browser_edit_preserves_agent_update_across_restart(self):
        with self.running():
            task = self.post("create", {"title": "Закладки"}, ui=True)["task"]
            original = versioned(task)
            changed = self.post("edit", {**original, "actor": "chat-a", "priority": "P1"})["task"]
            self.post("edit", {**original, "priority": "P3"}, ui=True, expected=409)
        with self.running():
            saved = self.post("show", {"id": task["id"]})["task"]
            self.assertEqual(saved["title"], "Закладки")
            self.assertEqual(saved["priority"], "P1")
            self.assertEqual(saved["version"], changed["version"])
            self.assertEqual(saved["history"], changed["history"])

    def test_two_clients_claim_the_same_version(self):
        gate = Barrier(2, timeout=5)

        def claim(actor):
            body = json.dumps({**versioned(task), "actor": actor}).encode()
            gate.wait()
            status, _, _ = self.request("/api/claim", body, **{
                "Content-Type": "application/json", "X-Tracker-Client": "cli",
            })
            return status, actor

        with self.running():
            task = self.post("create", {"title": "Поиск"}, ui=True)["task"]
            with ThreadPoolExecutor(max_workers=2) as pool:
                attempts = sorted(pool.map(claim, ("chat-a", "chat-b")))
            self.assertEqual([status for status, _ in attempts], [200, 409])
            winner = attempts[0][1]
            self.assertEqual(self.get()["tasks"][0]["assignee"], winner)
        with self.running():
            saved = self.post("show", {"id": task["id"]})["task"]
            self.assertEqual(saved["status"], "active")
            self.assertEqual(saved["assignee"], winner)

    def test_only_same_origin_board_can_accept_result(self):
        with self.running():
            task = self.post("create", {
                "title": "Счётчик", "description": "Показать номер страницы",
                "criteria": "Виден номер", "actor": "chat-a",
            })["task"]
            active = self.post("claim", {**versioned(task), "actor": "chat-a"})["task"]
            review = self.post("submit", {
                **versioned(active), "actor": "chat-a", "result": "Готово", "checks": "Проверено",
            })["task"]
            decision = versioned(review)
            self.post("accept", {**decision, "actor": "chat-a"}, expected=403)
            self.post("accept", decision, ui=True, Origin="https://example.invalid", expected=403)
            self.post("accept", decision, ui=True, expected=403, **{"X-Tracker-UI": "0"})
            self.assertEqual(self.get()["tasks"][0]["status"], "review")
            accepted = self.post("accept", decision, ui=True)["task"]
            self.assertEqual(accepted["status"], "done")

    def test_catalog_seed_respects_previous_decisions_on_restart(self):
        with self.running(seed=True):
            state = self.get()
            initial = json.loads((HERE / "catalog.json").read_text(encoding="utf-8"))
            self.assertCountEqual([row["title"] for row in state["drafts"]],
                                  [row["title"] for row in initial])
            self.assertEqual(state["features"], [])
            approved, rejected, *pending = state["drafts"]
            self.post("feature-accept", versioned(approved), expected=403)
            self.post("feature-accept", versioned(approved), ui=True)
            self.post("feature-reject", versioned(rejected), ui=True)
        with self.running(seed=True):
            state = self.get()
            self.assertEqual([row["title"] for row in state["features"]], [approved["title"]])
            self.assertCountEqual([row["id"] for row in state["drafts"]], [row["id"] for row in pending])


if __name__ == "__main__":
    unittest.main()
