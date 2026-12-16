# 03 Design: part 8, code's checks

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026, as version 1.0 ([DR-024](../decisions/DR-024-design-accepted.md)); its words are draft 0.8's. DQ-5 accepted ([DR-011](../decisions/DR-011-engine-decisions.md)) |
| Date | 16 December 2026 |
| Part of | [03 Design](README.md) |
| Built on | 02 sections 4 and 10, AD-3, AD-5, AD-9; DR-011 |

*Why this part exists: a model can write a right-sounding citation to a passage that says something else, or a date one day
out. Code cannot judge law, but it can check what is mechanical, every time, at no model cost. This part does that, and is
honest about what it cannot check.*

## 1. Purpose

- **It owns:**
  - the mechanical checks on every reply and draft before it is shown (FR-25);
  - deciding which replies go to Terra's review, from facts, never from wording (AD-3);
  - the notes code adds to a reply: FR-58's notice, the note on research that was not complete, and Terra's concern beside
    a point the lead kept (section 3.2);
  - withholding what still fails after correction, with a plain note (FR-25);
  - working out dates and amounts, so that a model never does the arithmetic (H50; DR-011).
- **It never:**
  - judges a question of law or fact;
  - changes the lead's words, except to withhold a failed point or add its notes;
  - reads a reply's meaning through lists of words. A check that would need one is left to Terra and to measures on test
    matters (the owner's rule, 15 December 2026).
- **It runs inside the engine,** in the worker program (02 section 3).

## 2. Cards

**H24. Check a reply**

| | |
|---|---|
| Used by | The engine |
| Purpose | Check a reply or draft before it can be shown. |
| Input | The turn; the hand-in (H15's output) *(as its card)*: the reply's words and each draft, checked alike. Code reads the label register and the ledger (H23, H44), and asks whether the user has stated that they are an advocate (H60). |
| Task | Makes every check in section 3.1. Decides whether the reply goes to review (section 3.3). |
| Output | **Passed**, or **faults**, each with its place in the reply, the label, what is wrong and what the source says, in plain words the lead can act on. **Whether to review** *(strict)*. **What was checked,** as counts, for "How NM checked this reply" *(strict)*. |
| Failures | None of its own: a fault is an answer, not a failure. Store codes if the register cannot be read. |
| Side effects | None. A check is an event (H34). |
| Bound | One second for a long reply, as an assumption. No model call. |

After the last round, the engine calls H24 once more with *withhold*: each point that still fails is taken out, and a plain
note says what was withheld and why (FR-25). In a draft, a marked gap is left in its place, and the note stands with the reply's
words, so that the document never loses a passage unseen (part 4, section 3.3). Code writes the gap as *[withheld: what was left out,
and why]*. The lead's blanks begin with *blank* (section 3.1), so the page and export can count the two apart. Then the notes of
section 3.2 are added. Each is handed back apart from the reply's words, with its kind and the sentence it stands beside, and is saved so
(H26): the page and export show it in a style of its own.

**H50. Work out a date or an amount**

| | |
|---|---|
| Used by | The lead, as a tool |
| Purpose | Work out a last day or an amount exactly, so the reply can show working that can be checked (FR-17, FR-18). Use it for every time limit and every sum, rather than working it out yourself. |
| Input | **What it is for** *(free)*, such as *the last day for a suit for specific performance*: the board shows it. **For a date:** the starting date, with its year in full, and the page, message or earlier calculation it comes from, by label *(strict)*; what happened that day *(free)*; the period in days, months or years, and its provision, by label *(strict)*; whether the starting day counts *(strict)*; and, where the lead has them, the provisions on counting it and on a last day when the court is closed, by label *(strict)*. **For an amount:** the figures, each with its label *(strict)*, and the working: added, taken away, multiplied, or simple interest at a rate for a period *(strict)*. Example: *the last day to reply to the notice; from 3 March 2025 [D2.1], when it was received; 30 days [P5]; the starting day not counted [P6].* |
| Task | Works it out in Indian time, by the calendar (a month after 31 January is the last day of February). Gives the result a C label. |
| Output | **The result**, **the working in words**, each step with its source, and **its C label** *(strict)*. For a date, the day of the week, and a plain statement that court holidays are not taken into account, because NM does not hold the courts' calendars. |
| Failures | `handover.refused` (a figure without its label, a period it cannot read). |
| Side effects | The calculation is saved with the matter and its label (H23). |
| Bound | No model call; a fraction of a second. |

*Why a tool:* the lead writes its working in its own words, and code cannot reliably read working written freely. With the
tool, the working is code's own, and the reply cites it like any other source. It needs a new label, C, which changes the
label scheme of AD-5 (DQ-5, accepted in DR-011).

**Cards it uses:** H23 (labels), H25 (review), H44 (reading the matter) and H60 (what the user stated).

## 3. Stages and rules

### 3.1 The checks

| Check | What code does | Serves |
|---|---|---|
| Every label is real and was given | Each label in the reply is in the matter's register, and was given to the lead or to an agent of this matter. A W label stands for something found on the web: it is shown as such, never as law | FR-11, FR-68, AD-5 |
| Every quotation is word for word | Words in quotation marks, followed by a label, must be found in that label's text. Spacing, line breaks and the style of quotation marks do not count. A quotation with no label is a fault. A quotation from a translated page may give the original or the translation, and is shown with both | FR-11, FR-38 |
| Figures and dates match their page | Each date and amount in a sentence that cites a page or a message must appear on that page or in that message. Formats are read as the same: *3 March 2025* and *03.03.2025*; *Rs. 5,00,000* and *₹500000*. On a translated page, the original or the translation will do, and the figures of Hindi, Telugu and Urdu are read as the same as ours: *०३.०३.२०२५* is *03.03.2025*. Where a page writes the year with two figures, as in *12.05.98*, the day, the month and those two figures must match: code does not guess the century | FR-18 |
| Working adds up | A date or amount stated beside a C label must be that calculation's result | FR-17, FR-18 |
| The last days for the board | Each last day the lead names as holding (H15) is a date code worked out in this matter, and not an amount. Whether the lead named the right ones is not something code can see: the board shows each with what it is for and its working (DR-018) | FR-17 |
| No link, no address | No web address or email address in the lead's own words. Citations, which code writes, are not links to the outside | FR-23 |
| Blanks in drafts | A blank is written as *[blank: what is missing]*, and is not a fault | FR-46 |

**What these checks cannot see** (AD-3): whether a passage says what the reply claims; whether the right provision or
starting event was chosen; whether every fact carries its source; whether NM asked for something it must not ask for
(FR-23), or said something was done that was not (FR-24). Those are for Terra, where FR-25 names the reply, and for the
measures on test matters, which count what goes through unreviewed (02 section 15). FR-24 is also met by how NM is built:
NM's agents can do nothing beyond reading, asking and writing, and the page's own confirmations, such as *received*, come
from code only after the store has saved (H3).

### 3.2 The notes code adds

- **Research that was not complete (FR-14).** For each question of this turn whose status is *cut short*, *library
  unavailable*, *passages dropped* or *failed*, code adds a short plain note saying what could not be fully searched, and
  why. So the advocate can always tell "the library holds nothing" from "this was not fully searched", whatever the reply's
  wording. The lead and Terra see the ledger too, and usually say it in the reply.
- **Terra's concern beside a point the lead kept (FR-25, DR-011).** Where the lead keeps a point Terra faulted, code adds
  Terra's words on what is wrong beside the sentence it is about, plainly marked as the reviewer's concern. The advocate
  judges between them.
- **FR-58's notice.** For a user who has not stated that they are an advocate, code adds the short note to every reply and
  draft, and export keeps it in the file. No model is involved.

### 3.3 Which replies are reviewed (FR-25, AD-3)

| The reply | Reviewed by Terra |
|---|---|
| Form *read-back* (NM's statement of the disputes) | Yes |
| Form *full advice* | Yes |
| Form *draft* | Yes |
| Any reply that adds, removes or redefines a dispute | Yes |
| Any other reply: a short answer, a chronology | No. Code's checks only |

The decision uses only the hand-in's strict fields (H15). A time limit is reviewed only inside full advice or a draft
(DR-004).

## 4. Failures

| Code | When | What happens |
|---|---|---|
| `handover.refused` | H50's input did not fit | Back to the lead with what failed |
| Store codes | The register or ledger cannot be read | As part 5 says; the reply is not shown unchecked |

A reply is never shown because a check could not run. If the checks cannot run, the turn pauses with the store's code.

## 5. Settings

| Setting | Starting value | Why | Measured by |
|---|---|---|---|
| Date and amount formats read as the same | The common Indian forms, listed in the code with an example each | FR-18 | Faults on test matters: missed and false |
| How much of a quotation may differ | Nothing but spacing, line breaks and the style of quotation marks | FR-11 asks for word for word | False faults on test matters |

## 6. Running it alone

- **What it needs:** the matter store's stand-in, holding a register, pages and a ledger; NM's clock, set by the test.
- **The stand-in it offers:** answers H24 with set faults or *passed*, and set review decisions, so the engine's loop can be
  tested against each.

## 7. Tests

- **Each check catches its fault:** a label never given, a label given to another matter, a quotation one word out, a date
  that is not on its page, an amount in another format that is on its page (no fault), a web address in the reply.
- **No false faults** on a set of correct replies, including quotations with curly quotation marks and line breaks, and
  section numbers that are not amounts, a date that stands on its page in Hindi, Telugu or Urdu figures, and *12 May 1998* for a page that says
  *12.05.98*.
- **The review table** (section 3.3), each row.
- **Withholding.** A point that still fails is taken out, and the note says so; nothing else changes.
- **The notes.** FR-58's note is on every reply to a user who is not an advocate, and never on one to an advocate. The
  research note appears for each incomplete question, and never for a complete one.
- **H50** against worked examples: month ends, leap years, the starting day counted and not, simple interest.
- **The permanent test** (02 section 15): every label in a reply shown to the advocate resolves to a source an agent was
  given, and every quotation matches.

## 8. Reuse

Inspected in [reuse.md](reuse.md), section 3.8. This is the best fit in the archive. Taken (DR-019): from `engine/checks.py`, finding a quotation in its
source, adding days and months to a date, and reading dates and amounts in their Indian forms; and from `shared/clock_contracts.py`, today's date in
Indian time. The reader of citations written freely is not taken, because labels replaced them (AD-5).

## 9. Done

The part counts as built when:
- its cards work as written, checked on both sides;
- the tests above pass, the permanent label test above all;
- the missed and false faults on the first test matters are counted, and the owner has seen them.

## 10. Traces

| Requirement or decision | Where |
|---|---|
| FR-11, AD-5 | Section 3.1, labels and quotations |
| FR-14, AD-9 | Section 3.2, research not complete |
| FR-17, FR-18, AD-5, DR-011 | H50; section 3.1 |
| FR-23, FR-24 | Section 3.1; what the checks cannot see |
| FR-25, AD-3, DR-004, DR-011 | H24; section 3.2, Terra's concern; section 3.3; withholding |
| FR-38 | Section 3.1, quotations from translated pages |
| FR-46 | Section 3.1, blanks |
| FR-58 | Section 3.2 |
| FR-68 | Section 3.1, W labels |
