"""Plan R1.2: the old engine is kept for the record only, so nothing active may use it.

Two ways an active file could still reach it: by name in its code (an import, a lazy import inside a function,
an attribute chain, or a dotted name or path in a string, which only fails when that line runs) and at import
time. Both are checked over the whole active population, not a list of the files that used it before the move.
Comments and docstrings may say where the old engine went: they are read by people, not run.
"""
import ast
import re
import subprocess
import sys
from pathlib import Path

from nm.shared.source_layout import active_source_files

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "nm" / "core_engine"
ARCHIVE = "Archives" + "." + "old_engine"  # built here so this file does not name itself

#: Active Python outside nm/ that may name engine modules: tools, jobs, checks and the tests that guard live code.
OTHER_ACTIVE = ("operations", "pipeline", "development_environment", "assurance")


def _active_python():
    files = set(active_source_files(root=ROOT))
    for folder in OTHER_ACTIVE:
        files.update(p for p in (ROOT / folder).rglob("*.py") if "Archives" not in p.parts)
    files.update(p for p in (ROOT / "tests").glob("*.py") if p.name != Path(__file__).name)
    return sorted(files)


_ENGINE_NAME = re.compile(r"\bnm[./]core_engine[./]([A-Za-z_]\w*)")


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        return ".".join([node.id, *reversed(parts)])
    return ""


def _code_words(text):
    """What the file's code names: imports, attribute chains and strings, never comments or docstrings."""
    tree = ast.parse(text)
    docstrings = {id(n.value) for n in ast.walk(tree)
                  if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield node.module
            yield from (node.module + "." + alias.name for alias in node.names)
        elif isinstance(node, ast.Attribute):
            yield _dotted(node)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            yield node.value


def test_no_active_code_names_the_archive_or_an_engine_module_that_is_not_there():
    present = {p.stem for p in ENGINE.glob("*.py")} | {p.name for p in ENGINE.iterdir() if p.is_dir()}
    wrong = []
    for path in _active_python():
        for word in _code_words(path.read_text(encoding="utf-8", errors="replace")):
            if ARCHIVE in word or ARCHIVE.replace(".", "/") in word:
                wrong.append((path.relative_to(ROOT).as_posix(), word[:120]))
            wrong.extend((path.relative_to(ROOT).as_posix(), "nm.core_engine." + name)
                         for name in _ENGINE_NAME.findall(word) if name not in present)
    assert wrong == []


def test_importing_every_active_module_never_reaches_the_archive():
    names = sorted({".".join(p.relative_to(ROOT).with_suffix("").parts).removesuffix(".__init__")
                    for p in active_source_files(root=ROOT)})
    script = f'''
import importlib, importlib.abc, sys
class RejectArchive(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "nm.{ARCHIVE}" or fullname.startswith("nm.{ARCHIVE}."):
            raise AssertionError("archived dependency: " + fullname)
sys.meta_path.insert(0, RejectArchive())
for name in {names!r}:
    if name.endswith("__main__"):
        continue
    importlib.import_module(name)
assert not any(n.startswith("nm.{ARCHIVE}") for n in sys.modules)
'''
    result = subprocess.run([sys.executable, "-c", script], cwd=ROOT, text=True, capture_output=True, timeout=120)
    assert result.returncode == 0, result.stderr[-3000:]
