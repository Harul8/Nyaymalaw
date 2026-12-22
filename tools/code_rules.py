"""Reads NM's own code, and says where it breaks one of NM's rules. It runs nothing.

1. No error is caught and hidden (02, AD-10, point 5): a place that catches one records it, or passes it on.
2. Nothing leaves NM except through the gateway (02, AD-11; DR-008): no other folder uses a module that can open a connection.
3. One clock (docs/03_design/shared.md, section 1).
4. No part relies on another's inside (02, Q-9): a part uses another only through what that part offers.
5. Nothing is loaded from the archive, or by a name worked out while NM runs.
6. Only the matter store opens the matters file (docs/03_design/data.md, section 6), one place opens databases, and one place locks.
7. NM's PostgreSQL writes always take turns (owner decision D5): only the store's adapter names the advisory lock or the switch
   that turns write turns off, which a test alone may use.
"""
from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROGRAMS = frozenset({"installation", "program", "start", "web_server", "worker"})

#: Calls that record an error: on its own, as the end of a step, and how records itself does it when the records file cannot be written.
RECORDS = frozenset({"record_failure", "fails", "_set_one_apart"})
CONNECTS = frozenset({"socket", "ssl", "http.client", "urllib.request", "urllib3", "httpx", "httpx2", "httpcore", "httpcore2", "requests", "aiohttp", "smtplib",
                      "imaplib", "poplib", "ftplib", "telnetlib", "nntplib", "xmlrpc", "websockets", "openai", "anthropic", "grpc"})
CONNECTS_BY_CALL = frozenset({"open_connection", "create_connection", "start_tls", "sock_connect", "connect_ex"})
GATEWAY = "nm/gateway/"
#: Starting another program is a way out too, so each file that does it is named, with why.
STARTS_PROGRAMS = {"nm/start.py": "starts NM's own two programs",
                   "nm/export/render.py": "runs the approved local LibreOffice converter (DR-017)",
                   "nm/paper_reader/formats.py": "runs the project's own ffmpeg on cleared papers (DR-046)"}
#: What only one place in NM's code may use.
ONE_PLACE = {"psycopg": "nm/shared/postgres.py", "pypdfium2": "nm/paper_reader/__init__.py", "sqlite3": "nm/shared/database.py", "cryptography": "nm/shared/locking.py", "ctypes": "nm/shared/locking.py"}
MATTERS_FILE, MATTER_STORE = "matters.db", "nm/matter_store/"
CLOCK = "nm/shared/clock.py"
#: Words only the PostgreSQL adapter may write: the lock that orders writers, and the test-only switch that turns it off (D5).
WRITE_TURNS = ("pg_advisory", "write_turns")
CLOCK_CALLS = frozenset({("datetime", "now"), ("datetime", "utcnow"), ("datetime", "today"), ("date", "today"), ("time", "time"),
                         ("time", "time_ns"), ("time", "localtime"), ("time", "gmtime"), ("time", "ctime"), ("time", "strftime")})
#: What a part offers the others: the names in its own folder's `__init__`, and its cards.
OFFERS = frozenset({"cards"})


def problems(name: str, code: str) -> list[str]:
    """What is wrong in one file. `name` is its path from the project's folder, such as `nm/engine/lead.py`."""
    return [f"{name}:{line}: {what}" for line, what in sorted(_problems(name, ast.parse(code)))]


def problems_in(folder: Path) -> list[str]:
    return [problem for path in sorted(folder.rglob("*.py"))
            for problem in problems(path.relative_to(folder.parent).as_posix(), path.read_text(encoding="utf-8"))]


def _problems(name: str, tree: ast.AST) -> Iterator[tuple[int, str]]:
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            if node.type is None:
                yield node.lineno, "catches every error, even the one that ends the program"
            elif not _records_or_passes_on(node):
                yield node.lineno, "catches an error and neither records it nor passes it on"
        elif isinstance(node, ast.Try):
            for inside in node.finalbody:
                for leaving in ast.walk(inside):
                    if isinstance(leaving, (ast.Return, ast.Break, ast.Continue)):
                        yield leaving.lineno, "leaves a `finally` early, which hides the error under way"
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for module in _modules(name, node):
                yield from ((node.lineno, what) for what in _import_problems(name, module))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if MATTERS_FILE in node.value and not name.startswith(MATTER_STORE):
                yield node.lineno, "names the matters file, which only the matter store opens"
            if any(one in node.value for one in WRITE_TURNS) and name != ONE_PLACE["psycopg"]:
                yield node.lineno, "names the lock that orders PostgreSQL writers, which only the store's adapter uses"
        elif isinstance(node, ast.Attribute) and node.attr == "write_turns" and name != ONE_PLACE["psycopg"]:
            yield node.lineno, "turns PostgreSQL write turns on or off, which only a test may do"
        elif isinstance(node, ast.Call):
            yield from ((node.lineno, what) for what in _call_problems(name, node))


def _records_or_passes_on(handler: ast.ExceptHandler) -> bool:
    for node in ast.walk(ast.Module(body=handler.body, type_ignores=[])):
        if isinstance(node, ast.Raise):
            return True
        if isinstance(node, ast.Call) and _last_name(node.func) in RECORDS:
            return True
    return False


def _last_name(node: ast.AST) -> str:
    return node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else ""


def _modules(name: str, node: ast.Import | ast.ImportFrom) -> list[str]:
    if isinstance(node, ast.Import):
        return [one.name for one in node.names]
    if node.level:
        folder = name.removesuffix(".py").split("/")[: -node.level]
        base = ".".join([*folder, *([node.module] if node.module else [])])
    else:
        base = node.module or ""
    return [f"{base}.{one.name}" for one in node.names]


def _starts_with(module: str, names: frozenset[str]) -> bool:
    return any(module == one or module.startswith(one + ".") for one in names)


def _import_problems(name: str, module: str) -> Iterator[str]:
    if _starts_with(module, frozenset({"nm.shared.postgres"})) and not name.startswith(
            ("nm/front_door/", "nm/matter_store/", "nm/records/")):
        yield "opens a PostgreSQL owner area outside the three stores"
    if _starts_with(module, CONNECTS) and not name.startswith(GATEWAY):
        yield f"uses {module.split('.')[0]}, which can open a connection, outside the gateway"
    if _starts_with(module, frozenset({"subprocess", "pty"})) and name not in STARTS_PROGRAMS:
        yield "starts another program, and is not on the list of files that may"
    for only, place in ONE_PLACE.items():
        # The type of what a transaction gives is named where its rows are read; nothing is opened by naming it.
        if (_starts_with(module, frozenset({only})) and name != place
                and not (only == "sqlite3" and name.startswith(MATTER_STORE))
                and not (only == "pypdfium2" and name == "nm/checks/rendition.py")):
            yield f"uses {only}, which only {place} does"
    if _starts_with(module, frozenset({"importlib", "runpy"})):
        yield "loads code by a name worked out while NM runs"
    if _starts_with(module, frozenset({"contextlib.suppress"})):
        yield "hides errors with `suppress`"
    if _starts_with(module, frozenset({"Archived", "tests", "tools", "standins"})):
        yield f"uses {module.split('.')[0]}, which is not part of NM"
    inside = module.split(".")
    if inside[0] == "nm" and len(inside) > 1:
        mine, theirs = name.split("/")[1].removesuffix(".py"), inside[1]
        if mine in PROGRAMS or theirs in (mine, "shared"):
            return
        if theirs in PROGRAMS:
            yield f"uses the program {theirs}"
        elif mine == "shared" and theirs.islower():
            yield f"is shared by every part, so it cannot use the part {theirs}"
        elif len(inside) > 2 and inside[2] not in OFFERS and (ROOT / "nm" / theirs / f"{inside[2]}.py").exists():
            yield f"uses the inside of {theirs} ({inside[2]}), not what it offers"


def _call_problems(name: str, node: ast.Call) -> Iterator[str]:
    last = _last_name(node.func)
    owner = _last_name(node.func.value) if isinstance(node.func, ast.Attribute) else ""
    if (owner, last) in CLOCK_CALLS and name != CLOCK:
        yield f"asks the computer for the time ({owner}.{last}), not NM's clock"
    if last in CONNECTS_BY_CALL and not name.startswith(GATEWAY):
        yield f"opens a connection ({last}) outside the gateway"
    if isinstance(node.func, ast.Name) and last in ("eval", "exec", "__import__", "compile"):
        yield f"runs code made while NM runs ({last})"
    if owner == "os" and last in ("system", "popen", "startfile", "spawnl", "spawnv", "execv"):
        yield f"starts another program (os.{last})"
    if owner == "sqlite3" and last == "connect" and name != ONE_PLACE["sqlite3"]:
        yield "opens a database itself"
    if last == "suppress":
        yield "hides errors with `suppress`"
    for word in node.keywords:
        if word.arg == "return_exceptions" and not (isinstance(word.value, ast.Constant) and word.value.value is False):
            yield "gathers errors as if they were answers"


if __name__ == "__main__":
    found = problems_in(ROOT / "nm")
    print("\n".join(found) or "NM's code keeps the rules")
    raise SystemExit(bool(found))
