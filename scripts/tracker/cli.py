"""Client and process controls for the local task board. No third-party packages."""
import argparse
import http.client
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
import uuid
import webbrowser

from server import APP, HOST, serve
from store import Problem, Store

DEFAULT_DB = Path.home() / "Library/Application Support/ForeignWordsReader/Tracker/board.sqlite3"
DEFAULT_PORT = 8769
ENTRY = Path(__file__).resolve().parents[2] / "tracker"
EDITABLE = "priority size kind domain platforms description criteria plan links feature_id dependencies"
FEATURE = "title description domain android ios source"


def output(data, stream=sys.stdout):
    print(json.dumps(data, ensure_ascii=False), file=stream, flush=True)


class Usage(argparse.ArgumentParser):
    def error(self, message):
        output({"error": message}, sys.stderr)
        raise SystemExit(2)


def options():
    p = Usage(prog="./tracker", description="Локальная доска ForeignWordsReader")
    p.add_argument("--port", type=int, default=DEFAULT_PORT, help="Порт сервиса (8769)")
    p.add_argument("--actor", default=os.environ.get("CODEX_THREAD_ID") or os.environ.get("TRACKER_ACTOR"),
                   help="ID чата или уникальное имя исполнителя")
    p.add_argument("--direct", type=Path, help="Обратиться к существующей базе напрямую")
    sub = p.add_subparsers(dest="command", required=True, metavar="команда")
    for action, purpose in [("serve", "Запустить в терминале"), ("start", "Запустить в фоне"),
                            ("open", "Запустить и открыть доску")]:
        cmd = sub.add_parser(action, help=purpose)
        cmd.add_argument("--db", type=Path, default=DEFAULT_DB)
        cmd.add_argument("--empty", action="store_true", help="Не добавлять начальные черновики функций")
    sub.add_parser("status", help="Проверить сервис")
    sub.add_parser("stop", help="Остановить сервис")
    ls = sub.add_parser("list", help="Список задач")
    ls.add_argument("--status", choices=["backlog", "active", "review", "done"])
    ls.add_argument("--mine", action="store_true")
    ls.add_argument("--feature-id")
    sub.add_parser("features", help="Каталог и ожидающие решения предложения")
    sub.add_parser("state", help="Все задачи и функции")
    show = sub.add_parser("show", help="Карточка, история и связанные данные")
    show.add_argument("id")
    for name, purpose, fields in [
        ("create", "Добавить в бэклог", EDITABLE),
        ("edit", "Изменить карточку", "title " + EDITABLE),
        ("claim", "Взять задачу по ID", ""),
        ("progress", "Записать шаг или причину блокировки", "progress blocker"),
        ("propose", "Передать план на согласование", "description criteria plan size"),
        ("submit", "Передать результат на проверку", "result checks skipped links proposal"),
        ("feature-propose", "Предложить новую функцию", FEATURE),
        ("feature-edit", "Исправить неподтверждённый черновик функции", FEATURE),
        ("import", "Перенести задачи бэклога из JSON", ""),
    ]:
        cmd = sub.add_parser(name, help=purpose, argument_default=argparse.SUPPRESS)
        if name == "create":
            cmd.add_argument("title")
        elif name == "import":
            cmd.add_argument("file", type=Path, help="JSON-массив задач с ID")
        elif name != "feature-propose":
            cmd.add_argument("id")
            cmd.add_argument("--version", type=int, required=name != "claim",
                             help="Номер версии из show")
        cmd.add_argument("--request-id", help="Один и тот же ключ для повторов одной операции")
        for field in fields.split():
            flag = "--" + field.replace("_", "-")
            if field == "dependencies":
                cmd.add_argument(flag, nargs="*", help="ID через пробел, без аргументов для очистки")
            elif field == "proposal":
                cmd.add_argument(flag, type=Path, help="Файл JSON с предложением для каталога")
            else:
                cmd.add_argument(flag)
    return p.parse_args()


class ClientError(Exception):
    pass


def call(port, action, data=None):
    connection = http.client.HTTPConnection(HOST, port, timeout=8)
    try:
        # Connect directly to loopback even if the user has configured an HTTP proxy.
        headers = {"Content-Type": "application/json", "X-Tracker-Client": "cli"}
        body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
        connection.request("POST" if body is not None else "GET", "/api/" + action, body, headers)
        response = connection.getresponse()
        if response.headers.get_content_type() != "application/json":
            raise ClientError("На порту отвечает другой сервис.")
        result = json.loads(response.read())
        if response.status >= 400:
            raise ClientError(result.get("error", "Ошибка HTTP " + str(response.status)))
        if action == "health" and result.get("service") != APP:
            raise ClientError("На порту отвечает другой сервис.")
        return result
    finally:
        connection.close()


def start(args):
    db = args.db.expanduser().resolve()
    try:
        existing = call(args.port, "health")
    except ConnectionRefusedError:
        pass
    else:
        if existing.get("db") != str(db):
            raise ClientError("Порт уже занят трекером с другой базой. Выберите другой --port.")
        return existing
    db.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    log = db.parent / "tracker.log"
    command = [sys.executable, str(ENTRY), "--port", str(args.port), "serve", "--db", str(db)]
    if args.empty:
        command.append("--empty")
    with log.open("ab") as stream:
        process = subprocess.Popen(command, start_new_session=True, stdin=subprocess.DEVNULL,
                                   stdout=stream, stderr=stream, close_fds=True)
    until = time.monotonic() + 8
    while time.monotonic() < until and process.poll() is None:
        try:
            result = call(args.port, "health")
            if result["pid"] == process.pid:
                return result
        except ConnectionRefusedError:
            pass
        time.sleep(0.08)
    raise ClientError(f"Не удалось запустить сервис. Подробности в {log}")


def task_command(args):
    cmd = args.command
    if args.direct:
        path = args.direct.expanduser().resolve()
        if not path.is_file():
            raise ClientError("Не найдена общая база. Новая база не создана.")
        store = Store(path, existing_only=True)
        request = store.run
    else:
        call(args.port, "health")
        def request(action, data):
            return call(args.port, action, None if action == "state" else data)

    if cmd in ("list", "state", "features"):
        state = request("state", {})
        if cmd == "state":
            return state
        if cmd == "features":
            return {k: state[k] for k in ("features", "drafts")}
        if args.mine and not args.actor:
            raise ClientError("Укажите --actor перед командой list.")
        summary = "id title status stage assignee size priority blocker feature_id version".split()
        return {"tasks": [{k: t[k] for k in summary} for t in state["tasks"]
                          if (not args.status or t["status"] == args.status)
                          and (not args.mine or t["assignee"] == args.actor)
                          and (not args.feature_id or t["feature_id"] == args.feature_id)]}
    if cmd == "show":
        return request("show", {"id": args.id})
    data = {k: v for k, v in vars(args).items() if k not in ("port", "direct", "command", "actor")}
    if not args.actor and cmd in ("claim", "propose", "progress", "submit"):
        raise ClientError("Задайте уникальный --actor перед командой или используйте чат Codex.")
    data["actor"] = args.actor or "CLI"
    data.setdefault("request_id", str(uuid.uuid4()))
    if cmd == "import":
        data["tasks"] = json.loads(data.pop("file").read_text(encoding="utf-8"))
    if "proposal" in data:
        data["proposal"] = json.loads(data["proposal"].read_text(encoding="utf-8"))
    if cmd == "claim" and "version" not in data:
        data["version"] = request("show", {"id": args.id})["task"]["version"]
    try:
        result = request(cmd, data)
    except (TimeoutError, http.client.RemoteDisconnected, ConnectionResetError):
        # The server may already have committed this exact request.
        result = request(cmd, data)
    return dict(result, request_id=data["request_id"])


def main():
    os.umask(0o077)
    args = options()
    try:
        if not 1 <= args.port <= 65535:
            raise ClientError("Порт должен быть в диапазоне 1–65535.")
        if args.direct and args.command in ("serve", "start", "open", "status", "stop"):
            raise ClientError("Для запуска сервиса используйте --db после команды.")
        if args.command == "serve":
            serve(args.db.expanduser().resolve(), args.port, not args.empty)
            return 0
        if args.command in ("start", "open"):
            result = start(args)
            if args.command == "open":
                webbrowser.open(result["url"])
        elif args.command in ("status", "stop"):
            result = call(args.port, "health")
            if args.command == "stop":
                result = call(args.port, "stop", {"service": APP})
        else:
            result = task_command(args)
        output(result)
        return 0
    except (ConnectionRefusedError, PermissionError) as exc:
        output({"error": "Проверьте запуск ./tracker start и доступ к локальному сервису или базе.",
                "detail": str(exc)}, sys.stderr)
    except (OSError, sqlite3.Error, http.client.HTTPException, Problem, ClientError, ValueError) as exc:
        output({"error": str(exc)}, sys.stderr)
    return 1
