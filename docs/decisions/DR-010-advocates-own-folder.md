# DR-010. The advocate's own folder

| | |
|---|---|
| Status | Accepted by the owner, 15 December 2026 |
| Changes | 01 Requirements, version 1.7 to 1.8: FR-69 added, a Should for version 1; section 3. 02 Architecture, version 1.3 to 1.4: parts 4 and 5, section 4, section 8, sections 14 and 15. 03 Design: [data.md](../03_design/data.md), section 5.4, and [handovers.md](../03_design/handovers.md), H42 and H43, are no longer proposals. |
| Raised by | The owner, when accepting DR-009. Proposed in 03 Design as DQ-3. |

## Context

When accepting the data decisions (DR-009), the owner asked for a separate folder where an advocate keeps templates for
drafts and standing instructions, like the skills feature of Claude, kept flexible so that other material can be added later.
01 had no such requirement: FR-45 lets the advocate give a template, but only as a paper within one matter.

## The owner's decision

FR-69 is added, a Should for version 1, in the words proposed in 03 Design (DQ-3).

## What it replaces

| | Was (01 version 1.7) | Is (01 version 1.8) |
|---|---|---|
| FR-69 | — | The advocate can keep a folder of their own, apart from their matters, of material NM uses in all their matters, such as templates for drafts and standing instructions on how they want the work done. NM uses an item where it applies and shows which it used. An item never sets aside NM's rules on law and confidentiality. Only the advocate sees their folder (DR-010). |
| 01 section 3, in scope | — | The advocate's own folder of templates and standing instructions, used in all their matters (FR-69). |

In 02 (version 1.3 to 1.4):
- **Part 5, the matter store,** also owns the advocate's own folder.
- **Part 4, export,** can use a template from the folder.
- **The lead** is given the list of the advocate's items with each turn, and opens one when the work needs it.
- **Section 8** keeps the folder locked, readable by the user only, until the user removes an item or closes their account.
- **Section 14** traces FR-69.
- **Section 15** adds one permanent test.

## Consequences

- **One kind of entry.** The folder holds items. Each has a name, when to use it, its contents and any files. A new kind of
  material needs no change to the store ([data.md](../03_design/data.md), section 5.4).
- **Low cost.** The lead sees only each item's name and when to use it, and opens an item only when the work needs it. A large
  folder therefore costs a few lines per turn.
- **Safe.** An item is the advocate's own instruction. It cannot widen what agents can do (AD-6), and it cannot set aside NM's
  requirements. Where an item asks for something NM must not do, NM says so and does the rest.
- **Private.** The owner never sees the folder, just as with a matter (FR-64). It is deleted when the user closes their
  account (FR-57).
- **Built after the Musts.** As a Should, it is built once the journeys the Musts need are working.
