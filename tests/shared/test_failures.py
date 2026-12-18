"""S1. Compare the independent reviewed catalogue, generated representation and call sites."""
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
    table = make_failure_codes.LIST.read_text(encoding="utf-8")
    rows = re.findall(r"^\|\s*`([a-z_.]+)`", table, re.MULTILINE)
    assert len(rows) == len(set(rows)) and set(rows) == set(CODES)
    assert all(CODES[k].meaning.startswith("v2 only.") for k in ("access.code_refused", "access.codes_limit"))
    assert CODES["gateway.mail_failed"].owner == "at_once"
    assert "never mail" in CODES["gateway.mail_failed"].owner_emailed


def test_every_code_named_in_the_design_is_in_the_list():
    # In S1 only activated incident codes are required. Typed waits are addressed separately.
    import ast

    names = {"handover.refused", "records.unwritable", "store.busy", "export.pdf_failed", "access.terms_changed"}
    for path in (make_failure_codes.ROOT / "nm").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "Failure" and node.args:
                if isinstance(node.args[0], ast.Constant):
                    names.add(node.args[0].value)
    assert not names - CODES.keys()


@pytest.mark.parametrize("defect", ["missing", "access.code_refused", "access.codes_limit", "alert"])
def test_challenge_catalogue(tmp_path, monkeypatch, defect):
    source = make_failure_codes.LIST.read_text(encoding="utf-8")
    wrong = tmp_path / "wrong.md"
    if defect == "missing":
        source = "\n".join(line for line in source.splitlines() if "`store.busy`" not in line)
    elif defect == "alert":
        source = source.replace("| No |", "| Unmapped |", 1)
    else:
        source = source.replace(f"`{defect}` | 2 | v2 only.", f"`{defect}` | 2 |")
    wrong.write_text(source, encoding="utf-8")
    monkeypatch.setattr(make_failure_codes, "LIST", wrong)
    if defect == "missing":
        assert make_failure_codes.as_text() != make_failure_codes.COPY.read_text(encoding="utf-8")
    else:
        with pytest.raises(ValueError):
            make_failure_codes.as_text()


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
