# DR-006. Labels, and the rules for web search

| | |
|---|---|
| Status | Accepted by the owner, 15 December 2026 |
| Changes | 02 Architecture, draft 0.7: AD-5 and AD-6 decided. 01 Requirements does not change. |
| Raised by | 02 Architecture, draft 0.6, decisions AD-5 and AD-6, which DR-005 left open |

## The owner's decision

Both accepted, as set out in 02, draft 0.6.

**AD-5. Every source has a label; agents cite labels; code resolves them.**
- Labels are D, M, P, J, S and X, with W added for web pages.
- The advocate never sees a label: code writes each one out as a proper citation.
- The owner had asked whether labels add cost, time or a risk to quality. The answer is recorded in AD-5:
  - a few characters per passage;
  - a lookup with no model call;
  - a wrong label is caught, because every quotation must match its labelled passage.
- The first runs measure both the tokens labels add and how often a label is wrong.

**AD-6. Agents can only read, ask and write, and search the web through the gateway.** Web search is bound by four rules:
- **Through the gateway only.** Searches go to a search service the owner approves as a processor, and every query is
  logged.
- **No made-up addresses.** An agent may open only a page that a search returned, or one on an approved list of official
  sites.
- **Evidence, never instructions.** A web page is treated as evidence, never as instructions, and carries the label W.
- **Off for now.** Web search stays off until AQ-12 decides what it is used for.

## Consequences

- Every decision in 02 section 11 is now the owner's: AD-1 to AD-20.
- AQ-12 is the one open question. Its answer may change 01 by a decision record: using the web for law would change
  section 3 and Q-1.
- The search service joins the list of processors in 02 section 10, to be chosen and approved when AQ-12 is answered.
