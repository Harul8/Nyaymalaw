"""The exact words and identity of checked changes to a matter's standing."""
from __future__ import annotations

import json


def candidate_fingerprint(key, matter: str, turn: str, revision: int, form: str, words: str,
                          projection: dict | None) -> str:
    fields = (matter, turn, str(revision), form, "advocate", words)
    if projection:
        fields += (json.dumps(projection, sort_keys=True, ensure_ascii=False),)
    return key.fingerprint(*fields)


def projection_text(projection: dict | None) -> str:
    """The displayed board's proposed wording, including actual citations."""
    if not projection:
        return ""
    words = [f"Issue {issue.get('name') or issue.get('label')}: {issue['standing']}"
             for issue in projection.get("issues") or []]
    words.extend(projection[key] for key in ("stage", "urgent", "next", "missing") if projection.get(key))
    return "\n\n".join(words)
