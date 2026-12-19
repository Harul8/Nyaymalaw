"""The exact words and identity of checked changes to a matter's standing."""
from __future__ import annotations

import json
from nm.shared.outward import omission_note


def folder_use_text(uses: list[dict] | None) -> str:
    if not uses:
        return ""
    return "**Personal folder guidance**\n\n" + "\n\n".join(
        f"Item {one['item']} · version {one['revision']}: {one['reason']}" for one in uses)


def _draft_parts(draft: dict) -> tuple[str, str]:
    before = [f"## {'Incomplete reviewed draft' if draft.get('omissions') else 'Reviewed draft'}: {draft['document']}", f"Intended audience: {draft['audience']}",
              draft["instrument"], "## Private notes for the advocate"]
    after = [f"**Open instructions:** {draft['blanks']}", f"**Prior positions:** {draft['conflicts']}"]
    if draft.get("omissions"):
        after.append("**Incomplete draft — required disclosure and risk**\n\n" + omission_note(draft))
    for conflict in draft.get("sworn_conflicts") or []:
        resolution = (f"Confirmation [{conflict['confirmation']}]" if conflict.get("confirmation") else "Awaiting confirmation")
        after.append(f"Sworn fact: {conflict['fact']} [{conflict['prior']}]. {resolution}.")
    if draft.get("previous"):
        after.extend((f"**Previous draft:** {draft['previous']}", f"**Changes:** {draft['changes']}",
                      f"**Affected checks:** {draft['checks']}"))
    return "\n\n".join(before) + "\n\n", "\n\n" + "\n\n".join(after)


def draft_preview(draft: dict, notes: str) -> str:
    """Bind the proposed instrument and its private review notes as one preview."""
    before, after = _draft_parts(draft)
    return before + notes + after


def draft_matches(draft: dict, words: str) -> bool:
    before, after = _draft_parts(draft)
    return words.startswith(before) and words.endswith(after) and len(words) > len(before) + len(after)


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
    words.extend(point["reason"]+" "+point["action"] for point in projection.get("comparison") or [])
    words.extend(projection[key] for key in ("stage", "urgent", "next", "missing") if projection.get(key))
    return "\n\n".join(words)
