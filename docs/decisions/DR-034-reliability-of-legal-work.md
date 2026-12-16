# DR-034. Reliability of legal work

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026 for version 1.19 of [01 Requirements](../01_requirements.md) |
| Changes | 01, versions 1.18 to 1.19, sections 1, 4, 5, 6 and 10. The architecture, design and build plan still have to follow. |
| Raised by | The owner's review of how an error in AI-assisted work could harm a client even when all the citations are genuine |

## Context

Suppose a file holds a signed agreement, a draft replacement and an amendment to one clause. A brief can quote the
agreement exactly and still advise on the wrong obligation. A second reading confined to those quotations can miss
the same amendment. Even after a correction, a downloaded draft or an earlier hearing note may still carry the mistake.

## Decision

The owner adopted the reliability requirements, including withholding work whose required checks fail and stopping a
release on a critical test failure until the fault is corrected and the work retested. The requirements and the
acceptance cases are in [01, sections 5 and 6](../01_requirements.md#5-functional-requirements).

| Where in 01 | What changes from 1.18 |
|---|---|
| FR-101, FR-110 | Deal with an uncertain reading and establish which parts of which document applied at the relevant time. |
| FR-11, FR-102, FR-103, FR-107 | Require support in context, look for omissions, show what each material conclusion depends on and limit the answer to what the sources support. |
| FR-82, FR-94, FR-104, FR-106 | Explain a changed view and flag earlier work affected by an error, even when the advocate supplied nothing new. Make the distinction in UJ2 explicit for chronologies too. NM flags changes when it considers the new material and revises the work on request. |
| FR-25, FR-105, FR-109 | Check the work actually shown. The independent reading can examine original material beyond the passages selected for the reply. Show the advocate what still needs attention. |
| FR-108 | Separate matters throughout the work, including two matters belonging to the same advocate. |
| Q-12 to Q-15 | Measure consistency, deterioration after changes, material omissions and judgment under uncertainty. Section 6 specifies when a release must wait. |
| FR-07, FR-09, FR-41, FR-79 | A fact never rests on NM's own earlier work. Each party and person is kept distinct. Judgments given under an earlier provision that a new law re-enacts are found too. A provision is read whole, with its provisos, the definitions it uses and anything that overrides it. |
| FR-102, FR-103, FR-105, FR-109 | Omissions are checked against the law NM may rely on. Each condition of a rule is taken in turn, and each conclusion says how firm it is. The independent reading opens the papers and searches the held law itself, for contrary authority among the rest. What still needs verifying comes most consequential first, and is kept short. |
| FR-33, FR-36, section 6 | The owner approves the models NM uses, each at a stated version, and each reply records them. Moving to a new version waits for the checks before release. Loss of quality short of a critical failure is released only once the owner accepts it. Every failure found becomes a test case, and five more test matters try the new clauses. |

The owner agreed the changes in the last three rows the same day, after an analysis of how AI can go wrong in legal work.
They joined this record when the two drafts of version 1.19 were merged.

## Choices and consequences

- **Review.** [DR-003](DR-003-review-and-tunnel.md) made the second reading selective. FR-25 keeps the list in 1.18.
  A mechanical match alone cannot settle whether a passage supports the point. A material correction can require
  another reading of the parts it affects, with a cost in time and model use. This supersedes the single round in
  [DR-011](DR-011-engine-decisions.md) where that round would leave a material change unchecked.
- **Incomplete work.** A warning beside an unchecked recommendation still leaves the advocate a recommendation they
  could act on. NM withholds the affected work. Where the missing check concerns the whole answer, the whole answer
  waits. Where verified parts stand alone, the advocate can use them and see what is outstanding.
- **Earlier work.** A correction is visible alongside the old work in NM. Saved replies retain their original words.
  A late paper still waits for the advocate's next request under [DR-018](DR-018-late-papers-restores-last-days.md).
  NM can warn about a copy already taken away only within NM. The draft file follows [DR-017](DR-017-export.md).
- **Release.** A single average score can conceal a missed remedy, an unsupported conclusion or disclosure of another
  client's material. A critical failure stops release even if other scores improve. The evaluation records the failure
  and the outcome of the retest. Measured targets for other qualities follow OQ-7.

## For the next design pass

Trace the requirements through reading papers, research, review after a correction, resuming a turn, the matter
board and downloads. In particular, reconcile the single review in 03 parts 7 and 8 with FR-25 and FR-105. Carry the
release checks into 04. The answer keys belong with the evaluation, outside the instructions given to a model.
