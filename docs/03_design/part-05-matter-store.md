# 03 Design: part 5, the matter store

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026, as version 1.0 ([DR-024](../decisions/DR-024-design-accepted.md)). Version 1.1 applies [DR-025](../decisions/DR-025-looks-that-find-no-news.md): section 2.1, rule 7. DQ-22 and DQ-23 accepted ([DR-018](../decisions/DR-018-late-papers-restores-last-days.md)) |
| Date | 16 December 2026 |
| Part of | [03 Design](README.md) |
| Built on | 02 section 3 (part 5), sections 6 to 8, AD-7, AD-8, AD-12, AD-13, AD-16; [data.md](data.md); [DR-018](../decisions/DR-018-late-papers-restores-last-days.md) |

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
   it reveals nothing. It is recorded as `access.not_yours`. When the matter belongs to another account, the owner is emailed at once,
   because in normal use that never happens. A number that belongs to no one, such as a matter the user has just deleted in another
   window, is only recorded, and the owner is emailed if it repeats.
2. **Every write is one transaction,** answered only once it is on the disk ([data.md](data.md), section 3). Nothing is
   reported as saved before then (FR-24).
3. **Every write carries the caller's request number.** If the same request comes again within a day, the store gives the
   first answer and changes nothing. A write can therefore always be tried again safely: after a dropped connection, a
   timeout or a crash. **What a step of a turn saves is also kept under the step's stable name** ([shared.md](shared.md), section 2),
   for as long as the turn. So a turn continued weeks later finds the question it already asked, and does not ask it again.
4. **Strict fields are checked exactly, on both sides** ([shared.md](shared.md), section 6). Free fields hold words written by
   the advocate or a model. They are stored as given, locked, and never checked for form.
5. **A deleted matter reads as not found** to its user from the moment it is marked deleted. NM's own programs, when they come to
   save work for it, are told *deleted* instead: they save nothing and stop, and nobody is emailed.
6. **Failures every card can give:** `store.busy`, `store.write_failed`, `access.not_yours` and `handover.refused`. A read can
   also give `store.file_damaged` ([shared.md](shared.md), section 5).
7. **Every call writes its start and end as events** (H34), with the part, the card and the outcome, and never the words. **A call that
   only looks for news** writes one event, its end, when it finds some or fails, and nothing when there is none (DR-025). These are the turns that wait, the turns whose
   hold ran out (H48), and what is new in an open matter (H7).
8. **Bound:** a write without files answers within one second under the load of 50 users (02 section 15). This is an
   assumption, to be measured.

### 2.2 The cards

**H3. Add to the conversation**

| | |
|---|---|
| Used by | Front door |
| Purpose | Save what the advocate sent: a message, papers, or both. The files come first, each in pieces; then one *send* takes the message and them together. Not for NM's own replies (H26) or questions (H27). |
| Input | *A piece:* the account; the number the page gave the file; which piece it is, and the piece *(strict)*. *Send:* the account and the matter, or *new* to start one *(strict)*. The words *(free; may be empty when papers are sent)*. Each file, by its number and fingerprint *(strict)*, with the name it was sent with. The question of NM's it answers, if any, by its M number *(strict)*. The request number *(strict)*. |
| Task | *A piece:* adds it to the file, in the files folder, under a new identifier. A piece that comes twice is written once. *Send:* 1. Sees that every file named has arrived whole, by its fingerprint ([data.md](data.md), section 3, rule 7). 2. In one transaction: starts the matter if it is new; adds the entry with the next M number; adds each paper with the next D number, its malware check *waiting* and its reading *unread*; sets the time of the last message, bringing an archived matter back (FR-59); and either puts the entry in the inbox of the matter's open turn, continuing that turn if it was paused or stopped, or queues a new turn (H4; [part-06-turn-runner.md](part-06-turn-runner.md)). |
| Output | *A piece:* how much of the file has arrived, so that a broken connection carries on from there. *Send:* the matter; the entry and its M number; each paper and its D number; and whether the message joined the open turn or started one, waiting in line (FR-65). |
| Failures | Those in 2.1. `handover.refused` if there are neither words nor papers, or if a file named has not arrived whole. |
| Side effects | Files written; the entry, papers and a turn saved. A file whose *send* never comes has no record, and is cleared after a day ([data.md](data.md), section 7). |

*Why the message and its turn are saved together:* a message saved without its turn would wait for ever, and a turn saved
without its message would run on nothing. Saving both in one transaction means neither can happen (AD-7).

**H7. Matters and the board**

| | |
|---|---|
| Used by | Front door |
| Purpose | Everything the advocate's page shows or does with whole matters. |
| Input | The account. What is wanted *(strict)*: *list* (current or archived matters); *open* (one matter; whole, or only what changed after a given number, so the page can follow the work); *board*; *passage* (the source behind a citation in a reply); *rename*; *delete*; *delete all* (when the user closes their account, H41). The matter, where one is needed. A new name *(free)*, to rename. The request number, for a write. |
| Task | *list:* each matter's name, the time of its last message, whether it is current or archived, and what the advocate should know before opening it: that NM is at work on it, waiting in line, paused or stopped; that a question of NM's has no answer yet; that there is a reply they have not opened; that a paper has been read since the last reply. Until NM has named a matter, the first words of its first message stand in. *open:* the entries in order, each with everything saved with it ([data.md](data.md), section 5.1): for a reply, its drafts, code's notes and what was checked; each paper's name, D number and state, and for one not read, or read in part, why and which pages; whether it was read only after the last turn ended, so that the page can offer *Take it in* (DR-018); the open turn's state, why it is paused, and how many turns wait ahead of it; the progress lines. It records that the matter was opened. *board:* each current dispute, its name, where it now stands, and the reply that said so (AD-16); and the last days that now hold, for each current dispute and for the matter as a whole, nearest first, each with what it is for and its C label (DR-018). *passage:* turns the citation's label back into its exact text (H23) with what surrounds it: the rest of the provision or judgment, or the page of a paper with its translation beside it. *rename:* a new name. *delete:* marks the matter deleted, and ends its open turn, in one transaction ([data.md](data.md), section 7). *delete all:* the same for every matter of the account and for its own folder, in one transaction. |
| Output | As asked. For *delete* and *delete all*: done, once saved. |
| Side effects | *delete* and *delete all* start the deletion job within minutes (H38). |

**H8. Feedback**

| | |
|---|---|
| Used by | Front door |
| Purpose | Save the advocate's mark on one of NM's replies or drafts (FR-54). |
| Input | The account and the matter; the reply's entry *(strict: it must be one of NM's replies)*, and which of its drafts, when it is a draft that is marked *(strict)*; *wrong* or *helpful* *(strict)*; the note *(free)*; the request number. |
| Task | Saves the feedback. The page has already shown the advocate exactly what the owner will see: the reply, or the draft, and the note. |
| Output | The feedback's identifier. |

**H13. Feedback sent**

| | |
|---|---|
| Used by | Owner's console |
| Purpose | Show the owner the feedback advocates sent. It is the only way the owner sees any matter's words (FR-64). |
| Input | The owner's account *(strict: it must be marked as the owner's)*; from which date. |
| Task | Returns each piece of feedback with the reply, or the draft, it marks. Nothing else of the matter. |
| Output | For each: the time; the account's number; the matter's number; the words of the reply, or the draft's name and words; the mark; the note. And the turn's number, with the instructions, the models and the library's version that produced the reply (FR-33), so that a wrong reply leads the owner to what made it. None of these is a word of the matter. |
| Failures | Those in 2.1. Any account other than the owner's gets `access.not_yours`. |

**H16. Read the inbox**

| | |
|---|---|
| Used by | The engine, before each of the lead's steps, and once more before the reply is saved |
| Purpose | Give the lead what the advocate wrote while it worked: answers to its questions, and corrections (FR-21, AD-13). |
| Input | The turn; the step's stable name *(strict; [shared.md](shared.md), section 2)*. |
| Task | Returns the entries that came to this turn and were not read at an earlier step, and the papers that have finished their reading since, and records both as read at this step. Asked again for the same step, it returns the same entries. A resumed step therefore sees exactly what it saw before. |
| Output | Each entry: its M number, its words, the question it answers, if it names one, and its papers with their D numbers, each read, still being read, or not read and why. Each paper that has since been read. |

**H23. Labels**

| | |
|---|---|
| Used by | *Give out:* authority sources, code's checks (C), the engine (X) and the matter store itself. *Resolve:* code's checks and the engine. *Shown:* the engine. |
| Purpose | Keep the matter's label register ([shared.md](shared.md), section 3), so that agents cite labels and code turns each one back into its exact words (AD-5). |
| Input | The matter. *Give out:* the kind (D, M, P, J, S, X, W or C) and the source *(strict)*: the page, the entry, the library's own identifier with the library's version, the admitted document's part, the dispute's name, the web result, or the calculation, which is saved with its label ([data.md](data.md), section 5.1). For P and J, the passage's words. *Resolve:* the label. *Shown:* the turn, the step and the labels put before an agent. |
| Task | *Give out:* if this source already has a label in this matter, returns it; otherwise gives the next number in the order of first use. For a judgment, the judgment takes its number when it is first used, and the point is the paragraph as the judgment numbers it. A dispute gets its label when the lead first names it, in a question for research or in its hand-in; it is then *proposed*, until a saved reply adds it (section 3). *Resolve:* returns where the label points and its exact words. *Shown:* records it. |
| Output | *Give out:* the label, for example J4.17 for paragraph 17 of the fourth judgment used in the matter. *Resolve:* the kind, where it points, the words and the version. *Shown:* done. |
| Failures | Those in 2.1. `handover.refused`, naming the label, for a label never given out in this matter. |

**H26. Save the reply**

| | |
|---|---|
| Used by | The engine |
| Purpose | Save NM's reply, and what it changes, at the end of a turn. Only after this is the reply shown (02 section 6, step 8). |
| Input | The turn, and the worker's hold on it *(strict; H48)*. The words *(free)*. The form, as the lead gives it *(strict: read-back, short answer, full advice, chronology or draft; FR-26)*. Each draft, apart from the words: its name and its text *(free)*, and the template it was made in and the earlier draft it revises, if any *(strict)*. The fingerprints of the approved versions used, the models and the library's version *(strict; FR-33)*. Whether Terra reviewed it *(strict)*, and each fault Terra found with the lead's answer: corrected, withheld or kept, and why. Code's notes, as H24 gives them: each one's kind *(strict)*, its words and the sentence it stands beside. What code checked, as counts *(strict)*. The disputes it changes *(strict list: add, by its X label; remove; rename, with a name)*. For each dispute it discusses, the sentence that says where it now stands *(the X label strict; the sentence free)*, and the C labels of the last days that now hold for it, or *none* *(strict; DR-018)*. The same for the matter as a whole. The folder items it used *(strict; FR-69)*. The papers to work from, once the advocate has chosen them *(strict; FR-06)*. The matter's name, with the first reply *(free)*. The request number. |
| Task | 1. Checks that each standing sentence appears word for word in the reply (AD-16), that each dispute exists or is being added, that a draft named as revised is in this matter, that each last day named is a date code worked out in this matter, that the turn is still running, and that this worker still holds it. If the advocate has pressed Stop, the reply is not shown: the hand-in is already saved as a step, and Continue saves it as the reply at once. 2. In one transaction: adds the entry with the next M number; saves the new versions of the disputes; marks the turn done; and, if any inbox entry was never read, queues a new turn for it at once. |
| Output | The entry and its M number; and a new turn, if one was queued. |

*Why the unread inbox is checked here as well:* the engine reads the inbox just before saving ([part-07-engine.md](part-07-engine.md),
section 2.4), but a message can arrive in the moment the reply is saved. Without this check, it would sit
in a finished turn's inbox, unread (FR-21).

**H27. Ask the advocate**

| | |
|---|---|
| Used by | The engine; authority sources, for the warning of H22 |
| Purpose | Put a question to the advocate at once, while the lead carries on with work that does not depend on the answer (FR-19, AD-13). |
| Input | The turn, the step's stable name, and the worker's hold *(strict)*; the question *(free)*; what NM would assume, if it says *(free; optional)*, which the page offers to agree to; whether it asks which papers to work from *(strict; FR-06)*, so that the page lists them to choose; the request number. |
| Task | Adds the question as an entry. The page shows it at once. Asked again for the same step, however much later, it gives the entry already saved. The answer arrives through the inbox (H16), naming the question. |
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
| Used by | The turn runner, on each job's schedule; the restore steps, before NM starts ([data.md](data.md), section 8) |
| Purpose | NM's own work on the store: the daily backup, deleting, archiving and clearing ([data.md](data.md), sections 7 and 8). |
| Input | The job *(strict: backup, delete, archive or clear)*; or *after a restore*, with the list of deletions *(strict)*. |
| Task | Each job finds its work in the store each time it runs, so running it twice, or again after it was cut off, is safe. The backup sends its package through the gateway (H31), and the list of deletions with it, even when the list is empty. The deletion job sends the list first and then removes; if the list cannot go, it removes all the same and the list is tried again (DR-018; [data.md](data.md), sections 7 and 8). *After a restore:* puts the list's lines back into the store, and marks each matter and folder item on it deleted. |
| Output | What was done: matters deleted or archived, files cleared, the backup's size and fingerprint. |
| Failures | `store.backup_failed`, `store.delete_failed`, `store.archive_failed`, `store.clear_failed`; each is tried again within a bound, and the owner is emailed. |
| Bound | The backup within an hour; the others within minutes. Both are assumptions, to be measured. |

**H42. The advocate's own folder**

| | |
|---|---|
| Used by | Front door |
| Purpose | Let the advocate keep their own items: templates, standing instructions and anything else they want NM to use in all their matters (FR-69). |
| Input | The account. What is wanted *(strict: list, add, change, remove, add a file, remove a file)*. The item's name, when to use it, and its contents *(free)*. A file, with its name. The request number. |
| Task | A change saves a new version and keeps the earlier ones ([data.md](data.md), section 5.4). A removed item's number joins the list of deletions, in the same transaction (DR-018). A file is written and checked as a paper is: the paper reader checks it for malware and reads it (H14, H45). |
| Output | The item and its version. |
| Failures | For *add*, *change* and *add a file*, the front door first refuses with `access.terms_changed` while a new version of one of the three texts waits for the user's yes, because NM reads these with the AI model provider ([part-02-front-door.md](part-02-front-door.md), section 3.9; DR-019). *List*, *remove* and *remove a file* stay open. |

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
| Input | The matter, and the turn where there is one (a download has none). What is wanted *(strict)*: the conversation; the list of papers; the pages of some or all papers; the disputes, proposed ones marked so; the research ledger; one entry; one file, which may be a paper's, a folder item's, or an export's, found by its identifier or by what it was made from. |
| Task | Returns what was asked, with each source's label. *The list of papers:* each one's name, D number, kind, number of pages, size and state, and for one that is waiting, not read, or read in part, why and which pages. A paper's pages are returned only once its malware check has passed and it has been read (FR-60). |
| Output | As asked. |
| Side effects | None. It is a read. |

**H45. Save a reading**

| | |
|---|---|
| Used by | Paper reader |
| Purpose | Save the malware check and the reading of a paper, or of a file in the advocate's own folder (FR-02, FR-03, FR-38, FR-60). |
| Input | The paper or file *(strict)*, and the worker's hold on it *(strict; H48)*. Then one or more of: the malware check's outcome *(strict)*; a page: its number, its text *(free)*, how it was read *(strict)*, its language, its translation *(free)*, how much hidden text was left out *(a count)*, or why it could not be read *(strict)*, with its version stamps and what its model calls cost; the state of the reading, and why *(strict)*. A progress line *(free)*. The request number. |
| Task | Saves what it is given in one transaction. **Each page is saved as it is read,** and so is its translation, so a reading cut off halfway loses at most the page under way. A page already saved is not read again (FR-32). The store refuses pages for a paper whose malware check has not passed. |
| Output | Saved. |

**H46. Save authority records**

| | |
|---|---|
| Used by | Authority sources |
| Purpose | Keep with the matter the documents admitted under FR-56, and the web searches made at the advocate's request (FR-68). |
| Input | What it is *(strict)*: an admitted document ([data.md](data.md), section 5.1), a web search with its results, the text of a result that was opened, or the file, when the result is one. Its fields as data.md gives them. The request number. |
| Task | Saves it. A web search must name a message of the advocate's from the same turn (AD-6). Authority sources checks this before searching, and the store checks it again here. A file is kept as a paper's is, and joins the papers to be read (H48). |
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
| Purpose | Hold the record of every turn, and of every paper to be read, so that none is lost and two workers never take the same one (AD-7, AD-20). |
| Input | What is wanted *(strict)*: the turns waiting, in order; *claim* a turn, naming the worker; *renew* the worker's hold; *set* a turn's state (running, paused with its code, stopped, done, or back to waiting in its place); *stop*; *continue*; the turns whose hold has run out. And for the papers of matters, the files opened from the web and the files of folders: those *to be read*, in order; *claim* and *renew*, as for a turn; *wait*, with why and when to try again. The request number, for a write. |
| Task | *Claim* succeeds for only one worker: the second gets "already taken". **Each claim has a number of its own, the hold.** A worker shows it whenever it renews, asks to go on (H49), asks the advocate (H27) or saves a reply (H26) or a reading (H45). If the turn or paper has been claimed again since, the older hold is refused. Which turn to claim is the turn runner's rule (fair shares, AD-20). The store only makes the claim safe. |
| Output | As asked. |

## 3. Stages and rules

**A matter.**
- *Current* becomes *archived* after a year with no message (FR-59). A new message makes it *current* again.
- *Current* or *archived* becomes *deleted* when the advocate deletes it, or closes their account.
- A *deleted* matter is gone once the deletion job has run.

**A paper.**
- Its malware check goes from *waiting* to *passed*, *malware found*, or *could not be checked*. A paper that could not be
  checked goes back to *waiting* when the checker is back (FR-60).
- Its reading goes from *unread* to one of:
  - *read*;
  - *read in part*, when some pages could not be read: each of those says why;
  - *not read*, with why, such as a file locked with a password;
  - *waiting*, with why and when to try again: the checker is down, the AI service is busy, or the account may not spend just now. It
    goes back to *unread* when that time comes, or with Continue ([part-06-turn-runner.md](part-06-turn-runner.md), section 4).

**A turn.** Its states are the turn runner's, and are set out in its file. The store holds them.

**A dispute** is *proposed* when the lead first names it, and gets its label then, because a question for research must name its dispute.
It becomes *current* when a saved reply adds it, and *removed* when one removes it. The board shows only current ones, so no dispute is
shown before the reply that sets it out has been checked and reviewed (FR-25). One that no reply ever adds stays proposed, with its
research, and the lead sees it marked so.

**What the page follows.** Every change the page shows takes the matter's own next number, in the same transaction as the change: an
entry, a progress line, a paper's state, the state of the turn. The page asks for what came after the last number it has (H5, H7).
*Why not the events' numbers:* events are in another file, are written after the work they record, and can be delayed when that file
cannot be written ([data.md](data.md), section 3). A page that followed them could miss a reply that was already saved.

**An item in the advocate's own folder.** Each change makes a new version. Removing the item removes all its versions.

## 4. Failures

| Code | When | What happens |
|---|---|---|
| `store.busy` | A write waited past its bound | Tried again by the caller |
| `store.write_failed` | The disk is full, or the file is damaged | The turn pauses; the owner is emailed |
| `access.not_yours` | A call named a matter or item the account does not own | Answered as "not found"; the owner is emailed at once if it belongs to another account, and otherwise if it repeats |
| `store.file_damaged` | A file or locked field failed its check | Not read; the owner is emailed |
| `store.key_missing`, `store.file_missing`, `store.version_unknown` | At start | The store is not opened, and nothing is changed. Everyone who comes is told that NM is unavailable ([part-02-front-door.md](part-02-front-door.md), section 3.8); the owner is emailed |
| `store.backup_failed`, `store.delete_failed`, `store.archive_failed`, `store.clear_failed` | A job failed | Tried again; the owner is emailed |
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
- **Last days.** The board shows those the latest reply about each dispute named, and no others. A date that code did not work out in this matter is
  refused. A dispute that is removed takes its last days off the board.
- **The list of deletions.** Deleting a matter, removing a folder item and closing an account each put a number on it, in the same transaction. With
  the storage unreachable, the deletion still finishes, the owner is emailed, and the list goes out when the storage answers.
- **Labels.** The same source always gets the same label; numbers follow the order of first use; a label resolves to the
  same words after the library changes.
- **Claims.** Two workers claiming the same turn at the same moment: exactly one succeeds. A worker paused past its hold, while another
  claims the turn, can then save no reply, ask no question and start no step.
- **Files in pieces.** A file sent with a break after any piece arrives whole, with no piece doubled. A *send* that names a file with a
  piece missing is refused, and saves nothing.
- **Disputes named early.** A dispute named in a question for research has its label before the question is saved, and is not on the
  board until a reply adds it.
- **Long after.** A question asked by a step is found again by that step a month later, and is not asked twice.
- **Deleted while in use.** A save for a matter just deleted is refused as *deleted*, with no email. A read of it by its user says *not
  found*, with no email. A read of another account's matter emails the owner.
- **Page by page.** A reading killed after any page goes on from the next.
- **The owner sees only feedback.** H13 returns the marked reply and the note, nothing else, and refuses every account but
  the owner's.
- **Pages only after the malware check.** H45 refuses pages for a paper that has not passed, and H44 never returns them.
- **Each failure in section 4,** forced on purpose, gives its code and reaches whoever [shared.md](shared.md) says is told.

## 8. Reuse

Inspected in [reuse.md](reuse.md), section 3.5. Taken (DR-019): how a new database file is put in place whole. The archive's locking and its small
database stores are guides only. The sealed conversation (`core_engine/conversation.py`) and the file stores are not taken.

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
| FR-06, FR-20 | H27, H3 (the question answered; the papers chosen) |
| FR-56, FR-68, AD-6 | H46 |
| FR-62, FR-63 | H38 |
| DR-018 | H7, H26, H38, H42 |
| DR-019 | H42 |
| FR-65, AD-20 | H3, H48 |
| FR-69 | H42, H43 |
