# 03. Design

| | |
|---|---|
| Status | Draft 0.7, for the owner's review. Each file is reviewed and accepted on its own. |
| Date | 15 December 2026 |
| Built on | [01 Requirements](../01_requirements.md), version 1.8, and [02 Architecture](../02_architecture.md), version 1.4, with the decision records DR-001 to DR-010. |
| Next | 04 Build plan: the phases and thin slices, each with the checks that show it works. |

| Version | Date | Change |
|---|---|---|
| 0.1 | 15 Dec 2026 | First draft: the method, the principles, the template every part follows, the shared conventions and the map of hand-overs. |
| 0.2 | 15 Dec 2026 | DQ-1 answered: the gateway is shared code that both processes use ([DR-008](../decisions/DR-008-gateway-shared-code.md)). |
| 0.3 | 15 Dec 2026 | The data: every record NM keeps, writing safely from both programs, locking, keeping and deleting, backups. Proposes DD-1 to DD-3 and asks DQ-2. Shared conventions gain the data's failure codes and the voice-note label; the map gains H40. |
| 0.4 | 15 Dec 2026 | The owner accepted DD-1 to DD-3 and the answer to DQ-2 ([DR-009](../decisions/DR-009-data-decisions.md)). The data sets out suspending and closing; the map gains H41. The advocate's own folder is proposed as DQ-3 (data, section 5.4; H42 and H43). |
| 0.5 | 15 Dec 2026 | DQ-3 accepted: the advocate's own folder is FR-69, a Should for version 1 ([DR-010](../decisions/DR-010-advocates-own-folder.md)). |
| 0.6 | 15 Dec 2026 | The foundation parts: the matter store (part 5), records (part 12) and the gateway (part 11), each to the template. The map gains five hand-overs that were missing (H44 to H48); the shared list gains the access and gateway codes; the data gains the request record and each step's bound. |
| 0.7 | 15 Dec 2026 | Part 6, the turn runner: resuming by running the turn again over its saved steps; one open turn per matter, which a new message continues; H49, one check before each step for Stop, the safety stops and the worker's hold. The matter store, the data and the map follow. |

## How to read this design

The architecture named twelve parts and said what each one owns. This design says, for each part, exactly enough for it to be
built and tested without anyone inventing behaviour along the way:
- what goes in and what comes out;
- how it fails, and who is told;
- how to show that it works.

It stops short of code.

The design is split into files, so that each part can be designed, reviewed and accepted on its own.

| File | What it holds | Status |
|---|---|---|
| This file | The method, the principles, and the template every part follows | Draft 0.1 |
| [Shared conventions](shared.md) | The clock, identifiers, labels, version stamps, failure codes, checking a hand-over, the call card, stand-ins | Draft 0.3 |
| [The map of hand-overs](handovers.md) | Every hand-over between parts and with the outside, who provides it and who uses it | Draft 0.6 |
| [The data](data.md) | Every record NM keeps: its fields, who writes and reads it, how it is locked, how long it is kept | Draft 0.5 |
| [Part 5: the matter store](part-05-matter-store.md) | Its cards (H3, H7, H8, H13, H16, H23, H26 to H28, H38, H42 to H48), stages, failures, tests | Draft 0.2 |
| [Part 12: records](part-12-records.md) | Events, the outgoing-data log, the watchdog, health checks, alerts | Draft 0.1 |
| [Part 11: the gateway](part-11-gateway.md) | The approved list, model calls, web search, backups, alerts, signing in, approving instructions | Draft 0.1 |
| [Part 6: the turn runner](part-06-turn-runner.md) | How turns run and resume, Stop and Continue, safety stops, which turn starts next, restarts, NM's own jobs | Draft 0.1 |
| One file each for parts 7 to 10, and 1 to 4 | Each part to the template below: the engine and its tools next, then the screens | Not started |
| Journeys and failures | The nine journeys traced through the parts; the failure table | Not started |
| Reuse | Each candidate from the archive inspected: reused, rewritten or dropped, and why | Not started |

They are written in that order, because each depends on the ones before it.

## The method

The owner set this method on 15 December 2026.

1. **Modular.** Each part is designed, built and tested on its own. If every part passes its own tests, a fault in the whole
   can only sit at a hand-over between parts. That narrows the search at once.
2. **Shared things first.** Parts can be designed apart only once they agree on a few things:
   - the clock;
   - identifiers;
   - labels;
   - version stamps;
   - failure codes;
   - the map of hand-overs.

   These are fixed first, in [shared.md](shared.md) and [handovers.md](handovers.md). After that, each part can be designed
   separately, even in parallel.
3. **A call card for every hand-over.**
   - Every hand-over has a card: its purpose, its input, its task, its output and its failures.
   - The card is written once, in the file of the part that provides it.
   - The same card is used to check the hand-over, to tell a model what a tool or agent is for, and to write the tests.
   - The lead itself has a card, like every other part.
4. **Strict only where code acts; free where the model thinks.** The owner's rule:
   - Nothing strict that works against what the models do well. Forced formats add tokens and time, and they lower
     quality.
   - A card fixes only what code needs in order to act: labels, dispute numbers, statuses, which tool is called and its
     required inputs.
   - Everything a model thinks or writes is natural language, in one field, with no imposed headings, sections, lengths or
     templates. A reply takes the form that fits what was asked (FR-26), and the lead chooses that form.
   - Instructions to models say what the job is, why it matters and what a good result looks like. They are not lists of
     rules. Every model step thinks, acts, checks its own work and revises.
   - A format, limit or rule that a model must follow is added only when a measured fault shows it is needed. The reason is
     recorded with it.
5. **Each part tested in the way that suits it.**
   - **Plain code:** exact tests, with the neighbouring parts replaced by stand-ins.
   - **A part driven by a model:** the code around the model is tested exactly. The model's judgment is measured on test
     matters with answer keys written first, because the same input can be worded differently each time.
   - **A part with a screen:** Playwright scenarios in a real browser, with stand-ins behind the screen.
   - **The whole:** a few journeys end to end in Playwright, with the scripted stand-in for the model provider. Every part can
     pass alone and the whole still break where they join, so these are needed. They are kept few.

   Each part's own tests run alone, in seconds, with no paid calls.
6. **In real use, the hand-overs point to the fault.**
   - Every hand-over is checked on both sides. A refusal names the part, the hand-over and the field (shared.md, section 6).
   - Every step records its part in the event log (02 AD-10).

   A failure therefore reads as "this hand-over, this field", not "the turn failed".

## Principles

1. **Everything traces.** Every detail names the part it belongs to and the requirement it serves. A detail with no reason is
   not added.
2. **Inside the architecture.** No new part and no new way out of NM. If the design finds the architecture wrong, the change
   comes through a decision record, not quietly.
3. **Hand-overs first, insides second.** What passes between parts is fixed exactly. How a part works inside is described only
   where it matters.
4. **Every failure is designed:** its code, its effect, and who is told (FR-67). Nothing is waved away as "should never
   happen".
5. **Written so it can be tested.** Each rule is stated so that a test can show it holds.
6. **Measure, don't guess.** Every number starts as a stated assumption, with how it will be measured.
7. **Reuse without the old baggage.** Archived code brings only its mechanical work: none of its old caps, keyword lists,
   extra calls or fallbacks (02 AD-14).
8. **Simple enough for a very small team** (D-3): the fewest moving parts, and well-proven tools.
9. **Privacy by design.** Matter text goes only where it is needed, and records never hold it (Q-2).
10. **Plain words, one fact in one home, and nothing decided without the owner's yes.**

## The template every part follows

1. **Purpose.** Why the part exists (from 02), what it owns, and what it never does.
2. **Cards.** The cards it provides, in full, and the cards it uses, by name ([handovers.md](handovers.md)).
3. **Stages and rules.** For example, a turn moves from waiting to running, paused, stopped or done.
4. **Failures.** Each failure, its code ([shared.md](shared.md), section 5), what happens next, and who is told.
5. **Settings.** Each with a starting value, why, and how it will be measured.
6. **Running it alone.** The stand-ins it needs, and the stand-in it offers its neighbours.
7. **Tests:**
   - its own logic;
   - both sides of each hand-over;
   - each failure, forced on purpose;
   - for a part driven by a model, its measures on test matters with answer keys;
   - for a part with a screen, its Playwright scenarios.
8. **Reuse.** What it takes from the archive, inspected and named, or "new".
9. **Done.** What must be true before the part counts as built.
10. **Traces.** The requirements and decisions it serves.

## Design decisions and questions

Proposed design decisions (DD-n) and open questions (DQ-n) are listed here as they arise. Each one the owner accepts is
recorded in [`docs/decisions/`](../decisions/).

| # | Question | Raised in | Answer |
|---|---|---|---|
| DQ-1 | **Sign-in leaves NM from the web server, but the gateway sits in the worker.** 02 AD-11 says everything that leaves NM goes through the gateway. 02 figure 2 places the gateway in the worker process. Signing in, through Google or Microsoft, happens in the web server. Proposed: the gateway becomes one shared piece of code that both processes use, with one approved list and one outgoing-data log. Its rules do not change, only where it runs. Because 02 is accepted, this needs a decision record. | [handovers.md](handovers.md) | Yes: the gateway is shared code that both processes use ([DR-008](../decisions/DR-008-gateway-shared-code.md)) |
| DD-1 | **The store is kept in SQLite,** a database held in one ordinary file, with no server to run: three database files (matters, accounts, records) and one folder of files. Several programs write to it safely, each change whole or not at all. At AD-20's last step, more workers, only the owning parts change, to a database server. | [data.md](data.md), section 2 | Accepted ([DR-009](../decisions/DR-009-data-decisions.md)) |
| DD-2 | **NM locks matter content itself, with a store key,** so locking works on any computer NM is restored to. Backups are locked again with a backup key whose unlocking half is kept only in the owner's password manager, so getting into the computer does not open old backups. | [data.md](data.md), section 4 | Accepted ([DR-009](../decisions/DR-009-data-decisions.md)) |
| DD-3 | **A web search appears in the outgoing-data log by its number; the words of the query stay with the matter, locked.** This reads 02 AD-6 with section 8, which says that log holds no matter content. No change to 02. | [data.md](data.md), section 6 | Accepted ([DR-009](../decisions/DR-009-data-decisions.md)) |
| DQ-2 | **What happens to the matters of a closed account?** FR-51 says NM deletes a matter only when the advocate does, so a closed account's matters would be kept for ever, unreachable. Proposed: suspending is the owner's step against misuse and keeps everything; closing is at the user's own request and deletes their matters as FR-51 does. Needs a decision record for 01 (FR-57). | [data.md](data.md), section 7 | Accepted: FR-51 and FR-57 changed ([DR-009](../decisions/DR-009-data-decisions.md)) |
| DQ-3 | **The advocate's own folder,** asked for by the owner when accepting DR-009: templates for drafts and standing instructions, used in all the advocate's matters, like Claude's skills, and flexible enough to hold other material later. Proposed: one kind of entry, an item, with a name, when to use it, its contents and any files. The lead sees only the list of names with each turn, and opens an item when the work needs it, so a large folder costs little. An item is the advocate's instruction, but cannot widen what NM can do or set aside its requirements. Only the advocate sees it. It needs a new requirement, proposed as FR-69, a Should: *"The advocate can keep a folder of their own, apart from their matters, of material NM uses in all their matters, such as templates for drafts and standing instructions on how they want the work done. NM uses an item where it applies and shows which it used. An item never sets aside NM's rules on law and confidentiality. Only the advocate sees their folder."* | [data.md](data.md), section 5.4 | Accepted: FR-69, a Should for version 1 ([DR-010](../decisions/DR-010-advocates-own-folder.md)) |
