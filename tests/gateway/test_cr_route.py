"""CR-01 to CR-05: the real route takes the new instruction versions and answer forms. The provider here is the pretend one."""
import json
import re

from nm.engine import lead, review
from nm.engine.cards import HAND_IN
from nm.engine.instructions import DRAFT_REVIEWER, LEADS, PAGE_LOOK, PAGE_READER, REVIEWER, TRANSCRIBER
from nm.gateway.approved import APPROVED
from nm.shared import identifiers
from nm.shared.cards import schema_of
from tests.gateway.conftest import answered
from tests.gateway.test_live_local import _live, _wav


def _strict(shape):
    """What the provider asks of a strict answer form: every object closed, and every one of its fields required."""
    if isinstance(shape, dict):
        if shape.get("type") == "object" or "properties" in shape:
            assert shape["additionalProperties"] is False and sorted(shape["required"]) == sorted(shape["properties"]), shape
        # The provider's guide, as it stood on 25 December 2026, takes a `pattern` for a string, and for nothing else (CR-40: a day, a figure).
        assert not {"minLength", "maxLength", "format", "default", "oneOf", "allOf"} & {k for k, v in shape.items() if not isinstance(v, dict)}
        assert not isinstance(shape.get("pattern"), str) or (shape["type"] == "string" and re.compile(shape["pattern"]))
        for one in shape.values():
            _strict(one)
    elif isinstance(shape, list):
        for one in shape:
            _strict(one)


def test_every_version_the_copy_runs_is_listed_and_its_forms_are_strict():
    for setting in (*LEADS.values(), REVIEWER, DRAFT_REVIEWER, PAGE_LOOK, PAGE_READER, TRANSCRIBER):
        assert setting.version in APPROVED, setting.job
    assert schema_of(HAND_IN)["properties"]["kind"]["enum"][0] == "not legal"
    for shape in (schema_of(HAND_IN), schema_of(review.ASSESSMENT),
                  *({"type": "object", "additionalProperties": False, "required": list(fields), "properties": fields} for fields in (lead._SEEN, lead._WRITTEN_OUT))):
        _strict(shape)


def test_a_second_look_travels_the_real_route_as_the_page_reader_and_a_second_hearing_as_the_transcriber(outside):
    live = _live(outside)
    matter, account, turn = identifiers.new("matter"), identifiers.new("user"), identifiers.new("turn")
    whose = dict(matter=matter, account=account, turn=turn)
    shape = {"type": "object", "additionalProperties": False, "required": list(lead._SEEN), "properties": lead._SEEN}
    said = {name: getattr(PAGE_LOOK, name) for name in ("version", "job", "model", "effort", "instructions")}
    looked = outside.call(answered('{"details": []}'), **said, material=["List the details on this page."], image="/9j/" + "A" * 40,
                          shape=json.dumps(shape), step=f"{turn}/look/1/1/1", **whose)
    sent = outside.provider.sent()
    assert looked["output"] == '{"details": []}' and sent["text"]["format"]["strict"] is True and sent["reasoning"]["effort"] == "medium"
    said = {name: getattr(TRANSCRIBER, name) for name in ("version", "job", "model", "effort", "instructions")}
    heard = outside.call((200, {}, {"text": "On the 27th of November."}), **said, material=[], recording=_wav(4.0), step=f"{turn}/look/2/1/1", **whose)
    assert heard["output"].startswith("On the 27th") and live._spending.report()[0]["calls"] == 2
