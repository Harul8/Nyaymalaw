# DR-011. The engine's decisions: Terra's faults, a tool for dates and amounts, and the web search service

| | |
|---|---|
| Status | Accepted by the owner, 15 December 2026 |
| Changes | 01 Requirements, version 1.8 to 1.9: FR-25. 02 Architecture, version 1.4 to 1.5: section 3 (part 8), section 4, section 5, AD-3, AD-5, sections 11, 14 and 15. 03 Design: DQ-4, DQ-5 and DQ-6 are no longer proposals (parts 7, 8, 10 and 11, [shared.md](../03_design/shared.md), [handovers.md](../03_design/handovers.md), H50, and [data.md](../03_design/data.md)). |
| Raised by | 03 Design draft 0.8, as DQ-4, DQ-5 and DQ-6 |

## Context

Designing the engine and its tools (03 parts 7 to 10) raised three questions that 01 and 02 did not settle.

- **Terra can be wrong too.** FR-25 said that faults are corrected, or withheld where they cannot be. That left no room for
  the lead to hold, with reason, that a point Terra faulted is right. The lead would have to give way every time, even when
  it had the better of the argument.
- **Working that code can check.** FR-17 and FR-18 ask for working that can be checked, and AD-3 says code checks that the
  working adds up. But a model writes its working in its own words, and code cannot reliably read working written freely.
- **Which web search service.** AD-6 allows web search through the gateway, and left the choice of service to 03.

## The owner's decisions

1. **DQ-4. The lead answers each of Terra's faults, and may keep a point it holds is right.** In one round, for each fault,
   the lead either corrects it, or withholds the point with a plain note, or keeps it. Where it keeps a point, the advocate is
   shown Terra's concern beside it, as a note. No fault is dropped unseen, and a real disagreement is put to the advocate to
   judge.
2. **DQ-5. Code works out dates and amounts, and the reply cites the result by a new label, C.** The lead works out every
   last day and every sum with a tool (03 H50), and cites the result by its C label. Code checks that the date or amount
   beside a C label is the tool's result. A model therefore never does the arithmetic.
3. **DQ-6. Web search uses a separate search service.** The service is approved as a processor and called through the
   gateway, and NM opens the pages itself, so every rule of AD-6 is NM's own to enforce. The model provider's own web search
   is not used, because it runs inside the provider, where NM may not be able to check each page against its search, record
   each query before it goes, or refuse a search the advocate did not ask for. The service is chosen by comparing a few on
   their terms for keeping queries, their price, and how well they find Indian legal sources. The owner approves it before
   web search is switched on, and until then web search stays off (FR-68 is a Should).

## What it replaces

In 01 (version 1.8 to 1.9):

| | Was (01 version 1.8) | Is (01 version 1.9) |
|---|---|---|
| FR-25 | Before any reply or draft is shown, its citations, quotations, names, figures and dates are checked. The replies where a mistake would cost most are also independently read for misstatements and omissions before they are shown: NM's statement of the disputes and any change to it, full advice, and every draft. Faults are corrected; where one cannot be, the faulty point is withheld with a plain note (DR-003, DR-004). | Before any reply or draft is shown, its citations, quotations, names, figures and dates are checked. The replies where a mistake would cost most are also independently read for misstatements and omissions before they are shown: NM's statement of the disputes and any change to it, full advice, and every draft. Faults are corrected; where one cannot be, the faulty point is withheld with a plain note. Where NM holds that a point the independent reading faulted is right, it may keep the point, and shows the advocate that reading's concern beside it (DR-003, DR-004, DR-011). |

In 02 (version 1.4 to 1.5):
- **Section 3, part 8, code's checks,** also works out dates and amounts when the lead asks.
- **Section 4.** Code's checks hand back a worked-out date or amount with its C label. In the steps that make a reply safe,
  step 2 checks that every date or amount cited by a C label is code's result, and step 5 becomes: the lead answers each of
  Terra's faults, by correcting it, withholding the point, or keeping it with Terra's concern shown beside it.
- **Section 5.** The label C is added: a date or amount worked out by code at the lead's request, with its working.
- **AD-3** gains the lead's answer to Terra's faults. **AD-5** gains the label C, and serves FR-17 and FR-18.
- **Section 11** says that DR-011 changed AD-3 and AD-5.
- **Section 14.** FR-15 to FR-18 are also served by AD-5.
- **Section 15** gains a permanent test: a date or amount cited by a C label is code's result. The reviewer's measure also
  counts how often the lead keeps a point Terra faulted, and which of them was right.

DQ-6 changes nothing in 01 or 02. 02 already says that a web search service is chosen in 03 and approved before web search
is switched on (section 10). The choice of a separate service is recorded in 03 part 10.

## Consequences

- **Terra's review stays honest both ways.** The reviewer is not overruled silently, and the lead is not made to give way
  where it is right. The cost is a note the advocate may need to weigh. The test matters measure how often the lead keeps a
  faulted point and who was right; if the lead keeps too many wrongly, the rule is revisited by a decision record.
- **The lead says what it did with each fault.** Its hand-in after a review states, for each of Terra's faults, corrected,
  withheld or kept, so that code knows where to put Terra's concern ([part-07-engine.md](../03_design/part-07-engine.md),
  H15).
- **Dates and sums are exact.** Arithmetic is code's own: months by the calendar, the starting day counted or not as the
  provision says, in Indian time. The working shown to the advocate is code's, so it can be checked. A date says plainly that
  court holidays are not taken into account, because NM does not hold the courts' calendars.
- **One more label, at little cost.** A C label is a few characters, like any other. A calculation is saved with the matter
  and never changes ([data.md](../03_design/data.md)).
- **What the tool cannot do.** It does not choose the provision or the starting event. Those remain the lead's judgment, and
  are reviewed by Terra only inside full advice or a draft (DR-004).
- **Web search waits.** Until the owner approves a service, the lead tells the advocate that web search is not yet available.
  Nothing else in NM waits on it.
