"""The whole answer's sources hold every source a section was written from (plan AN.62, D444; register item 55).

Each dispute's section is written and checked from its own part's sources; the page, the saved answer and the check across the
sections read the whole answer's. On 7 Dec 2026 a five-dispute matter could not be shown: a section cited a judgment paragraph its
dispute had picked, and the whole answer's sources had left it out, because another dispute had read that judgment - as an extract
that did not hold the paragraph. Whether a judgment was read is now asked of the dispute whose search found the paragraph. The
judgment and its words are invented.
"""
from copy import deepcopy

import pytest

from nm.core_engine import answer_sources, research
from nm.core_engine.retrieval import HybridSearcher
from tests.test_core_research import Model, proposal
from tests.test_core_understanding import context
from tests.test_current_brain_retrieval import Collection

pytestmark = pytest.mark.class_a


def library():
    """One long judgment of thirty paragraphs, too long to read whole: the first dispute's search finds its third paragraph, the
    second dispute's searches its third and its sixteenth."""
    provisions = Collection()
    provisions.rerank = lambda pairs, *, anchors=None: [1.0] * len(pairs)
    held = Collection("judgment")
    held.rows = {k: {"chunk_id": f"long{k}", "full_text": f"Paragraph {k + 1} of the long case. " + "The court reasons at length. " * 120,
                     "case_id": "long case", "case_name": "Long Case", "paragraph_num": str(k + 1),
                     "court": "Supreme Court of India", "year": "1996", "cited_by_count": 10, "paragraph_type": "reasoning"}
                 for k in range(30)}
    held.lexical = held.semantic = lambda query, depth: [15] if "D2" in query else [2]
    held.rerank = lambda pairs, *, anchors=None: [1.0] * len(pairs)
    held.judgment_paragraphs = lambda case_id: [(p, deepcopy(row)) for p, row in held.rows.items() if row["case_id"] == case_id]
    held.context = lambda position, source: {"scope": "selected_indexed_segment", "bounded": False, "unread_positions": [],
                                             "segments": [{"position": p, "row": deepcopy(held.rows[p])}
                                                          for p in (position - 1, position, position + 1) if p in held.rows]}
    return HybridSearcher({"provision": provisions, "judgment": held})


class FirstReads(Model):
    """The first dispute's pick names the judgment to read in full; the second's names none."""

    def structured(self, prompt, schema, tier, **kwargs):
        if prompt.operation == "core_research_judgment_pick":
            self.full = (lambda chosen: []) if "of dispute 2?" in prompt.user else None
        return super().structured(prompt, schema, tier, **kwargs)


def test_a_paragraph_one_dispute_picked_stays_in_the_whole_answer_though_another_dispute_read_its_judgment():
    ctx = context("Find the applicable law.")
    plan = research.accept(proposal(1, 2), ctx)
    record = research.retrieve(plan, library(), ctx, model=FirstReads())
    assert record["contract"] in research.FEW_IN_FULL
    # The first dispute read the long judgment as an extract that does not hold the sixteenth paragraph; the second read none.
    (read,) = record["judgments"]["D1"]
    assert read["whole"] is False and 15 not in {paragraph["position"] for paragraph in read["read"]}
    assert record["judgments"]["D2"] == []
    whole = answer_sources.build(ctx, record)
    for dispute_id in ("D1", "D2"):
        part = answer_sources.build(ctx, research.part_of(record, dispute_id))
        assert set(part) <= set(whole), dispute_id
        for identity, row in part.items():
            linkless = lambda r: {k: v for k, v in r.items() if k not in answer_sources._LINK_FIELDS}
            assert linkless(whole[identity]) == linkless(row), (dispute_id, identity)
    # The second dispute's sixteenth paragraph, with the paragraph either side, as its section read them.
    (work,) = research.dispute_work(plan)["D2"]
    second = [row for row in whole.values() if row["kind"] == "judgment" and work["id"] in row["work_ids"]
              and row["coverage"][0]["scope"] == "adjacent_indexed_segments"]
    assert {row["source_identity"]["position"] for row in second} >= {14, 15, 16}
    # The first dispute's own search keeps no paragraph beside its reading: it stands by its extract alone.
    first = answer_sources.build(ctx, research.part_of(record, "D1"))
    assert {row["coverage"][0]["scope"] for row in first.values() if row["kind"] == "judgment"} == {"judgment_extract"}
