# DR-005. The proposed architecture decisions the owner accepted

| | |
|---|---|
| Status | Accepted by the owner, 15 December 2026. The details of AD-10 were left to Claude, and the owner can overturn them. AD-5 and AD-6, left open here, were accepted later in [DR-006](DR-006-labels-and-web-search.md). |
| Changes | 01 Requirements, version 1.4 to 1.5: FR-67 added. 02 Architecture, draft 0.6. |
| Raised by | 02 Architecture, draft 0.5, section 11: decisions AD-1, AD-2 and AD-4 to AD-14 |

## The owner's answers

| Decision | The owner's answer | Recorded as |
|---|---|---|
| AD-1. One lead owns the matter | Yes: the lead holds everything and works with other agents, such as research agents working on several questions at once. | Accepted as proposed |
| AD-2. Search agents side by side | Yes. | Accepted as proposed |
| AD-4. Opposing counsel | It can be a specialised tool helping the lead, or a separate agent if it proves worthy. | Accepted with the owner's change (below) |
| AD-5. Labels | The owner asked whether labels add overhead to cost, time and quality. | Still open: answered in 02, AD-5, awaiting the owner's yes |
| AD-6. Agents only read, ask and write | Include web search as well; how it is used is decided later. | Still open: web search added, its use is AQ-12 |
| AD-7. Two processes | Two processes. No turn may be lost, and work paid for must never be lost. | Accepted, with the owner's condition (below) |
| AD-8. Save at every model call; safety stops | Yes. | Accepted as proposed |
| AD-9. Code keeps research outcomes and the ledger | Yes. | Accepted as proposed |
| AD-10. The event log | Yes. Make it comprehensive and easy to diagnose failures; nothing should fail silently. | Accepted; the details left to Claude (below); FR-67 added |
| AD-11. One gateway | Yes. | Accepted as proposed |
| AD-12. Conversations only added to; deleting | Yes. | Accepted as proposed |
| AD-13. The turn's inbox | Yes. | Accepted as proposed |
| AD-14. Reuse only what is named and inspected | Yes. | Accepted as proposed |

## The changes the owner made

**AD-4. The other side's case.** The lead sets out the other side's best case itself (FR-15). It can also call a specialised
tool: one focused call that builds the other side's best case on one dispute, from the papers and passages the lead gives it.
The tool hands back arguments with labels. The lead decides when to call it. A separate opposing-counsel agent, with research
of its own, is added only if tests show that it measurably improves the advice.

**AD-7. No turn lost, no paid work lost.**
- A turn waiting its turn is kept in the store, not in a process's memory, so a restart loses none.
- Paid work is never lost: AD-8 saves the work at every model call, and Continue never pays for it again.

**AD-10. Nothing fails silently.** The owner left the details to Claude. They are set out in 02, AD-10. In short:
- One event log covers all of NM's work: every turn, and every job NM runs on its own, such as the daily backup.
- Every step records a start and an end. A step with a start and no end is found by code and recorded as a failure.
- Every failure gets a code from one list, with a plain meaning. A failure with no code of its own is recorded as
  "unclassified", and that is reported too.
- The advocate is told, in plain words, of any failure that affects their work. The owner is told at once, by email, of any
  failure that needs them. An outside check tells the owner if NM cannot be reached at all.

## Added to 01

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-67 | No failure is silent. Every failure, in a turn or in work NM does on its own such as a backup, is recorded with its reason. The advocate is told of any failure that affects their work, and the owner is told promptly of any failure that needs them, without having to look for it. | Must | UJ5, UJ7 |

## Consequences

- AD-1, AD-2, AD-4 and AD-7 to AD-14 are decisions now, no longer proposals. AD-5 and AD-6 still wait for the owner.
- **Mail.** NM sends mail only to the owner, to report failures that need them, through the Gmail account named in DR-002.
  The mail carries a code and a time, never matter content, and no link.
- **The outside check.** It learns only whether NM's address answers. It receives no matter material, so it is not a
  processor under FR-35.
- **Web search** (AQ-12). Using it for law would change 01, section 3 and Q-1, by a decision record. Whatever it is used for,
  the safety rules set out in 02, AD-6 apply.
