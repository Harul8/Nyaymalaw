"""The one list of failure codes (docs/03_design/shared.md, section 5)."""
import re

import pytest

from nm.shared import failures
from nm.shared.failures import CODES, Failure
from tools import make_failure_codes


def test_the_code_s_list_is_the_document_s_list():
    assert make_failure_codes.COPY.read_text(encoding="utf-8") == make_failure_codes.as_text(), \
        "run: python tools/make_failure_codes.py"


def test_no_code_in_the_document_s_table_was_passed_over():
    """Counted a second way: every row of the document's table that starts with something in code marks."""
    table = make_failure_codes.LIST.read_text(encoding="utf-8").split("## 5. Failure codes")[1].split("## 6.")[0]
    rows = [line for line in table.splitlines() if re.match(r"\|\s*`", line)]
    assert len(rows) == len(CODES) > 50


def test_every_code_named_in_the_design_is_in_the_list():
    parts = {code.split(".")[0] for code in CODES if "." in code}
    missing = {}
    for path in make_failure_codes.LIST.parent.glob("*.md"):
        for name in re.findall(r"`([a-z]+\.[a-z_]+)`", path.read_text(encoding="utf-8")):
            if name.split(".")[0] in parts and name not in CODES and not re.search(r"\.(py|db|md|json|csv|html|css|js)$", name):
                missing.setdefault(name, path.name)
    assert missing == {}


def test_a_code_outside_the_list_cannot_be_raised():
    with pytest.raises(ValueError):
        Failure("turn.went_wrong")


def test_what_is_recorded_of_an_unknown_error_never_holds_its_message():
    try:
        raise ValueError("the sale deed of Plot 14")
    except ValueError as error:
        seen = failures.seen(error)
    assert (seen.code, seen.kind) == ("unclassified", "ValueError")
    assert seen.place.startswith("tests/shared/test_failures.py:") and "Plot" not in repr(seen)


def test_a_failure_keeps_its_own_code():
    try:
        raise Failure("store.busy")
    except Failure as error:
        assert failures.seen(error).code == "store.busy"
