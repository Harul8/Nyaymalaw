# DR-003. Which replies are reviewed, and the tunnel's provider

| | |
|---|---|
| Status | Accepted by the owner, 15 December 2026. Replies that work out a time limit were later struck from the review list by [DR-004](DR-004-time-limits-not-reviewed.md). |
| Changes | 01 Requirements, version 1.2 to 1.3: FR-25 changed; FR-66 added (planned for later); section 3 changed. 02 Architecture, draft 0.4. |
| Raised by | 02 Architecture, draft 0.3, questions AQ-11 and AQ-10 |

## Context

**Review.** FR-25 asked that every reply and draft be independently read before it is shown. The owner asked why every reply
needs this. A review costs a model call and time on every turn. Code's mechanical checks already catch a passage that was never
given, a quotation that is not word for word, and arithmetic or dates that do not match the papers. A review adds what code
cannot see. Examples: a judgment cited for the opposite of what it held; a disputed fact stated as settled; a missed dispute or
deadline.

**The tunnel.** The tunnel the pilot used decrypts the traffic on its provider's servers. That provider can therefore see every
page and paper sent between the advocate and NM, which makes it a processor under FR-35.

## The owner's decision

**Review.**
- Reviewing every reply by default costs model calls and time, so NM does not do it.
- Code checks every reply. If a check fails, the failed points go back to Luna, which reworks the reply.
- An independent review is used selectively, only where NM cannot afford to be wrong: for example, identifying the disputes,
  final drafts and final advice.
- The review is Terra's, as DR-002 already set: "Terra for review".

**The tunnel.**
- For now, the tunnel's provider is approved as a processor.
- Later, all traffic is to be encrypted all the way to NM's own computer, so that the tunnel's provider can read nothing.

## Decision

Changed in 01:

| | Was (version 1.2) | Is (version 1.3) |
|---|---|---|
| FR-25 | Before any reply or draft is shown, its citations, quotations, names, figures and dates are checked, and it is independently read for misstatements and omissions. Faults are corrected; where one cannot be, the faulty point is withheld with a plain note. | Before any reply or draft is shown, its citations, quotations, names, figures and dates are checked. The replies where a mistake would cost most are also independently read for misstatements and omissions before they are shown: NM's statement of the disputes and any change to it, full advice, every draft, and any reply that works out a time limit. Faults are corrected; where one cannot be, the faulty point is withheld with a plain note. |

Added to 01:

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-66 | Traffic between the advocate and NM is encrypted all the way to NM's own computer, so that no service it passes through can read it. Planned for a later version. | Won't | All |

Section 3 lists FR-66 among the things planned for a later version.

## How the list of reviewed replies was settled

The owner named identifying the disputes, final drafts and final advice, "and so on". Claude added replies that work out a time
limit. The reason is in 01's own words: one missed limitation date can harm a client. Code checks a time limit's arithmetic,
but not whether the right provision and starting event were chosen. The owner can strike it out.

What counts as a draft or as full advice is the form the lead gives its reply (FR-26). The statement of the disputes is any
reply that adds, removes or redefines a dispute. Code decides which replies go to review from these facts, never from the
wording of a reply.

## Consequences

- **Cost and time.** Most turns make no review call, which saves cost and time on every one of them.
- **What goes unreviewed.** A reply outside the list is checked by code only, for example a short answer that cites a
  judgment. Code confirms that the passage exists and the quotation matches; it does not confirm that the passage says what
  the reply claims. Test matters include such replies, so that the cost of not reviewing them is measured (02 section 15). If
  faults slip through, the list is widened by a decision record.
- **One second view.** The review is a different model from the writer's (Terra reads Luna's work), so where it is used it
  is a true second view.
- **The tunnel.**
  - The approved processors are recorded in one place (02 section 10).
  - Encrypting traffic all the way is planned, not built. Until then, NM's users' traffic is readable by the tunnel's
    provider, as it was in the pilot.
