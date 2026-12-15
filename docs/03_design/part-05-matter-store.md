# 03 Design: part 5, the matter store

| | |
|---|---|
| Status | Draft 0.8, for the owner's review |
| Date | 15 December 2026 |
| Part of | [03 Design](README.md) |
| Built on | 02 section 3 (part 5), sections 6 to 8, AD-7, AD-8, AD-12, AD-13, AD-16; [data.md](data.md) |

*Why this part exists: every piece of an advocate's work is kept here, and only here. If it is kept well, no turn, message or
paid step is ever lost, and no one sees a matter that is not theirs.*

## 1. Purpose

- **It owns:**
  - the matters file and the files folder ([data.md](data.md), section 2);
  - the conversation, which is only ever added to;
  - papers and their readings, labels, disputes, the research ledger;
  - the records of turns and saved steps, which the turn runner's cards describe;
  - progress lines, exports, feedback, and the advocate's own folder;
  - deleting, archiving, clearing and the daily backup.
- **It never:**
  - decides anything about law or facts;
  - changes a saved conversation entry;
  - gives one account's data to another.
- **It is the only code that opens the matters file** ([data.md](data.md), section 6). Every other part reaches a matter
  through the cards below.

The records themselves, field by field, are in [data.md](data.md), section 5. This file says how they are written and read.

## 2. Cards

Every card here is at version 1. What every card shares is written once, in 2.1. Each card then gives only what is its own.

### 2.1 What every card here shares

1. **The account is named on every call, and the matter wherever there is one.** The store checks that the account owns the
   matter or item. A call that names someone else's matter gets exactly the answer a matter that does not exist would get, so
   it reveals nothing. It is recorded as `access.not_yours`, and the owner is emailed, because in normal use it never happens.
2. **Every write is one transaction,** answered only once it is on the disk ([data.md](data.md), section 3). Nothing is
   reported as saved before then (FR-24).
3. **Every write carries the caller's request number.** If the same request comes again within a day, the store gives the
   first answer and changes nothing. A write can therefore always be tried again safely: after a dropped connection, a
   timeout or a crash.
4. **Strict fields are checked exactly, on both sides** ([shared.md](shared.md), section 6). Free fields hold words written by
   the advocate or a model. They are stored as given, locked, and never checked for form.
5. **A deleted matter reads as not found** from the moment it is marked deleted.
6. **Failures every card can give:** `store.busy`, `store.write_failed`, `access.not_yours` and `handover.refused`. A read can
   also give `store.file_damaged` ([shared.md](shared.md), section 5).
7. **Every call writes its start and end as events** (H34), with the part, the card and the outcome, and never the words.
8. **Bound:** a write without files answers within one second under the load of 50 users (02 section 15). This is an
   assumption, to be measured.

### 2.2 The cards

**H3. Add to the conversation**

| | |
|---|---|
| Used by | Front door |
| Purpose | Save what the advocate sent: a message, papers, or both. Used once for each send. Not for NM's own replies (H26) or questions (H27). |
| Input | The account and the matter, or *new* to start one *(strict)*. The words *(free; may be empty when papers are sent)*. Each file, with the name it was sent with. The request number *(strict)*. |
| Task | 1. Writes each file whole into the files folder under a new identifier, and takes its fingerprint ([data.md](data.md), section 3, rule 7). 2. In one transaction: starts the matter if it is new; adds the entry with the next M number; adds each paper with the next D number, its malware check *waiting* and its reading *unread*; sets the time of the last message, bringing an archived matter back (FR-59); and either puts the entry in the inbox of the matter's open turn, continuing that turn if it was paused or stopped, or queues a new turn (H4; [part-06-turn-runner.md](part-06-turn-runner.md)). |
| Output | The matter; the entry and its M number; each paper and its D number; and whether the message joined the open turn or started one, waiting in line (FR-65). |
| Failures | Those in 2.1. `handover.refused` if there are neither words nor papers. |
| Side effects | Files written; the entry, papers and a turn saved. |

*Why the message and its turn are saved together:* a message saved without its turn would wait for ever, and a turn saved
without its message would run on nothing. Saving both in one transaction means neither can happen (AD-7).

**H7. Matters and the board**

| | |
|---|---|
| Used by | Front door |
| Purpose | Everything the advocate's page shows or does with whole matters. |
| Input | The account. What is wanted *(strict)*: *list* (current or archived matters); *open* (one matter, from a given event number onwards, so the page can follow progress); *board*; *passage* (the source behind a citation in a reply); *rename*; *delete*; *delete all* (when the user closes their account, H41). The matter, where one is needed. A new name *(free)*, to rename. The request number, for a write. |
| Task | *list:* each matter's name, the time of its last message and its state. *open:* the entries in order with their words; each paper's name, D number and state; the progress lines after the given event. *board:* each current dispute, its name, where it now stands, and the reply that said so (AD-16). *passage:* turns the citation's label back into its exact text (H23) with what surrounds it: the rest of the provision or judgment, or the page of a paper with its translation beside it. *rename:* a new name. *delete:* marks the matter deleted in one transaction ([data.md](data.md), section 7). *delete all:* marks every matter of the account, and its own folder, deleted in one transaction. |
| Output | As asked. For *delete* and *delete all*: done, once saved. |
| Side effects | *delete* and *delete all* start the deletion job within minutes (H38). |

**H8. Feedback**

| | |
|---|---|
| Used by | Front door |
| Purpose | Save the advocate's mark on one of NM's replies or drafts (FR-54). |
| Input | The account and the matter; the reply's entry *(strict: it must be one of NM's replies)*; *wrong* or *helpful* *(strict)*; the note *(free)*; the request number. |
| Task | Saves the feedback. The page has already shown the advocate exactly what the owner will see: the reply and the note. |
| Output | The feedback's identifier. |

**H13. Feedback sent**

| | |
|---|---|
| Used by | Owner's console |
| Purpose | Show the owner the feedback advocates sent. It is the only way the owner sees any matter's words (FR-64). |
| Input | The owner's account *(strict: it must be marked as the owner's)*; from which date. |
| Task | Returns each piece of feedback with the reply it marks. Nothing else of the matter. |
| Output | For each: the time; the account's number; the matter's number; the reply's words; the mark; the note. And the turn's number, with the instructions, the models and the library's version that produced the reply (FR-33), so that a wrong reply leads the owner to what made it. None of these is a word of the matter. |
| Failures | Those in 2.1. Any account other than the owner's gets `access.not_yours`. |

**H16. Read the inbox**

| | |
|---|---|
| Used by | The engine, before each of the lead's steps |
| Purpose | Give the lead what the advocate wrote while it worked: answers to its questions, and corrections (FR-21, AD-13). |
| Input | The turn; the step's stable name *(strict; [shared.md](shared.md), section 2)*. |
| Task | Returns the entries that came to this turn and were not read at an earlier step, and records them as read at this step. Asked again for the same step, it returns the same entries. A resumed step therefore sees exactly what it saw before. |
| Output | Each entry: its M number, its words, and its papers with their D numbers. |

**H23. Labels**

| | |
|---|---|
| Used by | *Give out:* authority sources and the matter store itself. *Resolve:* code's checks and the engine. *Shown:* the engine. |
| Purpose | Keep the matter's label register ([shared.md](shared.md), section 3), so that agents cite labels and code turns each one back into its exact words (AD-5). |
| Input | The matter. *Give out:* the kind (D, M, P, J, S, X or W) and the source *(strict)*: the page, the entry, the library's own identifier with the library's version, the admitted document's part, the dispute, or the web result. For P and J, the passage's words. *Resolve:* the label. *Shown:* the turn, the step and the labels put before an agent. |
| Task | *Give out:* if this source already has a label in this matter, returns it; otherwise gives the next number in the order of first use. For a judgment, the judgment takes its number when it is first used, and the point is the paragraph as the judgment numbers it. *Resolve:* returns where the label points and its exact words. *Shown:* records it. |
| Output | *Give out:* the label, for example J4.17 for paragraph 17 of the fourth judgment used in the matter. *Resolve:* the kind, where it points, the words and the version. *Shown:* done. |
| Failures | Those in 2.1. `handover.refused`, naming the label, for a label never given out in this matter. |

**H26. Save the reply**

| | |
|---|---|
| Used by | The engine |
| Purpose | Save NM's reply, and what it changes, at the end of a turn. Only after this is the reply shown (02 section 6, step 8). |
| Input | The turn. The words *(free)*. The form, as the lead gives it *(strict: read-back, short answer, full advice, chronology or draft; FR-26)*. Each draft, apart from the words: its name and its text *(free)*, and the template it was made in and the earlier draft it revises, if any *(strict)*. The fingerprints of the approved versions used, the models and the library's version *(strict; FR-33)*. Whether Terra reviewed it *(strict)*. What was withheld, if anything *(free)*. The disputes it changes *(strict list: add, with a name; remove; rename, with a name)*. For each dispute it discusses, the sentence that says where it now stands *(the X label strict; the sentence free)*. The folder items it used *(strict; FR-69)*. The papers to work from, once the advocate has chosen them *(strict; FR-06)*. The matter's name, with the first reply *(free)*. The request number. |
| Task | 1. Checks that each standing sentence appears word for word in the reply (AD-16), that each dispute exists or is being added, and that a draft named as revised is in this matter. 2. In one transaction: adds the entry with the next M number; saves the new versions of the disputes; marks the turn done; and, if any inbox entry was never read, queues a new turn for it at once. |
| Output | The entry and its M number; and a new turn, if one was queued. |

*Why the unread inbox is checked here:* a message can arrive in the moment the reply is saved. Without this check, it would sit
in a finished turn's inbox, unread (FR-21).

**H27. Ask the advocate**

| | |
|---|---|
| Used by | The engine |
| Purpose | Put a question to the advocate at once, while the lead carries on with work that does not depend on the answer (FR-19, AD-13). |
| Input | The turn; the question *(free)*; what NM would assume, if it says *(free; optional)*; the request number. |
| Task | Adds the question as an entry. The page shows it at once. The answer arrives through the inbox (H16). |
| Output | The entry and its M number. |

**H28. Save a step**

| | |
|---|---|
| Used by | The engine and the turn runner |
| Purpose | Save paid work at every model call, so that nothing paid for is done twice (AD-8, FR-32). |
| Input | The turn. The step's stable name *(strict)*, for example the turn, then *research*, then X2, then question 1. The attempt number. *Started*, *done*, or *failed* with its code *(strict)*. What the step produced *(free, in whatever form it came)*. Its version stamps, tokens and cost. With it, where there are any: the research ledger's new records *(the outcome status and labels strict, the reasons free; AD-9)*, and a progress line *(free)*. The request number. *Find:* the turn and the step's name. |
| Task | Saves the step, and whatever comes with it, in one transaction. A step already saved as done keeps its first saving: the answer says so, and the caller uses the saved result. *Find* returns a step's saved result, or that there is none. |
| Output | Saved, or already done with its saved result. |

**H38. Run a job**

| | |
|---|---|
| Used by | The turn runner, on each job's schedule |
| Purpose | NM's own work on the store: the daily backup, deleting, archiving and clearing ([data.md](data.md), sections 7 and 8). |
| Input | The job *(strict: backup, delete, archive or clear)*. |
| Task | Each job finds its work in the store each time it runs, so running it twice, or again after it was cut off, is safe. The backup sends its package through the gateway (H31). |
| Output | What was done: matters deleted or archived, files cleared, the backup's size and fingerprint. |
| Failures | `store.backup_failed`, `store.delete_failed`, `store.archive_failed`; each is tried again within a bound, and the owner is emailed. |
| Bound | The backup within an hour; the others within minutes. Both are assumptions, to be measured. |

**H42. The advocate's own folder**

| | |
|---|---|
| Used by | Front door |
| Purpose | Let the advocate keep their own items: templates, standing instructions and anything else they want NM to use in all their matters (FR-69). |
| Input | The account. What is wanted *(strict: list, add, change, remove, add a file, remove a file)*. The item's name, when to use it, and its contents *(free)*. A file, with its name. The request number. |
| Task | A change saves a new version and keeps the earlier ones ([data.md](data.md), section 5.4). A file is written and checked as a paper is: the paper reader checks it for malware and reads it (H14, H45). |
| Output | The item and its version. |

**H43. Open a folder item**

| | |
|---|---|
| Used by | *List:* the code that builds the lead's view (H15). *Open:* the lead, as a tool. |
| Purpose, as the lead reads it | "The advocate keeps their own items for all their matters: templates for drafts, and how they want the work done. Each item says when to use it. When the work in hand fits an item, open it and follow it, as you would an instruction from the advocate. If it asks for something NM must not do, say so and do the rest." |
| Input | The turn and the step. *Open:* the item's identifier *(strict)*. |
| Task | *List:* each item's identifier, name and when to use it. *Open:* the item's contents, and each of its files with its name, kind and text as read; and records that the item was opened at this step ([data.md](data.md), section 5.4). |
| Output | As asked. |

**H44. Read the matter**

| | |
|---|---|
| Used by | The engine (the lead's view, the reviewer), code's checks, export |
| Purpose | Give the parts that work on a matter what they need to read, and nothing they may not. |
| Input | The matter, and the turn where there is one (a download has none). What is wanted *(strict)*: the conversation; the pages of some or all papers; the disputes; the research ledger; one entry; one file, which may be a paper's, a folder item's, or one export made. |
| Task | Returns what was asked, with each source's label. A paper's pages are returned only once its malware check has passed and it has been read (FR-60). |
| Output | As asked. |
| Side effects | None. It is a read. |

**H45. Save a reading**

| | |
|---|---|
| Used by | Paper reader |
| Purpose | Save the malware check and the reading of a paper, or of a file in the advocate's own folder (FR-02, FR-03, FR-38, FR-60). |
| Input | The paper or file *(strict)*. The malware check's outcome *(strict)*. The reading's state *(strict)*. Each page: its number, its text *(free)*, how it was read *(strict)*, its language, its translation *(free)*, how much hidden text was left out *(a count)*, and its version stamps. A progress line *(free)*. The request number. |
| Task | Saves the paper's check and all its pages in one transaction. The store refuses pages for a paper whose malware check has not passed. |
| Output | Saved. |

**H46. Save authority records**

| | |
|---|---|
| Used by | Authority sources |
| Purpose | Keep with the matter the documents admitted under FR-56, and the web searches made at the advocate's request (FR-68). |
| Input | What it is *(strict)*: an admitted document ([data.md](data.md), section 5.1), a web search with its results, or the text of a result that was opened. Its fields as data.md gives them. The request number. |
| Task | Saves it. A web search must name a message of the advocate's from the same turn (AD-6). Authority sources checks this before searching, and the store checks it again here. |
| Output | The record's number. Its labels are given out through H23. |

**H47. Save an export**

| | |
|---|---|
| Used by | Export |
| Purpose | Keep with the matter the Word or PDF file made from a reply or draft (FR-28, FR-47). |
| Input | The entry; the reply itself, or which of its drafts; Word or PDF; the template used, if any, with its version; the version of export that made it; the file; the request number. |
| Task | Writes the file whole, then its record. |
| Output | The export's identifier. |

**H48. Keep the turns**

| | |
|---|---|
| Used by | The turn runner. The front door writes Stop and Continue through it (H6). |
| Purpose | Hold the record of every turn, so that no turn is lost and two workers never run the same one (AD-7, AD-20). |
| Input | What is wanted *(strict)*: the turns waiting, in order; *claim* a turn, naming the worker; *renew* the worker's hold; *set* a turn's state (running, paused with its code, stopped, done, or back to waiting in its place); *stop*; *continue*; the turns whose hold has run out. The request number, for a write. |
| Task | *Claim* succeeds for only one worker: the second gets "already taken". Which turn to claim is the turn runner's rule (fair shares, AD-20). The store only makes the claim safe. |
| Output | As asked. |

## 3. Stages and rules

**A matter.**
- *Current* becomes *archived* after a year with no message (FR-59). A new message makes it *current* again.
- *Current* or *archived* becomes *deleted* when the advocate deletes it, or closes their account.
- A *deleted* matter is gone once the deletion job has run.

**A paper.**
- Its malware check goes from *waiting* to *passed*, *malware found*, or *could not be checked*. A paper that could not be
  checked goes back to *waiting* when the checker is back (FR-60).
- Its reading goes from *unread* to *read*, *cannot be read now* or *failed*. A paper that cannot be read now goes back to
  *unread*, to be read again later.

**A turn.** Its states are the turn runner's, and are set out in its file. The store holds them.

**An item in the advocate's own folder.** Each change makes a new version. Removing the item removes all its versions.

## 4. Failures

| Code | When | What happens |
|---|---|---|
| `store.busy` | A write waited past its bound | Tried again by the caller |
| `store.write_failed` | The disk is full, or the file is damaged | The turn pauses; the owner is emailed |
| `access.not_yours` | A call named a matter or item the account does not own | Answered as "not found"; the owner is emailed |
| `store.file_damaged` | A file or locked field failed its check | Not read; the owner is emailed |
| `store.key_missing`, `store.version_unknown` | At start | NM does not start; the owner is emailed |
| `store.backup_failed`, `store.delete_failed`, `store.archive_failed` | A job failed | Tried again; the owner is emailed |
| `handover.refused` | A strict field did not fit its card | Refused, naming the field |

What the advocate is told for each is in [shared.md](shared.md), section 5.

## 5. Settings

The store's settings are in [data.md](data.md), section 12. It adds one:

| Setting | Starting value | Why | Measured by |
|---|---|---|---|
| How long a request number is remembered | One day | Long enough for any retry; short enough to keep the record small | The retry tests |

## 6. Running it alone

- **What it needs:** a folder on the disk and a store key made for the test. Nothing else.
- **The stand-in it offers:** a matter store held in memory, with every card, the same refusals and the same request-number
  behaviour. It can be told to fail with any of its codes. A test checks that the stand-in and the real store agree
  ([shared.md](shared.md), section 8).

## 7. Tests

The data's own tests are in [data.md](data.md), section 11: two writers at once, killed mid-write, entries that never change,
one user's matters only, no matter content outside the matters file, deletion, expiry, jobs run twice, damaged and missing
files, backups. This part adds:

- **Each card, on both sides.** Every strict field is refused when wrong, and the refusal names the field.
- **Repeats are harmless.** Every write, sent twice with the same request number, changes the store once and gives the same
  answer twice.
- **A message never loses its turn.** A crash forced between any two steps of H3 leaves either nothing saved, or the message
  and its turn both saved.
- **No message left unread.** A message that arrives while H26 saves the reply starts a new turn.
- **A resumed step reads the same inbox.** H16 asked twice for the same step returns the same entries.
- **Standing sentences.** H26 refuses a standing sentence that is not in the reply word for word.
- **Labels.** The same source always gets the same label; numbers follow the order of first use; a label resolves to the
  same words after the library changes.
- **Claims.** Two workers claiming the same turn at the same moment: exactly one succeeds.
- **The owner sees only feedback.** H13 returns the marked reply and the note, nothing else, and refuses every account but
  the owner's.
- **Pages only after the malware check.** H45 refuses pages for a paper that has not passed, and H44 never returns them.
- **Each failure in section 4,** forced on purpose, gives its code and reaches whoever [shared.md](shared.md) says is told.

## 8. Reuse

02 section 12 names three candidates for this part:
- `core_engine/conversation.py`: the sealed conversation and its receipts;
- `shared/store_sealing.py` and `store_envelope.py`: locking what is saved;
- the store modules.

They are inspected in the reuse file against this design, and none is taken before then (AD-14).

## 9. Done

The part counts as built when:
- every card in section 2 works as written, checked on both sides;
- the tests in section 7 and in [data.md](data.md), section 11, pass;
- the stand-in agrees with the real store;
- the time of a save at each model call and the store's growth per matter have been measured and recorded (AD-8).

## 10. Traces

| Requirement or decision | Where |
|---|---|
| FR-01, FR-05, FR-24 | H3 |
| FR-19, FR-21, AD-13 | H3, H16, H26, H27 |
| FR-26, FR-30, FR-33, AD-16 | H26, H7 (board) |
| FR-31, AD-12 | Section 2.1; H3 |
| FR-32, AD-7, AD-8 | H28, H48; section 2.1, point 3 |
| FR-11, AD-5 | H23 |
| FR-14, AD-9 | H28 (ledger) |
| FR-02, FR-03, FR-38, FR-60 | H45, H44 |
| FR-28, FR-47 | H47 |
| FR-34 | Section 2.1, point 1 |
| FR-50, FR-51, FR-57, FR-59 | H7; section 3 |
| FR-54, FR-64 | H8, H13 |
| FR-56, FR-68, AD-6 | H46 |
| FR-62, FR-63 | H38 |
| FR-65, AD-20 | H3, H48 |
| FR-69 | H42, H43 |
