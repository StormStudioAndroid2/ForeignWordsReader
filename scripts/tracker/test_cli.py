"""Black-box checks of the documented commands using a disposable board."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

HERE = Path(__file__).resolve().parent
ENTRY = HERE.parents[1] / "tracker"
sys.path.insert(0, str(HERE))
try:
    from server import Board
    from store import Problem
finally:
    sys.path.pop(0)


class CommandTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "shared.sqlite3"
        self.board = Board(self.db, 0, seed=False)
        self.addCleanup(self.board.server_close)
        worker = threading.Thread(target=self.board.serve_forever, kwargs={"poll_interval": 0.02})
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(self.board.shutdown)
        for folder in ("A", "B"):
            (self.root / folder).mkdir()

    def cli(self, *args, actor="A", fails=False, direct=False):
        target = ["--direct", str(self.db)] if direct else ["--port", str(self.board.server_port)]
        result = subprocess.run(
            [sys.executable, str(ENTRY), *target, *args], cwd=self.root / actor,
            env=dict(os.environ, CODEX_THREAD_ID=actor), capture_output=True,
            text=True, timeout=15, encoding="utf-8",
        )
        if fails:
            self.assertNotEqual(result.returncode, 0)
            return json.loads(result.stderr)["error"]
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_create_assign_plan_and_submit_via_real_commands(self):
        task = self.cli("create", "Закладки", "--request-id", "one")["task"]
        key = task["id"]
        self.assertEqual(self.cli("create", "Закладки", "--request-id", "one")["task"], task)
        self.assertEqual(self.cli("show", key, actor="B")["task"], task)
        self.cli("edit", key, "--version", "1", "--priority", "P1", actor="B")
        self.cli("edit", key, "--version", "1", "--priority", "P2", fails=True)
        self.assertEqual(self.cli("claim", key)["task"]["stage"], "design")
        self.assertIn("A", self.cli("claim", key, actor="B", fails=True))
        self.assertEqual(self.cli("list", "--mine")["tasks"][0]["priority"], "P1")
        self.cli("submit", key, "--version", "3", "--result", "X", "--checks", "X", fails=True)
        plan = self.cli("propose", key, "--version", "3", "--plan", "Сохранить позицию",
                        "--criteria", "Восстановить позицию", "--description", "Закладка",
                        "--size", "M")["task"]
        self.assertEqual(plan["stage"], "approval")
        self.board.store.run("approve", {"id": key, "version": plan["version"]}, human=True)
        update = self.cli("progress", key, "--version", "5", "--progress", "Проверка", direct=True)
        self.assertEqual(update["task"]["version"], 6)
        self.cli("submit", key, "--version", "6", "--result", "Добавлено", "--checks", "3 теста")
        self.assertEqual(self.cli("show", key, actor="B")["task"]["status"], "review")
        self.assertFalse(self.cli("list", "--status", "done")["tasks"])

    def test_repeat_import_keeps_ids_dependencies_and_user_edits(self):
        source = str(HERE / "backlog.json")
        self.assertEqual(self.cli("import", source)["created"], 12)
        self.cli("edit", "TRK-006", "--version", "1", "--size", "L")
        self.assertEqual(self.cli("import", source, direct=True)["skipped"], 12)
        record = self.cli("show", "TRK-006")
        self.assertEqual(record["open_dependencies"], ["TRK-004", "TRK-005"])
        self.assertEqual(record["task"]["size"], "L")

    def test_edit_pending_draft_requires_review_of_new_version(self):
        draft = self.cli("feature-propose", "--title", "Оглавление", "--description", "Список глав",
                         "--android", "Проверено", "--ios", "Проверяется", "--source", "docs/epub.md")["draft"]
        key = draft["id"]
        args = ("feature-edit", key, "--version", str(draft["version"]))
        new = self.cli(*args, "--ios", "Проверено", actor="B")["draft"]
        self.assertEqual(new, dict(draft, ios="Проверено", version=draft["version"]+1))
        self.cli(*args, "--title", "Устаревшая правка", fails=True)
        self.assertEqual(self.cli("features"), {"drafts": [new], "features": []})
        with self.assertRaises(Problem) as error:
            self.board.store.run("feature-accept", {"id": key, "version": draft["version"]}, human=True)
        self.assertEqual(error.exception.status, 409)
        self.board.store.run("feature-accept", {"id": key, "version": new["version"]}, human=True)
        self.cli("feature-edit", key, "--version", str(new["version"]), "--ios", "Отменено", fails=True)
        self.assertEqual(self.cli("features"), {"drafts": [], "features": [dict(new, version=1)]})

    def test_direct_mode_never_creates_a_second_database(self):
        self.db = self.root / "missing.sqlite3"
        self.cli("list", direct=True, fails=True)
        self.assertFalse(self.db.exists())
