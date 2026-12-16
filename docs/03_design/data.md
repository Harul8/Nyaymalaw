# 03 Design: the data

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026, as version 1.0 ([DR-024](../decisions/DR-024-design-accepted.md)); its words are draft 0.26's. DD-1 to DD-3 and DQ-2 accepted ([DR-009](../decisions/DR-009-data-decisions.md)); DQ-3 accepted as FR-69 ([DR-010](../decisions/DR-010-advocates-own-folder.md)); the calculation record accepted with DQ-5 ([DR-011](../decisions/DR-011-engine-decisions.md)); registration, plans and payments with DQ-7 to DQ-9 ([DR-012](../decisions/DR-012-joining-plans-and-payment.md)), payments in version 2 ([DR-013](../decisions/DR-013-payment-in-version-2.md)); the session's device name with DQ-10 ([DR-014](../decisions/DR-014-archive-carry-overs.md)); passwords, codes, known devices, the balance and the mark of a trial with DQ-11 to DQ-13 ([DR-015](../decisions/DR-015-sign-in-codes-and-allowance.md)); the list of deletions, and the last days that hold, with DQ-22 and DQ-23 ([DR-018](../decisions/DR-018-late-papers-restores-last-days.md)); the three texts accepted, and the working folder ([DR-019](../decisions/DR-019-reuse-connections-and-agreeing.md), [DR-020](../decisions/DR-020-defender-on-nms-computer.md)); Windows' crash reports ([DR-021](../decisions/DR-021-what-windows-may-send.md)); the owner's account carried in ([DR-031](../decisions/DR-031-email-and-password-first.md), version 1.5, section 13); codes by email in version 2 ([DR-032](../decisions/DR-032-codes-in-version-2.md), version 1.6, sections 5.2, 7 and 8) |
| Date | 16 December 2026 |
| Part of | [03 Design](README.md) |
| Built on | 02 section 8 (what is kept, where, and for how long), section 7 (saving work), AD-7, AD-8, AD-10, AD-12, AD-19 |

*Why this file exists: every part saves or reads something. If two parts understand a record differently, the fault shows up
far from its cause. So every record NM keeps is set out here once: what it holds, which part writes it, which parts read it,
how it is locked and how long it is kept.*

## 1. What this file proposes

Most of this file follows from 02. These points are new:

| # | Point | Section | Status |
|---|---|---|---|
| DD-1 | The store is kept in SQLite, in three database files and one folder of files | 2 | Accepted (DR-009) |
| DD-2 | NM locks matter content itself, with a store key; backups are locked again with a backup key whose unlocking half never stays on the computer | 4 | Accepted (DR-009) |
| DD-3 | The outgoing-data log records each web search by its number; the words of the query stay with the matter, locked | 6 | Accepted (DR-009) |
| DQ-2 | The owner suspends; only the user closes their own account, and closing deletes its matters | 7 | Accepted (DR-009) |
| DQ-3 | The advocate's own folder: templates for drafts and standing instructions, used in all their matters | 5.4 | Accepted: FR-69, a Should (DR-010) |

## 2. Where data lives

**The store engine (DD-1, accepted).** The store is kept in SQLite.
- *What it is:* a database that lives in one ordinary file on the computer. No separate database server has to be installed,
  started or looked after. It is among the most widely used and most tested databases there is.
- *Why it fits:*
  - NM runs on one computer (AD-19), and a very small team looks after it (D-3).
  - It saves each change whole or not at all, and several programs can read and write the same file safely (section 3).
  - It copies itself consistently while NM is running, which the daily backup needs (section 8).
- *What it cannot do:* several machines cannot write to one SQLite file. That matters only at the last of AD-20's three
  steps, running more workers. Every read and write already goes through its owning part (section 6), so at that step only
  those parts change, to a database server.
- *Options considered:*
  - a database server, such as PostgreSQL: more than one machine needs, and one more program to run, update and back up;
  - plain files: lines added at the same moment by several programs to one text file have been seen to go missing on this
    computer (measured on 10 November 2026).

**Three database files and one folder.** Records are grouped by how they are kept and how they are locked:

| File | What it holds | Locked | Kept |
|---|---|---|---|
| Matters | Everything that belongs to a matter: the conversation, papers, labels, disputes, the research ledger, turns, saved steps, progress, exports, feedback (section 5.1); and the advocate's own folder (section 5.4, FR-69) | Matter content, yes (section 4) | With the matter, until the advocate deletes it or closes their account (FR-51, FR-57) |
| Accounts | Accounts, signed-in sessions, plans, payments, and the versions of model instructions the owner approved (section 5.2) | Email addresses, yes | Until the user closes the account (FR-57); payments permanently (FR-75); approved versions always |
| Records | The event log, the outgoing-data log, alerts sent, and each account's monthly totals (section 5.3) | No: it holds no matter content | One year (FR-61); monthly totals stay with the account (FR-57) |
| The files folder | The papers as sent, and the exported Word and PDF files, one folder per matter; and one folder per account for the advocate's own files (FR-69) | Yes, every file | With the matter, or with the account |

*Why three files and not one:*
- **Privacy that can be tested.** Only the matter store's code opens the matters file (section 6). The owner's console works
  from the accounts and records files. A test can show that nothing else ever opens the matters file, which keeps FR-64 true
  by construction, not by care.
- **Different lives.** A matter lasts until the advocate deletes it, a record for one year, an approved version for ever.
  Each file's clearing job then works on one file.
- **A fault stays small.** A damaged records file cannot touch a matter.

**Where on the computer.**
- The data folder sits outside any folder that OneDrive or a similar service keeps in step. Such a service copies files while
  they are being written, and can hold them open.
- It also sits outside the user's AppData folder. On 3 December 2026, a copy placed there was visible only inside the Claude
  app, and the pilot went down.
- The health check (AD-10) confirms the folder's place and its free space.
- **The working folder** is the one place where a file may lie unlocked (DR-019): the malware checker's own copy while it looks, and the converter's files while it works. Each is named with a random number, never with the paper's own name (DR-020). It is not part of the store
  or of any backup. It is emptied after each use, and each time NM starts, so that a crash leaves nothing in it. A test looks for a made-up phrase on the disk
  after a paper has been read and a PDF made.
- **Windows' crash reports carry nothing of NM's (FR-35, DR-021).** NM holds papers unlocked in memory while it works on them, and a report of a crash can include what was in memory. Two things prevent it:
  - Before any real matter is worked on, the owner sets Windows to send only *required* diagnostic data: *Settings*, *Privacy & security*, *Diagnostics & feedback*. With that, Microsoft says, the
    contents of a crash are not collected ([Microsoft](https://support.microsoft.com/en-us/windows/diagnostics-feedback-and-privacy-in-windows-28808a2b-a31b-dd73-dcd3-4559a5199319), read
    16 December 2026). On that day this computer was also sending the *optional* data, which can include them.
  - NM's installation asks Windows to leave each of NM's programs out of its crash reports
    ([Microsoft](https://learn.microsoft.com/en-us/windows/win32/api/werapi/nf-werapi-weraddexcludedapplication), read 16 December 2026). A test makes a program crash while it
    holds a made-up phrase, then looks for that phrase on the disk and among Windows' reports.
- The library copy (02 section 9) stays where it is, read-only, and is not part of the store.

## 3. Writing safely when both programs write

The owner asked how both programs' entries reach the one log without loss. These rules answer that for every record, not only
the log.

1. **Every change is a transaction.** A *transaction* is a group of changes the database saves whole or not at all. A crash
   halfway leaves the record as it was before, never half-written.
2. **Writers take turns.** SQLite runs in its write-ahead mode: any number of readers at once, and one writer at a time.
   - A writer that finds another writing waits its turn, up to a bound (section 12).
   - Readers never wait for writers.
   - Past the bound, the write fails with `store.busy`. That is treated as a temporary failure: the step is tried again.
3. **"Saved" means on the disk.** A transaction counts as done only when the disk holds it, so a power cut straight after
   cannot undo it. Until then, NM tells no one that anything was saved (FR-24).
4. **No model call and no network call inside a transaction.** Writes are short, so no one waits behind a slow provider.
5. **No program adds lines to a text file that another program also writes.** That is how lines went missing before.
6. **When the records file cannot be written** (the disk is full, or the file is damaged):
   - each program writes its events to an emergency file of its own, which no other program writes;
   - the owner is emailed with the code `records.unwritable`;
   - once the records file can be written again, the emergency entries are moved into it and the emergency file is
     emptied.

   An event is therefore never lost because the log could not take it (AD-10, point 5).
7. **A file is written whole before its record.** A paper is written in full under a new name, its fingerprint is taken, and
   only then is its record saved. Only after that is the page told the paper was received (FR-24). It arrives in pieces (H3), and counts
   as whole when its fingerprint is the one the page gave.
   - A crash before the record leaves a file with no record. The clearing job removes it (section 7).
   - A file is never changed once written, so it is never renamed a second time.
8. **Across files, the matters file is the truth.** A step saves its work in the matters file first, and then writes its
   event in the records file.
   - If a crash comes between the two, the step has a start with no end. The watchdog finds it (AD-10, point 2) and records
     `step.ended_without_record`.
   - The turn resumes from the saved work, so nothing is done twice (FR-32).

9. **A database file that is missing is never made again by itself.** This kind of database, left to itself, answers a missing file with a new,
   empty one. Every matter would then seem to be gone, and the next backup would be a backup of nothing.
   - Only the installation and a restore make a database file. It is made complete beside its place, then put there in one step.
   - At every other time NM opens a file only if it is there. If it is not, nothing is opened, NM says that it is unavailable, and the owner is
     emailed (`store.file_missing`).

**How it is shown to work** (section 11): both programs write ten thousand events and saved steps at the same moment, and
every one must arrive whole. The programs are then killed at random points mid-write, and the store must open with every
entry either whole or absent.

## 4. Locking (DD-2, accepted)

*Locked* means stored encrypted: unreadable without the right key (02 glossary).

**What is locked, and what is plain.**
- **Locked:** every field that holds matter content or a person's details. That covers:
  - the words of messages and replies;
  - page text, readings and translations;
  - passages copied into the matter, dispute names and standing sentences;
  - questions, reasons and notes;
  - web queries and pages;
  - original file names;
  - every file in the files folder;
  - email addresses.
- **Plain:** identifiers, times, statuses, codes, numbers and labels. Code must find, sort and count by these without
  unlocking anything. None of them carries matter content (shared.md, section 2).
- Each locked field and file carries its own check, so a field that was damaged or tampered with is found when it is read,
  not misread (`store.file_damaged`).

**Locked by NM itself, not by the disk.** Windows can lock a whole disk, but not on every edition. This computer runs Windows
11 Home. Locking by NM works the same on any computer NM is restored to.

**The keys.**
- **The store key** locks matter content.
  - On the computer, it is kept protected by Windows for the account NM runs under.
  - A second copy is kept in the owner's password manager, so that NM can be restored on another machine (FR-62).
- **The backup key** locks each daily backup as a whole (section 8). It comes in two halves:
  - the half that locks is kept on the computer;
  - the half that unlocks is kept only in the owner's password manager.

  Someone who gets into the computer therefore still cannot open the backups held in cloud storage. That matters because a
  deleted matter stays in those backups for up to 30 days (FR-51).

**What locking protects against, and what it does not.**
- It protects against a copy of the store, the files folder or a backup being read elsewhere: a stolen disk, a leaked backup,
  or a file sent by mistake.
- It does not protect against someone using the owner's computer while signed in to the account NM runs under, because NM
  itself must be able to read the matters. That is guarded by the computer's own sign-in.

## 5. The records

Each record below names the part that writes it and the parts that read it. Fields marked *(locked)* are locked as in
section 4. Every record also carries the version stamps of [shared.md](shared.md), section 4.

### 5.1 The matters file (part 5, the matter store)

| Record | What it holds | Written by | Read by | Rules |
|---|---|---|---|---|
| Matter | Its identifier; the account it belongs to; its title *(locked)*, once NM has given it one; when it began; when the last message came; when the advocate last opened it; the number of its last change, which the page follows ([part-05-matter-store.md](part-05-matter-store.md), section 3); current, archived or deleted; the papers to work from, once the advocate has chosen them because the matter is too large to read whole (FR-06; [part-07-engine.md](part-07-engine.md), section 2.2) | Matter store | Front door (the list, FR-50); turn runner; NM's own jobs | Every read names the account, and a matter is shown only to that account (FR-34). Deleted means gone from every list at once (section 7). |
| Conversation entry | Its M number; whose it is (the advocate's message, NM's reply, or NM's question); the words *(locked)*; when; the turn; the papers sent with it; for a message, the question it answers, if it names one; for a question, the step that asked it. For NM's reply also: its form as the lead gives it (FR-26); each draft it holds, apart from its words, with the draft's name and text *(locked)*, the template it was made in, if any (FR-45), and the earlier draft it revises, if any (FR-48); the fingerprints of the instructions, the models used and the library's version (FR-33); what code checked, as counts; code's notes, each with its kind and the sentence it stands beside *(locked)*; the last days that hold for the matter as a whole, by C label (DR-018); whether Terra reviewed it; what was withheld, if anything; each of Terra's faults with the lead's answer (corrected, withheld or kept, and why), and the concern shown beside a point kept (DR-011) | Front door (messages); the engine, through H26 and H27 (replies and questions) | The lead; the reviewer; the page; export | Only ever added to (FR-31, AD-12). The database itself refuses any change to a saved entry. Only the deletion of the whole matter removes entries. |
| Paper | Its D number; the entry it came with; its original file name *(locked)*; its kind (text PDF, scan, photograph, voice note); its size and fingerprint; the malware check (waiting, passed, malware found, could not be checked) and when; its reading (unread, read, read in part, waiting, or not read) with why, how often it was tried, when it is next, and when its reading ended; which worker is reading it, and its hold | Front door, on arrival; paper reader | The lead; the paper reader; export, for a template | The file itself is in the files folder, under the paper's identifier, never under the name it was sent with, because a file name can carry a person's name. A paper the advocate gives as a template for drafts (FR-45) is a paper like any other. The draft that uses it names it. |
| Page | The paper and the page number; the text as read *(locked)*; how it was read (from its own text, read by the model, or heard by the speech model); the original language; the English translation where there is one *(locked)*; how much hidden text was left out (FR-03), as a count, never the text; what its model calls cost; or why it could not be read | Paper reader | The lead; code's checks (labels and quotations) | The original reading is kept beside its translation (FR-38). For a voice note, its parts by time stand in for pages, and each part keeps its start and end times (FR-02). |
| Label | The label (shared.md, section 3) and what it points to: a page, an entry, a library provision or judgment paragraph with the library's version, a part of an admitted document, a dispute, a web result, or a calculation (DR-011). For a library passage, the passage's words are copied in *(locked)* | Matter store, when authority sources, code's checks, the engine or the matter store give a label out (H23) | Code's checks; the lead; the reviewer | A label resolves to the same words for the life of the matter, even after the library changes, because the words were copied when the label was given. |
| Calculation | Its C label; the turn; what it is for *(locked)*; what was asked (the starting date with its source, the period with its provision and whether the starting day counts, or the figures with their labels and the working); the result; the working in words *(locked)* | Matter store, when code's checks ask for its label (H50, H23) | The lead; code's checks; the page | Never changes once saved |
| Label shown | The label; the turn; the step that showed it to an agent | Matter store, whenever a label is put in front of an agent | Code's checks | This is how code knows that an agent was given a label before citing it (FR-11). |
| Admitted document | Its S number; where it came from (a paper, or a web result the advocate admitted); what it is (a judgment, an Act, rules, a notification, an order); how it qualifies (a copy from the issuing body's own website, the body's seal or signature, or the advocate's word after NM's warning); the entries holding the warning and the advocate's word | Authority sources (H22) | The lead; search agents; code's checks; the reviewer | It is relied on only as FR-56 allows. Its parts get S labels like any other source. |
| Web search | Its number; the turn; the advocate's own message that asked for it (FR-68); the query *(locked)*; the search service; when. Each result: its W number, address, title and summary *(locked)*, and, if it was opened, the page's text *(locked)*, or the file, with its malware check and its pages as for a paper | Authority sources (H21); paper reader, for a file | The lead; the page; code's checks | A search with no message of the advocate's in the same turn is refused before anything is sent (AD-6). The outgoing-data log refers to the search by its number (DD-3). |
| Dispute | Its X number; its name *(locked)*; where it now stands *(locked)*, with the reply that said so, and the last days that now hold for it, by C label (DR-018); whether it is proposed, current or removed | Matter store: its label and name when the lead first names it (H23), the rest from the reply the lead saves (H26, AD-16) | The lead; the board; code's checks, to decide on review (FR-25) | Each change is a new version, kept, and earlier versions are never changed. The board shows the latest. A dispute added, removed or redefined is what sends a reply to review (AD-3). |
| Research question | The order's identifier; the turn; the dispute's X label; the question *(locked)*; its outcome status (02 section 5), with its date and the version of the library it was asked of; the reason in plain words *(locked)*; the labels relied on, each with why it matters *(locked)*; what was not found, not read or dropped | The engine's code, after it validates the hand-back (AD-9), with the step's saving (H28) | The lead; the reviewer | The research ledger is these records, grouped by dispute. Code writes them, never a model. |
| Turn | Its identifier; the matter and the account; the entry that started it; its state (waiting, running, paused, stopped, done); the code of its last pause; when it was queued, started and ended; which worker holds it, until when, and the hold's number (H48); when Stop was pressed; since the last Continue, its model calls, cost, running time and the lead's rounds, for the safety stops; and its total cost | Front door (queued, H4; Stop and Continue, H6); turn runner | Turn runner; front door (progress, and that a turn is waiting) | A matter has at most one open turn: waiting, running, paused or stopped (AD-13; [part-06-turn-runner.md](part-06-turn-runner.md), H4). The counts for the safety stops are added to in the same transaction as each saved step (H28). Waiting turns are records, not memory, so a restart loses none (AD-7). A worker's hold on a turn runs out if it is not renewed, so a turn held by a worker that died is found and resumed. |
| Inbox read | The entry; the turn; the step at which the lead read it | Engine (H16) | The lead | An entry never changes, so whether the lead has read it is recorded here, beside it (AD-13). |
| Saved step | The turn; the step's stable name (shared.md, section 2); the attempt number; started, done or failed with its code; what the step produced *(locked)*; for a call to a model, its own working, which the provider locked so that only its models can read it, kept for the turn's next rounds *(locked again by NM)*; tokens, cost and times | The engine and the turn runner (H28) | Turn runner, to resume | Saved at every model call (AD-8). The lead's orders are saved before any agent starts. A step saved as done is never run again (FR-32). A call that finishes after Stop is still saved (02 section 6). |
| Progress line | The turn; its number among the matter's changes; the identifier of the event it goes with; the words the advocate sees *(locked)* | Engine; turn runner; paper reader | The page (H5) | Kept with the matter, with its event's identifier, so the owner can follow a turn without seeing its words (AD-10, point 10). |
| Export | The entry; the reply itself, or which of its drafts; Word or PDF; the template used, if any, with its version; the version of export that made it; the file; when it was made | Export | The page (download) | The file is kept in the files folder with the matter. The same request gives the same file again ([part-04-export.md](part-04-export.md), section 3.8). |
| Request | The caller's request number; the card; the answer given; when | Matter store, on every write | Matter store | Kept a day, so that a repeated request gets the first answer and changes nothing ([part-05-matter-store.md](part-05-matter-store.md), section 2.1) |
| Feedback | The entry it is about, and which of its drafts, if it is a draft; wrong or helpful; the note *(locked)*; when | Front door (H8) | The owner's console (H13) | The owner sees the reply that was marked and the note, nothing else of the matter (FR-64). The advocate is shown exactly that before they send it. It is deleted with the matter (FR-54). |
| Deletion | The number of a matter, of an item of the advocate's own folder, or of an account; which of the three it is; when it was deleted | Matter store, in the same transaction as the deletion (H7, H42) | The backup and deletion jobs; restoring | The list that goes to the backup storage is made from these (section 8). A number only: no name, and nothing of what was deleted (DR-018). |

### 5.2 The accounts file

| Record | What it holds | Written by | Read by | Rules |
|---|---|---|---|---|
| Account | Its identifier; each way the user signs in: Google or Microsoft, with a keyed fingerprint of the provider's account number, or a password, as its one-way result with the settings it was made with, never the password (FR-34, DR-015); the email address *(locked)* and a keyed fingerprint of it; the statement made at sign-up (FR-53) and when; the name and any other details given at registration or on the profile *(locked)*, and each version of the terms of use, the privacy notice and the notice on sharing with the AI model provider that was accepted, with when, a later one being a new line (FR-70, DR-019); whether the email address was confirmed by the provider or, from version 2, by a code, and when (DR-015, DR-032); when it was made, and when it last signed in; the plan; each amount of allowance given or taken back, when, and the owner's note *(locked)* (FR-72); the balance, what it was when it was last added to, and what is set aside for calls under way (FR-73, DR-015); whether this is the owner's account; registering, active, suspended, closing or closed, with each change, who made it, when, and the owner's note *(locked)* | Front door (sign-up, H1; closing, H41); owner's console, through the front door (suspending, H11); gateway (the balance, before and after each model call, H29) | Front door; owner's console; code's checks (whether to add FR-58's notice) | An account is found at sign-in by the keyed fingerprint, so the email is never searched in the clear. A change of state is a new line, and earlier lines are kept. |
| Signed-in session | A fingerprint of the session's secret, never the secret; the account; the browser and system it was signed in from, as the browser names them, so the profile can show it (DR-014); when it began, when it was last used and when it ends | Front door | Front door | A suspended or closed account's sessions end at once. |
| One-time code (DR-015; version 2, DR-032) | What it is for (joining, a new device, a new password, another way in); a keyed fingerprint of the email address, one of the code, and one of the network address it was asked from; when it was sent and when it runs out; how many times it was tried; whether it was used | Front door | Front door | Never the code itself. |
| Known device (DR-015; version 2, DR-032) | The account; a fingerprint of the device's secret; when it was last used | Front door | Front door | All of an account's known devices are forgotten when its password is replaced. |
| Wrong try (DR-015) | When; a keyed fingerprint of the address tried, and one of the network address it came from; whether it was a known device | Front door | Front door | Never the password tried, nor either address in the clear. |
| Trial given (FR-72, DR-015) | A keyed fingerprint of the email address; when the trial was given | Front door, at registration | Front door, at registration | Holds no account and no name, so it can outlast the account (section 7). |
| Plan | Its name; its allowance, for each month of a plan, or once for the trial; its last month; the month it was last given for (DR-016); the account it was given to, or none for the trial (FR-72); when the owner set or changed it. In version 2 also its price and the tax on it, and whether anyone may choose it (DR-013) | Owner's console, through the front door | Front door; the page; the public pages, for what the trial gives (FR-71) | In version 2, a change applies to the next period, never to one already paid for |
| New accounts a day (DR-016) | The number; when the owner set it, and the note | Owner's console, through the front door (H11) | Front door, when someone joins | Each change is a new line. The latest counts. |
| Payment *(version 2, DR-013)* | Its number; the account; the plan and the period it pays for; the amount and its tax details; the payment service's own reference; the receipt and any tax invoice; when *(the user's details locked)* | Front door, only on a notice from the payment service checked as genuine (FR-74) | The user, their own, on the profile; the owner, all of them, with download for the accounts (FR-75) | Only ever added to. Kept permanently, even after the account is closed (FR-75). No matter content. |
| Approved version | Which job it serves (the lead, a search agent, the reviewer, the other-side tool, reading, translating); the model; how hard it reasons; the instructions; one fingerprint of all of these together; when the owner approved it, and when it was withdrawn, each with the owner's note | Gateway, when the owner approves in the console (H12) | Gateway, which refuses any call whose fingerprint is not approved (FR-36) | Never removed. The model, how hard it reasons and the instructions are approved together. Changing any one of them is a new version, so a reply's fingerprint says exactly what produced it (FR-33). |

### 5.3 The records file (part 12, records)

| Record | What it holds | Written by | Read by | Rules |
|---|---|---|---|---|
| Event | The time; the turn or job; the step's stable name; the part and the agent; the model and the instructions' fingerprint; start or end; for a start, the step's bound, so the watchdog knows when it is overdue; the outcome (done, paused, refused, stopped, failed) and its code; tokens, cost and duration; the account and the matter as numbers only; labels where useful | Every part (H34), through records' shared code, in either program | Owner's console (H10); the watchdog; the alert sender; the daily summary | It holds no words from the matter (Q-2). For a failure it keeps the kind of error and the place in the code where it happened, never the error's message, because a message can quote the data that caused it. |
| Outgoing-data entry | The time; the turn or job and the step; the processor; what kind of material went (matter text, page images, a recording, a search query, a backup, an alert, a sign-in); its size; which papers, pages or search it was, by identifier and label; the instructions' fingerprint; the provider's own request number; the outcome | Gateway (H35), in either program | Owner's console | It shows what went where, never the material itself (FR-35). A web search appears by its number (DD-3). |
| Alert | The code; the event it came from; when it was sent; whether the mail went or failed, and each retry | Records | Owner's console; the daily summary | It carries a code and a time, never matter content and no link (AD-10, point 7). |
| Monthly totals | The account; the month; turns, model calls, tokens and cost | Records, by a daily job that adds up the day's events | Owner's console (FR-57) | Kept while the account lasts, after the events themselves expire. Each day is added once, and is marked as added, so a job that runs twice adds nothing twice. |

Health checks need no record of their own: each check writes an event (AD-10, point 8).

### 5.4 The advocate's own folder (FR-69)

*Why (FR-69, DR-010): the owner asked for a place, apart from any matter, where an advocate keeps what they want NM to use in all their
matters: templates for drafts, and standing instructions on how they want the work done, like the skills feature of Claude.
The owner asked for it to stay flexible, so that other kinds of material can be kept there later.*

**How it stays flexible.** The folder has one kind of entry, an *item*, and no fixed list of what an item may be. Each item
has:
- a name;
- when to use it, in the advocate's own words;
- its contents, in the advocate's own words;
- any files it needs, such as a Word template.

A template, a standing instruction, a set of standard clauses or a checklist is each just an item. A new kind of material
needs no change to the store. Nothing in an item is held to a format, by the owner's rule on models
([README.md](README.md), method 4).

**How NM uses it: only the item that is needed, when it is needed.** This is how Claude's skills work, and it keeps the cost
low:
- With every turn, the lead is given the list of the advocate's items: each one's name and when to use it. That is a few
  lines, however large the folder grows.
- When the work calls for an item, the lead opens it and reads its contents and files (H43). Only then do its words enter
  the call.
- When the lead drafts in a template from the folder, it names the item and the file. That name is the one strict field,
  because export acts on it (H9).
- Each reply records which items, and which versions of them, were opened for it. The advocate can see what shaped the
  reply, just as FR-33 records the instructions and the library.

**What an item can and cannot do.**
- It is the advocate's own instruction, like a message from them. Unlike a paper, it is not evidence to be weighed (FR-04).
- It cannot widen what NM can do. Agents can still only read, ask and write (AD-6). An item cannot send, fetch or open
  anything.
- It cannot set aside NM's requirements, for example that law comes only from the held library and admitted documents
  (Q-1), or that nothing is said to be done before it is confirmed (FR-24). Where an item asks for something NM must not do,
  NM says so plainly, and does the rest.

| Record | What it holds | Written by | Read by | Rules |
|---|---|---|---|---|
| Folder item | Its identifier; the account; its version; its name, when to use it, and its contents *(all locked)*; when it was made and changed | Matter store, from the advocate's page (H42) | The lead (the list with each turn; an item when opened, H43); the page | Each change is a new version, and earlier versions are kept until the advocate removes the item. The account is named in every read, and no other account can reach it. |
| Folder file | The item; the file's name *(locked)*, kind, size and fingerprint; the malware check and the reading, as for a paper | Matter store and paper reader | The lead; export, for a template | Kept in the files folder, under the account's own folder, by identifier. Checked for malware before anything reads it (FR-60). |
| Item opened | The turn; the step; the item and its version | Matter store, when the lead opens an item | Code; the page, which shows the advocate what was used | This is how a reply records what shaped it. |

**Where it lives, and who sees it.**
- In the matters file, behind the matter store's one door, locked like matter content.
- Only the advocate sees and changes their folder. The owner never sees it, as with a matter (FR-64).
- It is in the daily backup, and it is deleted when the user closes their account (DQ-2).

## 6. Rules for every record

- **One owning part per record.** Only the part that owns a record writes it. Other parts ask through the cards on the map
  ([handovers.md](handovers.md)).
- **Only the matter store opens the matters file.** It is the one door to it, and the backup copies the whole file without
  reading it. A test checks the code for any other opening.
- **Every read and write of a matter names the account and the matter** (02 section 10). The matter store refuses one that
  does not match.
- **The accounts and records files never hold matter content.** A test sends a matter with a unique made-up phrase in its
  papers and messages through whole turns. It then searches every file outside the matters file for the phrase. It also
  searches the matters file and the files folder as they lie on the disk, where locking must have hidden it.
- **A web search in the outgoing-data log (DD-3, accepted).** 02 AD-6 says every query is written in the outgoing-data log;
  02 section 8 says that log holds no matter content; and a query may carry matter details (02 section 10). Read together,
  the log records each query by its search number, service, time and size, and the query's words are kept with the matter,
  locked, under that number. The owner sees that a query went out and where it went; the words stay with the matter, as
  FR-64 requires.
- **Identifiers, times and version stamps** follow [shared.md](shared.md). Times are saved in Indian time, with the offset.

## 7. How long each thing is kept, and the jobs that keep it so

| What | Kept | Removed by | When the job runs |
|---|---|---|---|
| A matter and all it holds, its files included | Until the advocate deletes it, or closes their account (FR-51, FR-57) | The deletion job | Within minutes of the deletion, and again each day |
| A closed account, with its monthly totals | Until its matters are gone | The accounts job | After its matters |
| Payments, with their receipts and tax invoices *(version 2)* | Permanently, even after the account is closed (FR-75) | — | — |
| A matter with no message for a year | Moved to the advocate's archive, still theirs to open and carry on (FR-59) | The archiving job | Each day |
| A file with no record (left by a crash, or sent up and never used) | One day | The clearing job | Each day |
| A line of the list of deletions | 30 days. The last backup that still held what was deleted has gone by then | The clearing job | Each day |
| A signed-in session | Until it ends, or the user signs out | The accounts job (H61) | Each day |
| An account left registering | One day | The accounts job | Each day |
| A one-time code *(version 2)* | One day | The accounts job | Each day |
| A known device *(version 2)* | 30 days since its last use | The accounts job | Each day |
| A wrong try | One day | The accounts job | Each day |
| The fingerprint of an email address that had a trial | While the account lasts, and one year after it is closed (FR-57) | The accounts job | Each day |
| Events, outgoing-data entries and alerts | One year (FR-61) | The records job (H40) | Each day |
| Monthly totals | While the account lasts (FR-57) | Records (H40), when the accounts job asks | After its matters |
| Approved versions | Always | — | — |
| Backups | 30 days each (FR-63) | The storage's own expiry rule, with a daily check by NM | Each day |

**Jobs keep no state of their own.** Each time it runs, a job finds its work in the store: matters marked deleted, matters a
year without a message, records more than a year old, backups more than 30 days old. A job that fails or is cut off halfway is
therefore put right by running it again. Every run writes its events, and a failed run emails the owner (AD-10).

**Deleting a matter, step by step (FR-51, AD-12).**
1. The advocate deletes the matter. It is marked deleted in one transaction, and from that moment it is in no list and opens
   for no one. The advocate is told it is gone only after that is saved (FR-24). Its open turn, if any, ends in the same transaction. NM
   starts no new step and reads no new page for it, and an answer still on its way is not saved
   ([part-06-turn-runner.md](part-06-turn-runner.md), section 4).
2. The matter's number joins the list of deletions, in the same transaction. The deletion job sends the list to the backup storage first
   (section 8).
3. Then it waits until no worker holds the matter's turn or papers: ten minutes at most, the longest a call may take. It
   removes the matter's files, and then all its records. So nothing can be written after it has passed.
4. If the job fails, it is tried again, and the owner is emailed (`store.delete_failed`). If only the list could not be sent, the matter is removed all
   the same, and the list is tried again (`store.backup_failed`).
5. Events and outgoing-data entries about the matter stay for their year (FR-61). They hold only its number, never its
   content.
6. Backups made before the deletion still hold the matter, locked, until they expire within 30 days. If NM is restored from one, the list keeps the
   matter deleted.

**Archiving (FR-59).** Archiving changes the matter's state, not where it is kept. A new message from the advocate brings it
back to their current matters.

**Suspending and closing an account (DQ-2, accepted: FR-57 as changed by DR-009).**
- **Suspending** is the owner's step against misuse (H11). The account's sessions end at once, and nothing is deleted. Lifting
  the suspension restores everything.
- **Closing** is the user's own step (H41).
  1. The page says plainly what will be deleted, and the user confirms.
  2. The account is marked *closing* and its sessions end; then every one of its matters is marked deleted; then the account
     is marked *closed*. Accounts and matters are two files (section 2), which no single transaction covers, so the order is
     what keeps it safe: nobody can open the account from the first step on. If NM stops in between, the daily job finds the
     account marked *closing* and finishes.
  3. The deletion job then removes each matter as above, and the advocate's own folder (FR-69).
  4. Once its matters are gone, the account record and its monthly totals are removed. From version 2, its payments stay,
     permanently, with the name and tax details they were made under (FR-75).
  5. Events keep only the account's number, for their year (FR-61). Backups made before the closing still hold it, locked,
     until they expire within 30 days.
- Before the closing, the owner could see the account in the console. After it, only the account's payments, from version 2,
  remain for the owner to see (FR-75).

## 8. Backups and restoring

**Each day, at a quiet hour (FR-62, AD-19):**
1. A consistent copy is taken of each database file while NM runs. SQLite makes such a copy without stopping either program.
2. The copies and the files folder are packed together and locked with the backup key's locking half (section 4).
3. The package is sent through the gateway to the approved cloud storage (H31), and the outgoing-data log records it. The list of deletions goes with it,
   even when it is empty.
4. The latest package is also kept on the computer, so that a damaged store can be restored without downloading.
5. Each package is removed after 30 days (FR-63). The storage's own expiry rule is set to 30 days, and NM checks each day that
   nothing older is left.
6. A failure at any step is tried again within a bound, and the owner is emailed (`store.backup_failed`). The health check
   also reports the age of the last good backup (AD-10, point 8).

**The library copy** is not in the daily backup. One copy is kept off the computer and refreshed when the library changes
(02 section 9).

**Restoring.** NM is installed on the new machine. The two keys are taken from the owner's password manager, the latest
package is fetched and opened, and the files are put in place. What must be put right first is put right (below). NM then starts, and turns that were running resume from their
last save. The restore drill (02 section 15) times this against the day FR-62 allows, before NM is offered to users.

**What a restore brings back that should not come back.** The backup is NM as it was in the night. What has happened since is gone, and what
was undone since is there again.

*Before NM starts,* the owner runs the restore steps of the install guide at the computer. They do two things, through the parts' own code, because
only the front door writes the accounts (H61) and only the matter store the matters (H38):
- **Every session is ended and every known device forgotten.** A password replaced that day, perhaps because it was stolen, is the old one
  again. From version 2, with no device known, a password alone opens nothing: a code goes to the mailbox first
  ([part-02-front-door.md](part-02-front-door.md), section 3.7). In version 1 the old password opens the account at once (DR-032).
- **What was deleted since is deleted again** (DR-018). Beside the backups, the storage keeps one small locked list: the numbers of the matters
  and folder items deleted, and of the accounts closed, in the last 30 days, and when. It goes out within minutes of each deletion, and
  with each daily backup. It goes through the gateway as a backup does (H31), locked with the same key, and each one takes the place of the last.
  The restore steps:
  1. fetch the list and open it. It must be at least as new as the backup. A list that is missing, older or will not open stops the restore, and
     the owner is told: it never counts as "nothing was deleted";
  2. put its lines back into the store, so that the next list NM sends is not short of them;
  3. mark each matter and folder item on it deleted, and each account on it *closing*. From then on nobody can open them. Once NM runs, the
     deletion job and the accounts job finish the work as they always do.

  *What this cannot cover:* something deleted in the last minutes before the computer was lost, or while the storage could not be reached.

*Once NM runs:*
- **The owner looks again** at accounts suspended or let back in, allowance given, and instructions approved or withdrawn since the backup. NM
  cannot know what they were, because its records went back too, so the restore steps ask the owner.
- **Every user is told,** at the next sign-in and until they close the notice: *"NM was restored on [date]. Your work up to [time of the
  backup] is here. Anything you sent or received after that is lost: please send it again. If you deleted anything shortly before [date of
  the loss], please check that it is gone."* NM said *received* to those messages, so it must also say that they are gone (FR-24, FR-67).

## 9. When the shape of the data changes

- **Each database file records its own version.**
- **An update that changes a file's shape brings a step that converts it.** It runs when the update is installed, after a
  fresh backup, and is tested first on a copy of the real store.
- **NM will not open a file whose version it does not know.** The owner is told (`store.version_unknown`), and
  nothing is changed. Anyone who comes to NM meanwhile is told that it is unavailable
  ([part-02-front-door.md](part-02-front-door.md), section 3.8).
- **Saved work inside a file** follows [shared.md](shared.md), section 4: it is converted by a written step, or the turn
  pauses, the advocate is told why, and Continue does that step again (`store.version_mismatch`).

## 10. Failures

The data raises these codes, besides `store.backup_failed` and `store.version_mismatch`, which were already listed. Each is
entered in full, with what the advocate is told and whether the owner is emailed, in the one list of codes
([shared.md](shared.md), section 5):
- `store.busy`: a write waited past its bound;
- `store.write_failed`: a write could not be saved;
- `store.file_damaged`: a file or locked field failed its check;
- `store.key_missing`: the store key could not be found or did not fit;
- `store.file_missing`: a database file is not in its place;
- `store.version_unknown`: a database file's version is not one this code knows;
- `store.delete_failed`, `store.archive_failed` and `store.clear_failed`: one of the store's own jobs failed;
- `records.unwritable`: the records file could not be written.

## 11. Tests

Each runs alone, in seconds where it can, with no paid calls.

- **Two writers at once.** Both programs write ten thousand events and saved steps at the same moment; every one arrives,
  whole.
- **Killed mid-write.** A program is killed at random points while writing, many times over. The store opens each time, every
  entry is whole or absent, and the watchdog finds each step left open.
- **Entries never change.** Changing a saved conversation entry is refused, both through NM's code and directly in the
  database.
- **One user, one set of matters.** With two accounts, no read or write by one reaches the other's matters (FR-34).
- **No matter content outside the matters file,** and none readable in it on the disk: the made-up phrase test of section 6.
- **Only the matter store opens the matters file:** a check of the code.
- **Deletion.** A deleted matter is gone from every list at once, and its records and files are gone after the job runs.
  Restoring a backup does not bring it back, whether it was made before the deletion or after. The same holds for a folder item and a closed
  account. A second restore, from an older backup, does not bring it back either. With the list missing, the restore stops and says so.
- **After a restore,** no old session and no old device opens anything, and every user sees up to when their work is there.
- **Expiry and archiving,** run with the clock set forward (shared.md, section 1): records older than a year are removed and
  the monthly totals stay; a matter a year without a message is archived, and a new message brings it back.
- **Jobs run twice.** Every job, run twice or cut off halfway and run again, ends in the same state as one clean run.
- **Damaged and missing.** A damaged file, a damaged locked field, a missing key, a missing database file, an unknown version and a full disk each
  produce their code and reach whoever section 10 says is told.
- **Backups.** A backup taken while turns are writing opens on another machine, consistent. No backup older than 30 days is
  left.
- **Measured, not assumed:** the time of a save at each model call (AD-8), the time of an event write, and how much the store
  grows per matter and per day.

**The stand-in.** The matter store offers a stand-in held in memory, with the same cards and the same refusals, so other parts
are tested without a database. A test checks that it and the real store agree (shared.md, section 8).

## 12. Settings

Each starts as a stated assumption and is measured (principle 6).

| Setting | Starting value | Why | Measured by |
|---|---|---|---|
| How long a writer waits for its turn | 5 seconds | Writes are short (section 3, rule 4), so a longer wait means something is wrong | The two-writer test, and the load test (02 section 15) |
| The hour of the daily backup | 3 am Indian time | Few turns then | The backup's own duration, from its events |
| How soon the deletion job runs after a deletion | Within 5 minutes | FR-51 allows 30 days; sooner is simply better | The deletion test |

## 13. Reuse

Inspected in [reuse.md](reuse.md), section 3.5. Two small pieces are agreed (DR-019): how a new database file is put in place whole, and, as a guide, how a locked field is
tied to its matter. The sealed conversation and the old file stores are not taken. One key for each matter was looked at and is not proposed
([reuse.md](reuse.md), section 6). Only code is reused, never data (DR-002), apart from the owner's own account in the earlier NM: its email address, name and the
one-way form of its password (DR-031).

## 14. Traces

| Requirement or decision | Where it is met here |
|---|---|
| FR-02, FR-03, FR-38 | Page (5.1) |
| FR-11 | Label shown (5.1) |
| FR-14, AD-9 | Research question (5.1) |
| FR-24 | Section 3, rules 3 and 7; section 7, deletion step 1 |
| FR-26, FR-33, FR-36 | Conversation entry (5.1); approved version (5.2) |
| FR-31, AD-12 | Conversation entry (5.1); section 11 |
| FR-32, AD-7, AD-8 | Turn and saved step (5.1); section 3, rule 8 |
| FR-34 | Section 6; section 11 |
| FR-35, AD-11 | Outgoing-data entry (5.3); DD-3 |
| FR-37, FR-61, FR-67, AD-10 | Event and alert (5.3); section 3, rule 6; section 10 |
| FR-45 | Paper (template), export (5.1) |
| FR-50, FR-51, FR-59 | Matter (5.1); section 7 |
| FR-53, FR-57, FR-58 | Account and monthly totals (5.2, 5.3); section 7, suspending and closing |
| FR-54, FR-64 | Feedback (5.1); section 2, why three files |
| FR-56, FR-68, AD-6 | Admitted document and web search (5.1); DD-3 |
| FR-62, FR-63, AD-19 | Sections 4 and 8 |
| FR-65, AD-20 | Turn (5.1); section 2, what SQLite cannot do |
| AD-13 | Turn and inbox read (5.1) |
| AD-16 | Dispute (5.1) |
| Q-2 | Sections 2, 4 and 6 |
| FR-69 | The advocate's own folder (5.4) |
