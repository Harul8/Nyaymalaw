"""Every package from outside is fixed to one exact version, with why NM needs it (02, AD-21)."""
import ast
import re
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _same(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _listed(file: str) -> dict[str, str]:
    found = {}
    for line in (ROOT / file).read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            row = re.fullmatch(r"([A-Za-z0-9_.-]+)==([0-9][0-9a-z.]*) +# (\S.+)", line)
            assert row, f"{file}: {line!r} needs an exact version and a reason"
            found[_same(row[1])] = row[2]
    return found


def test_what_is_installed_is_exactly_what_is_listed():
    listed = _listed("requirements.txt") | _listed("requirements-tests.txt")
    # What follows a plus sign is how that one release was built, such as for a graphics card.
    installed = {_same(one.metadata["Name"]): one.version.partition("+")[0] for one in metadata.distributions()}
    installed.pop("pip", None)
    assert installed == listed


def test_nm_uses_only_what_it_lists_for_itself():
    chosen = _listed("requirements.txt")
    owners = metadata.packages_distributions()
    for path in (ROOT / "nm").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = ([one.name for one in node.names] if isinstance(node, ast.Import)
                     else [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level else [])
            for name in {one.split(".")[0] for one in names} - sys.stdlib_module_names - {"nm", "__future__"}:
                assert any(_same(owner) in chosen for owner in owners.get(name, [])), f"{path.name} uses {name}"
