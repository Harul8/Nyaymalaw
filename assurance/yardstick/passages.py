"""Plan R2.3 (D455): find, in the held library, the passages each answer key says a sound answer would rest on.

A key names each judgment by its case-index identity and the words of its holding as a short pattern; a provision by its Act
and number. This reads them through the held-law search's own readers - a judgment's paragraphs, a provision by number - and
says which paragraph holds the pattern, so that the key can name the held passage and a later run can be checked against it.
Read only and free: no model, no vectors.

    python -m assurance.yardstick.passages --library C:/path/to/the/checkout/holding/legal_database 1_commercial
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from nm.core_engine.retrieval import HybridSearcher

HERE = Path(__file__).resolve().parent


def paragraph_hits(collection, case_id, pattern):
    """(paragraph number, part, the paragraph's opening words) for each held paragraph of the judgment matching the pattern."""
    hits = []
    for _, row in collection.judgment_paragraphs(case_id):
        text = " ".join(str(row.get("full_text") or "").split())
        if re.search(pattern, text, re.I):
            hits.append((row.get("paragraph_num"), row.get("part"), text[:220]))
    return hits


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--library", required=True)
    parser.add_argument("matter")
    args = parser.parse_args()
    wanted = json.loads((HERE / "matters" / args.matter / "passages.json").read_text(encoding="utf-8"))
    judgments = HybridSearcher.local(root=Path(args.library)).collections["judgment"]
    found = {}
    for item in wanted["judgments"]:
        hits = paragraph_hits(judgments, item["case_id"], item["pattern"])
        found[item["case_id"]] = [{"paragraph": num, "part": part, "opens": words} for num, part, words in hits]
        print(f"{item['case_id']}: {len(hits)} paragraph(s) for {item['for']}")
        for num, part, words in hits[:3]:
            print(f"   para {num} ({part}): {words[:160]}")
    (HERE / "matters" / args.matter / "passages_found.json").write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8",
                                                                         newline="\n")


if __name__ == "__main__":
    main()
