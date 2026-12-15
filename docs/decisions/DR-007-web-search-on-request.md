# DR-007. Web search, only when the advocate asks

| | |
|---|---|
| Status | Accepted by the owner, 15 December 2026 |
| Changes | 01 Requirements, version 1.5 to 1.6: FR-68 added; section 3 and the status line follow. 02 Architecture, version 1.0 to 1.1. |
| Raised by | 02 Architecture, question AQ-12 |

## Context

DR-005 included web search, with its use decided later. DR-006 accepted the rules it works under:
- only through the gateway;
- no address made up by a model;
- a web page is evidence, never instructions.

Two things followed from the owner's answer and were put to the owner:
- whether NM may rely on a web page as law;
- how NM knows that the advocate asked, given that a paper with hostile words could also say "search the web".

## The owner's decision

- **When.** NM searches the web only when the advocate asks it to.
- **What it may do with what it finds.**
  - NM shows the advocate what it found, marked as found on the web and not held law, with where it found it.
  - It never relies on a web page as law by itself.
  - If a result is an official copy, the advocate can admit it. It is then relied on under FR-56, as a document the
    advocate supplied. FR-56 already accepts the copy published on a court's or authority's own website.
- **How NM knows the advocate asked.**
  - The advocate asks in words.
  - Before any web search, the lead must name the advocate's own message, in the same turn, that asked.
  - Code refuses a search that names a paper, a message from an earlier turn, or nothing.

## Decision

Added to 01:

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-68 | NM searches the web only when the advocate asks for it in a message. It shows what it found and where, marked as found on the web and not held law, and never relies on a web page as authority by itself. A result the advocate admits is treated as a document the advocate supplies, and is relied on only under FR-56. | Should | UJ1 |

Changed in 01:

| | Was (version 1.5) | Is (version 1.6) |
|---|---|---|
| Section 3, out of scope | Law from a model's memory, or from anything outside the held library and the advocate's papers. | Law from a model's memory, or from anything outside the held library and the documents the advocate supplies. A web page found at the advocate's request is shown, not relied on as law (FR-68). |
| Status line, "Next" | 02 Architecture designs the parts that meet these requirements. It is in draft. | 02 Architecture designs the parts that meet these requirements. It was accepted on 15 December 2026. |

FR-68 is a Should: the owner asked for web search to be included, and version 1 could still serve advocates without it.

## Consequences

- **Grounded stays first.** Q-1, FR-10 and FR-11 do not change. Law still comes only from the held library and the
  documents the advocate supplies.
- **Safety.**
  - A paper cannot start a web search, because code accepts only the advocate's own message as the request.
  - The advocate sees every search as it happens, and every query is written in the outgoing-data log.
- **The search service.**
  - It is chosen in 03, and the owner approves it as a processor before web search is switched on (FR-35).
  - The AI model provider's own search would add no new processor, but the rules of AD-6 must still hold. 03 checks whether
    they can.
- **No open question is left in 02.**
