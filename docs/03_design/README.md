# 03. Design

| | |
|---|---|
| Status | Draft 0.34, for the owner's review. Each file is reviewed and accepted on its own. |
| Date | 15 December 2026 |
| Built on | [01 Requirements](../01_requirements.md), version 1.13, and [02 Architecture](../02_architecture.md), version 1.10, with the decision records DR-001 to DR-018. |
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
| 0.8 | 15 Dec 2026 | The engine and its tools: the engine (part 7), code's checks (part 8), the paper reader (part 9) and authority sources (part 10). The map gains H50; the shared conventions gain the way a model writes a label and five codes; the data gains the papers to work from. Three new questions for the owner: DQ-4 to DQ-6. |
| 0.9 | 15 Dec 2026 | The owner accepted DQ-4 to DQ-6 ([DR-011](../decisions/DR-011-engine-decisions.md)): the lead may keep a point Terra faulted, with Terra's concern shown beside it; code works out dates and amounts, cited by the label C; web search uses a separate service, approved before it is switched on. Parts 7, 8, 10 and 11, the shared conventions, the map and the data follow. |
| 0.10 | 15 Dec 2026 | Before the screens (parts 1 to 4): the owner's instruction to keep the archived look (DD-4), and three questions from the owner's answers on the screens: signing in with a code sent by email as well (DQ-7), the public website (DQ-8), and plans, usage and payment in version 1 (DQ-9). Each has proposed wording for 01 and 02. |
| 0.11 | 15 Dec 2026 | DQ-7 revised on the owner's word: signing in stays Google and Microsoft only, and a registration and profile page is proposed instead (FR-70). FR-23's rewording moves to DQ-9, because only paying now touches it. |
| 0.12 | 15 Dec 2026 | The owner accepted DQ-7 to DQ-9 ([DR-012](../decisions/DR-012-joining-plans-and-payment.md)), asking also that every payment and its tax details be gathered in the owner's console and kept permanently (FR-75). The data gains the registration details, plans and payments. |
| 0.13 | 15 Dec 2026 | Paying online and plans with prices move to version 2 ([DR-013](../decisions/DR-013-payment-in-version-2.md)). Part 1, the web page: the archived look kept (DD-4), every screen, the picture of how NM works, and what the privacy notice and terms must change from the archive's. The map gains H51 to H53. DQ-10 proposes four things carried over from the archive. |
| 0.14 | 15 Dec 2026 | DQ-10 accepted ([DR-014](../decisions/DR-014-archive-carry-overs.md)): dictation, "How NM checked this reply", time limits on the board and signed-in devices take their places in part 1. |
| 0.15 | 15 Dec 2026 | Mock-ups of part 1's screens, in the archived look, on a private design canvas linked from part 1. |
| 0.16 | 15 Dec 2026 | The owner's word on the mock-ups: the matter board on the left of the conversation and the reading pane on its right, as in the archive; recent work at the top. Part 1 and the canvas changed to match, and the owner accepted the mock-ups. |
| 0.17 | 15 Dec 2026 | Part 2, the front door: signing in, registration, sessions, the allowance, sending, progress, dictation, closing an account and the owner's account list. Found while writing it: closing an account cannot be one transaction across two files, so it is three safe steps ([data.md](data.md), section 7); the reading pane's passage was missing from card H7; and the allowance needed a card of its own from records (H54). DQ-11 (how the allowance is shown, and where it is worked out) and DQ-12 (a guard on new trial accounts) proposed. |
| 0.18 | 15 Dec 2026 | The owner's answers on part 2. DQ-11: one balance on the account, brought up to date after every call and checked by the gateway before every model call, so a turn pauses when it runs out. DQ-12: a mobile number confirmed by a one-time code, and an email code where the provider has not confirmed the address; one trial for each number (H55). H54 becomes the daily check of balances against the records. DQ-13 (passwords) raised: a code cannot reset a password NM does not have. |
| 0.19 | 15 Dec 2026 | DQ-13 answered by the owner: people may also join and sign in with an email address and password (H56). With it: a code to the mobile number on a device NM does not know, two confirmations out of three for a new password, long passwords with no rule about symbols, and the owner's account through Google or Microsoft only. FR-34 reworded and one new requirement proposed. |
| 0.20 | 15 Dec 2026 | The owner's answer on the cost of codes: by email only in version 1, with SMS in version 2. No mobile number is asked for in version 1. In its place, one trial for each email address and a daily number of new accounts guard the trial. A new password needs a code by email, so the mailbox is the key until version 2. |
| 0.21 | 15 Dec 2026 | DQ-11 to DQ-13 accepted ([DR-015](../decisions/DR-015-sign-in-codes-and-allowance.md)) and applied to 01 (version 1.12, with FR-76 and FR-77) and 02 (version 1.8). Part 2 has no open question. |
| 0.22 | 15 Dec 2026 | The sign-in and joining mock-ups redrawn for DR-015, with two new boards, for the owner's yes. Found while drawing: the home page still said NM never asks for a password; the forgotten-password page must not claim to have written to an address that has no account; and the mail with a code should say what the code is for (H55, proposed). |
| 0.23 | 15 Dec 2026 | The owner accepted the redrawn sign-in and joining screens, and the mail that says what its code is for. Part 3, the owner's console: five screens, two cards (H58, H59) and the front door's card that opens it (H57). Found while writing it: a suspended account's running turn would have gone on spending; nothing said what "the share left" is a share of, how a mistaken amount is taken back, or what a plan does when a month begins; and nothing checked the age of the malware checker's list. DQ-14 (an authenticator code for the console), DQ-15 (which instructions are used while a new version waits), DQ-16 (the trial and new accounts a day set from the console) and DQ-17 (unused allowance in a plan) proposed. |
| 0.24 | 15 Dec 2026 | The owner's answers on the console ([DR-016](../decisions/DR-016-owners-console.md)). DQ-14: no code in version 1, so H57 is removed and the owner's Google or Microsoft account is the key. DQ-15: NM waits until new instructions are approved; waiting turns keep their places and carry on by themselves, and the owner may turn a new version down. DQ-16: the trial and the number of new accounts a day are set from the console. DQ-17: unused allowance in a plan is not carried over. Part 3 has no open question. |
| 0.25 | 15 Dec 2026 | The owner's console drawn on the canvas, for the owner's yes: Today, Turns and failures (two boards), Instructions and Feedback, with Accounts redrawn for DR-016. Found while drawing: a health check that went on failing would have mailed the owner every hour, and could have hidden another check's failure, so each is now one failure with one mail a day (part 12); and how hard the model reasons when reading and translating was never set (part 9, section 5). |
| 0.26 | 15 Dec 2026 | The owner accepted the console's screens, and the rule that a health check that goes on failing is mailed when it starts, once a day while it lasts, and when it works again (part 12). |
| 0.27 | 15 Dec 2026 | Part 4, export: one card (H9), what a reply's and a draft's file hold, how the advocate's template is filled and cleaned, the PDF, and a check that every file reads back word for word. With it, all twelve parts are written. Found while writing it: a draft was not kept apart from the lead's words about it, so a file could not have held the document alone (H15, H26); nothing said how headings, lists and tables in a reply are read (shared.md, section 9); an authority could have been lost from a draft with its label; and no tool was named for finding a Word file's printed pages (part 9). DQ-18 (the tools for Word and PDF files), DQ-19 (a checking copy of a draft) and DQ-20 (whether a draft says that AI was used) proposed. |
| 0.28 | 15 Dec 2026 | The owner's answers on export ([DR-017](../decisions/DR-017-export.md)). DQ-18: python-docx and LibreOffice, which joins 02 section 9 (version 1.9). DQ-19: the clean draft only, so the checking copy is removed. DQ-20: nothing in a draft about AI, and a sentence to the advocate with each download. Part 4 has no open question. |
| 0.29 | 15 Dec 2026 | The draft's screens drawn on the canvas, for the owner's yes: its own sheet with its sources beside it, its download step by step, and both on a phone (part 1). Found while drawing: nothing recorded that one draft revises another, so the page could not fold the earlier one away (H15, H26 and the data now say it); and nothing said how code tells a passage left out of a draft from a blank, so the count before a download could have been wrong (parts 4 and 8). |
| 0.30 | 15 Dec 2026 | The owner accepted the draft's screens, a PDF beside Word under a reply, and the two fixes found while drawing: the lead names the draft it revises, and a passage left out of a draft has its own mark. Part 1 now lists the screens that have no mock-up: starting a matter, the list of all matters with the archive, and the public pages other than Home. |
| 0.31 | 15 Dec 2026 | Journeys and failures ([journeys.md](journeys.md)): the ten journeys followed from card to card through all twelve parts, one table of everything that can fail, and the four journeys that become tests of the whole. It found 44 places where the parts did not fit, among them: in a new matter no question could have been sent for research, because a dispute had no label yet; a large file would have been refused by the tunnel with NM knowing nothing of it; a correction that came while a reply was being reviewed was read too late; and a computer waking from sleep could have run a turn twice. Every part's file, the data, the shared conventions and the map (H60, H61) follow. Three questions for the owner: DQ-21 to DQ-23. |
| 0.32 | 15 Dec 2026 | DQ-21 to DQ-23 accepted ([DR-018](../decisions/DR-018-late-papers-restores-last-days.md)): a paper read after the reply is offered with *Take it in*; a locked list of recent deletions is kept beside the backups, so that a restore does not bring back what was deleted; and the board shows only the last days that still hold, for each dispute and for the matter as a whole. 02 follows (version 1.10), and 01 and 02 now name ten journeys (01 version 1.13). No question is open. |
| 0.33 | 15 Dec 2026 | The archive inspected ([reuse.md](reuse.md)): each candidate gets a verdict, *take*, *guide* or *drop*, with what changes and what is left behind; the library is set against what part 10 needs; and the search is timed on the owner's computer. Reading the archive showed eight gaps in the new design, now covered, among them: the lead would have lost its own reasoning between rounds; a call cut off before its answer would have looked free; and a missing database file would have been replaced by an empty one. Five questions for the owner: DQ-24 to DQ-28. |
| 0.34 | 15 Dec 2026 | The last screens drawn, on ten new boards: starting a matter, moment by moment; all matters, with the archive; papers read late or in part, signing in again, and NM not available; both on a phone; and the six public pages other than Home, with the privacy notice and the terms of use in draft. One rule added: Send waits for the files. Found while drafting: registration does not ask about sharing with the AI model provider, and nothing said what happens when the words change (DQ-29); and how users are told of a leak is still to be settled, with a lawyer, before launch (part 1, section 5). |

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
| [Shared conventions](shared.md) | The clock, identifiers, labels, version stamps, failure codes, checking a hand-over, the call card, stand-ins, the layout of what the lead writes | Draft 0.15 |
| [The map of hand-overs](handovers.md) | Every hand-over between parts and with the outside, who provides it and who uses it | Draft 0.20 |
| [The data](data.md) | Every record NM keeps: its fields, who writes and reads it, how it is locked, how long it is kept | Draft 0.23 |
| [Part 5: the matter store](part-05-matter-store.md) | Its cards (H3, H7, H8, H13, H16, H23, H26 to H28, H38, H42 to H48), stages, failures, tests | Draft 0.11 |
| [Part 12: records](part-12-records.md) | Events, the outgoing-data log, the daily check of balances, the watchdog, health checks, alerts | Draft 0.10 |
| [Part 11: the gateway](part-11-gateway.md) | The approved list, model calls, web search, backups, alerts, signing in, approving instructions | Draft 0.13 |
| [Part 6: the turn runner](part-06-turn-runner.md) | How turns run and resume, Stop and Continue, safety stops, which turn starts next, restarts, NM's own jobs | Draft 0.7 |
| [Part 7: the engine](part-07-engine.md) | The lead's rounds and view, research, making a reply safe, the other side's case, the review | Draft 0.7 |
| [Part 8: code's checks](part-08-checks.md) | The checks on every reply, which replies are reviewed, the notes code adds, working out dates and amounts | Draft 0.7 |
| [Part 9: the paper reader](part-09-paper-reader.md) | The malware check, kinds of file, hidden text, reading scans and voice notes, translating | Draft 0.8 |
| [Part 10: authority sources](part-10-authority-sources.md) | The held library, reading exactly, admitting documents, web search | Draft 0.4 |
| [Part 1: the web page](part-01-web-page.md) | The look, every screen, the picture of how NM works, the privacy notice and terms; the mock-ups | Draft 0.21 |
| [Part 2: the front door](part-02-front-door.md) | Its cards (H1, H2, H5, H11, H37, H41, H51 to H53, H56, H60, H61), account states, sessions, requests from elsewhere, failures, tests | Draft 0.11 |
| [Part 3: the owner's console](part-03-owners-console.md) | Its five screens, how an act is carried out, what it cannot do, its cards (H58, H59) | Draft 0.5 |
| [Part 4: export](part-04-export.md) | Its card (H9), what a reply's and a draft's file hold, the advocate's template, the check on every file, the PDF | Draft 0.5 |
| [Journeys and failures](journeys.md) | The ten journeys followed through the parts, what can fail, the journeys that become tests of the whole, and what the tracing showed | Draft 0.4 |
| [Reuse](reuse.md) | Each candidate from the archive, with its verdict; what the library holds against what part 10 needs; what was measured | Draft 0.1 |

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
| DQ-4 | **When the lead holds that a point Terra faulted is right.** FR-25 says faults are corrected, or withheld where they cannot be. But a reviewer can be wrong too. Proposed: the lead answers each fault in one round. It corrects it; or withholds the point, with a plain note; or keeps it, and the advocate is shown Terra's concern beside the point, as a note. No fault is then dropped unseen, and a real disagreement is put to the advocate to judge. The alternative: every fault Terra raises is corrected or withheld, whatever the lead thinks. | [part-07-engine.md](part-07-engine.md), section 2.4 | Accepted: FR-25 changed ([DR-011](../decisions/DR-011-engine-decisions.md)) |
| DQ-5 | **A tool that works out dates and amounts, cited by a new label, C.** FR-17 and FR-18 ask for working that can be checked, and 02 AD-3 says code checks that it adds up. But code cannot reliably read working a model writes in its own words. Proposed: the lead works out every last day and every sum with a tool (H50), and cites the result by its C label; code then checks that the date or amount beside the label is the tool's result. It adds a label to AD-5's scheme, so it needs a decision record changing 02 section 5 and AD-5. Without it, code checks only that figures and dates match their pages, and the working is left to Terra and the advocate. | [part-08-checks.md](part-08-checks.md), H50 | Accepted: AD-5 and 02 section 5 changed ([DR-011](../decisions/DR-011-engine-decisions.md)) |
| DQ-6 | **The web search service,** which 02 AD-6 leaves to 03. Two ways: (a) the model provider's own web search, which adds no new processor, but runs inside the provider, where NM may not be able to check each page against its search, record each query before it goes, or refuse a search the advocate did not ask for; (b) a separate search service, approved as a processor and called through the gateway, with NM opening the pages itself, so that every rule of AD-6 is NM's own to enforce. Proposed: (b). The service is chosen by comparing a few on their terms for keeping queries, their price, and how well they find Indian legal sources, and the owner approves it before web search is switched on. Until then, web search stays off (FR-68 is a Should). | [part-10-authority-sources.md](part-10-authority-sources.md), section 4 | Accepted: (b) ([DR-011](../decisions/DR-011-engine-decisions.md)) |
| DD-4 | **The screens keep the archived design.** The owner's instruction: the web page, signing in, the matter board and the reading pane keep the archived layout, palette and fonts (`Archived/nm/app/app.css` and `Archived/nm/site/site.css`). Their content changes where the requirements have changed since. Anything that could be better is proposed to the owner, not assumed. | The owner, before parts 1 to 4 | The owner's instruction, 15 December 2026 |
| DQ-7 | **A registration and profile page; signing in stays Google and Microsoft only.** The owner first asked for an email sign-in as well, then decided, to keep NM simple, that users sign in only with their Google or Microsoft account, as FR-34 and AD-15 already say (so NM keeps no passwords and sends no sign-in email), and that there is a page where users register and later update their details. Proposed FR-70, a Must: *"At their first sign-in, a user registers: their name, the statement FR-53 asks for, and their acceptance of the terms of use and the privacy notice. They can see and change their details at any time on their profile page, including those a tax invoice needs. NM asks only for details it uses."* The email address is the one Google or Microsoft gives, so the profile shows it but does not change it. A change to the FR-53 statement applies from the next reply (FR-58). The profile page is also where the user sees their usage and plan (DQ-9) and closes their account (FR-57). In 02: the front door (part 2) owns registration and the profile, and the account record gains the details. | The owner's answers, 15 December 2026 | Accepted: FR-70 added; signing in unchanged ([DR-012](../decisions/DR-012-joining-plans-and-payment.md)) |
| DQ-8 | **The public website.** Agreed by the owner. 01 and 02 do not mention it, so it needs a requirement. Proposed FR-71, a Must: *"Anyone can read, before signing up, what NM does and does not do, how it works, what law it holds, how matters are kept private, the plans and their prices, the privacy notice and the terms of use. What these pages say about NM is true of NM as built."* The owner's rules for its words: no other product is named; the pages say what NM does well compared with general-purpose and legal AI tools, as statements about NM itself. A picture of how NM works, stage by stage, with what NM adds at each stage, is drawn once and used both on the site and inside the app. In 02, part 1 also serves the public pages, which read no matter. | The owner's answer, 15 December 2026 | Accepted: FR-71 ([DR-012](../decisions/DR-012-joining-plans-and-payment.md)) |
| DQ-9 | **Plans, usage and payment in version 1.** The owner decided that they are in version 1. 01 has no requirement for them. Proposed, each a Must: (1) FR-72: *"Every new account starts with a trial allowance. After it, the user chooses a plan. The owner sets the plans, their prices and their allowances, and can give a user a plan of their own, such as for chambers."* (2) FR-73: *"The user can see how much of their allowance is left, and what they have paid. When the allowance runs out, NM says so before a new turn starts and offers a plan; a turn already running is finished."* (3) FR-74: *"A user pays for a plan online, through a payment service the owner has approved. NM never sees or keeps a card number. Each payment gets a receipt, and a tax invoice where the law requires one. A user can cancel, and the plan then runs to the end of the period paid for."* (4) FR-75: *"Payment records are kept for as long as tax law requires, even after the account is closed. They carry no matter content."* (5) FR-23, reworded so that paying does not break it: *"NM never asks for a password, a code or a card number in a reply, draft or question, and never sends a link. A card number is given only on the payment service's own page."* FR-57 then says that closing an account keeps only these. A new journey, UJ10: someone reads the site, signs up, tries NM within the trial allowance, and chooses and pays for a plan. Section 3 of 01 lists plans, usage and payment as in scope, and its out-of-scope "billing" becomes "billing the advocate's clients", so the two are not confused. In 02: a payment service joins the approved processors, receiving the user's name, email address and the amount, never matter material; it tells NM when a payment is made, and NM checks that the notice is genuine; the front door owns plans and payment, and the owner's console sets the plans. The archived plans are the starting values: Pro at Rs 5,000 and Elite at Rs 10,000 a month, Enterprise by agreement, all before GST. | The owner's answer, 15 December 2026 | Accepted, with payment and tax records kept permanently and gathered for the owner: FR-72 to FR-75 ([DR-012](../decisions/DR-012-joining-plans-and-payment.md)); payment and prices moved to version 2 ([DR-013](../decisions/DR-013-payment-in-version-2.md)) |
| DQ-10 | **Four things carried over from the archive,** not required by 01, each fitting the new design without changing 01 or 02: (1) dictation in the message box through the approved speech model, the words appearing for the advocate to correct before sending (H53), without the archive's live mode; (2) "How NM checked this reply", folded under each reply, from what is already saved with it; (3) time limits on the board, each code's own worked-out date with its working; (4) signed-in devices on the profile, each to sign out. | [part-01-web-page.md](part-01-web-page.md), section 15 | Accepted ([DR-014](../decisions/DR-014-archive-carry-overs.md)) |
| DQ-11 | **The allowance, checked before every model call** (the owner's answer, 15 December 2026). One balance on the account, brought up to date after every call; when it runs out, the turn pauses with its work kept, where DR-012 had it finish. The user sees the share left, never an amount of money. Rewords FR-73. | [part-02-front-door.md](part-02-front-door.md), section 11 | Accepted ([DR-015](../decisions/DR-015-sign-in-codes-and-allowance.md)) |
| DQ-12 | **One-time codes: by email in version 1, by SMS in version 2** (the owner's answers, 15 December 2026). Version 1 asks for no mobile number. In its place, to guard the trial: one for each email address, remembered for a year after an account is closed, and at most 20 new accounts a day to start. Rewords FR-57, FR-70 and FR-72, and adds FR-77 for version 2. | [part-02-front-door.md](part-02-front-door.md), section 11 | Accepted ([DR-015](../decisions/DR-015-sign-in-codes-and-allowance.md)) |
| DQ-13 | **Email and password, as a third way to sign in** (the owner's answer, 15 December 2026), beside Google and Microsoft. A code by email sets a new password, and is asked for on a device NM does not know. Replaces "NM keeps no passwords" (DR-002, DR-012). Rewords FR-34, adds FR-76, changes AD-15. | [part-02-front-door.md](part-02-front-door.md), section 11 | Accepted ([DR-015](../decisions/DR-015-sign-in-codes-and-allowance.md)) |
| DQ-14 | **What the owner's console asks for, beyond signing in.** Proposed: a code from an authenticator app, because Google does not let NM ask it to check the person again. | [part-03-owners-console.md](part-03-owners-console.md), section 12 | Nothing more in version 1: Google or Microsoft sign-in is enough ([DR-016](../decisions/DR-016-owners-console.md)) |
| DQ-15 | **What NM does while new instructions wait for the owner.** Proposed: carry on with the approved version. | [part-03-owners-console.md](part-03-owners-console.md), section 12 | NM waits until they are approved ([DR-016](../decisions/DR-016-owners-console.md)) |
| DQ-16 | **The trial's amount and the number of new accounts a day, set from the console,** each with a note. All other settings stay in the code. | [part-03-owners-console.md](part-03-owners-console.md), section 12 | Accepted ([DR-016](../decisions/DR-016-owners-console.md)) |
| DQ-17 | **Unused allowance in a plan of an account's own** is not carried over: when a month begins, the balance is brought up to the plan's amount if it is below it, and left alone if it is above. | [part-03-owners-console.md](part-03-owners-console.md), section 12 | Accepted ([DR-016](../decisions/DR-016-owners-console.md)) |
| DQ-18 | **The tools that make files.** Proposed: python-docx, to write Word files and fill templates; LibreOffice, to make PDFs from them on NM's own computer. Adds LibreOffice to 02 section 9. | [part-04-export.md](part-04-export.md), section 3.6 | Accepted ([DR-017](../decisions/DR-017-export.md)) |
| DQ-19 | **A checking copy of a draft.** Proposed: a second download, with each source, concern and note as a comment in Word's margin. | [part-04-export.md](part-04-export.md), section 3.3 | Not taken: the clean draft only ([DR-017](../decisions/DR-017-export.md)) |
| DQ-20 | **Whether a draft says that AI helped to write it.** Proposed: nothing in the file, and a plain sentence to the advocate with each download. | [part-04-export.md](part-04-export.md), section 3.3 | Accepted ([DR-017](../decisions/DR-017-export.md)) |
| DQ-21 | **A paper that had to wait is read after NM has replied.** Proposed: NM says so in the conversation and offers a button, *Take it in*, so that nothing is spent until the advocate asks. The other way: NM starts a new turn by itself. | [journeys.md](journeys.md), section 8 | Accepted ([DR-018](../decisions/DR-018-late-papers-restores-last-days.md)) |
| DQ-22 | **How deleted matters stay deleted when NM is restored from a backup.** Proposed: with each deletion, NM also sends the backup storage a short locked list of what was deleted in the last 30 days, numbers only, and restoring applies it. The other way: after a restore, users are asked to delete again. Changes 02 (section 10, AD-12, AD-19). | [journeys.md](journeys.md), section 8 | Accepted ([DR-018](../decisions/DR-018-late-papers-restores-last-days.md)) |
| DQ-23 | **Which last days the board shows.** Proposed: only those that still hold, named by the lead with each dispute, so that one worked out from a date later corrected does not stay on the board. Changes DR-014, which said every last day worked out. | [journeys.md](journeys.md), section 8 | Accepted ([DR-018](../decisions/DR-018-late-papers-restores-last-days.md)) |
| DQ-24 | **Which pieces of the archive may be taken.** AD-14 asks for the owner's yes. Proposed: every piece marked *take* in the reuse file, with the changes named beside it. | [reuse.md](reuse.md), section 8 | Open |
| DQ-25 | **The search by meaning, on NM's own computer.** Proposed: one model, the one both indexes were made with, and the free software it needs; about 8 GB of memory, and nothing leaves the computer. Names what 02 section 9 calls *the search models*. | [reuse.md](reuse.md), section 8 | Open |
| DQ-26 | **The case index,** a small database made from the library's own judgments, with dates, judges, citations and pointers to later treatment. Proposed: use it, read-only, as part of the library; a pointer is always read before anything is said. | [reuse.md](reuse.md), section 8 | Open |
| DQ-27 | **Acts' names.** Proposed: the checked list of short names, corrected in two places; an Act always shown under the title it is held by; and both named where one Act is held under both States' names. | [reuse.md](reuse.md), section 8 | Open |
| DQ-28 | **The antivirus program on the owner's computer opens NM's encrypted connections.** Proposed: the owner sets it not to, and not to send files to its maker, before any real matter is worked on; NM then accepts only the provider's true certificate. | [reuse.md](reuse.md), section 8 | Open |
| DQ-29 | **Agreeing to the sharing with the AI model provider, and what happens when the terms or a notice change.** Proposed: a box of its own at registration, and a user accepts a new version before sending anything more; their matters stay open to them meanwhile. Changes 01 (FR-70). | [part-01-web-page.md](part-01-web-page.md), section 16 | Open |
