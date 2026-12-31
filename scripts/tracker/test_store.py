"""Use real temporary files to exercise SQLite locks, restarts and rollbacks."""

import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

if __package__:
    from .store import Problem, Store
else:
    from store import Problem, Store


SCOPE = dict(description="Показать оглавление", criteria="Переход к выбранной главе")
PLAN = dict(SCOPE, plan="Использовать оглавление EPUB", size="M")
REPORT = dict(result="Переход добавлен", checks="Проверены три главы", skipped="Нет iPhone")
FEATURE = dict(title="Оглавление", description="Выбор главы", domain="Чтение",
               android="Проверено", ios="Не проверено", source="docs/epub.md")


def key(record):
    return {"id": record["id"], "version": record["version"]}


class StoreTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "Доска #1.sqlite"
        self.store = Store(self.path)

    def state(self):
        return self.store.run("state", {})

    def create(self, **fields):
        return self.store.run("create", dict(title="Оглавление", **fields))["task"]

    def agent(self, action, task, actor="чат-1", **fields):
        return self.store.run(action, dict(key(task), actor=actor, **fields))["task"]

    def human(self, action, task, **fields):
        return self.store.run(action, dict(key(task), **fields), human=True)["task"]

    def fails(self, status, action, data, *, human=False):
        with self.assertRaises(Problem) as error:
            self.store.run(action, data, human=human)
        self.assertEqual(error.exception.status, status, str(error.exception))
        return str(error.exception)

    def feature(self):
        draft = self.store.run("feature-propose", FEATURE)["draft"]
        return self.store.run("feature-accept", key(draft), human=True)["feature"]

    def test_creation_retry_is_persistent_and_distinct_from_same_title(self):
        first = self.create(request_id="одна идея")
        self.assertEqual((first["id"], first["status"], first["version"]), ("FWR-001", "backlog", 1))
        self.assertEqual(first["assignee"], "")
        updated = self.human("edit", first, priority="P1", actor="самозванец")
        self.assertEqual(updated["history"][-1]["actor"], "Разработчик")
        self.store = Store(self.path)
        self.assertEqual(self.create(request_id="одна идея"), first)
        self.fails(409, "create", {"title": "Другая идея", "request_id": "одна идея"})
        self.fails(409, "edit", dict(key(first), priority="P3"))
        self.assertEqual(self.state()["tasks"], [updated])
        self.assertEqual(self.create()["id"], "FWR-002")

    def test_simultaneous_claims_and_owner_only_writes(self):
        initial = self.create(**SCOPE)
        clients = [self.store, Store(self.path)]
        barrier = Barrier(2)

        def claim(index):
            barrier.wait(timeout=5)
            try:
                return clients[index].run("claim", dict(key(initial), actor=f"чат-{index}"))
            except Problem as exc:
                return exc

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(claim, range(2)))
        winner, = [reply["task"] for reply in results if isinstance(reply, dict)]
        loser, = [reply for reply in results if isinstance(reply, Problem)]
        self.assertEqual(loser.status, 409)
        self.assertIn(winner["assignee"], str(loser))
        self.assertEqual(winner["stage"], "implementation")
        self.assertEqual(self.agent("claim", initial, winner["assignee"]), winner)
        for action, update in [("progress", {"progress": "x"}), ("edit", {"size": "M"}), ("submit", REPORT)]:
            self.fails(403, action, dict(key(winner), actor="ещё один чат", **update))
        self.assertEqual(Store(self.path).run("show", {"id": winner["id"]})["task"], winner)

    def test_cannot_skip_design_via_edit_or_release(self):
        task = self.agent("claim", self.create())
        self.assertEqual(task["stage"], "design")
        task = self.agent("edit", task, **PLAN)
        self.fails(409, "submit", dict(key(task), actor="чат-1", **REPORT))
        task = self.agent("propose", task, **PLAN)
        self.assertEqual(task["stage"], "approval")
        self.fails(403, "approve", dict(key(task), actor="Разработчик"))
        self.fails(409, "submit", dict(key(task), actor="чат-1", **REPORT))
        task = self.agent("progress", task, progress="Подобран API", blocker="Жду согласования")
        task = self.human("release", task)
        self.assertEqual((task["status"], task["assignee"]), ("backlog", ""))
        task = self.agent("claim", task, actor="чат-2")
        self.assertEqual((task["stage"], task["progress"]), ("design", "Подобран API"))
        self.fails(403, "progress", dict(key(task), actor="чат-1", progress="Запоздалый отчёт"))
        task = self.agent("propose", task, actor="чат-2", **PLAN)
        task = self.human("release", self.human("approve", task))
        task = self.agent("claim", task, actor="чат-3")
        self.assertEqual(task["stage"], "implementation")
        review = self.agent("submit", task, actor="чат-3", **REPORT)
        self.assertEqual(review["blocker"], "")
        self.assertIn("Жду согласования", [e.get("blocker") for e in review["history"]])

    def test_scope_and_non_scope_edits(self):
        task = self.agent("propose", self.agent("claim", self.create()), **PLAN)
        self.fails(400, "revise", dict(key(task), comment=" "), human=True)
        task = self.human("revise", task, comment="Уточнить платформу")
        self.assertEqual((task["stage"], task["comment"]), ("design", "Уточнить платформу"))
        task = self.agent("edit", task, platforms="Android")
        task = self.agent("propose", task, **PLAN)
        task = self.human("approve", task)
        task = self.human("edit", task, priority="P0", title="Оглавление EPUB")
        self.assertEqual(task["stage"], "implementation")
        task = self.human("edit", task, platforms="Android, iOS")
        self.assertEqual(task["stage"], "design")
        self.fails(409, "submit", dict(key(task), actor="чат-1", **REPORT))
        task = self.agent("propose", task, **PLAN)
        self.assertEqual(self.human("edit", task, criteria="Две платформы")["stage"], "design")

    def test_only_human_can_accept_latest_report_once(self):
        first = self.agent("submit", self.agent("claim", self.create(**SCOPE)), **REPORT)
        self.fails(403, "accept", key(first))
        self.fails(400, "return", dict(key(first), comment=""), human=True)
        self.fails(409, "edit", dict(key(first), criteria="Добавить тесты"), human=True)
        task = self.human("return", first, comment="Добавить тесты")
        self.assertEqual((task["stage"], task["result"]), ("revision", REPORT["result"]))
        second = self.agent("submit", task, result="Добавлены тесты", checks="Успешно")
        self.fails(409, "accept", key(first), human=True)
        accepted = self.human("accept", second, request_id="последняя проверка")
        self.store = Store(self.path)
        self.assertEqual(self.human("accept", second, request_id="последняя проверка"), accepted)
        self.assertTrue(accepted["closed_at"])
        self.assertEqual(accepted["status"], "done")
        events = accepted["history"]
        self.assertEqual([e["action"] for e in events], ["create", "claim", "submit", "return", "submit", "accept"])
        self.assertEqual(events[2]["skipped"], REPORT["skipped"])
        self.assertEqual(events[3]["comment"], "Добавить тесты")
        self.fails(409, "edit", dict(key(accepted), title="Переписать"), human=True)

    def test_initial_catalog_drafts_are_separate_and_have_no_fictitious_tasks(self):
        first = self.store.run("feature-propose", dict(FEATURE, request_id="черновик"))["draft"]
        self.assertEqual(self.state(), {"tasks": [], "drafts": [first], "features": []})
        self.fails(403, "feature-accept", key(first))
        self.fails(404, "create", {"title": "Переход", "feature_id": first["id"]})
        self.store.run("feature-reject", key(first), human=True)
        self.store.run("feature-propose", dict(FEATURE, request_id="черновик"))
        self.assertFalse(self.state()["drafts"])
        feature = self.feature()
        self.assertNotEqual(first["id"], feature["id"])
        self.assertEqual(self.state(), {"tasks": [], "drafts": [], "features": [feature]})

    def test_task_level_new_feature_requires_confirmation(self):
        task = self.agent("claim", self.create(**SCOPE))
        review = self.agent("submit", task, proposal=FEATURE, **REPORT)
        self.assertEqual(self.state()["drafts"], [])
        self.fails(400, "accept", dict(key(review), confirm_feature=1), human=True)
        self.assertFalse(self.state()["features"])
        self.assertEqual(self.state()["tasks"], [review])
        done = self.human("accept", review, confirm_feature=True)
        feature, = self.state()["features"]
        self.assertEqual(feature["id"], done["feature_id"])
        self.assertEqual(self.store.run("show", {"id": done["id"]})["feature"], feature)

    def test_optimistic_feature_conflict_rolls_back_acceptance_and_preserves_other_platform(self):
        feature = self.feature()

        def review(**change):
            task = self.agent("claim", self.create(**SCOPE, feature_id=feature["id"]))
            return self.agent("submit", task, proposal=dict(key(feature), **change), **REPORT)

        ios = review(ios="Проверено на iPhone")
        android = review(android="Проверено на Pixel")
        self.human("accept", ios, confirm_feature=True)
        before = self.state()
        self.fails(409, "accept", dict(key(android), confirm_feature=True), human=True)
        self.assertEqual(self.state(), before)
        latest = before["features"][0]
        self.assertEqual(latest["android"], feature["android"])
        task = self.human("return", android, comment="Сверить изменения iOS")
        updated = self.agent("submit", task, proposal=dict(key(latest), android="Проверено на Pixel"), **REPORT)
        self.human("accept", updated, confirm_feature=True)
        current, = self.state()["features"]
        self.assertEqual((current["version"], current["ios"], current["android"]),
                         (3, "Проверено на iPhone", "Проверено на Pixel"))

    def test_import_with_forward_dependencies_preserves_newer_data_and_does_not_duplicate(self):
        rows = [{"id": "TRK-002", "title": "Второй", "dependencies": ["TRK-001"]},
                {"id": "TRK-001", "title": "Первый"}, {"id": "FWR-023", "title": "Поиск", "status": "done"}]
        self.fails(403, "import", {"tasks": rows})
        self.assertFalse(self.state()["tasks"])
        self.assertEqual(self.store.run("import", {"tasks": rows}, human=True), {"created": 3, "skipped": 0})
        shown = self.store.run("show", {"id": "TRK-002"})
        self.assertEqual(shown["open_dependencies"], ["TRK-001"])
        active = self.agent("claim", shown["task"])
        self.store = Store(self.path)
        self.assertEqual(self.store.run("import", {"tasks": rows}, human=True), {"created": 0, "skipped": 3})
        self.assertEqual(self.store.run("show", {"id": "TRK-002"})["task"], active)
        self.assertEqual(self.store.run("show", {"id": "FWR-023"})["task"]["status"], "done")
        self.assertEqual(self.create()["id"], "FWR-024")
        interrupted = {"id": "TRK-003", "title": "Без исполнителя", "status": "active"}
        self.store.run("import", {"tasks": [interrupted]}, human=True)
        task = self.store.run("show", {"id": "TRK-003"})["task"]
        self.fails(403, "edit", dict(key(task), priority="P2"))
        self.assertEqual(self.human("release", task)["status"], "backlog")

    def test_dependency_errors_do_not_leave_partial_data(self):
        self.fails(400, "create", {"title": "Поиск", "dependencies": ["FWR-010"]})
        first = self.create()
        second = self.create(dependencies=[first["id"]])
        self.fails(400, "edit", dict(key(first), dependencies=[second["id"]]))
        self.assertEqual(self.state()["tasks"], [first, second])
        self.fails(400, "import", {"tasks": [{"id": "TRK-001", "title": "Зациклить", "dependencies": ["TRK-001"]}]})
        self.assertEqual(self.state()["tasks"], [first, second])

    def test_reject_invalid_fields_and_status_bypasses(self):
        for invalid in [{"title": "   "}, {"title": []}, {"title": "Тест", "size": "XXL"},
                        {"title": "Тест", "priority": "P9"}, {"title": "Тест", "dependencies": ["", 1]},
                        {"title": "Тест", "status": "done"}]:
            self.fails(400, "create", invalid)
        task = self.create()
        for field in ("status", "assignee", "stage", "proposal", "approval_required", "history"):
            self.fails(400, "edit", dict(key(task), **{field: "done"}), human=True)
        self.fails(400, "claim", dict(key(task), actor=" "))
        self.fails(400, "edit", {"id": task["id"], "version": True, "priority": "P2"})
        self.fails(400, "create", {"title": "Ошибка", "priority": float("nan"), "request_id": "nan"})
        self.fails(404, "show", {"id": "FWR-123"})
        self.assertEqual(self.state()["tasks"], [task])

    def test_unrelated_database_is_refused(self):
        other = self.path.with_name("other.sqlite")
        db = sqlite3.connect(other)
        try:
            db.execute("CREATE TABLE books(title TEXT)")
            with self.assertRaises(Problem):
                Store(other)
            self.assertEqual(db.execute("SELECT name FROM sqlite_master").fetchall(), [("books",)])
        finally:
            db.close()

    def test_existing_only_refuses_missing_or_empty_files(self):
        unknown = self.path.with_name("empty.sqlite")
        with self.assertRaises((Problem, sqlite3.OperationalError)):
            Store(unknown, existing_only=True)
        self.assertFalse(unknown.exists())
        unknown.touch()
        with self.assertRaises(Problem):
            Store(unknown, existing_only=True)
        self.assertEqual(unknown.read_bytes(), b"")
        task = self.create()
        self.assertEqual(Store(self.path, existing_only=True).run("state", {})["tasks"], [task])

    def test_seed_catalog_rolls_back_bad_input_and_runs_only_once_across_checkouts(self):
        with self.assertRaises(Problem):
            self.store.seed_catalog([FEATURE, {"title": "Без источника"}])
        self.assertFalse(self.state()["drafts"])
        self.store.seed_catalog([FEATURE, dict(FEATURE, title="Проверка закладок")])
        first, second = self.state()["drafts"]
        self.store.run("feature-reject", key(first), human=True)
        self.store.run("feature-accept", key(second), human=True)
        previous = self.state()
        other = Store(self.path)
        other.seed_catalog([dict(FEATURE, title="Другое название")])
        self.assertEqual(other.run("state", {}), previous)
