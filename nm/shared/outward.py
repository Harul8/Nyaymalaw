"""Mechanical guards for the independently read outward and title projection."""
import unicodedata


OMISSION_MARK = "Incomplete draft - review before use."


def safe_title(words):
    return (isinstance(words, str) and 1 <= len(words.strip()) <= 100
            and not any(unicodedata.category(char).startswith("C") for char in words))


def _normal(words):
    text = unicodedata.normalize("NFKC", words).casefold()
    return " ".join("".join(char for char in text if not unicodedata.category(char).startswith("C")).split())


def clear_projection(protection, *surfaces):
    """Test declared individual identifiers and combined hints across all surfaces."""
    combined = _normal(" ".join(text for text in surfaces if text))
    for case in protection or []:
        hints = [_normal(hint) for hint in case["hints"]]
        if not hints or any(not hint for hint in hints) or all(hint in combined for hint in hints):
            return False
    return True


def omission_note(draft):
    omissions = draft.get("omissions") or []
    return "\n\n".join(f"Required item left out: {one['item']} [{one['source']}]. Risk: {one['risk']}. "
                          f"Advocate instruction [{one['instruction']}]." for one in omissions)
