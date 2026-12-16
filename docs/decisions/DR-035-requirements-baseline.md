# DR-035. Requirements version 2.0, the baseline

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026. [01 Requirements](../01_requirements.md) becomes version 2.0, the baseline going forward |
| Changes | 01, version 1.19 to 2.0: FR-25, FR-36, FR-41, FR-92, FR-103, section 6 and Appendix A. The architecture, design and build plan follow from version 2.0 |
| Raised by | A review of version 1.19, whose findings were checked against the library and the documents on 16 December 2026 |

## Context

Version 1.19 added the reliability requirements ([DR-034](DR-034-reliability-of-legal-work.md)). A review of it found ten
places where the wording could lead the design astray, or claimed more than the library shows. Two had come in with 1.19
itself: a test built from an advocate's feedback could have kept part of a real matter after the advocate deleted it, and
a single label for how firm a conclusion is hid which part of it was in doubt.

The clearest case concerns the criminal laws. Both the old and the new are held, and two guides link their sections:
India Code's notes in the held texts, and a table of 875 matches in the legal database. Neither is complete, and 840 of
the table's rows were matched by their headings alone. The table gives section 318 of the Bharatiya Nyaya Sanhita for
both section 415 and section 420 of the Indian Penal Code, but section 318 has four sub-sections. NM following the table
would find the right judgments and could apply them to the wrong part of the new section.

## Decision

The owner accepted the ten corrections below and made the result version 2.0, the baseline going forward. None adds a
requirement or changes a priority.

| Where in 01 | What changes from 1.19 |
|---|---|
| FR-41, Appendix A | A provision that may continue an earlier one is compared with it: what was kept, changed, added or removed, divided or joined. A judgment under the earlier provision is relied on only as far as its reasoning still stands. A table or a note helps find the provisions; the texts decide. Appendix A no longer says that holding both sets of laws meets FR-41, and records what the two guides hold. |
| FR-25 | A reply of any length that advises a step the client could not easily undo, such as signing, settling, conceding, giving up a claim, withdrawing a proceeding or transferring property, is independently read. This widens DR-003. A check that finishes and finds that law or a paper is missing has not failed: the work is shown with the gap stated. |
| FR-103 | How settled the law is, how far the evidence establishes the facts and how clearly the law applies to them are kept apart, and whichever limits the conclusion is named. A conclusion of law that NM relies on again is checked against the library as it now stands. |
| FR-92 | A draft that leaves out a required disclosure, at the advocate's wish, is never presented as complete. |
| FR-36 | If an approved model is withdrawn before a replacement has passed the checks before release, the work that needs it pauses, with nothing lost, and the advocate and the owner are told. |
| Section 6 | A failure found through feedback becomes an invented test matter that holds nothing from the advocate's matter. Before a loss of quality is put to the owner, it is told apart from ordinary variation between runs, a sound difference of judgment and a corrected mistake. A fault is recorded at each step where it arose. The test matter for FR-41 has a provision that the new law divided or reworded. |

## Choices and consequences

- **A baseline.** Versions 1.16 to 1.18 changed 01 directly; 1.19 and 2.0 came through decision records. From 2.0, 01
  changes only through a decision record, and the architecture, design and build plan follow it.
- **No second model to switch to.** NM could switch to another approved model when one is withdrawn, but each would need
  its own checks before release, doubling that cost for a rare event. The work pauses instead, as D-2 already provides
  when no provider is available.
- **FR-83 stays a Should.** Only a conclusion of law that NM relies on again is checked against the library as it now
  stands (FR-103). Looking again at every matter whenever the library changes is left for later.
- **Cost.** More replies are independently read, and telling a loss from ordinary variation needs repeated runs. Each run
  of the test matters calls a paid model, and the owner approves each one.

## For the next design pass

- The independent reading must be able to report what a reply leaves out, which a fault tied to a quoted sentence cannot
  (03 part 7, H25), and must open the papers and search the held law itself (FR-105).
- A reply now needs the independent reading for what it advises, as well as for its form (03 part 8, section 3.3).
- An old criminal-law section's successor is a lead, from the table or a note, to be settled by comparing the texts
  (03 part 10).
- Estimate the cost and time of a turn early, before S12 measures them.
