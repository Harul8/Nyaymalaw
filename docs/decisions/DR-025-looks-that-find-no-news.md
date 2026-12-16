# DR-025. A look that finds no news leaves nothing in the records

| | |
|---|---|
| Status | Accepted by the owner, 16 December 2026 |
| Changes | 02 Architecture, AD-10, point 2 (version 1.14). 03 Design (version 1.1): part 5, section 2.1, rule 7; part 12, H34 and section 3 (both version 1.1). 04 Build plan, the line of S3 in section 11 (version 1.3) |
| Raised by | Building S3, where it was measured |

## The question

Every call to the matter store wrote two events, its start and its end. Three of those calls only look for news: the turns that wait, the turns whose worker
no longer holds them, and what is new in a matter that is open on a page. NM makes them all day, whether or not anyone is using it.

**Measured on 16 December 2026, on this computer, over 100 seconds:** NM at rest wrote about 14,000 lines a day, some 4.5 MB, and each open page about 11,000 more.
Nearly all of them said that there was no news. The events that tell what happened would be hard to find among them.

| Option | What it means |
|---|---|
| **(a) Leave out a look that finds no news** | The records hold what happened, and what went wrong |
| (b) Record everything, as designed | Every look can be found, among very many |

## The owner's decision

**(a).** A call that only looks for news writes one event, its end, when it finds some or when it fails. When there is no news it writes nothing. Every other call writes its start and its end, as before.

## What is given up

**A look that hangs leaves no trace of its own,** because it writes no start, and the watchdog finds a step by its start. Nothing is lost with it: a look changes nothing. What notices it:

- the health check of the worker, every five minutes, from the web server (part 12, section 3);
- the page, whose stream ends and is opened again (part 2, section 5).

## Consequences

- **The health check of the worker cannot take these events as a sign that the worker is alive.** A worker with nothing to do writes nothing. The slice that builds that check (S19) gives it a sign of its own.
- A new call that only looks for news follows the same rule.
