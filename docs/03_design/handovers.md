# 03 Design: the map of hand-overs

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026, as version 1.0 ([DR-024](../decisions/DR-024-design-accepted.md)); its words are draft 0.21's. Version 1.6: H51's code, H55, and H56's codes in version 2 ([DR-032](../decisions/DR-032-codes-in-version-2.md)) |
| Date | 16 December 2026 |
| Part of | [03 Design](README.md) |

*Why this file exists: it lists every hand-over in NM, so that each one gets its card and nothing passes between parts any
other way.*

**Rules.**
- **A hand-over that is not on this map does not exist.** A new one is added here first, and then given its card.
- **A number is never reused.** A new hand-over takes the next free number, and is listed in the group it belongs to.
- **Each card is provided by one part,** and lives in that part's file. The last column says which part.
- **The kinds of hand-over:**
  - *Call:* one part asks another, and waits for the answer.
  - *Order:* the lead, or code, gives an agent a task.
  - *Record:* one part saves something that another reads later.
  - *Stream:* a series of updates while work goes on.
- **A hand-over marked "model"** has a model on one side. Its card keeps strict fields to the few that code acts on, and
  leaves the rest as free text ([shared.md](shared.md), section 7).
- **The tunnel is not a hand-over.** It carries the page's traffic, but NM never calls it.

Parts are numbered as in 02 section 3: 1 Web page, 2 Front door, 3 Owner's console, 4 Export, 5 Matter store, 6 Turn runner,
7 Engine, 8 Code's checks, 9 Paper reader, 10 Authority sources, 11 Gateway, 12 Records.

## A. The advocate

| # | Name | From → to | What passes | Kind | Card in |
|---|---|---|---|---|---|
| H1 | Sign in | Web page → front door | Who the user is, through Google or Microsoft (FR-34). Leaving NM: H33 | Call | 2 Front door |
| H2 | Send a message | Web page → front door | Each paper or voice note, in pieces; then the message, with them, and which of NM's questions it answers | Call | 2 Front door |
| H3 | Add to the conversation | Front door → matter store | The message and its papers. They are saved before the page is told they were received (FR-24), in the same transaction as the turn that will take them up (H4) | Call | 5 Matter store |
| H4 | Queue a turn | Front door → turn runner | Start a turn for the matter, or put the message in the inbox of the matter's open turn, continuing it if it was paused or stopped (02 AD-13). Written with the message, in one transaction (H3), and kept in the store, so a restart loses none (02 AD-7) | Record | 6 Turn runner |
| H5 | Progress | Front door → web page | What NM is doing; that a turn is waiting; failures in plain words (FR-29, FR-65, FR-67) | Stream | 2 Front door |
| H6 | Stop and Continue | Web page → front door → turn runner | Stop or continue the matter's open turn. Written through the store (H48); the worker sees it before its next step (H49) | Call, then record | 6 Turn runner |
| H7 | Matters and the board | Web page → front door → matter store | The list of matters; one matter; the board; a cited passage, for the reading pane; archive or delete | Call | 5 Matter store |
| H8 | Feedback | Web page → front door → matter store | A reply or draft marked wrong or helpful, with a note (FR-54) | Call | 5 Matter store |
| H9 | Download | Web page → front door → export | A reply or a draft as a Word or PDF file, made and then fetched; a draft in the template the lead named: one of the matter's papers, or a file in the advocate's own folder (FR-69) | Call | 4 Export |
| H41 | Close my account | Web page → front door | The user's own request to close their account, confirmed after the page says what will be deleted (FR-57, DR-009) | Call | 2 Front door |
| H42 | The advocate's own folder | Web page → front door → matter store | Add, change or remove an item and its files (FR-69) | Call | 5 Matter store |
| H51 | Register and the profile | Web page → front door | At the first sign-in, the user's registration, with, from version 2, a one-time code where the email address is not yet confirmed (DR-015, DR-032); later, their details to see and change, and a new version of the texts to accept (FR-53, FR-58, FR-70; DR-012, DR-019) | Call | 2 Front door |
| H52 | The allowance | Web page → front door | How much of the user's allowance is left, and whether NM may go on (FR-72, FR-73; DR-013) | Call | 2 Front door |
| H53 | Dictate a message | Web page → front door → gateway → AI model provider | A recording from the message box, turned into words for the advocate to correct before sending (DR-014) | Call | 2 Front door |
| H56 | Email and password | Web page → front door | Joining, signing in and setting a new password with an email address (FR-34; FR-76 in version 2; DR-015, DR-032) | Call | 2 Front door |

## B. The owner

| # | Name | From → to | What passes | Kind | Card in |
|---|---|---|---|---|---|
| H10 | Turns and failures | Owner's console → records | Turns and their timelines, failures, costs, what left NM, alerts, health checks, and the daily summary (FR-35, FR-37, FR-67) | Call | 12 Records |
| H11 | Accounts | Owner's console → front door | List accounts, suspend one, or lift a suspension; give an account more allowance, or a plan of its own, or correct its balance; set what joining gives (FR-57, FR-72; DR-009, DR-013, DR-016) | Call | 2 Front door |
| H12 | Model instructions | Owner's console, and the turn runner → gateway | Approve or withdraw a version of the instructions a model is given (FR-36); for the turn runner, which version each job uses | Call | 11 Gateway |
| H13 | Feedback sent | Owner's console → matter store | Only what advocates chose to send as feedback (FR-64), and what produced the reply (FR-33) | Call | 5 Matter store |
| H57 | *Not used* | — | A code to open the console, proposed and not taken (DR-016) | — | — |
| H58 | See the console | Web page → front door → owner's console | One screen of the console (FR-37, FR-54, FR-57, FR-64, FR-67) | Call | 3 Owner's console |
| H59 | Act from the console | Web page → front door → owner's console | One decision of the owner's, with the note that says why (FR-36, FR-57, FR-72) | Call | 3 Owner's console |

## C. A turn

| # | Name | From → to | What passes | Kind | Card in |
|---|---|---|---|---|---|
| H14 | Read a paper | Turn runner → paper reader | Check for malware, then page text, readings and translations (FR-60, AD-18). Model | Call | 9 Paper reader |
| H15 | Run the turn | Turn runner → the lead | The lead's view: the conversation, the papers with labels, the dispute list, the research ledger. Back: a reply, orders, or a question. Model | Call | 7 Engine |
| H16 | Read the inbox | The lead → matter store | Messages that arrived during the turn, read before each step (AD-13) | Call | 5 Matter store |
| H17 | Research a question | The lead → a search agent | One question for one dispute. Model | Order | 7 Engine |
| H18 | The other side's case | The lead → the other-side tool | The other side's best case on one dispute (AD-4). Model | Call | 7 Engine |
| H19 | Search the library | A search agent → authority sources | A search of the held library and admitted documents | Call | 10 Authority sources |
| H20 | Read exactly | The lead or a search agent → authority sources | A named provision, a judgment's paragraph, or part of an admitted document | Call | 10 Authority sources |
| H21 | Search the web | The lead → authority sources | Only when the advocate asked, naming that message (FR-68) | Call | 10 Authority sources |
| H22 | Admit a document | The lead → authority sources | A document the advocate supplies, or a web result they admit, under FR-56 | Call | 10 Authority sources |
| H23 | Labels | Matter store, authority sources, the engine and code's checks give out; code's checks resolve | Give out a label; turn a label back into its exact text | Call | 5 Matter store |
| H24 | Check a reply | The lead → code's checks | A draft reply. Back: faults, each with its place and label, or "passed" | Call | 8 Code's checks |
| H25 | Review a reply | Code's checks → the reviewer (Terra) | A reply FR-25 names. Back: faults, each tied to a sentence and a label. Model | Order | 7 Engine |
| H26 | Save the reply | The engine → matter store | The reply, the changes to the dispute list, the marked board lines (AD-16), and the last days that now hold (DR-018) | Record | 5 Matter store |
| H27 | Ask the advocate | The engine, and authority sources for a warning → matter store → front door | A question, shown at once (FR-19, AD-13) | Record | 5 Matter store |
| H28 | Save a step | The engine, the turn runner, and authority sources for the look at a paper's seal → matter store | A checkpoint after each model call, with its stable name (AD-8), and with it any new research-ledger records and a progress line | Record | 5 Matter store |
| H43 | Open a folder item | The lead → matter store | One item's contents and files (FR-69). The list of items, each with its name and when to use it, comes with the lead's view (H15). Model | Call | 5 Matter store |
| H44 | Read the matter | The engine, code's checks and export → matter store | The conversation, papers' pages, disputes, ledger, an entry, or a file (a paper's, a folder item's or an export's), with labels; pages only once a paper has passed its malware check | Call | 5 Matter store |
| H45 | Save a reading | Paper reader → matter store | A paper's malware check and its pages, readings and translations; also for files in the advocate's own folder | Record | 5 Matter store |
| H46 | Save authority records | Authority sources → matter store | Documents admitted under FR-56, and web searches with their results, the files opened among them | Record | 5 Matter store |
| H47 | Save an export | Export → matter store | The Word or PDF file made from a reply or draft | Record | 5 Matter store |
| H48 | Keep the turns | The turn runner, and the front door for Stop and Continue → matter store | The turns waiting in order, and the papers to be read, claiming one, renewing a worker's hold, a turn's state, the turns whose hold ran out | Call | 5 Matter store |
| H49 | May I go on? | The engine and the paper reader → turn runner | Before each step or page: has the advocate pressed Stop, has a safety stop been reached, may the step be tried again; and the worker's hold renewed (AD-8) | Call | 6 Turn runner |
| H60 | What the user stated | Code's checks → front door's shared code | Whether the user has stated that they are an advocate, so that FR-58's note is put in or left out | Call | 2 Front door |
| H50 | Work out a date or an amount | The lead → code's checks | A last day or a sum, worked out by code and cited by its C label (FR-17, FR-18; DR-011) | Call | 8 Code's checks |

## D. Leaving NM, always through the gateway

| # | Name | From → to | What passes | Kind | Card in |
|---|---|---|---|---|---|
| H29 | A model call | Any part with a model → gateway → AI model provider | Approved instructions and the matter text the call needs. Model | Call | 11 Gateway |
| H30 | A web search | Authority sources → gateway → web search service | The search, and the pages it returns (AD-6) | Call | 11 Gateway |
| H31 | A backup, and the list of deletions | Matter store → gateway → backup storage | The locked daily backup, and the locked list of what was deleted in the last 30 days, by number (DR-018); never their key (AD-19); and the daily check that no copy older than 30 days is left (FR-63) | Call | 11 Gateway |
| H32 | An alert | Records → gateway → mail | A code and a time, never matter content and no link (AD-10) | Call | 11 Gateway |
| H33 | Signing in | Front door → gateway → Google or Microsoft | Who the user is (AD-15). The web server uses the gateway's shared code (DR-008) | Call | 11 Gateway |
| H55 | A one-time code or account notice | Front door → gateway → mail | A code, or a fixed notice about the account, to a user's own email address, from version 2 (DR-015, DR-032), and by SMS too (FR-77) | Call | 11 Gateway |

## E. Records, health and NM's own jobs

| # | Name | From → to | What passes | Kind | Card in |
|---|---|---|---|---|---|
| H34 | An event | Every part → records | A step's start or end, its outcome and code; never matter content (AD-10) | Record | 12 Records |
| H35 | Outgoing data | Gateway → records | What was sent where, for the outgoing-data log (FR-35) | Record | 12 Records |
| H36 | A health check | Records → every part | "Are you working?" (AD-10) | Call | Every part |
| H37 | Are you there? | The outside check → front door | Whether NM is working, and nothing else; not working also while an alert to the owner cannot be sent (DR-019) | Call | 2 Front door |
| H38 | Run a job | Turn runner, and the restore steps → matter store | The daily backup, deleting matters the advocate deleted, archiving after a year, and clearing files left with no record; after a restore, deleting again what was deleted since the backup (DR-018) (FR-51, FR-59, FR-63; [data.md](data.md), section 7) | Call | 5 Matter store |
| H39 | The library | Authority sources → the held-law library | Searches and exact reads, with the store's version. The library is built by a separate job, and this is its own interface | Call | The library |
| H61 | Keep the accounts | Turn runner, and the restore steps → front door's shared code | Clearing ended sessions, old codes and wrong tries, finishing an account left half closed, and removing a closed one once its matters are gone (FR-57; [data.md](data.md), section 7) | Call | 2 Front door |
| H40 | Keep the records | Turn runner, and the accounts job → records | Removing events, outgoing-data entries and alerts older than a year (FR-61), and adding each day's costs to each account's monthly totals (FR-57) | Call | 12 Records |
| H54 | Check the balances | Turn runner → records | Whether each account's balance agrees with the recorded costs of its calls (FR-73, DR-015) | Call | 12 Records |

## What the map showed

- **Signing in left NM from the web server, but the gateway ran only in the worker.** Raised as DQ-1, and settled by
  [DR-008](../decisions/DR-008-gateway-shared-code.md): the gateway is shared code that both processes use.
- **Five hand-overs were missing,** found while writing the matter store's cards: reading the matter, and saving readings,
  authority records, exports and turns (H44 to H48). Each part reached the store through them, but no card said so.
- **Who starts NM's own jobs.** The worker runs them as well as turns: the turn runner starts each job on its schedule (H38).
  The turn runner's file sets this out.
- **The console's own hand-overs were missing,** found while writing part 3. The map said what the console asks of the other parts, but
  not how the owner's page reaches the console. H58 and H59 close that.
- **A draft had no place of its own,** found while writing part 4. The lead handed in one text, holding both the draft and what it said
  about the draft, so export could not have told which words belong in the file. The hand-in (H15) and the saved reply (H26) now keep
  each draft apart from the words about it.
- **Following ten journeys from card to card found 44 places where the parts did not fit,** most of them at a hand-over:
  [journeys.md](journeys.md), section 6. Two hand-overs were missing altogether: nothing told code's checks whether the user is an advocate
  (H60), and nothing asked the front door to clear its old records or to finish an account left half closed (H61). The others lacked
  something the next part needs, and their cards now carry it.
