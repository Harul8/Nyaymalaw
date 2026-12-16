# 02. Architecture

| | |
|---|---|
| Status | Accepted by the owner on 15 December 2026, as version 1.0. It changes only through a decision record in `docs/decisions/`, which says what it replaces. Versions 1.1 to 1.17 apply DR-007 to DR-013, DR-015, DR-017 to DR-019, DR-021, DR-022, DR-025, DR-026, DR-031 and DR-032. Every decision in section 11 is the owner's (DR-002 to DR-008, DR-011, DR-012, DR-015, DR-018, DR-019, DR-022, DR-031, DR-032). No question is open (section 13). |
| Date | 16 December 2026 |
| Built on | 01 Requirements, version 1.15 (version 1.0 accepted 14 December 2026; DR-001 to DR-005, DR-007, DR-009 to DR-013, DR-015, DR-018, DR-019 and DR-032 applied since). The design inputs X1 to X6 in the appendix of `Archived/docs/architecture/ARCHITECTURE.md`. |
| Next | 03 Design details each part: its contracts, its data and the words its model is given. It starts on the owner's word. |

| Version | Date | Change |
|---|---|---|
| 0.1 | 15 Dec 2026 | First draft. |
| 0.2 | 15 Dec 2026 | AQ-4 answered by the owner and added to 01 as FR-60 to FR-63 ([DR-001](decisions/DR-001-malware-records-backups.md)). Backups are kept 30 days, so AD-12 no longer needs a key per matter: it now deletes the files and lets the backups expire. Sections 1, 3, 7 to 10, 12, 14 and 15 and figure 2 follow. |
| 0.3 | 15 Dec 2026 | The owner's answers to AQ-1 to AQ-9 applied ([DR-002](decisions/DR-002-architecture-answers.md)): AD-15 to AD-20 added (sign-in, the analysis written once, models, reading and translating, running on the owner's computer, size). AD-3 and AD-7 follow. AQ-10 (the tunnel's provider) and AQ-11 (which replies are reviewed) raised. Every section and both figures updated. |
| 0.4 | 15 Dec 2026 | The owner's decisions on AQ-10 and AQ-11 applied ([DR-003](decisions/DR-003-review-and-tunnel.md)). Code checks every reply and Luna corrects what fails; Terra reviews only the replies where a mistake would cost most (AD-3 and AD-17 rewritten; sections 1, 3, 4, 6, 14, 15). The tunnel's provider is approved for now, and encrypting traffic all the way is planned (FR-66; sections 2, 9, 10). The approved processors are listed in section 10. |
| 0.5 | 15 Dec 2026 | Replies that work out a time limit leave Terra's review list ([DR-004](decisions/DR-004-time-limits-not-reviewed.md); sections 4, 11). The status line, which still said draft 0.3, corrected. |
| 0.6 | 15 Dec 2026 | The owner accepted AD-1, AD-2, AD-4 and AD-7 to AD-14 ([DR-005](decisions/DR-005-architecture-decisions-accepted.md)). AD-4 changed: a tool the lead can call, and an agent only if proven. AD-7: no turn and no paid work lost. AD-10 rewritten so that nothing fails silently (FR-67): one log for turns and NM's own jobs, steps without an end found, one list of codes, the owner told by email, an outside check. AD-5 answers the owner's question on overhead. AD-6 adds web search, its use open (AQ-12). Sections 1 to 4, 7, 11, 13 to 15 and figures 1 and 2 updated. |
| 0.7 | 15 Dec 2026 | The owner accepted AD-5 (labels) and AD-6 (read, ask, write, and web search under its rules) ([DR-006](decisions/DR-006-labels-and-web-search.md)). Label W added to section 5; the search service added to the processors in section 10. |
| 1.0 | 15 Dec 2026 | Accepted by the owner. The content is draft 0.7's, unchanged. |
| 1.1 | 15 Dec 2026 | AQ-12 answered ([DR-007](decisions/DR-007-web-search-on-request.md)): web search only when the advocate asks, never law by itself, an official copy relied on once the advocate admits it under FR-56 (FR-68). AD-6, sections 2, 3, 5, 10, 13 to 15 and figures 1 and 2 follow. |
| 1.2 | 15 Dec 2026 | The gateway is shared code that both processes use, so signing in also leaves NM only through it ([DR-008](decisions/DR-008-gateway-shared-code.md)). Part 11, section 3, AD-11 and figure 2 follow; figure 2 also now shows that backups leave through the gateway. |
| 1.3 | 15 Dec 2026 | Only the user can close their own account, and closing deletes its matters; the owner can suspend ([DR-009](decisions/DR-009-data-decisions.md)). Section 8 follows. DR-009's other decisions (the database, locking, web queries in the log) belong to 03 and change nothing here. |
| 1.4 | 15 Dec 2026 | The advocate's own folder (FR-69, [DR-010](decisions/DR-010-advocates-own-folder.md)): the matter store keeps it, export can use its templates, the lead sees its list with each turn and opens an item when needed. Parts 4 and 5, sections 4, 8, 14 and 15 follow. |
| 1.5 | 15 Dec 2026 | The engine's decisions ([DR-011](decisions/DR-011-engine-decisions.md)): the lead answers each of Terra's faults, and may keep a point it holds is right, with Terra's concern shown beside it (FR-25); code works out dates and amounts, cited by a new label, C. Section 3 (part 8), sections 4, 5, 11, 14 and 15, AD-3 and AD-5 follow. The web search service is chosen in 03, as 02 already said. |
| 1.6 | 15 Dec 2026 | Joining NM ([DR-012](decisions/DR-012-joining-plans-and-payment.md)): registration and the profile (FR-70), the public website (FR-71), plans, the allowance and payment through an approved payment service (FR-72 to FR-74), and payment and tax records kept permanently for the owner (FR-75). Signing in stays Google and Microsoft only. Sections 2, 3, 6, 8, 10, 11, 12, 14 and 15, AD-15 and figures 1 and 2 follow. |
| 1.7 | 15 Dec 2026 | Paying online and plans with prices move to version 2 ([DR-013](decisions/DR-013-payment-in-version-2.md)); the owner gives more allowance by hand. Sections 2, 3, 6, 8, 10, 14 and 15 and figures 1 and 2 follow. |
| 1.8 | 15 Dec 2026 | Signing in and the allowance ([DR-015](decisions/DR-015-sign-in-codes-and-allowance.md)): an email address and password as a third way to sign in, with codes by email (FR-34, FR-70, FR-76); the gateway checks the allowance before every model call, and a turn pauses when it runs out (FR-73); SMS is planned for version 2 (FR-77). Sections 2, 3, 6, 7, 8, 10, 12, 14 and 15, AD-11, AD-15 and figure 1 follow. |
| 1.9 | 15 Dec 2026 | Export's tools ([DR-017](decisions/DR-017-export.md)): LibreOffice, a free office program, joins what runs on NM's computer, to make PDFs and to find a Word paper's printed pages. Section 9 follows. |
| 1.10 | 15 Dec 2026 | What was deleted stays deleted after a restore ([DR-018](decisions/DR-018-late-papers-restores-last-days.md)): a locked list of recent deletions, numbers only, also goes to the backup storage, and restoring applies it. Sections 2, 7, 8, 9, 10 and 15, AD-12 and AD-19 follow. Section 15 names ten journeys. |
| 1.11 | 16 Dec 2026 | Reuse, connections and agreeing ([DR-019](decisions/DR-019-reuse-connections-and-agreeing.md)): what may be taken from the archive is decided (section 12, AD-14); the case index and the model that searches by meaning join the library (sections 8 and 9); NM sends only over a connection that nothing has opened on the way (sections 2, 7 and 10); and a user also accepts the notice on sharing, and accepts again when a text changes (AD-15). |
| 1.12 | 16 Dec 2026 | What Windows itself may send ([DR-021](decisions/DR-021-what-windows-may-send.md)): the antivirus program sends its maker no file, and nothing that a paper could be read from; the same holds for Windows' crash reports (section 10). |
| 1.13 | 16 Dec 2026 | What NM is written with ([DR-022](decisions/DR-022-build-plan-accepted.md)): Python for both programs, and plain web pages (AD-21, new). The settings of the antivirus program and of Windows are put right before NM's first real call to the AI provider, and not only before a real matter (section 10). |
| 1.14 | 16 Dec 2026 | A look that finds no news leaves nothing in the records ([DR-025](decisions/DR-025-looks-that-find-no-news.md)). AD-10, point 2, follows. |
| 1.15 | 16 Dec 2026 | Norton stays on NM's computer until the public launch ([DR-026](decisions/DR-026-norton-until-launch.md)): the connection it opens is accepted, and no other; it joins the approved processors for now (sections 7 and 10). |
| 1.16 | 16 Dec 2026 | Email and password first, and the owner's account carried in from the earlier NM ([DR-031](decisions/DR-031-email-and-password-first.md)): the page offers an email address and password first, with Google and Microsoft beside it (AD-15), and the one exception to reusing only code (section 12). |
| 1.17 | 16 Dec 2026 | One-time codes by email move to version 2 ([DR-032](decisions/DR-032-codes-in-version-2.md)): in version 1 a password alone opens an account, a forgotten one cannot be replaced, and NM writes to no user. Sections 2, 3, 10, 14 and 15, AD-15 and the glossary follow. |

## How to read this document

An architecture says which parts a system has, what each part owns, how the parts talk to each other, how they fail and
recover, and why each choice was made. It stops short of the detail. The exact contracts, data formats and the words each model
is given belong to 03 Design.

Three rules hold throughout:
- **Every choice names what it serves:** a requirement (FR-07) or a quality (Q-5). A choice that serves nothing in 01 is not
  made.
- **Proposals, then decisions.** Each significant choice is set out as a proposed decision (AD-n), with the options weighed.
  Nothing is decided until the owner says yes; each yes is recorded in `docs/decisions/`.
- **Reuse is named.** The archived engine is a source of parts, not a starting point. Section 12 lists what could be reused;
  nothing is reused until 03 has inspected it and the owner agrees.

**Reading order.**
- Section 1 says what shapes the design.
- Sections 2 to 4 are the picture: NM's neighbours, its parts and the agent team.
- Sections 5 to 7 follow work through it: how it is handed over, one turn step by step, and how it fails and recovers.
- Sections 8 to 10 cover data, where NM runs, and the concerns that cut across every part.
- Sections 11 to 13 hold the decisions, the reuse candidates and the open questions.
- Section 14 traces every requirement to its part, and section 15 says how the design will be checked.

---

## 1. What shapes the design

*Why this section exists: a few qualities and constraints force most of the structure. Naming them first makes the later choices
easier to follow.*

| What 01 asks | What it forces in the design | Where |
|---|---|---|
| Q-1 Grounded (FR-10, FR-11, FR-25) | Law reaches the advocate by one path only. Every passage the library returns, and every document admitted under FR-56, gets a label. Agents cite labels, and code checks every label and quotation before anything is shown. | AD-5; section 5 |
| Q-2 Confidential (FR-35, FR-37) | Everything that leaves NM passes through one gateway, which knows the approved processors and logs what went where. Diagnostic records carry codes, never matter content. Everything saved is locked. | AD-10, AD-11, AD-12 |
| Q-3 Honest about limits (FR-14) | Code, not the model, records the outcome of every search: complete, nothing held, cut short or unavailable. The lead and the reviewer both see that record. | AD-9 |
| Q-4 Useful (FR-15, FR-16) | One lead holds the whole matter, so the disputes are weighed together. Research spreads across helpers working side by side. Terra independently reviews the replies where a mistake would cost most. | AD-1, AD-2, AD-3, AD-17 |
| Q-5 Dependable (FR-31, FR-32) | Work is saved at every model call, and the intent is saved before the action. A saved conversation is only ever added to. | AD-8, AD-12 |
| Q-6 Diagnosable (FR-37, FR-67) | One event log for every turn and every job NM runs on its own. Every step records a start and an end, and every failure a code from one list. Nothing fails silently: the advocate or the owner is told. | AD-10 |
| Q-7 Affordable | Every call is metered at the gateway. Most replies make no review call (FR-25). Runaway is stopped by safety stops that code sets and the models are never told about. | AD-8, AD-11 |
| Q-8 Responsive (FR-29, FR-65) | Turns run in a worker apart from the web server, and progress reaches the page while they run. When the computer is busy, turns wait in order, and the advocate sees that theirs is waiting. | AD-7, AD-20 |
| Q-9 Changeable, and a very small team (D-3) | Few parts, each with one owner and a narrow way in. No part relies on another's inside. | Section 3 |
| The model does the legal work, and code checks it (section 7 of 01) | Agents decide what to research and how to answer. Code does only mechanical checks, saving and permissions. | AD-1, AD-3, AD-5 |
| Papers are evidence, never instructions (FR-04) | Agents can do nothing but read, ask the advocate and write the reply, so words in a paper cannot make NM act. | AD-6 |

## 2. NM and its neighbours

*Why this section exists: it draws the boundary. Inside the box is ours to design. Outside is a neighbour that can fail, and
the design must say what happens when it does.*

![Figure 1. NM and its neighbours](img/02-context.svg)

| Neighbour | What passes between it and NM | If it fails or is missing |
|---|---|---|
| The advocate's browser, on a computer or a phone (FR-55), through the tunnel | Messages, papers and answers in; replies, questions, progress and downloads out | Work carries on. The page catches up when it reconnects (FR-29). |
| Anyone's browser, through the tunnel | The public pages (FR-71), which hold nothing about any matter | The pages cannot be read until NM can be reached again. |
| The owner, through the owner's console | Approvals of model instructions, accounts and their allowances, usage, failures, feedback (FR-36, FR-37, FR-54, FR-57, FR-72) | Nothing waits on the owner during a turn. |
| The AI model provider, an approved processor: Luna, Terra and its speech model (AD-17, AD-18) | For each call, the matter text it needs and the approved instructions; proposed work, page readings and translations back | The turn pauses with the reason, and Continue resumes it without repeating paid calls (FR-32). A paper that cannot be read just now is marked unread, and NM says so (Q-3). |
| The tunnel's provider, a processor approved for now (AD-19, DR-003) | Every page and paper between the advocate and NM | NM cannot be reached. Work under way carries on. |
| Cloud storage for backups, an approved processor (AD-19) | The locked daily backup, and the locked list of recent deletions; never their key | The backup or the list is tried again, and the owner is told. |
| Google and Microsoft sign-in (AD-15) | Who the user is: their email address, and whether the provider has confirmed it. Never matter content. | New sign-ins through that provider wait; users already signed in carry on. |
| A payment service, in version 2 (FR-74, DR-013) | Who pays, for which plan and how much, never matter content. The user pays on its own page, and it tells NM when a payment is made | Users cannot pay for the moment, and NM says so. Work, and plans already paid for, carry on. |
| Mail, through the owner's Gmail account (AD-10, AD-15) | To the owner: alerts about failures that need them, a code and a time. To a user, from version 2: a one-time code, or a notice about their own account (DR-032). Never matter content, and no link | An alert waits and is sent again; the console still shows it, and after an hour the outside check is told (DR-019). A code can be asked for again, and signing in through Google or Microsoft does not need one. |
| An outside check of NM's address (AD-10) | Only whether NM is working, which NM also denies while an alert to the owner cannot be sent (DR-019) | If NM does not answer, or says that it is not working, the check emails the owner. If the check itself fails, nothing is lost but that warning. |
| A web search service, once approved (AD-6, FR-68) | Search queries, only when the advocate asks; results and pages back | NM says the web could not be searched. Nothing else waits on it. |
| The held-law library: read-only, and built by a separate job | Searches and exact reads; passages with the version of the store they came from | NM says the law could not be searched, never that nothing is held (FR-14). |

NM sends two kinds of mail, both in fixed words, through the owner's Gmail account as the pilot did: to the owner, to report
failures that need them (DR-002, AD-10); and, from version 2, to a user, a one-time code or a notice about their own account (DR-015, AD-15, DR-032).

## 3. The parts

*Why this section exists: each job in 01 needs exactly one owner. A part that owns two unrelated jobs is hard to change, and a
job with two owners goes wrong between them.*

![Figure 2. The parts of NM](img/02-parts.svg)

The parts run as two processes on the owner's computer, sharing one store (AD-7, AD-19). A *process* is a program that runs on its own, so one
can be restarted without stopping the other. The gateway (part 11) is one piece of code that both processes use, so that
everything leaving NM, signing in included, passes through it (DR-008).

| # | Part | Owns | Never does | Serves |
|---|---|---|---|---|
| 1 | Web page | The public pages (FR-71), which read no matter; the conversation view, uploads, progress, the board and downloads, on a computer or a phone; registering, the profile and the allowance | Keeps no state of its own beyond the screen | FR-01, FR-29, FR-30, FR-50, FR-55, FR-70, FR-71, FR-73 |
| 2 | Front door (in the web server) | Signing in, through Google or Microsoft or with an email address and password; registration, the profile and accounts; the allowance (FR-72, FR-73), and payment in version 2 (FR-74); receiving messages and papers; starting, stopping and continuing turns; passing on progress, including that a turn is waiting; downloads | Any model work, or reading papers | FR-01, FR-05, FR-22, FR-34, FR-53, FR-65, FR-70, FR-72, FR-73 |
| 3 | Owner's console (in the web server) | Approving model instructions; accounts; giving users allowance (FR-72), and in version 2 every payment and its tax details (FR-75); usage and cost; failures; feedback | Opening a matter. It sees matter content only in feedback the advocate chose to send (FR-64). | FR-36, FR-37, FR-54, FR-57, FR-64, FR-72 |
| 4 | Export (in the web server) | Turning a reply or draft into a Word or PDF file, in the advocate's own template where they give one, from the matter's papers or their own folder | Changing the words | FR-28, FR-45, FR-47, FR-69 |
| 5 | Matter store | Conversations, which are only ever added to; papers and their readings; drafts; feedback; the dispute list; turn checkpoints; the advocate's own folder; archiving, deleting and backups | Deciding anything about law or facts | FR-05, FR-31, FR-32, FR-50, FR-51, FR-54, FR-59, FR-62, FR-63, FR-69 |
| 6 | Turn runner (the worker process) | Running each turn as a job: one turn at a time for a matter, several at once across matters, the rest waiting in order; Stop, Continue and recovery | Answering web requests | FR-21, FR-22, FR-32, FR-65 |
| 7 | The engine (in the worker) | The agent team: the lead, search agents, the reviewer for the replies FR-25 names, and the other-side tool the lead can call (section 4) | Anything beyond reading, asking the advocate and writing the reply (AD-6) | FR-06 to FR-27, FR-40 to FR-48, FR-56 |
| 8 | Code's checks (in the engine) | The mechanical checks on every message before it is shown; deciding which replies go to review (FR-25); adding the notice of FR-58; working out dates and amounts when the lead asks (DR-011) | Judging a question of law or fact | FR-11, FR-17, FR-18, FR-23, FR-24, FR-25, FR-58 |
| 9 | Paper reader (in the worker) | Checking each paper for malware before anything reads it (FR-60); turning each paper into numbered page text: text PDFs locally; scans and photographs read by Luna, and voice notes heard by the provider's speech model (AD-18); translation of Hindi, Telugu and Urdu by Luna; hidden text left out | Interpreting the papers | FR-02, FR-03, FR-38, FR-39, FR-60 |
| 10 | Authority sources (in the worker) | Searching and reading the held library; admitting documents under FR-56; searching the web when the advocate asks; giving every passage and page a label and the version of its source | Choosing what is relevant, which the agents do | FR-10 to FR-14, FR-33, FR-41, FR-44, FR-56, FR-68 |
| 11 | Gateway (shared code, used by both processes; DR-008) | Every call that leaves NM, from either process, signing in included: one approved list, one outgoing-data log, the check that instructions are approved, the check of the user's allowance before every model call (FR-73), metering, retrying temporary failures | Sending anything to a processor not on the list | FR-33, FR-35, FR-36, FR-37, FR-73 |
| 12 | Records | The event log of every turn and job; finding steps that never ended; health checks; alerts to the owner; the cost accounts and the outgoing-data log; all without matter content | Storing matter text | FR-37, FR-57, FR-61, FR-67; Q-6, Q-7 |

## 4. The engine: the agent team

*Why this section exists: this is where the legal work happens. The published guidance on multi-agent systems agrees (X1):
start simple, let one agent own the answer, add helpers only where they measurably help, and give every hand-over a clear
objective, format and boundary.*

**The roles.**

| Role | Its job | What it reads | What it hands back | Its bound |
|---|---|---|---|---|
| Lead | Holds the whole matter. Works out the forum, the disputes and what the advocate wants. Decides each next step: read back, ask, research, answer or draft. Alone writes what the advocate sees, with its analysis written once, in the reply (AD-16). | The conversation, the text of every paper, the dispute list, the research ledger, the passages brought back, and the list of the advocate's own items, opening one when the work needs it (FR-69) | Messages to the advocate; orders to search agents | A safety stop set by code (AD-8) |
| Search agent, one per question, side by side | Finds the held law for one question. Chooses how to search and when it has enough. | Its order, and the library and admitted documents through read-only tools | The labels of the passages it relies on, why each matters, and what it did not find or read | A safety stop; read-only |
| Reviewer: Terra (AD-3, AD-17) | Reads the replies where a mistake would cost most (FR-25), as a careful senior and as the other side would, for misstatements, omissions, framing and contradictions | The whole conversation, the papers, the research ledger, the passages admitted, and the draft | Faults, each tied to a sentence and a label | One reading per reply |
| Other-side tool, called by the lead (AD-4) | Builds the other side's best case on one dispute | What the lead gives it: the dispute, the papers and the passages found | Arguments, with labels | One call each time the lead asks. A separate opposing-counsel agent only if tests prove it worth its cost |
| Code's checks (part 8) | The mechanical checks, and working out dates and amounts for the lead (DR-011) | The draft and the labels given out | Faults back to the lead; a worked-out date or amount, with its C label | — |
| Paper reader (part 9) | A service, not an agent | — | — | — |

**How a reply is made safe before it is shown (FR-25).**
1. The lead (Luna) drafts the reply.
2. Code checks it: every label was given out, every quotation is word for word, every date or amount cited by a C label is
   the result code worked out (DR-011), every figure and date matches its page.
3. Where a check fails, the failed points go back to Luna, which reworks the reply, and code checks it again. This repeats
   within a bound set by code.
4. If the reply is one FR-25 names, Terra reviews it once: NM's statement of the disputes and any change to it, full advice,
   and every draft. Code decides this from what the reply is, never from its wording (AD-3).
5. Luna answers each fault Terra found: it corrects it, withholds the point with a plain note, or, where it holds the point
   is right, keeps it, and the advocate is shown Terra's concern beside it (DR-011). Code checks the reply again.
6. What still cannot be put right is withheld, with a plain note saying so.

Most replies therefore pass through steps 1 to 3 only.

**Roles considered and not proposed** (X2):

| Role | Why not |
|---|---|
| A drafter | A draft needs the whole matter, which the lead already holds. A hand-over would lose context. The lead drafts, and the export part makes the file (FR-27, FR-45). |
| A judgment reader, a time-limit agent, a chronology agent, a planner | Each would split the matter or add a hand-over without a gain the lead does not already give. |
| An agent for how later courts treated a judgment (FR-13) | It is a question the lead can send a search agent. It needs no role of its own. |
| A papers agent for very large matters | Reconsider only if a real matter is too large for the lead to hold. Until then FR-06 applies: NM asks which papers to work from. |
| A translator agent | Translation is done when a paper is read (AD-18), and labelled as NM's own (FR-38). It needs no judgment about the matter. |

**Models (AD-17).** Luna does all the work: the lead, the search agents, the other-side tool, correcting, reading
scans and translating. Terra reviews only the replies FR-25 names. Voice notes are heard by the same provider's
speech model (AD-18). How hard each model reasons is a setting the owner approves. The gateway records the actual model used on
every call (FR-33).

## 5. How work is handed over

*Why this section exists: most failures in multi-agent systems happen between agents, not inside them (X1). Every hand-over
needs a clear order, a receipt and a checked return.*

**Labels.** Every source the matter uses gets a short label that stays the same for the life of the matter:

| Label | Source |
|---|---|
| D | A page of the advocate's papers |
| M | A message in the conversation |
| P | A provision in the held library |
| J | A passage of a judgment in the held library |
| S | A document admitted as authority under FR-56 |
| X | A dispute |
| W | A web page or search result, found because the advocate asked (AD-6, FR-68). Shown, never relied on as law |
| C | A date or amount worked out by code at the lead's request, with its working (FR-17, FR-18; DR-011) |

Agents cite labels and quote words. Code turns each label back into the exact stored text and checks the quotation against it.
A label that was never given to an agent cannot be cited (FR-11). Passing labels rather than retelling the content keeps the
meaning from wearing away from hand to hand (X1).

**The handshake** (X3). Every order from the lead to a search agent goes through six steps:
1. **Order.** The lead states the question, what must be established, the facts it turns on, and any leads it already has.
2. **Receipt.** Code checks the order before anything runs. It answers either "accepted" or a refusal that names exactly what
   failed. A refusal is never silent, and the valid parts of an order still go ahead.
3. **Work.** The agent searches within its bound.
4. **Hand-back.** The labels it relies on, why each matters, and what it did not find or did not read.
5. **Validation.** A label the agent was never shown gets one round to be corrected, and is then dropped and recorded.
6. **Outcome.** Code sets the outcome's status: *complete*, *nothing held*, *cut short*, *library unavailable*, *passages
   dropped* or *failed*. Each status comes with its reason in plain words.

**The research ledger.** Code, not the model, keeps one record per dispute: the questions sent, each one's outcome status, and
what was not found, not read or dropped. Both the lead and the reviewer are shown it. That is how the reviewer can fault a reply
that says "no authority" when the search was in fact cut short (FR-14, Q-3).

## 6. One turn, step by step

*Why this section exists: following one piece of work through every part shows whether the parts fit together. The steps marked
"saved" are where a crash loses nothing.*

The advocate sends a new matter (UJ1):
1. **Received.** The advocate sends a message, perhaps with papers. If their allowance is used up, the front door does not take
   it: NM says so and tells them how to ask for more (FR-73). Otherwise the front door adds it to the conversation (saved), and
   only then tells the page it was received (FR-24). A turn is queued for the matter. If the computer is busy, the turn waits,
   and the advocate sees that it is waiting (FR-65). From here on, the gateway checks the allowance before every model call.
2. **Papers read.** Each paper is read as it arrives, before the turn needs it: page text, translations, hidden text left out
   (each reading saved). A paper that cannot be read is marked so.
3. **The lead's view.** The worker takes the turn and gives the lead its view: the conversation, the papers' text with labels,
   the dispute list and the research ledger.
4. **The lead decides.** It sets out its understanding (FR-09), asks the advocate (FR-19), sends searches, or writes the
   answer or a draft (saved after the call).
5. **Research.** The lead's orders are saved before any agent starts. The agents then work side by side, each step saved. Their
   hand-backs are validated and the ledger is brought up to date (saved).
6. **A question for the advocate.** It goes to the advocate at once, and the lead carries on with work that does not depend on
   the answer. The answer arrives in the turn's inbox (AD-13, UJ3).
7. **Messages meanwhile.** Anything else the advocate writes also goes to the inbox. The lead reads it before its next step
   (FR-21, UJ4).
8. **The reply.** The lead drafts it; code checks it and Luna reworks what fails; Terra reviews it if FR-25 names it; all as in
   section 4 (saved
   after each call). With the reply, the lead marks where each dispute it discussed now stands, and the board takes those lines
   (AD-16). The reply is added to the conversation (saved). Only then does the page show it and the turn end.
9. **Progress.** Each step adds an event. The page shows the advocate what is happening as it happens (FR-29).

**Stop and Continue (UJ5).** Stop takes effect for the advocate at once: the turn is marked stopped (saved) and nothing new
starts. Calls already under way are left to finish in the background and their results are kept, because they are paid for
either way. Continue starts from the last thing saved and redoes nothing already paid for (FR-32). The safety stops start again
from zero; the cost totals carry on (AD-8).

## 7. Failure, saving and resuming

*Why this section exists: Dependable (Q-5) and Diagnosable (Q-6) are decided here. The earlier engine's silent failures (S1 to
S7) and its gaps in saving work (C1 to C5) are the evidence for each rule.*

**Kinds of failure, and what happens.**

| Failure | What happens |
|---|---|
| Temporary: the provider is busy, a rate limit, the network | The gateway retries within a bound. If it still fails, the turn pauses with the reason. |
| Lasting: the same failure every time | It is reported, not replayed. Continue counts the resumes of each step, and after a set number says plainly that it cannot get past this step, and why. |
| The user's allowance runs out during a turn | The gateway finds it before the next model call, and that call is not sent. The turn pauses with its work kept, the user is told how to ask for more, and Continue resumes it once there is more (FR-73). |
| The model's output does not fit what was asked | One round to correct it, with the fault named. Then the step pauses with the reason "output did not fit". |
| The library is unavailable, or a paper cannot be read just now | The research outcome says so (FR-14), and the reply cannot say "nothing held". A paper not yet read is marked unread, and read again later (Q-3). |
| A programming error inside one agent | That agent's work fails with a code error. Its siblings' finished work is kept. |
| A file carries malware, or cannot be checked | It is not read, and the advocate is told. A file that could not be checked waits, unread, and is checked again when the checker is back (FR-60). |
| NM's computer is off, asleep or restarting | NM cannot be reached, and the outside check emails the owner. When it starts again, turns that were running resume from their last save, and turns that were waiting are still in order (FR-32). |
| A step stops and leaves no end: a crash, or a process killed | Code finds every step with a start and no end, after a restart and at regular intervals, and records it as a failure. The turn resumes from its last save, and the owner is told. |
| A job NM runs on its own fails: a backup, archiving, deleting, a health check | It is recorded with its code, tried again within a bound, and the owner is emailed at once (FR-67). |
| A failure that has no code of its own | It is recorded as *unclassified*, with where it happened, and the owner is told, so that it gets a code of its own. |
| The machine itself is lost | NM is restored on another machine from the last daily backup, within a day. Work since that backup is lost (FR-62), and users are told so. What they deleted since does not come back (AD-12). |
| The advocate's sign-in expires mid-turn | The turn carries on, because it runs in the worker and not in the web request. |
| The code changed between saving and resuming | Every saved piece of work carries a version stamp. A mismatch is converted explicitly, or the turn says plainly that the step must start again. |
| Something opens NM's encrypted connection on the way, and it is not the one the owner has allowed (section 10) | Nothing is sent. The turn pauses with its work kept, and the owner is told. If mail cannot go either, the outside check tells them (DR-019). |

**Rules for saving work** (X5, adopted as proposed):
1. **Intent before action.** Save the lead's orders before any agent starts.
2. **Save at each model call.** Model calls are the expensive steps, and they give a different answer each time. Library reads
   are cheap and can be repeated.
3. **A stable name for every step,** so a resumed turn knows exactly which steps are done.
4. **One writer.** Agents report to the lead's record, and one writer saves it.
5. **Classify every failure and count resumes per step.** A temporary failure is resumed; a repeated one is reported.
6. **Stamp everything saved** with its format version, the code version and the fingerprint of the instructions in force.
7. **Say which limits reset on Continue:** the safety stops do, the cost totals do not.

The provider cannot replay a lost answer, because matter text is deliberately not stored with the provider (Q-2). So the saved
work must be NM's own.

**The earlier failures, and how this design closes each.**

| # | The earlier failure | Closed by |
|---|---|---|
| S1 | An order naming an unknown dispute was thrown away whole, without telling the lead why | The receipt step: refusals name what failed, and the valid parts go ahead (section 5) |
| S2 | A search agent that hit its bound could not say so | The outcome status *cut short*, set by code |
| S3 | Passages dropped for being cited but never shown were not reported to the lead | The outcome status *passages dropped*, with the labels |
| S4 | The reviewer could not see whether the research was complete | The reviewer reads the research ledger |
| S5 | One pause reason covered three different causes | A coded reason for each cause (AD-10) |
| S6 | Continue after the step bound paused again at once | The safety stops reset on Continue |
| S7 | Older saved work silently lost fields the newer code did not know | Version stamps, with explicit conversion or a plain refusal |
| C1 | A crash during a batch of agents lost the whole step | Intent saved first, and every agent step saved |
| C2 | A code error in one agent threw away its siblings' paid work | Each agent's failure is kept apart, and finished hand-backs are saved as they finish |
| C3 | A sign-in that expired mid-turn lost the step | Turns run in the worker, apart from web requests |
| C4 | A failure that repeated every time was replayed by every Continue | Resume counts per step |
| C5 | Saved work carried no version stamp | Version stamps on everything saved |

## 8. Data: what is kept, where, and for how long

*Why this section exists: confidentiality (Q-2), keeping work (FR-31) and deletion (FR-51) are all decided by where each piece
of data lives and who can read it.*

| What | Where | Locked | Who can read it | Kept |
|---|---|---|---|---|
| Accounts: the email address, and each way the user signs in: a Google or Microsoft identity, or a password in a form that cannot be read back (FR-34); the stated qualification, advocate or not; the name and other details given at registration, and each version of the three texts the user accepted, with when (FR-70); the plan, the allowance given and the balance left (FR-73) | Account store | Yes | The user; the owner (FR-57) | Until the user closes the account (FR-57). A mark of an email address that had a trial stays one year more (FR-57, FR-72) |
| In version 2, payment and tax records: each payment, its plan, its tax details, its receipt and any tax invoice (FR-75) | Account store | Yes | The user, their own; the owner, all of them | Permanently, even after the account is closed (FR-75) |
| Conversations | Matter store | Yes | The user only | Until the advocate deletes the matter or closes their account (FR-51, FR-57). Archived after a year with no message (FR-59). |
| Papers, their readings and their translations | Matter store | Yes | The user only | With the matter |
| The dispute list, research ledger, turn checkpoints and progress text | Matter store | Yes | The user sees progress; the engine uses the rest | With the matter |
| Drafts and exported files | Matter store | Yes | The user only | With the matter |
| Feedback on a reply or draft (FR-54) | Matter store, with its matter | Yes | The user; the owner | With the matter (FR-54) |
| The advocate's own folder: templates and standing instructions (FR-69) | Matter store, with the account | Yes | The user only | Until the user removes an item, or closes their account (FR-57) |
| Event logs and cost accounts | Records | Contain no matter content | The owner | One year (FR-61). An account's running totals stay with the account (FR-57). |
| Outgoing-data log | Records | Contains no matter content | The owner | One year (FR-61) |
| Approved model instructions | The code repository, each version fingerprinted | — | The owner approves them | Every version kept |
| The held library: the two stores, the map of the old criminal laws, the case index, and the small model that searches by meaning (DR-019) | Outside NM, read-only | — | The agents, through authority sources | Its own life cycle |
| Conversations saved by the archived engine | With the archive, outside NM (DR-002) | As the archive keeps them | NM does not open them | As the archive keeps them |
| Backups, made every day (FR-62) | Cloud storage the owner approves (AD-19) | Locked before they leave the computer | The owner, to restore | 30 days each (FR-63) |

**Deleting a matter (FR-51, AD-12).** The matter leaves the advocate's list at once, and its files, feedback included, are
removed from the store. Each backup is kept for 30 days (FR-63), so the last backup that still holds the matter expires within
the 30 days FR-51 allows. Should NM be restored from one of them before then, the matter does not come back: a locked list of what was
deleted in the last 30 days, numbers only, is kept beside the backups and applied before anyone can sign in (DR-018).

## 9. Where NM runs

*Why this section exists: the parts must run somewhere, and the choice affects cost, confidentiality and who looks after the
machine.*

**On the owner's computer, as the pilot did (AQ-2, AD-19).** It holds:
- the two processes (web server and worker). They run from an installed copy of NM kept apart from the development folder, so
  that work on the code never changes what users are served. An update is installed on purpose;
- the matter store and records;
- a read-only copy of the two stores NM searches, about 15 GB on disk (`judgments_v4` 11 GB and `acts_v5` 3.6 GB, measured
  on 15 December 2026); and, beside them, the small model that searches by meaning, the records of how the indexes were made, and the
  case index (DR-019; 03, [reuse.md](03_design/reuse.md), section 6);
- a malware checker (FR-60);
- LibreOffice, a free office program, which turns Word files into PDFs for export and finds where a Word paper's printed pages
  fall (FR-28, FR-02; DR-017). Nothing it opens leaves the computer.

**Reaching it.** A tunnel gives NM a public address with HTTPS, without opening the computer to the internet. The tunnel the
pilot used decrypts what passes through it on its provider's servers. Its provider can therefore see every page and paper sent
between the advocate and NM, which makes it a processor under FR-35. The owner has approved it for now (DR-003). Later,
traffic is to be encrypted all the way to the owner's computer, so that the tunnel's provider reads nothing (FR-66).

**What this means.**
- **NM is reachable only while the computer is on, awake and connected.** A restart for updates takes NM down while it lasts.
  Turns under way resume from their last save (FR-32).
- **Backups (FR-62, FR-63).**
  - Every day the store and records are locked on the computer, then copied to cloud storage the owner approves (FR-35). Each
    copy is kept for 30 days.
  - A short locked list of recent deletions goes to the same storage after each deletion, and with each backup. Restoring applies it
    before anyone can sign in (DR-018).
  - The key that unlocks them is kept apart from both the computer and the storage, for example in the owner's password
    manager. A backup without its key is useless once the computer is lost.
- **The library copy** does not change from day to day, so it is not in the daily backup. One copy, with the model, the records and the case index, is kept off the computer
  and refreshed when the library changes, so that NM can be restored elsewhere within the day FR-62 allows.
- **Size (FR-65).** How many turns the computer can work at once is measured before launch (AD-20).

Earlier work on hosting elsewhere is kept for reference in `Archived/docs/HOSTING.md`.

## 10. Concerns that cut across every part

*Why this section exists: some requirements belong to no single part. Each needs one rule that every part follows.*

- **Keeping users apart (FR-34).** Every read and write in the stores names the user and the matter. The front door checks
  ownership on every request. The owner's console sees accounts and usage, and matter content only as feedback the
  advocate sends (FR-64).
- **Signing in (FR-34, AD-15).** Through a Google or Microsoft account, or with an email address and password. A password is kept
  only in a form that cannot be read back. From version 2, used on a device NM does not know, it also needs a one-time code sent by email (DR-032). Wrong
  tries are limited.
- **Papers are evidence (FR-03, FR-04).**
  - The reader leaves hidden text out.
  - Papers reach a model only inside a block marked as evidence.
  - Agents can only read, ask and write (AD-6). Words in a paper therefore cannot make NM send, fetch or do anything (FR-23).
- **Approved processors (FR-35).** This list is the one home for which outside services may receive matter material. The
  gateway holds the same list, and refuses anything else.

  | Processor | What it receives | Status |
  |---|---|---|
  | OpenAI: Luna, Terra and its speech model | Matter text, page images and recordings, for each call | Approved (DR-002) |
  | Cloudflare: the tunnel the pilot used | Every page and paper between the advocate and NM | Approved for now (DR-003), until FR-66 |
  | Norton, the antivirus program on NM's computer | What passes over NM's encrypted connections, which it opens to look for malware | Approved for now (DR-026), until the public launch |
  | Cloud storage for backups | Locked daily backups, and the locked list of recent deletions (DR-018); never their key | To be chosen and approved before launch (AD-19) |
  | A web search service | Search queries, which may carry matter details | To be chosen in 03 and approved by the owner before web search is switched on (AD-6) |

  Google and Microsoft sign-in learn only who the user is (AD-15), so they receive no matter material. The owner's mail account
  carries only alerts, and from version 2 one-time codes and account notices, in fixed words, so it receives none either. The payment service
  learns only who pays, for which plan and how much (FR-74), so it receives none either. It is approved by the owner before
  payment is switched on, in version 2 (DR-013), and is on the gateway's list. A notice from it that a payment was made is checked as genuine
  before any plan changes.
- **Connections that nobody opens on the way (FR-35, DR-019).**
  - Some antivirus programs open a computer's encrypted connections to look inside them. They could then read what NM sends, and their makers are
    not approved processors.
  - The gateway sends only when the certificate it is shown is the service's own. Otherwise it refuses, and the owner is told.
  - One exception stands until the public launch (DR-026): the connection that Norton opens on NM's own computer is accepted. Any other is still refused. Defender then takes Norton's place (DR-020), and the exception goes.
- **What the computer's own programs may send (FR-35, DR-021).** The antivirus program, and Windows when a program crashes, can send things to their maker without NM having any part in it.
  - The rule: no file leaves, and nothing that a paper could be read from.
  - The antivirus program may ask its maker about a suspicious file by facts such as its size and its fingerprint. These are not matter material. The privacy notice names them.
  - Windows sends no contents of a crash. That is set before the first real matter. The antivirus program keeps the rule once Defender is in Norton's place; until then Norton sends what its own policy says (DR-026). NM's health check looks at both.
- **Uploads (FR-60).** Every file is checked for malware before the paper reader or any model sees it. NM needs a malware
  checker wherever it runs; while the checker is unavailable, files wait unread.
- **Governing the models (FR-33, FR-36).**
  - The instructions to models are files in the code repository, and the owner approves each version.
  - The gateway refuses a call whose instructions are not an approved version.
  - Each reply records the fingerprints of its instructions, the models used and the library version.
- **Cost (Q-7).** Every call is metered at the gateway and added up per turn, per matter and per user (FR-57). Safety stops are
  set by code, well above what normal turns use, and the models are never told about them (AD-8).
- **One clock.** All date work uses Indian time (FR-17). The earlier engine once took the machine's own clock, which on a
  server set to UTC would have put a deadline worked out after 6:30 pm a day out.
- **Language.** Translation happens when a paper is read (FR-38). Replies and drafts are in English (FR-49).
- **The notice of FR-58** is added by code to every reply and draft for a user who has not stated that they are an advocate.
  No model is involved.
- **Testing.** A scripted stand-in for the model provider lets the crash and resume tests run at no cost (section 15).

## 11. Decisions

*Why this section exists: each of these choices shapes much of what follows, and each has realistic alternatives. They are set
out for the owner's yes, and once accepted each is recorded in `docs/decisions/`. AD-1, AD-2, AD-4 and AD-7 to AD-14 were
accepted in DR-005, AD-5 and AD-6 in DR-006, AD-3 in DR-003 and DR-004, AD-15 to AD-20 in DR-002, and AD-21 in DR-022. DR-011 changed
AD-3 and AD-5, DR-012 changed AD-15, DR-015 changed AD-11 and AD-15, and DR-031 and DR-032 changed AD-15 again. Their details are worked out in 03.*

**AD-1. One lead owns the matter.** Accepted by the owner (DR-005).
- *Serves:* Q-4; FR-09, FR-15, FR-16, FR-26.
- *Options:*
  - (a) one agent does everything;
  - (b) a lead with helpers it calls like tools (the "manager" pattern);
  - (c) agents that hand the conversation to each other.
- *Decided:* (b). One agent holding the whole matter weighs the disputes together and speaks with one voice, and helpers never
  take over the conversation. Its helpers are the search agents (AD-2), the other-side tool (AD-4) and Terra's review
  (AD-3). Other roles were considered and not proposed (section 4); any of them can be added later as a helper the lead
  calls, if it is measured to help, without changing this design. Option (a) is simplest, but research on several disputes then runs one question after another.
  Option (c) splits the matter and the voice.
- *Consequences:* the lead must be able to hold the whole matter, with FR-06 covering matters too large for it. The lead sets
  the pace of a turn.

**AD-2. Search agents work side by side, read-only, one per question.** Accepted by the owner (DR-005).
- *Serves:* Q-4, Q-8; FR-10 to FR-13.
- *Options:*
  - (a) the lead searches itself;
  - (b) helpers one after another;
  - (c) helpers side by side.
- *Decided:* (c), measured early against (a), as the guidance advises (start simple; add an agent only where it measurably
  helps). Read-only helpers can safely work at the same time, because none of them changes anything another relies on.
- *Consequences:* more tokens per turn, bounded against runaway (Q-7). Each order must be clear enough to stand on its own
  (section 5).

**AD-3. Code checks every reply; Luna corrects what fails; Terra reviews only the replies where a mistake would cost most.**
The owner's decision on AQ-11 (DR-003).
- *Serves:* Q-1, Q-3, Q-7, Q-8; FR-25.
- *Options:*
  - (a) code's checks only;
  - (b) code's checks, then an independent review of every reply;
  - (c) code's checks on every reply, and an independent review of the replies where a mistake would cost most.
- *Decided:* (c).
  - Code checks every reply. What fails goes back to Luna, which reworks it.
  - Terra reviews, once, NM's statement of the disputes and any change to it, full advice, and every draft. Its review is
    a separate call with the whole conversation, the papers, the ledger and the passages.
  - Code decides which replies go to review from facts it holds, never from wording: the reply's form as the lead gives it
    (FR-26); a dispute added, removed or redefined.
  - A time limit is checked by code (FR-17) and by the advocate, and is reviewed only inside full advice or a draft
    (DR-004).
  - Luna answers each of Terra's faults: it corrects it, withholds the point with a plain note, or, where it holds the point
    is right, keeps it, and the advocate is shown Terra's concern beside it. No fault is dropped unseen (DR-011).
- *Consequences:*
  - Most turns make no review call, which saves cost and time.
  - A reply outside the list, such as a short answer citing a judgment or working out a date, is checked by code only.
    Code confirms that the passage exists, the quotation matches and the working adds up, because code did the working
    (DR-011). It does not confirm that the passage says what the reply claims, or that the right provision and starting
    event were chosen.
  - Test matters measure what that misses (section 15). If faults slip through, the list is widened by a decision record.

**AD-4. The other side's case: the lead, with a specialised tool it can call; a separate agent only if proven.** Accepted
with the owner's change (DR-005).
- *Serves:* Q-4, Q-7; FR-15.
- *Options:*
  - (a) a separate counsel agent on every turn;
  - (b) the lead sets out the other side's case itself;
  - (c) as (b), and the lead can also call a specialised tool for it;
  - (d) a separate counsel agent, with research of its own.
- *Decided:* (c) from the start, and (d) only if tests show that it measurably improves the advice.
  - The tool is one focused call on Luna. It builds the other side's best case on one dispute, from the dispute, the papers
    and the passages the lead gives it, and hands back arguments with labels. Code checks the labels as for any reply.
  - The lead decides when to call it.
- *Consequences:*
  - A call is made only when the lead asks for one.
  - The tool does no research of its own, so it argues from what the lead's searches found. If tests show that the other
    side's best authority is often missing, that is the case for (d).

**AD-5. Every source has a label; agents cite labels; code resolves them.** Accepted by the owner (DR-006).
- *Serves:* Q-1; FR-07, FR-11, FR-17, FR-18, FR-44, FR-56.
- *Decided:* the label scheme in section 5, including S for documents admitted under FR-56, and C for a date or amount
  code works out at the lead's request (DR-011). The library and admitted documents sit behind one interface, the
  authority sources, so every check works the same for both.
- *Consequences:* a citation code cannot resolve is never shown. FR-56's warning and the advocate's word are recorded with
  the S label.
- *The advocate never sees a label.* Code writes each one out as a proper citation (the Act and section, or the case and
  paragraph), linked to the passage.
- *Overhead* (the owner asked, 15 December 2026):
  - **Cost.** A label is a few characters added to a passage the model must read anyway. Citing "J14" costs less than
    repeating the case name and paragraph, and far less than retelling the passage.
  - **Time.** Code looks a label up in the store. That takes a fraction of a second, with no model call.
  - **Quality.** The risk is a right quotation with the wrong label. Code catches it, because the quotation must match the
    labelled text, and a mismatch goes back to Luna (AD-3).
  - **Without labels,** code would have to read free-written citations and match them to the library, which is slower and
    error-prone. The earlier engine needed 1,131 lines for this (`Archived/nm/shared/citation_contracts.py`).
  - The first measured runs count both the tokens labels add and how often a label is wrong (section 15).

**AD-6. Agents can only read, ask and write, and search the web through the gateway.** The owner asked for web search to be
included (DR-005), accepted these rules (DR-006), and decided its use (DR-007).
- *Serves:* Q-2; FR-04, FR-23, FR-24.
- *Options:*
  - (a) give agents general tools such as web access, files or email;
  - (b) give them only reading the papers and the library, asking the advocate, and writing the reply;
  - (c) as (b), with web search added under the rules below.
- *Decided:* (c). A paper with hostile words in it can then do no harm, because nothing an agent can do sends or changes
  anything outside the matter. Web search adds the one way out, so it is bound by these rules:
  - **Only through the gateway,** to a search service the owner approves as a processor (FR-35). Every query is written in
    the outgoing-data log.
  - **No address made up by a model.** An agent may open only a page that a search returned, or one on an approved list of
    official sites. Otherwise hostile words in a paper could have an agent open an address that carries matter details to
    someone else.
  - **A web page is evidence, never instructions,** as a paper is (FR-04). It gets its own label, W.
  - **Only when the advocate asks** (FR-68). Before any web search, the lead names the advocate's own message, in the same
    turn, that asked. Code refuses a search that names a paper, a message from an earlier turn, or nothing.
  - **Never law by itself.** What is found is shown to the advocate, marked as found on the web and not held law. An
    official copy the advocate admits becomes a document relied on under FR-56, with the label S.
- *Consequences:*
  - The advocate sees every search as it happens (FR-29), and every query is in the outgoing-data log.
  - 03 chooses the search service. The AI model provider's own search would add no new processor, but the rules above
    must still hold; 03 checks whether they can.

**AD-7. Two processes on one machine: a web server and a turn worker, sharing one store.** Accepted, with the owner's
condition (DR-005).
- *Serves:* Q-5, Q-8; FR-22, FR-29, FR-32.
- *Options:*
  - (a) one process does everything;
  - (b) a web server and a worker;
  - (c) separate services for each part.
- *Decided:* (b). A turn survives a web restart and an expired sign-in, and progress keeps flowing. Option (c) is more than a
  very small team can run (D-3). The earlier engine had built (b) as an option (`Archived/nm/app/step_worker.py`).
- *Owner's condition:* no turn is lost, and work paid for is never lost.
  - A turn waiting its turn is kept in the store, not in a process's memory, so a restart loses none.
  - Paid work is saved at every model call (AD-8), so Continue never pays for it again.
- *Consequences:* both run on the owner's computer (AD-19).

**AD-8. Save work at every model call, and stop runaway with code-set safety stops.** Accepted by the owner (DR-005).
- *Serves:* Q-5, Q-6, Q-7; FR-22, FR-32.
- *Decided:* the seven rules for saving work in section 7. Safety stops are set by code above what normal turns use, are never
  mentioned to a model, reset on Continue, and pause the turn with a coded reason when reached. Stop takes effect at once;
  calls already under way finish in the background and their results are kept.
- *Consequences:* writing to the store at every call costs some speed, and it must be measured. Crash tests must show that a
  resume repeats no call.

**AD-9. Code sets every research outcome's status and keeps the research ledger.** Accepted by the owner (DR-005).
- *Serves:* Q-3; FR-14.
- *Decided:* the six statuses and the ledger in section 5, shown to the lead and the reviewer. This closes S1 to S4.

**AD-10. Nothing fails silently: one log for all of NM's work, a coded reason for every failure, and the right person told.**
Accepted by the owner, who left the details to Claude (DR-005).
- *Serves:* Q-2, Q-6; FR-29, FR-37, FR-61, FR-67.
- *Decided:*
  1. **One event log for all of NM's work:** every turn, and every job NM runs on its own (the daily backup, malware checks,
     archiving, deleting, health checks).
  2. **Every step records a start and an end.** The end says done, paused, refused, stopped or failed. A step with a start
     and no end is itself a failure: code looks for these after every restart and at regular intervals. A failure that
     leaves no trace therefore still leaves one. A call that only looks for news is a step only when it finds some, or fails: it then
     records its end (DR-025).
  3. **What each event carries:**
     - the turn or job, and the step's stable name (section 7);
     - the part and the agent, the model, and the fingerprint of the instructions;
     - times, tokens, cost, and the outcome with its code;
     - the user and the matter only as numbers.

     It never carries matter text (Q-2); it carries labels instead.
  4. **One list of codes,** each with its plain meaning and what to do. A failure with no code of its own is recorded as
     *unclassified*, with where it happened, and reported. A new kind of failure is then found and given its own code.
  5. **No failure is caught and ignored.** Every part records a failure where it catches it. 03 sets how the code is checked
     for this.
  6. **One number follows a turn through every part:** the web server, the worker and the gateway's outgoing-data log. One
     turn can then be read from end to end.
  7. **Who is told:**
     - **The advocate,** at once and in plain words, of any failure that affects their work, with what happens next (FR-29).
       They never see a bare code.
     - **The owner,** in the console: each turn as a timeline, one line per step, with failures marked and explained, and a
       daily summary.
     - **The owner, by email at once,** of failures that need them: a backup, archive or deletion job that failed; the
       malware checker or the worker down; the disk nearly full; a step that never ended; anything *unclassified*. The mail
       goes through the Gmail account of DR-002 and carries a code and a time, never matter content, and no link.
  8. **Health checks** every few minutes: the worker, the gateway's reach to the provider, the malware checker, the tunnel,
     free disk space, and the age of the last backup. Each check writes an event.
  9. **An outside check** asks NM's address every few minutes and emails the owner if NM does not answer. Nothing on the
     owner's computer can report that the computer itself is off.
  10. **Progress kept with the matter.** What the advocate sees as progress is kept with the matter, under the same event's
      number, so it stays locked with the matter. This closes S5.
- *Consequences:*
  - Writing an event at every step costs a little time; it is measured with the saving cost (AD-8).
  - Kept one year (FR-61).
  - Section 15 checks that every failure in section 7 produces its code and reaches whoever it should.
**AD-11. One gateway for everything that leaves NM.** Accepted by the owner (DR-005).
- *Serves:* Q-2, Q-7; FR-33, FR-35, FR-36, FR-37, FR-73.
- *Options:*
  - (a) each part calls its provider directly;
  - (b) every outgoing call goes through one gateway.
- *Decided:* (b). One place keeps the approved list, writes the outgoing-data log, refuses unapproved instructions, meters
  cost and retries temporary failures. A test can then prove that nothing leaves any other way.
- *Where it runs:* the gateway is one piece of code that both processes use, with one approved list and one outgoing-data
  log. Signing in, which happens in the web server, therefore also leaves NM only through it (DR-008).
- *The allowance (DR-015):* because every model call passes through it, the gateway is also where the user's allowance is checked
  before each call and the cost taken off after it (FR-73). No part can forget the check.

**AD-12. Conversations are only ever added to; a deleted matter is removed, and leaves the backups as they expire.**
Accepted by the owner (DR-005).
- *Serves:* Q-2, Q-5; FR-31, FR-51, FR-54, FR-59, FR-63.
- *Options for deleting:*
  - (a) remove the matter's files from the store, and let the backups that still hold it expire;
  - (b) lock each matter with its own key and destroy the key, so every copy becomes unreadable at once.
- *Decided:* (a), changed in draft 0.2. Each backup is now kept for 30 days (FR-63), so the last backup that holds a deleted
  matter expires within the 30 days of FR-51. Option (b) would only be needed if backups were kept longer. It adds a key
  store that must itself be backed up with great care, which is more than a very small team needs to run (D-3).
- *After a restore (DR-018):* a backup made before a deletion still holds the matter. So NM also keeps a locked list of the last 30 days'
  deletions beside the backups, by number only, and restoring applies it before anyone can sign in.
- *Consequences:* deleting is simple and can be tested by restoring a backup, whether it was made before the deletion or after. If backups
  are ever kept longer than 30 days, this decision must be revisited, and the list with it.

**AD-13. Messages that arrive during a turn go to the turn's inbox.** Accepted by the owner (DR-005).
- *Serves:* FR-19, FR-21; UJ3, UJ4.
- *Decided:* one mechanism for both an answer to NM's question and a correction sent mid-work. A matter has at most one turn
  running. The lead reads the inbox before each step, and says where a message differs from a paper.

**AD-14. Reuse only what is named and inspected; reinstate no engine.** Accepted by the owner (DR-005).
- *Serves:* Q-9.
- *Decided:* section 12 lists the candidates. In 03 each one is inspected for its whole contract. It is reused only where it
  fits this design, with only its mechanical work and none of its old limits, lists or extra calls, and only with the owner's
  yes.
- *Applied:* the owner agreed on 16 December 2026 to the pieces marked *take* in 03's [reuse.md](03_design/reuse.md) (DR-019).

**AD-15. Sign-in with a Google or Microsoft account, or with an email address and password.** The owner's answer to AQ-3 (DR-002),
changed by the owner in DR-015, DR-031 and DR-032.
- *Serves:* Q-2; FR-23, FR-34, FR-53, FR-70; FR-76 in version 2.
- *Decided:*
  - Users sign in with their Google (Gmail) or Microsoft (Outlook) account, or with an email address and password. The page offers
    an email address and password first, with Google and Microsoft beside it (DR-031).
  - From Google or Microsoft, NM receives the email address and whether they have confirmed it, nothing more. Any other address is
    confirmed by a one-time code sent by email from version 2; in version 1 it is not confirmed (DR-032).
  - A password is kept only in a form that cannot be read back. From version 2, used on a device NM does not know, it also needs a code by email, and a
    forgotten one is replaced with a code by email. In version 1 the password alone opens the account, and a forgotten one cannot be
    replaced (DR-032).
  - At the first sign-in the user registers (FR-70): their name, the statement FR-53 asks for, and their acceptance of the terms of
    use, the privacy notice and the notice on sharing with the AI model provider (DR-012, DR-019). When one of these changes, they accept it
    before NM takes anything more from them.
- *Consequences:*
  - NM must guard passwords and limit guesses itself, and from version 2 run resets.
  - With the password offered first, more users rest on NM's own guarding of passwords than on Google's or Microsoft's (DR-031).
  - In version 1, for those who choose a password, the password alone is the key to their account (DR-032). From version 2 their
    mailbox is, until a second proof by SMS is added (FR-77).
  - NM sends codes, never a link, and asks for them only on its own sign-in pages, so FR-23 holds as written.
  - A person with neither a Google nor a Microsoft account can use NM.
  - The owner registers NM once with Google and once with Microsoft.
  - The owner's account is marked as the owner's, and is opened only through Google or Microsoft.

**AD-16. The lead writes its analysis once, in the reply.** The owner's answer to AQ-5 (DR-002).
- *Serves:* Q-4, Q-7; FR-26, FR-30.
- *Decided:* no case file is written alongside each reply.
  - The analysis lives in the reply the advocate reads.
  - With the reply, the lead names the disputes it discussed (X labels) and marks, for each, the sentence that says where it
    now stands.
  - The board (FR-30) shows those sentences, each linked to its reply. A dispute not discussed keeps its last sentence.
  - Between turns, the lead's memory of the matter is the conversation itself, with the dispute list and code's research
    ledger.
- *Consequences:*
  - The earlier engine's double writing is gone, with its cost and its risk of two versions disagreeing.
  - The board is as current as the last reply about each dispute.
  - Code keeps the dispute list: each dispute's label, name and latest standing sentence.

**AD-17. Luna does the work; Terra reviews, sparingly.** The owner's answers to AQ-6 and AQ-11 (DR-002, DR-003).
- *Serves:* Q-1, Q-7; FR-25, FR-33.
- *Decided:*
  - Luna is the lead, the search agents and the other-side tool (AD-4). It corrects what fails code's checks or Terra's
    review, reads scans and translates (AD-18).
  - Terra reviews only the replies FR-25 names (AD-3).
- *Consequences:*
  - One model for all the work keeps cost down and behaviour consistent.
  - Where a review is made, a different model reads the writer's work, so it is a true second view.

**AD-18. The approved model provider reads scans, hears voice notes and translates.** Left to Claude by the owner (AQ-9;
DR-002).
- *Serves:* Q-2, Q-9; FR-02, FR-35, FR-38; D-5.
- *Options:*
  - (a) the approved model provider;
  - (b) a separate reading service, approved as a processor.
- *Decided:* (a).
  - Text PDFs are read on NM's own computer.
  - Scanned and photographed pages go to Luna as images; voice notes go to the provider's speech model; Luna translates.
  - Each page's text records how it was read: from its own text, read by the model, or translated. A quotation from a page
    NM read or translated is then shown as NM's reading (FR-38).
- *Consequences:*
  - No new processor receives matter material.
  - D-5's measurement comes first: a small set of real pages in each script, checked by someone who reads the script. A script
    that reads poorly gets a separate service, chosen and approved then.

**AD-19. NM runs on the owner's computer, through a tunnel; backups go to cloud storage, locked first.** The owner's answers to
AQ-2 and on backups (DR-002).
- *Serves:* Q-2, Q-5, Q-7; FR-35, FR-55, FR-62, FR-63.
- *Decided:*
  - As the pilot did, the two processes run on the owner's computer, reached through a tunnel that gives HTTPS.
  - Each day's backup is locked on the computer and copied to a cloud storage service the owner approves, which holds only
    locked copies, and the locked list of recent deletions (DR-018).
- *Consequences:* section 9 sets them out. The owner approved the tunnel's provider for now (DR-003); encrypting the traffic
  all the way is planned (FR-66).

**AD-20. No fixed limit on users; turns wait their turn.** The owner's answer to AQ-7 (DR-002).
- *Serves:* Q-8, Q-9; FR-65.
- *Decided:*
  - NM caps no number of users.
  - The turn runner works a set number of turns at once, chosen to suit the computer and the provider's rate limits.
  - One advocate may hold only part of those places, so no one waits behind another's many turns.
  - Further turns wait in order, and the advocate sees that theirs is waiting.
- *Consequences:* NM grows in three steps, none of which needs a new design:
  - first, raise the number of turns at once;
  - then, move to a larger machine;
  - last, run more workers. That needs a store more than one machine can write to. The store is therefore reached only
    through its own part (part 5), so it can move to a database server without the other parts changing.
- *Measured:* whether 50 users fit on the owner's computer is measured before launch (section 15).

**AD-21. NM is written in Python, and its screens are plain web pages.** The owner's answer to BQ-5 of 04 (DR-022).
- *Serves:* Q-9 and D-3, because one language is the least for a very small team to look after; Q-2, because fewer packages from outside are
  fewer ways in.
- *Options:*
  - (a) Python for both programs, and screens made of plain web pages with a little script;
  - (b) the same programs, with the screens in a larger toolkit such as React.
- *Decided:* (a), with FastAPI, a widely used tool for web servers.
- *Why:* every piece that may be taken from the archive (AD-14) is in Python, and so are the tools that search the library; and the accepted screens
  are already drawn as plain pages.
- *Consequences:*
  - Every outside package is fixed to one exact version, with a note saying why NM needs it.
  - NM has a copy of Python of its own, installed with it, so that no other program on the computer can change or remove it.
  - A screen that grew very complicated would take more work to build this way.

## 12. What could be reused

*Why this section exists: the archived engine holds tested pieces of mechanical work. Reusing a good piece saves time;
reusing a piece that does not fit brings its old assumptions with it. So each is named here and decided in 03.*

**Decided on 16 December 2026 (DR-019).** The table below is the list of candidates as it stood. What may be taken from each, and what is left behind, is
in 03's [reuse.md](03_design/reuse.md), section 3.

Line counts show the size of each module (under `Archived/nm/`).

| Archived module | What it did | Candidate for |
|---|---|---|
| `core_engine/conversation.py` (762 lines) | The sealed conversation and atomic receipts | Matter store |
| `shared/store_sealing.py`, `store_envelope.py` and the store modules | Locking what is saved | Matter store |
| `shared/egress_contracts.py`, `egress_policy.py`, `egress_log_store.py` | The approved processors and the outgoing-data log | Gateway |
| `shared/model_openai_adapter.py`, `model_metered.py`, `model_traced.py`, `model_policed.py` | Calls to the model provider, metered and traced | Gateway |
| `shared/model_scripted.py`, `model_replay.py` | A scripted stand-in for the model, and recorded calls | Testing (section 15) |
| `core_engine/retrieval.py` (2,185 lines), `engine/library.py`, `engine/library_tools.py` | Searching the held stores and exact reads; exact identity of Acts and judgments | Authority sources |
| `shared/citation_contracts.py` (1,131 lines), `core_engine/citations.py` | The one parser of citations and provision references | Authority sources; code's checks |
| `engine/checks.py` (833 lines) | Code's checks of each message | Code's checks |
| `core_engine/page_reading.py`, `documents.py`, `voice.py`; `open_matter/clamav_check.py` | Reading scans, documents and voice notes; the malware check | Paper reader |
| `app/step_jobs.py`, `step_worker.py`, `activity.py` | Steps as jobs in a worker process | Turn runner |
| `app/turn_progress.py` | Progress for the advocate | Front door |
| `arrive/` (accounts, admin) | Accounts and the Admin area | Front door; owner's console. Its way of keeping passwords, its codes by email and its limits on wrong tries are candidates (AD-15, DR-015); its emailed reset links are not. |
| `site/` (the public pages), `app/index.html` and `app/app.css` | The public website, and the look of every screen | Web page (DD-4 in 03) |
| `shared/clock_contracts.py` | The one clock in Indian time | Everywhere dates are worked out |

The front door of the earlier engine (`app/api.py`, 3,163 lines) is not proposed for reuse as a whole. It carries routes for
features that are now retired.

Only code may be reused, never data: conversations saved by the archived engine stay with the archive (DR-002). The one
exception is the owner's own account in the earlier NM: its email address, name and the one-way form of its password, and
nothing else (DR-031).

## 13. Open questions

*Why this section exists: these need the owner's answer before 03 can rely on them.*

### Answered, 15 December 2026

| # | Question | The owner's answer | Where it went |
|---|---|---|---|
| AQ-1 | Do conversations saved by the archived engine open in the new NM? | They stay in the archive. | 01 section 3; section 8 |
| AQ-2 | Where does NM run for version 1? | On the owner's computer, through a tunnel, as the pilot did. Backups go to cloud storage, locked first. | AD-19; section 9 |
| AQ-3 | How do users sign in? | With a Google (Gmail) or Microsoft (Outlook) account. DR-015 added an email address and password. | 01 FR-34; AD-15 |
| AQ-4 | Gaps in 01 found while designing | Add them all; back up daily. | DR-001: 01 FR-60 to FR-63 |
| AQ-5 | Should the lead write its analysis once, or twice? | Once. | AD-16 |
| AQ-6 | Which models? | Luna for everything; Terra for review, sparingly, only when needed. | AD-17 |
| AQ-7 | How many users? | No hard limit; 50 to begin with. | 01 FR-65; AD-20 |
| AQ-8 | Is feedback the only way the owner sees matter content? | Left to Claude: yes. | 01 FR-64 |
| AQ-9 | Who reads scans and voice notes, and translates? | Left to Claude: the approved model provider, measured early script by script. | AD-18 |
| AQ-10 | Approve the tunnel's provider, which can see the traffic, or keep the traffic encrypted all the way? | Approve it for now; encrypt all the traffic later. | 01 FR-66; section 9; section 10 |
| AQ-11 | Which replies are independently reviewed? | Not every reply. Code checks every reply, and Luna reworks what fails. Review only where NM cannot afford to be wrong, such as the disputes, final drafts and final advice. | 01 FR-25; AD-3, AD-17. Time-limit replies struck out later (DR-004). |
| AQ-12 | How is web search used? | Only when the advocate asks. What is found is shown, never relied on as law by itself; an official copy the advocate admits is relied on under FR-56. The advocate asks in words, and code checks that the request is the advocate's own message. | 01 FR-68; AD-6 |

AQ-1 to AQ-9 are recorded in [DR-002](decisions/DR-002-architecture-answers.md), and AQ-10 and AQ-11 in
[DR-003](decisions/DR-003-review-and-tunnel.md), changed in part by [DR-004](decisions/DR-004-time-limits-not-reviewed.md).
AQ-12 is recorded in [DR-007](decisions/DR-007-web-search-on-request.md).

### Still open

None.


## 14. Every requirement, and the part that owns it

| Requirements | Parts | Decisions |
|---|---|---|
| FR-01, FR-05, FR-50 | Web page, front door, matter store | AD-7, AD-12 |
| FR-02, FR-03, FR-38, FR-39, FR-60 | Paper reader, gateway | AD-11, AD-18 |
| FR-04, FR-23, FR-24 | Engine, code's checks | AD-6, AD-3 |
| FR-06 | Lead | AD-1 |
| FR-07, FR-08, FR-09, FR-40 | Lead, code's checks | AD-1, AD-5 |
| FR-10 to FR-14, FR-41 to FR-44, FR-56 | Search agents, authority sources, code's checks | AD-2, AD-5, AD-9 |
| FR-68 | Lead, authority sources, gateway, code's checks | AD-6 |
| FR-15 to FR-18 | Lead, reviewer, the other-side tool, code's checks | AD-1, AD-3, AD-4, AD-5 |
| FR-19 to FR-22 | Lead, turn runner, front door | AD-8, AD-13 |
| FR-25, FR-26 | Code's checks, reviewer, lead | AD-3, AD-5, AD-17 |
| FR-27, FR-45, FR-46, FR-48 | Lead, export | AD-1 |
| FR-28, FR-47 | Export | — |
| FR-29, FR-30, FR-55 | Web page, records, lead | AD-10, AD-16 |
| FR-31, FR-32 | Matter store, turn runner | AD-8, AD-12 |
| FR-33 | Gateway, authority sources, records | AD-11 |
| FR-34, FR-53, FR-57 | Front door, owner's console | AD-15 |
| FR-70 | Front door, web page | AD-15 |
| FR-71 | Web page | — |
| FR-72, FR-73 | Front door, gateway, owner's console, web page | AD-11 |
| FR-35, FR-36, FR-37, FR-61 | Gateway, records, owner's console | AD-10, AD-11 |
| FR-67 | Records, every part, the owner's console, mail to the owner | AD-10 |
| FR-49, FR-52, FR-74, FR-75, FR-76, FR-77 | None: Won't in version 1 | — |
| FR-66 | None yet: planned for later (section 9) | AD-19 |
| FR-51, FR-59, FR-62, FR-63 | Matter store; backups (section 9) | AD-12, AD-19 |
| FR-69 | Matter store, lead, export | AD-1, AD-6 |
| FR-54, FR-64 | Front door, owner's console, matter store | AD-12 |
| FR-58 | Code's checks | — |
| FR-65 | Turn runner, front door | AD-20 |
| Q-1 to Q-9 | Section 1 | — |

## 15. How the design will be checked

*Why this section exists: a design on paper can look right and still fail. These checks find the gaps before and during the
build.*

- **Journeys on paper.** In 03, each journey (UJ1 to UJ10) is traced through the parts before anything is built.
- **A failure table.** Each failure in section 7, with how it is detected, its effect, the recovery, and who is told.
- **Permanent tests that guard the architecture.**
  - A resume never repeats a model call.
  - Nothing leaves NM except through the gateway, and only to an approved processor.
  - The event log holds no matter text.
  - Nothing fails silently. Each failure in section 7 is caused on purpose, and must produce its code and reach whoever
    section 7 says is told. A step killed half-way must be found, and an unknown error must be reported as
    *unclassified*.
  - Every label in a reply shown to the advocate resolves to a source an agent was given, and every quotation matches.
  - A date or amount cited by a C label is the result code worked out (DR-011).
  - A user can never read another user's matter.
  - With no allowance left, no model call is sent, and a turn continued after more is given repeats none (FR-73).
  - A password or a one-time code is never found in a record, a log, a mail to the owner or an answer (FR-34). From version 2, a password alone
    never opens an account on a device NM does not know (DR-032).
  - In version 2: a plan changes only on a payment notice the payment service genuinely sent (FR-74), and closing an
    account leaves only its payment and tax records (FR-57, FR-75).
  - An item in the advocate's own folder cannot widen what NM can do, and no one but that advocate can open their folder
    (FR-69).
  - A web search runs only when it names the advocate's own message in the same turn. A paper that asks for one is
    refused, and a web page is never cited as law.
  - A saved conversation entry never changes.
- **A restore drill.** Before NM is offered to users, it is restored from a backup onto another machine, timed against the
  day FR-62 allows. The drill also checks that no backup older than 30 days is left (FR-63), and that a matter
  deleted after the backup was made does not come back (DR-018).
- **Reading each script (D-5, AD-18).** Before NM relies on reading scans, a small set of real pages in Devanagari, Telugu and
  Urdu is read and checked by someone who reads each script.
- **Load (FR-65).** Before launch, the owner's computer is given the turns of 50 users, using the scripted stand-in for the
  model, to find how many turns it can work at once and how long a turn waits.
- **Crash tests.** The scripted stand-in replaces the model provider, and a crash is forced at each save point. The resumed
  turn must match an uninterrupted one.
- **Measuring the reviewer.** Known faults are planted in test replies, and the share it catches is counted. A review that
  finds nothing could otherwise mean it did not look. The same runs count how often the lead keeps a point Terra faulted,
  and which of them was right (DR-011).
- **What goes unreviewed (FR-25).** Test matters include replies outside the review list, such as short answers that cite
  judgments or work out a date, to measure the faults that code's checks alone let through.
- **Measuring labels (AD-5).** The first runs count the tokens labels add and how often a label is wrong.
- **Real matters.** A small set of real matters with answer keys written first (Q-4), and bounded paid runs on the owner's word.

## Glossary

| Term | Meaning |
|---|---|
| Architecture | The parts of a system, what each owns, how they talk, how they fail and recover, and why |
| Part | A piece of NM with one job and one owner |
| Process | A program running on its own, which can be restarted without stopping the others |
| Lead | The agent that holds the whole matter, decides what to do, and alone speaks to the advocate |
| Search agent | A helper sent to find the held law for one question |
| Reviewer | Terra, reading the replies where a mistake would cost most before the advocate sees them (FR-25) |
| Dispute list | Code's list of the matter's disputes: each one's label, name and the latest sentence saying where it stands |
| Board | The page that shows each dispute and where it stands (FR-30), drawn from the dispute list |
| Hand-back | What a search agent returns to the lead |
| Label | A short, stable name for one source, such as a page, a provision or a judgment passage |
| Research ledger | Code's record, per dispute, of the questions sent and how each turned out |
| Checkpoint | Work saved so that an interrupted turn can resume from it |
| Safety stop | A limit set by code to stop a runaway turn. The models are not told about it. |
| Gateway | The one way out of NM to any outside service |
| One-time code | A short number sent by email that works once and for a short time, to show that an address is the user's. From version 2 (DR-032) |
| Tunnel | A service that gives a computer a public web address without opening it to the internet |
| Locked (sealed) | Stored encrypted, readable only with the right key |
| Event log | The record of what happened in every turn and every job NM runs on its own, in codes and labels, without matter content |
| Decision record | A short record of one architecture decision: its context, options, choice and consequences |
| Manager pattern | One agent owns the answer and calls helpers like tools; the helpers never take over the conversation |
