# DR-008. The gateway is shared code that both processes use

| | |
|---|---|
| Status | Accepted by the owner, 15 December 2026 |
| Changes | 02 Architecture, version 1.1 to 1.2: part 11, section 3, AD-11 and figure 2. 01 Requirements does not change. |
| Raised by | 03 Design, question DQ-1, found while mapping the hand-overs |

## Context

- 02 AD-11 says that everything leaving NM goes through one gateway. A test can then prove that nothing leaves any other way.
- 02 placed the gateway in the worker process (part 11 and figure 2).
- Signing in happens in the web server, which contacts Google or Microsoft (AD-15). Sign-in would therefore have been the
  one thing that left NM without passing through the gateway.

## The owner's decision

The gateway becomes one shared piece of code that both processes use. Its rules do not change, only where it runs.

## What it replaces

| | Was (02 version 1.1) | Is (02 version 1.2) |
|---|---|---|
| Part 11 | Gateway (in the worker) | Gateway: shared code that both processes use, with one approved list and one outgoing-data log |
| Figure 2 | The gateway inside the worker process only | The gateway in the worker, and the same code in the web server for signing in |

## Consequences

- **AD-11 holds without an exception.** Every call that leaves NM, signing in included, goes through the gateway. The test
  that nothing leaves any other way covers both processes.
- **One list and one log.**
  - The approved list and the outgoing-data log are kept in one place that both processes read and write, not in either
    process's memory.
  - Two processes writing to one log must never lose an entry. On this computer, writes from two places to one file have
    been seen to lose lines. So 03 designs how both processes' entries reach the log safely.
- **No new part.** The gateway is still part 11. It now runs in two places, from one copy of the code.
