"""Transactional task and feature store shared by the board and agent commands."""

import json
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from graphlib import CycleError, TopologicalSorter
from pathlib import Path


class Problem(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


EDITABLE = {
    "title", "priority", "size", "kind", "domain", "platforms", "description",
    "criteria", "plan", "links", "feature_id", "dependencies",
}
SCOPE = {"description", "criteria", "plan", "platforms", "feature_id"}
FEATURE = {"title", "description", "domain", "android", "ios", "source"}
REPORT = {"result", "checks", "skipped", "links"}
KEY = {"id", "version"}
HUMAN_ONLY = {"approve", "revise", "return", "accept", "release", "feature-accept", "feature-reject"}
AGENT_ONLY = {"claim", "progress", "propose", "submit", "feature-edit"}
FIELDS = {
    "state": set(), "show": {"id"}, "create": EDITABLE, "edit": KEY | EDITABLE,
    "claim": KEY, "release": KEY, "progress": KEY | {"progress", "blocker"},
    "propose": KEY | {"description", "criteria", "plan", "size"},
    "approve": KEY, "revise": KEY | {"comment"}, "return": KEY | {"comment"},
    "submit": KEY | REPORT | {"proposal"}, "accept": KEY | {"confirm_feature"},
    "feature-propose": FEATURE, "feature-edit": KEY | FEATURE, "feature-accept": KEY, "feature-reject": KEY,
    "import": {"tasks"},
}
PRIORITIES = ("P0", "P1", "P2", "P3", "")
SIZES = ("XS", "S", "M", "L", "XL", "")
DEVELOPER = "Разработчик"


def _json(value):
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (ValueError, TypeError, RecursionError) as error:
        raise Problem(400, "Проверьте значения полей JSON.") from error


def _only(data, allowed):
    if not isinstance(data, dict) or not all(isinstance(k, str) for k in data):
        raise Problem(400, "Ожидается объект JSON.")
    extra = data.keys() - allowed
    if extra:
        raise Problem(400, "Недопустимые поля: " + ", ".join(sorted(extra)))


def _text(data, key, *, required=False):
    value = data.get(key, "")
    if not isinstance(value, str) or re.search(r"[\x00\ud800-\udfff]", value):
        raise Problem(400, f"Поле {key} должно содержать текст.")
    value = value.strip()
    if required and not value:
        raise Problem(400, f"Заполните поле {key}.")
    return value


def _version(data, record):
    if type(data.get("version")) is not int:
        raise Problem(400, "Укажите целую версию записи.")
    if data["version"] != record["version"]:
        raise Problem(409, f"Запись {record['id']} изменилась. Откройте свежую версию {record['version']}.")


def _task(db, task_id):
    row = db.execute("SELECT body FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not row:
        raise Problem(404, f"Задача {task_id} не найдена.")
    return json.loads(row[0])


def _feature(db, feature_id):
    if not feature_id:
        return None
    row = db.execute("SELECT body FROM features WHERE id=?", (feature_id,)).fetchone()
    if not row:
        raise Problem(404, f"Функция {feature_id} не найдена в подтверждённом каталоге.")
    return json.loads(row[0])


def _new_id(db, prefix):
    db.execute("UPDATE counters SET last=last+1 WHERE prefix=?", (prefix,))
    number = db.execute("SELECT last FROM counters WHERE prefix=?", (prefix,)).fetchone()[0]
    return f"{prefix}-{number:03d}"


def _check_dependencies(db):
    # Validate a complete batch only after inserting its forward references.
    graph = {key: json.loads(body)["dependencies"] for key, body in db.execute("SELECT id,body FROM tasks")}
    for key, dependencies in graph.items():
        missing = [dependency for dependency in dependencies if dependency not in graph]
        if missing:
            raise Problem(400, f"Для {key} не найдены задачи: {', '.join(missing)}.")
    try:
        TopologicalSorter(graph).prepare()
    except CycleError as error:
        raise Problem(400, "Цикл зависимостей: " + " → ".join(error.args[1])) from error


def _fields(db, data):
    fields = {key: _text(data, key, required=key == "title") for key in data.keys() & (EDITABLE - {"dependencies"})}
    if fields.get("priority", "") not in PRIORITIES:
        raise Problem(400, "Выберите приоритет от P0 до P3 или оставьте поле пустым.")
    if fields.get("size", "") not in SIZES:
        raise Problem(400, "Допустимые размеры: XS, S, M, L, XL.")
    if fields.get("feature_id"):
        _feature(db, fields["feature_id"])
    if "dependencies" in data:
        deps = data["dependencies"]
        if not isinstance(deps, list) or not all(isinstance(v, str) and v.strip() for v in deps):
            raise Problem(400, "Зависимости задаются списком ID задач.")
        fields["dependencies"] = list(dict.fromkeys(v.strip() for v in deps))
    return fields


def _complete(task):
    return bool(task["description"] and task["criteria"])


def _record(db, task, action, actor, **details):
    now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    task["version"] += 1
    task["updated_at"] = now
    if task["version"] == 1:
        task["created_at"] = now
    if action == "accept":
        task["closed_at"] = now
    task["history"].append(dict(
        at=now, action=action, actor=actor, version=task["version"],
        status=task["status"], stage=task["stage"], **details,
    ))
    if task["version"] == 1:
        db.execute("INSERT INTO tasks(id,body) VALUES(?,?)", (task["id"], _json(task)))
    else:
        db.execute("UPDATE tasks SET body=? WHERE id=?", (_json(task), task["id"]))
    return {"task": task}


def _create(db, data, actor, task_id=None):
    fields = _fields(db, data)
    if not fields.get("title"):
        raise Problem(400, "Укажите заголовок задачи.")
    task = dict.fromkeys(EDITABLE, "")
    task.update(
        id=task_id or _new_id(db, "FWR"), dependencies=[], status="backlog", stage="",
        assignee="", progress="", blocker="", result="", checks="", skipped="", comment="",
        closed_at="", version=0, history=[], proposal=None,
    )
    task.update(fields)
    if task_id:
        _import_status(task, data)
    task["approval_required"] = not _complete(task) or task["stage"] in ("design", "approval")
    return _record(db, task, "import" if task_id else "create", actor, **fields)


def _import_status(task, data):
    status = _text(data, "status") if "status" in data else "backlog"
    if status not in ("backlog", "active", "review", "done"):
        raise Problem(400, "Неизвестный статус импортируемой задачи.")
    task["status"] = status
    if status == "active":
        task["stage"] = _text(data, "stage") or ("implementation" if _complete(task) else "design")
        if task["stage"] not in ("design", "approval", "implementation", "revision"):
            raise Problem(400, "Неизвестный этап задачи.")
        if task["stage"] != "design" and not _complete(task):
            raise Problem(400, "Для этого этапа нужны описание и критерии.")
        if task["stage"] == "approval" and not (task["plan"] and task["size"]):
            raise Problem(400, "Для согласования нужны план и оценка.")
    if status != "backlog":
        for field in ("assignee", "progress", "blocker", "result", "checks", "skipped", "comment"):
            task[field] = _text(data, field)
    if status == "done":
        task["closed_at"] = _text(data, "closed_at")


def _import_tasks(db, data, actor, human):
    rows = data.get("tasks")
    if not isinstance(rows, list):
        raise Problem(400, "Ожидается список задач.")
    allowed = EDITABLE | {"id", "status"}
    if human:
        allowed |= {"assignee", "stage", "progress", "blocker", "result", "checks", "skipped", "comment", "closed_at"}
    created = 0
    for row in rows:
        _only(row, allowed)
        key = _text(row, "id", required=True)
        if not re.fullmatch(r"[A-Z][A-Z0-9]{0,15}-[0-9]{3,12}", key):
            raise Problem(400, f"Некорректный ID задачи {key}.")
        if not human and row.get("status", "backlog") != "backlog":
            raise Problem(403, "Агент может импортировать только бэклог.")
        if db.execute("SELECT 1 FROM tasks WHERE id=?", (key,)).fetchone():
            continue
        _create(db, row, actor, key)
        if key.startswith("FWR-"):
            db.execute("UPDATE counters SET last=max(last,?) WHERE prefix='FWR'", (int(key[4:]),))
        created += 1
    _check_dependencies(db)
    return {"created": created, "skipped": len(rows) - created}


def _proposal(db, data):
    _only(data, FEATURE | KEY)
    key = _text(data, "id")
    if key:
        draft = _feature(db, key)
        _version(data, draft)
    else:
        draft = {"id": _new_id(db, "FEAT"), "version": 0, "domain": ""}
        if "version" in data:
            _version(data, draft)
    for field in sorted(FEATURE):
        if field in data or field not in draft:
            draft[field] = _text(data, field, required=field != "domain")
    return draft


def _publish(db, draft):
    feature = dict(draft, version=draft["version"] + 1)
    if draft["version"]:
        _version(draft, _feature(db, draft["id"]))
        db.execute("UPDATE features SET body=? WHERE id=?", (_json(feature), feature["id"]))
    else:
        db.execute("INSERT INTO features(id,body) VALUES(?,?)", (feature["id"], _json(feature)))
    return feature


def _catalog(db, action, data):
    if action == "feature-propose":
        draft = _proposal(db, data)
        db.execute("INSERT INTO drafts(id,body) VALUES(?,?)", (draft["id"], _json(draft)))
        return {"draft": draft}
    key = _text(data, "id", required=True)
    row = db.execute("SELECT body FROM drafts WHERE id=?", (key,)).fetchone()
    if not row:
        raise Problem(404, f"Черновик {key} не найден или уже рассмотрен.")
    draft = json.loads(row[0])
    _version(data, draft)
    if action == "feature-edit":
        changes = {field: _text(data, field, required=field != "domain") for field in data.keys() & FEATURE}
        if not changes:
            raise Problem(400, "Укажите изменяемые поля черновика.")
        if any(draft[field] != value for field, value in changes.items()):
            draft.update(changes)
            draft["version"] += 1
            db.execute("UPDATE drafts SET body=? WHERE id=?", (_json(draft), key))
        return {"draft": draft}
    db.execute("DELETE FROM drafts WHERE id=?", (key,))
    if action == "feature-accept":
        # An independent draft has its own revision counter. Publication starts at v1.
        return {"feature": _publish(db, dict(draft, version=0))}
    return {"draft": draft}


def _edit(db, task, data, actor, human):
    fields = _fields(db, data)
    if not fields:
        raise Problem(400, "Укажите изменяемые поля.")
    changes = {key: value for key, value in fields.items() if value != task[key]}
    if not changes:
        return {"task": task}
    if changes.keys() & SCOPE or (task["stage"] == "approval" and changes.get("size") == ""):
        if task["status"] == "review":
            raise Problem(409, "Сначала верните задачу на доработку.")
        if task["status"] == "active":
            task.update(stage="design", approval_required=True)
        elif any(item["action"] == "release" for item in task["history"]):
            task["approval_required"] = True
        elif human:
            task["approval_required"] = not _complete({**task, **changes})
    task.update(changes)
    response = _record(db, task, "edit", actor, fields=sorted(changes), **changes)
    if "dependencies" in changes:
        _check_dependencies(db)
    return response


def _submit(db, task, data):
    report = {key: _text(data, key, required=key in ("result", "checks")) for key in REPORT - {"links"}}
    report["links"] = _text(data, "links") if "links" in data else task["links"]
    draft = None
    if data.get("proposal") is not None:
        draft = _proposal(db, data["proposal"])
        if task["feature_id"] and task["feature_id"] != draft["id"]:
            raise Problem(400, "Предложение должно относиться к связанной функции.")
    task.update(status="review", stage="", blocker="", proposal=draft, **report)
    return dict(report, proposal=draft)


def _change(db, action, data, actor, human):
    task = _task(db, _text(data, "id", required=True))
    status, stage = task["status"], task["stage"]
    if action == "claim" and status == "active" and type(data.get("version")) is int:
        if not task["assignee"]:
            raise Problem(409, "Разработчику нужно вернуть импортированную задачу в бэклог для назначения.")
        if actor == task["assignee"]:
            return {"task": task}
        raise Problem(409, f"Задачу уже ведёт {task['assignee']}.")
    _version(data, task)
    if status == "done":
        raise Problem(409, "Принятая задача доступна только для чтения.")
    if not human and status != "backlog":
        if status == "review":
            raise Problem(409, "Задача ожидает проверки разработчика.")
        if not actor:
            raise Problem(403, "Укажите исполнителя текущей задачи.")
        if actor != task["assignee"]:
            raise Problem(403, f"Изменить задачу может её исполнитель {task['assignee']}.")
    if action == "edit":
        return _edit(db, task, data, actor or "Агент", human)

    details = {}
    if action == "claim" and status == "backlog":
        design = task["approval_required"] or not _complete(task)
        task.update(status="active", assignee=actor, stage="design" if design else "implementation",
                    approval_required=design)
    elif action == "release" and status == "active":
        task.update(status="backlog", assignee="", stage="")
    elif action == "progress" and status == "active":
        details = {key: _text(data, key) for key in ("progress", "blocker") if key in data}
        if not details:
            raise Problem(400, "Укажите последний шаг или причину блокировки.")
        task.update(details)
    elif action == "propose" and stage in ("design", "implementation", "revision"):
        details = {key: _text(data, key, required=True) for key in ("description", "criteria", "plan", "size")}
        if details["size"] not in SIZES:
            raise Problem(400, "Допустимые размеры: XS, S, M, L, XL.")
        task.update(stage="approval", approval_required=True, **details)
    elif action == "approve" and stage == "approval":
        task.update(stage="implementation", approval_required=False)
    elif (action == "revise" and stage == "approval") or (action == "return" and status == "review"):
        details["comment"] = _text(data, "comment", required=True)
        task.update(status="active", stage="design" if action == "revise" else "revision",
                    comment=details["comment"], proposal=None)
    elif action == "submit" and stage in ("implementation", "revision"):
        details = _submit(db, task, data)
    elif action == "accept" and status == "review":
        if task["proposal"]:
            if data.get("confirm_feature") is not True:
                raise Problem(400, "Подтвердите изменения функции или верните задачу на доработку.")
            feature = _publish(db, task["proposal"])
            task.update(feature_id=feature["id"], proposal=None)
            details.update(feature_id=feature["id"], feature_version=feature["version"])
        task.update(status="done", stage="")
    else:
        raise Problem(409, "Действие недоступно на текущем этапе задачи.")
    return _record(db, task, action, actor, **details)


class Store:
    """One local file. Every read gets a snapshot, every write locks before validation."""

    def __init__(self, path, *, existing_only=False):
        self.path = Path(path).expanduser().resolve()
        if not existing_only:
            self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        with self._transaction(write=not existing_only, initialize=not existing_only) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if not existing_only and version == 0 and not db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                for table in ("tasks", "features", "drafts"):
                    db.execute(f"CREATE TABLE {table}(id TEXT PRIMARY KEY, body TEXT NOT NULL)")
                db.execute("CREATE TABLE counters(prefix TEXT PRIMARY KEY, last INTEGER NOT NULL)")
                db.execute("INSERT INTO counters VALUES ('FWR',0),('FEAT',0)")
                db.execute("CREATE TABLE requests(id TEXT PRIMARY KEY, payload TEXT NOT NULL, response TEXT NOT NULL)")
                db.execute("PRAGMA application_id = 0x46575452")
                db.execute("PRAGMA user_version = 1")
            elif version != 1 or db.execute("PRAGMA application_id").fetchone()[0] != 0x46575452:
                raise Problem(409, "Это не база трекера или её версия не поддерживается.")

    def seed_catalog(self, drafts: list):
        """Publish the initial *drafts* once, including across different checkouts."""
        with self._transaction(write=True) as db:
            db.execute("CREATE TABLE IF NOT EXISTS markers(name TEXT PRIMARY KEY)")
            if db.execute("SELECT 1 FROM markers WHERE name='catalog'").fetchone():
                return
            if not isinstance(drafts, list):
                raise Problem(400, "Для начального каталога нужен список функций.")
            for entry in drafts:
                _only(entry, FEATURE)
                _catalog(db, "feature-propose", entry)
            db.execute("INSERT INTO markers VALUES('catalog')")

    @contextmanager
    def _transaction(self, *, write, initialize=False):
        # mode=rw refuses to silently create a second file if the original disappears.
        uri = self.path.as_uri() + ("?mode=rwc" if initialize else "?mode=rw")
        with closing(sqlite3.connect(uri, uri=True)) as db, db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def run(self, action: str, data: dict, *, human: bool = False) -> dict:
        if not isinstance(action, str) or action not in FIELDS:
            raise Problem(400, "Неизвестное действие.")
        if (action in HUMAN_ONLY and not human) or (action in AGENT_ONLY and human):
            raise Problem(403, "Недостаточно прав для этого действия.")
        if action in ("state", "show"):
            _only(data, FIELDS[action])
            with self._transaction(write=False) as db:
                if action == "show":
                    task = _task(db, _text(data, "id", required=True))
                    pending = [k for k in task["dependencies"] if _task(db, k)["status"] != "done"]
                    return {"task": task, "feature": _feature(db, task["feature_id"]), "open_dependencies": pending}
                state = {
                    name: [json.loads(row[0]) for row in db.execute(f"SELECT body FROM {name} ORDER BY rowid")]
                    for name in ("tasks", "features", "drafts")
                }
                state["tasks"].sort(key=lambda task: PRIORITIES.index(task["priority"]))
                return state
        _only(data, FIELDS[action] | {"actor", "request_id"})
        data = data.copy()
        request_id = _text(data, "request_id", required=True) if "request_id" in data else None
        data.pop("request_id", None)
        actor = DEVELOPER if human else _text(data, "actor", required=action in AGENT_ONLY)
        if not human and actor == DEVELOPER:
            raise Problem(403, "Имя разработчика зарезервировано.")
        data.pop("actor", None)
        with self._transaction(write=True) as db:
            if request_id:
                payload = _json([action, data, actor, human])
                previous = db.execute("SELECT payload,response FROM requests WHERE id=?", (request_id,)).fetchone()
                if previous:
                    if previous[0] != payload:
                        raise Problem(409, "Этот ID запроса уже использован для другой операции.")
                    return json.loads(previous[1])
            if action == "create":
                result = _create(db, data, actor or "Агент")
                if data.get("dependencies"):
                    _check_dependencies(db)
            elif action == "import":
                result = _import_tasks(db, data, actor or "Агент", human)
            elif action.startswith("feature-"):
                result = _catalog(db, action, data)
            else:
                result = _change(db, action, data, actor, human)
            if request_id:
                db.execute("INSERT INTO requests VALUES(?,?,?)", (request_id, payload, _json(result)))
            return result
