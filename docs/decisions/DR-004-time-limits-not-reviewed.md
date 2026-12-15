# DR-004. Replies that work out a time limit leave the review list

| | |
|---|---|
| Status | Accepted by the owner, 15 December 2026 |
| Changes | 01 Requirements, version 1.3 to 1.4: FR-25 changed. 02 Architecture, draft 0.5. |
| Replaces | Part of [DR-003](DR-003-review-and-tunnel.md): the replies that work out a time limit, which Claude had added to the review list |

## Context

DR-003 sent four kinds of reply to Terra's review. The owner had named three of them: the disputes, full advice and drafts.
Claude added a fourth, replies that work out a time limit, and left it for the owner to strike out.

## The owner's decision

Strike it out. Luna can work out a time limit, and code and the advocate catch errors as a back-up.

## Decision

Changed in 01:

| | Was (version 1.3) | Is (version 1.4) |
|---|---|---|
| FR-25 | Before any reply or draft is shown, its citations, quotations, names, figures and dates are checked. The replies where a mistake would cost most are also independently read for misstatements and omissions before they are shown: NM's statement of the disputes and any change to it, full advice, every draft, and any reply that works out a time limit. Faults are corrected; where one cannot be, the faulty point is withheld with a plain note. | Before any reply or draft is shown, its citations, quotations, names, figures and dates are checked. The replies where a mistake would cost most are also independently read for misstatements and omissions before they are shown: NM's statement of the disputes and any change to it, full advice, and every draft. Faults are corrected; where one cannot be, the faulty point is withheld with a plain note. |

## Consequences

- **What still guards a time limit.**
  - Code checks every time limit's working and last day (FR-17 asks that each gives its provision, starting event,
    working and last day in a form that can be checked).
  - The advocate sees all four and can check them.
  - A time limit given as part of full advice, or written into a draft, is still reviewed with that reply.
- **What is not guarded.** Whether the right provision and the right starting event were chosen, in a reply that is neither
  full advice nor a draft, rests on Luna and the advocate. Test matters include such replies, so that this is measured
  (02 section 15). If faults slip through, the list is widened again by a decision record.
- **Fewer review calls** on turns that only work out a date.
