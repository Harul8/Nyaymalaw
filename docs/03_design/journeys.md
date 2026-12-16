# 03 Design: journeys and failures

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026, as version 1.0 ([DR-024](../decisions/DR-024-design-accepted.md)); its words are draft 0.5's. DQ-21 to DQ-23 accepted ([DR-018](../decisions/DR-018-late-papers-restores-last-days.md)). Two kinds of failure added, and the last screens accepted ([DR-019](../decisions/DR-019-reuse-connections-and-agreeing.md)). Version 1.6: codes by email in version 2 ([DR-032](../decisions/DR-032-codes-in-version-2.md)) |
| Date | 16 December 2026 |
| Part of | [03 Design](README.md) |

*Why this file exists: each of the twelve parts was designed on its own. This file follows one piece of work through all of them, to
see whether they join. 02 section 15 asks for two things, and both are here: every journey traced on paper before anything is built,
and one table of everything that can fail.*

**How it was made.** Every step of every journey in [01](../01_requirements.md), section 4, was followed from card to card. At each
step the same five questions were asked:
1. Does the card the sender uses carry everything the receiver needs?
2. What is saved, so that a stop here loses nothing?
3. What does the advocate see?
4. What can go wrong here, and which code says so?
5. What if the advocate does something else at this very moment: writes, presses Stop, deletes the matter, or closes the page?

Most of what was found came from the first and the fifth. Section 6 lists it: 44 places where the parts did not fit, and what was
changed. Afterwards the map was read once more for hand-overs that no journey had used. Those paths were followed too (the end of section 2), and
six of the 44 were there.

**Where the facts live.** A hand-over's card is in its part's file, and a code's meaning is in [shared.md](shared.md), section 5. This
file says which of them meet at each step, and repeats neither.

## 1. How to read a journey

Each step gives what happens and what the advocate sees; the hand-overs it uses ([handovers.md](handovers.md)); what is saved by the end
of it; and what can fail there, by its row in the table of failures (section 4), such as F5.

A journey that repeats another says so, and gives only what is different.

## 2. The journeys

### UJ1. A new matter

*An advocate sends a plaint and a legal notice, and asks where their client stands.*

| # | What happens | Hand-overs | Saved | Can fail |
|---|---|---|---|---|
| 1 | The advocate writes in the message box and attaches the two files. Each file goes up in pieces, with its progress shown. If the connection drops, it carries on from the last piece | H2, H3 | Each piece, as it arrives. The files are not part of any matter yet | F15, F27 |
| 2 | They press Send. The front door checks that some allowance is left. The store saves the message, its papers and the turn in one transaction. Only then does the page say *received* | H52, H2, H3, H4 | The matter, M1, papers D1 and D2, a turn that is *waiting* | F3, F15, F22 |
| 3 | The turn runner finds the two papers waiting to be read. Each is checked for malware, then read page by page. The page shows *checking*, *reading, page 2 of 14*, *read* | H48, H14, H49, H29, H45 | The check, then each page as it is read | F1, F3, F5, F7, F16 |
| 4 | Once both papers are read, or marked with why not, the turn may start. If the computer is busy, the page says how many are ahead | H48, H12 | The turn is *running*, and which worker holds it | F8, F18 |
| 5 | The lead is given its view: the conversation, the papers with their labels, the papers it does not have and why, the disputes, the research so far, and the list of the advocate's own items | H15, H44, H43, H16 | Which messages the lead has read | F22 |
| 6 | **First round.** The lead works out the forum and the disputes, and sends its questions out. Each names a new dispute, which gets its label there and then | H49, H29, H28, H17, H23 | The round and its orders, before any order runs. Disputes X1 to X3, *proposed*: the board does not show them yet | F1, F2, F3, F4, F17, F19 |
| 7 | **Research.** The search agents work side by side. Each passage found gets its label, and its words are copied into the matter | H19, H20, H39, H23, H29, H28 | Each agent's rounds; each answer; the research ledger | F1, F5, F6 |
| 8 | Where the advice needs it, the lead asks for the other side's case, and has a last day worked out by code | H18, H50, H23 | The arguments; the calculation, C1 | F4, F28 |
| 9 | The lead hands in its reply: full advice, the three disputes added, the sentence that says where each stands, and the matter's name | H15, H28 | The hand-in, as a step. Nothing is shown yet | F4 |
| 10 | Code checks it. What fails goes back to the lead, up to twice | H24, H23, H44, H60 | Each round | F22 |
| 11 | It is full advice, so Terra reads it once. The lead answers each fault, and code checks again | H25, H29, H24 | Terra's faults and the lead's answers | F1, F2, F4 |
| 12 | The engine looks at the inbox once more. Nothing new has come, so the reply is saved, with the notes code adds. The disputes become current, and the turn is *done* | H16, H26 | M2, the disputes, the board's lines | F9, F22 |
| 13 | The page shows the reply and the board. The advocate presses a citation, and its passage opens on the right | H5, H7 | — | F13, F22 |
| 14 | They download the reply as a Word file | H9, H44, H23, H47 | The file, with the matter | F24 |

**If the advocate closes the page** at any step after 2, nothing changes. The work does not depend on the page. When they come back, the
list of matters shows that there is a reply they have not opened (H7).

**If a paper had to wait,** because the malware checker was down or the AI service was busy, the reply says that NM did not have it. When it has been
read, the conversation says so and offers *Take it in*, a message that names the paper, and the list of matters shows it (H7, H2; DR-018). Nothing is
spent until the advocate presses it, or writes.

### UJ2. Coming back

*Days later, the advocate opens the matter and sends the other side's reply.*

| # | What happens | Hand-overs | Saved | Can fail |
|---|---|---|---|---|
| 1 | They sign in. From version 2, on a device NM does not know, a password also needs a code (DR-032) | H1 or H56, H33; H55 from version 2 | The session | F25 |
| 2 | The list shows each matter's name, and whether anything in it waits for them | H7 | — | F22 |
| 3 | They open the matter. Everything is there as it was shown | H7 | When it was last opened | F20, F27 |
| 4 | They send the new paper. If the matter was archived, the message brings it back. A new turn is queued | H2, H3, H4 | M3, D3, the turn | As UJ1, steps 1 and 2 |
| 5 | The turn runs as in UJ1. The lead also sees every earlier reply, and the research already done, each answer with its date and the version of the library searched | H44 | As UJ1 | As UJ1 |
| 6 | The reply says what the new paper changes. A dispute that is added, removed or renamed sends it to Terra; otherwise only full advice and drafts go | H24, H25, H26 | M4; the disputes' new versions, the old ones kept | As UJ1 |

### UJ3. NM needs something

*NM needs the date the notice was received.*

| # | What happens | Hand-overs | Saved | Can fail |
|---|---|---|---|---|
| 1 | In a round, the lead asks, and says what it would assume. The page shows the question at once, with *Answer*, and *Agree* where there is something to agree to | H27, H5 | The question, M5 | F22 |
| 2 | The lead carries on with what does not depend on the answer | As UJ1 | As UJ1 | As UJ1 |
| 3a | **The answer comes while NM works.** It names the question it answers, joins the open turn, and the lead reads it before its next round | H2, H3, H16 | M6, and that it was read | F3, F15 |
| 3b | **The answer has not come** when the lead can do no more. It hands in what it has, saying what waits, and the turn is *done*. Nothing runs, nothing is spent, and there is no time limit | H26 | The reply | As UJ1 |
| 4 | After 3b, the list of matters shows that a question waits. The answer, whenever it comes, starts a new turn, which sees the question and the answer | H7, H2, H4 | M7, a new turn | As UJ1 |

### UJ4. A correction mid-work

*While NM researches, the advocate writes that a date in the papers is wrong.*

| # | What happens | Hand-overs | Saved | Can fail |
|---|---|---|---|---|
| 1 | The message is saved and joins the open turn | H2, H3, H4 | M6, in the turn's inbox | F3, F15 |
| 2 | Research already sent out finishes, because it is paid for either way | H28 | Each answer | As UJ1 |
| 3 | Before its next round the lead reads the correction. It says where it differs from the paper, and works the last day out again | H16, H50 | C2. C1 stays on record | F28 |
| 4 | **The correction comes late,** while code or Terra is checking the finished reply. The reply is not shown: the lead reads the message first. If it changes the reply, the new one is checked again from the start, Terra included | H16, H24, H25 | Each round | As UJ1 |
| 5 | **It comes in the very moment the reply is saved.** The reply is shown, and a new turn starts for the message at once | H26 | The reply, a new turn | As UJ1 |
| 6 | The board shows the last day that now holds, and not the one it replaced (DR-018) | H7 | — | — |

### UJ5. Interrupted

*The AI service fails, or the advocate presses Stop.*

| # | What happens | Hand-overs | Saved | Can fail |
|---|---|---|---|---|
| 1 | **The AI service fails.** The gateway tries again, then gives up. The turn pauses, and the page says why, with *Continue* | H29, H48, H5 | Every step finished so far; the turn *paused*, and its code | F1 |
| 2 | **Or the advocate presses Stop.** The page shows *stopped* at once. No new step starts, and no new page of a paper is read. Calls under way finish and are kept | H6, H48, H49 | The turn *stopped* | F22 |
| 3 | **Or they press Stop when the reply is all but ready.** The finished reply is kept, not shown | H26 | The hand-in, as a step | — |
| 4 | Continue. Papers that were waiting are read first. The turn then runs again from its start, and every step already saved answers from what was saved, with no call made | H6, H48, H14, H15, H28 | The turn *waiting*, then *running* | F2, F14 |
| 5 | **The computer crashes, or wakes from sleep.** The worker no longer holds the turn. It claims it again, and goes on as in 4, with nobody pressing anything | H48, H49 | What was saved before | F8, F9 |
| 6 | **NM is updated.** The worker lets calls under way finish, puts its turns back in line, and stops. They carry on by themselves | H48, H12 | Every call | F14, F18 |

**What "nothing is paid for twice" means exactly.** A call that has finished is never made again. A call that was under way when the
computer lost power is lost, and must be made again. The advocate is not charged for the lost one, because its cost was never taken
from their balance ([part-11-gateway.md](part-11-gateway.md), section 4). The owner may be, by the provider.

### UJ6. A draft

*The advocate asks for a reply to a legal notice, in their own template.*

| # | What happens | Hand-overs | Saved | Can fail |
|---|---|---|---|---|
| 1 | The request starts a turn, as in UJ1 | H2, H3, H4 | As UJ1 | As UJ1 |
| 2 | The lead sees from the list of the advocate's items that one of them fits, and opens it | H43 | That the item was opened, and its version | F22 |
| 3 | It drafts in the form the held law gives and in the template, and leaves a marked blank for each fact it does not have | H20, H29, H28 | Each round | As UJ1 |
| 4 | The draft is handed in apart from the words about it. Code checks both, and Terra reads them | H15, H24, H25 | As UJ1 | As UJ1 |
| 5 | The page shows the draft on its own sheet, with its sources beside it and what is still open above it | H26, H5, H7 | The reply, and the draft within it | — |
| 6 | They download it. The page first says what is still open. The file is made in the template, read back and compared, and the page shows the words that came from the template's header | H9, H44, H47 | The file | F24 |
| 7 | They ask for a change. The lead hands in the whole draft again, names the one it revises, and says what changed. The earlier one folds away, and still opens | H15, H26 | The new draft | As UJ1 |
| 8 | They mark the draft *wrong*, with a note. The page shows what the owner will see: this draft and the note | H8 | The feedback, with the matter | F22 |

### UJ7. Something went wrong

*The owner opens the record of a turn that stopped.*

| # | What happens | Hand-overs | Saved | Can fail |
|---|---|---|---|---|
| 1 | A step fails with a code, or is found with no end. Its event is written | H34 | The event | F9, F11, F23 |
| 2 | If the code says the owner must know, an email goes at once: the code, its meaning, the time, the count | H32, H35 | The alert | F26 |
| 3 | The owner signs in and opens the console. *Today* shows what needs them | H1, H58, H10 | That they opened it | F25, F27 |
| 4 | They open the turn: one line for each step, the reading of its papers included, with the failure in its place and what happened next | H58, H10 | — | F23 |
| 5 | If it needs an act, such as more allowance or approving instructions, they do it with a note | H59, H11, H12 | The act, its note and its event | F28 |
| 6 | If an advocate marked a reply or draft *wrong*, the owner sees exactly that, the note, and what produced it. Nothing else of the matter | H13 | — | F27 |

### UJ8. A paper in another language

*The advocate sends an FIR written in Hindi.*

| # | What happens | Hand-overs | Saved | Can fail |
|---|---|---|---|---|
| 1 | The file is sent and checked, as in UJ1 | H2, H3, H14, H45 | D1 | F7, F15 |
| 2 | Each page goes to Luna as an image, and comes back as text in its own script | H49, H29, H45 | The original text, page by page | F1, F3, F16 |
| 3 | Each page is translated. The translation is kept beside the original, marked as NM's own | H29, H45 | The translation | F1, F3 |
| 4 | **A page in a language NM does not read,** such as Marathi or Tamil, is marked so. The advocate is told which page, and which languages NM reads. The lead is told too | H45 | Why the page was not read | F16 |
| 5 | The reply quotes the original words with the translation beside them, and cites the original page. Code finds a quotation, a date or an amount in either of the two | H24 | As UJ1 | As UJ1 |
| 6 | The reading pane opens the page as received, with the translation beside it | H7 | — | — |

### UJ9. Finishing with a matter

*Once the matter is over, the advocate deletes it.*

| # | What happens | Hand-overs | Saved | Can fail |
|---|---|---|---|---|
| 1 | The page says what will go, and asks. They confirm | H7 | — | — |
| 2 | In one transaction the matter is marked deleted and its open turn, if any, is ended. Only then does the page say it is gone. It is in no list, and opens for no one | H7 | The mark, and the matter's number on the list of deletions | F22 |
| 3 | **If NM was working on it,** no new step starts, and no new page is read. A call under way finishes, and nothing of it is saved. Its cost is still recorded | H49, H29 | — | F20 |
| 4 | Within minutes, the deletion job sends the list of deletions to the backup storage. Once no worker holds the matter, it removes its files and then its records | H38, H31 | — | F10 |
| 5 | The same matter, still open in another window, says that it could not be found. Nobody is alarmed by that | H5, H7 | — | F27 |
| 6 | Each backup that still holds it expires within 30 days. Should NM be restored from one of them meanwhile, the list keeps the matter deleted (DR-018; [data.md](data.md), section 8) | H31, H38 | — | F10, F12 |

### UJ10. Joining

*Someone reads the website, joins, and tries NM within the trial.*

| # | What happens | Hand-overs | Saved | Can fail |
|---|---|---|---|---|
| 1 | They read the public pages, which need no sign-in | — | — | F8, F21 |
| 2 | They continue with Google or Microsoft, or join with an email address and a password, and from version 2 a code (DR-032) | H1, H33, or H56; H55 from version 2 | An account that is *registering* | F25, F26 |
| 3 | They register. If they have not stated that they are an advocate, they are told that NM is built for lawyers | H51; H55 from version 2 | Their details, the three texts accepted, the trial | F25, F28 |
| 4 | Their first matter runs as UJ1. After each message the page shows how much is left, and warns when it is little | H52 | Each call's cost | As UJ1 |
| 5 | **It runs out during a turn.** The next call is not sent, the turn pauses, and the page says how to ask for more. If a paper was being read, the pages already read are kept | H29, H48, H5 | Everything done | F3 |
| 6 | They write to the owner. The owner gives more, with a note | H58, H59, H11 | The new balance | F28 |
| 7 | They press Continue. The rest of the paper is read first, then the turn goes on | H6, H48, H14 | As UJ5 | As UJ5 |

### Paths no journey takes

01's journeys are the main stories. These hand-overs serve smaller ones.

| Path | What happens | Hand-overs | Can fail |
|---|---|---|---|
| **A web search, and relying on what it found** (FR-68, FR-56) | The advocate asks for a search in a message. The results are shown as found on the web. One that is opened is kept: a page by its text, and a file, such as a judgment in PDF, as a paper is, checked for malware and then read. When the advocate asks NM to rely on it, it is admitted, with a warning if NM cannot see that it is official | H21, H30, H46, H48, H14, H22, H27 | F1, F7, F16, F26, F28 |
| **The advocate fills their folder** (FR-69) | An item is added, with a file. The file goes up in pieces, is checked and is read, with no matter and no turn. If the allowance runs out, it waits, and is looked at again every hour | H42, H48, H14, H45 | F3, F7, F15, F16 |
| **A message is dictated** (DR-014) | The recording goes to the speech model, and its words come back into the box. The page keeps the recording until then, so that a failure costs the advocate nothing but a second press | H53, H52, H29 | F1, F3, F15 |
| **An account is closed** (FR-57) | The page says what will go. All sessions end, every matter and the folder are marked deleted, with any turn under way ended as in UJ9, and then the account is marked closed. If NM stops between these steps, the daily job finishes them | H41, H7, H38, H61 | F10, F20, F22 |
| **A text changes** (FR-70, DR-019) | A new version of the terms of use, the privacy notice or the notice on sharing comes into force with an update. At their next visit each user sees what changed. Until they accept, nothing new is taken from them, and everything of theirs stays open. A turn already under way goes on | H51, H2, H6, H42, H53 | F33 |
| **NM looks after itself** | The health checks, the backup, deleting, archiving and clearing, the accounts, the records, the balances. Each writes its start and its end, and each can be run twice without harm | H36, H38, H31, H61, H40, H54, H37 | F8, F10, F23, F29, F30 |

## 3. What holds in every journey

- **Nothing is said to be done before it is saved** (FR-24). In every table above, what is in the *Saved* column comes first, and the
  page speaks after it.
- **The advocate need not be there.** NM sends no email about a matter: an inbox is no place for it, and the mail account carries only
  codes and notices. So the list of matters must show at a glance where something waits: a question, a reply not yet opened, a pause.
- **One worker at a time has a turn.** Whatever wakes up late finds that it no longer has it, and stops.
- **A step knows its own name.** Whether it is asked again after a second or after a month, it finds what it already saved.

## 4. What can fail

The first fourteen rows are the first fourteen kinds of failure in 02 section 7, in its order; its fifteenth is F32. The others were found by following the journeys. Every
code in [shared.md](shared.md), section 5, is in one row or more. If this table and that list ever differ on who is told, the list is
right.

| # | Failure | Codes | How it is found | What is kept, and what puts it right | Who is told |
|---|---|---|---|---|---|
| F1 | The AI service is busy, limits the rate, or the network fails | `gateway.provider_temporary` | The gateway's tries run out | All finished steps. The turn pauses, and Continue tries again. A paper waits, and is tried again by itself | Advocate. The owner sees it in the day's summary |
| F2 | The same step fails every time | `turn.step_repeats` | The attempts are counted before each step (H49) | All finished steps. A search is given up and the lead goes on without it. The lead's own step, or Terra's, waits for the advocate to write | Advocate; owner by email |
| F3 | The allowance runs out | `access.allowance_used` | The gateway looks before each model call; the front door before each message | All finished steps and pages. The owner gives more, and Continue goes on. A message not taken stays in its box | Advocate. The owner sees it in the console |
| F4 | A model's answer does not fit what code needs of it | `model.output_did_not_fit` | Code checks the strict fields | One round to correct it, then the turn pauses. An answer from a search agent that still does not fit is dropped and recorded | Advocate |
| F5 | The library cannot be searched, or a paper cannot be read just now | `library.unavailable`, `library.index_unusable`, `paper.unreadable_now` | The search or the reading fails | The question is marked *library unavailable*, and no reply can say "nothing held". Without the case index, the work goes on, and the reply says that full dates and later treatment could not be looked up. The paper is tried again, less and less often, for a day | Advocate, in the reply and beside the paper; owner by email for the library |
| F6 | A programming error inside one agent | `agent.code_error` | The engine catches it at the agent's edge | The other agents' work. That question is marked *failed* | Advocate, in the reply; owner by email |
| F7 | A file carries malware, or cannot be checked | `upload.malware`, `upload.unchecked` | The checker, before anything else reads the file | Malware: never read. Not checked: waits, and is checked when the checker is back | Advocate; owner by email when the checker is down |
| F8 | NM's computer is off, asleep or restarting | `step.ended_without_record`, for what was under way | The outside check (H37) gets no answer | All finished steps. On its return NM carries on by itself. The page, if open, says it is reconnecting; a page opened fresh shows the tunnel's own error, which NM cannot word | The advocate, if the page is open; owner by email, from the outside check |
| F9 | A step stops and leaves no end | `step.ended_without_record` | The watchdog, every minute and at each start | All finished steps. The turn goes on from its last save | Advocate; owner by email |
| F10 | One of NM's own jobs fails | `store.backup_failed`, `store.delete_failed`, `store.archive_failed`, `store.clear_failed`, `access.keeping_failed`, `records.keeping_failed` | The job's own end event; the age of the last good backup | Nothing is half done, and a deletion goes on even if the list of deletions cannot be sent: the job finds its work again when it next runs | Owner by email |
| F11 | A failure nobody foresaw | `unclassified` | It reaches the top of the program with no code | All finished steps. The turn pauses. The failure is then given a code of its own | Advocate; owner by email |
| F12 | The computer itself is lost | None: NM is not there to give one | The outside check | Everything up to the last daily backup, less what was deleted since (DR-018). NM is restored elsewhere within a day ([data.md](data.md), section 8) | Owner by email, from the outside check. Every user, when NM is back: up to when their work is there |
| F13 | The sign-in ends while NM works | `access.not_signed_in` | The front door, at the next request | The turn goes on. The page stays as it is, covered, with what was being written, until the same person signs in again | Advocate |
| F14 | NM was updated between a save and its use | `store.version_mismatch` | The version stamp on the saved step | The work is converted, where the update says how. Otherwise the turn pauses, and Continue does that one step again | Advocate |
| F15 | Sending breaks off, or a file is too large | `upload.too_large` | The page gets no receipt; the front door counts the size | What was typed, and the pieces that arrived. The page looks at what was saved before it says anything. The same send, repeated, is saved once | Advocate |
| F16 | A paper opens but cannot be read, or only in part | `paper.locked`, `paper.damaged`, `paper.kind_not_read`, `paper.language_not_read` | The paper reader, page by page | Every page that was read. The lead is told which pages it does not have. The advocate sends another copy | Advocate |
| F17 | A turn reaches a safety stop | `turn.safety_stop` | The counts, before each step (H49) | All finished steps. Continue starts the counts again | Advocate |
| F18 | New instructions wait for the owner, or one in use is withdrawn | `gateway.instructions_not_approved` | Before a turn starts (H12), and at each call | The turn keeps its place and goes on by itself once the owner approves | Advocate; owner by email |
| F19 | The account is suspended | `access.suspended` | The gateway, before each model call; the front door, at each request | Everything. Once it is lifted, Continue goes on | Advocate |
| F20 | The matter is deleted while NM works on it | None: it is the advocate's own wish | Before each step or page (H49), and when a call comes back | Nothing more is saved or started. The deletion job waits until no worker holds the matter | Nobody else |
| F21 | NM cannot open its store | `store.key_missing`, `store.file_missing`, `store.version_unknown` | At start | Nothing is changed. NM answers every request with one plain page saying it is unavailable, and tells the outside check that it is not working | Anyone who opens NM; owner by email |
| F22 | A save fails, or something saved cannot be read | `store.busy`, `store.write_failed`, `store.file_damaged` | The store itself, at that moment | What was saved before. Busy: tried again. Not written: the turn pauses. Damaged: not read, and restored from a backup if needed | Advocate; owner by email, except for *busy* |
| F23 | The records cannot be written | `records.unwritable` | The write fails | The work goes on. Each event goes to the program's own emergency file, and moves across later | Owner by email |
| F24 | A file for download cannot be made as asked | `export.failed`, `export.pdf_failed`, `export.template_not_used` | Export reads its own file back, word for word | The reply is safe. A plain layout, or the Word file, is offered where that is the answer | Advocate; owner by email for the first, and for the second if it repeats |
| F25 | Signing in or joining cannot go on | `access.signin_failed`, `access.password_weak`, `access.too_many_tries`, `access.joining_full`; from version 2, `access.code_refused` and `access.codes_limit` | The front door | The page says what to do next. Nothing is locked | The person; owner by email when a day's limit is reached, or a fault repeats |
| F26 | A service outside NM refuses, or its key is missing | `gateway.provider_refused`, `gateway.key_missing`, `gateway.mail_failed`, `gateway.not_allowed` | The gateway | All finished steps. A refused call is not tried again by itself. A mail is | Advocate, if it stops their work; owner by email, or in the console when it is the mail that fails |
| F27 | Someone asks for what is not theirs, or from another website | `access.not_yours`, `access.other_site` | Every card checks the account; the front door checks where the request came from | Nothing is shown, and the answer does not say whether the thing exists | The asker, that it was not found; owner by email when it belongs to another account, or if it repeats |
| F28 | A hand-over does not fit its card | `handover.refused`, `web.not_asked`, `gateway.page_not_allowed` | Both sides check | What does fit goes ahead. A model is told what was wrong and tries once more | The advocate only if it stops the work; owner by email if it repeats |
| F29 | A part stops working while nobody is using it | `health.check_failed` | The health checks, every five minutes | The work waits, and is taken up when the part is back | Owner by email |
| F30 | A balance does not agree with the costs behind it | `records.balance_differs` | The daily check (H54) | Nothing changes by itself. The owner corrects it | Owner by email |
| F31 | **The reply is well made, and wrong** | None | No code can see it. Terra may, for the replies it reads. The advocate may | The conversation, as it was. The advocate says so, or marks the reply *wrong* | The owner, only if the advocate sends it as feedback |
| F32 | Something opens NM's encrypted connection on the way, such as an antivirus program the owner has not allowed (DR-019, DR-026) | `gateway.connection_opened` | The gateway, from the certificate it is shown | All finished steps. Nothing is sent. The owner puts the computer right, and Continue goes on | Advocate; owner by email, or from the outside check, because mail fails the same way |
| F33 | One of the three texts has changed, and the user has not accepted it yet (DR-019) | `access.terms_changed` | The front door, at the next thing sent | Everything, and it stays open. What was typed stays in its box | The user |

**About F31.** Every row but this one ends with someone being told. This one may not. Code can show that a quotation is word for word, but not
that it is the right passage; that a date matches its page, but not that the scan was read rightly; that a search was complete, but not
that it asked the right question. What guards against it is the separate review, the sources beside every point, and the measures on test
matters with answer keys (02 section 15). That is also why NM tells the advocate to check a draft before it is used (DR-017).

## 5. The journeys that become tests of the whole

Each part's own tests run against stand-ins. These four run with every part real except the services outside NM: the scripted model, and
fake sign-in, mail, storage and search. They run in Playwright, on a computer's screen; the first also runs on a phone's. They are kept
few, because they are slow to run and to mend.

| Test | It follows | What only the whole can show |
|---|---|---|
| **1. From a stranger to a reply** | UJ10, UJ1, UJ3 | Join; register as someone who is not an advocate; send two papers, one of them larger than one request may be; be asked a question, and agree; get full advice with its note; open a citation; see the board |
| **2. The matter goes on** | UJ2, UJ8, UJ4, UJ6 | Come back; send a Hindi page; correct a date while the reply is being reviewed, and see it taken in and the old last day gone from the board; ask for a draft in a template; download it; ask for a change; mark the draft *wrong*, and find exactly that in the owner's console |
| **3. Everything that can stop it** | UJ5, UJ10, UJ7 | One turn that meets, one after another: a busy service, Stop, a killed worker, the allowance running out while a paper is read, more being given, and new instructions waiting for the owner. Its reply is the same as that of a turn nobody disturbed; no finished call was made twice; and the owner's console shows every stop in its place |
| **4. Gone means gone** | UJ9, and FR-34 | Two users. One deletes a matter while NM works on it, with the same matter open in a second window. It is gone from every list, every file and every record; nobody is alarmed; the other user sees nothing of it. Then NM is restored from a backup made before the deletion, and the matter does not come back (DR-018) |

Beside them, 02 section 15's check that nothing fails silently forces each row of section 4 but F31, one at a time, and looks for its
code, its event and whoever is told.

## 6. What the tracing showed

Each was put right in the part named. Three were the owner's to decide: 13, 17 and 21 (DR-018).

### A. A journey would have broken

| # | In | What was wrong | Now |
|---|---|---|---|
| 1 | UJ1 | A research question must name its dispute by label, but a dispute got its label only when a reply was saved. In a new matter no question could have been sent | A dispute gets its label when the lead first names it. It is *proposed*, and stays off the board, until a reply adds it (parts 5 and 7, data) |
| 2 | UJ1 | Nothing told the turn runner which papers wait to be read, or when to try one again | The store keeps that list, and a paper is claimed and held as a turn is (H48; part 6, section 4) |
| 3 | UJ1, UJ8 | One card said a paper is saved page by page, another that all its pages are saved together, and a third asked for a turn where there was none. A crash on page 190 of 200 would have lost 189 paid pages | Each page is saved as it is read, with what it cost (H45) |
| 4 | UJ5, UJ10 | A paper whose reading stopped when the allowance ran out was not read again on Continue. NM would have replied without it | Continue sends such papers to be read first, and the turn waits for them (H6) |
| 5 | UJ1 | NM takes files up to 100 MB, but the tunnel refuses any one request over 100 MB on the plans most likely to be used ([Cloudflare](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/4xx-client-error/error-413/), seen in search results on 15 December 2026). A large scan, or several files together, would have failed with an error NM never saw | Files go up in pieces, before the message is sent. A broken connection carries on from the last piece (H2, H3) |
| 6 | UJ4 | A correction that arrived while the finished reply was being checked or reviewed was read only after that reply had been shown. FR-21 says before | The inbox is read once more before the reply is saved (part 7, section 2.4) |
| 7 | UJ2, UJ4 | A paper sent while NM worked might still have been in reading when the reply went out | The reply waits until the paper has been read, or is marked with why not, and the lead is told (H16; part 7, section 2.4) |
| 8 | UJ5 | A computer that slept for more than two minutes would have woken with the turn both still running and free to be taken. It could have run twice, been paid for twice, and replied twice | Each claim has its own number. A worker whose claim is no longer the latest can neither start a step nor save a reply (H48, H49, H26) |
| 9 | UJ5 | Stop did not stop papers being read, and a reply finished just after Stop would have appeared under the word *stopped* | Reading stops after the page under way. The finished reply is kept, and Continue shows it (H6, H49, H26) |
| 10 | UJ5 | An update waited two minutes for calls under way, though one call may take ten. The longest and dearest calls would have been cut off and paid for twice | It waits until they finish, at most ten minutes (part 6, section 6) |
| 11 | UJ3, UJ5 | A repeated save is recognised for a day. A turn continued after a week would have asked its questions a second time | Anything saved by a step is found by the step's name, for as long as the turn is kept (part 5, section 2.1) |
| 12 | UJ9 | Nothing said what happens to a running turn when its matter is deleted. The worker could have saved a page or a file after the deletion job had passed | Deleting ends the turn, and the job waits until no worker holds the matter ([data.md](data.md), section 7) |
| 13 | UJ9, and all | A restored backup brings back what was deleted, and any password replaced, since it was made. And nobody was told that a day's work was missing | Every session ends and every device is forgotten; every user is told up to when their work is there; and a locked list kept beside the backups keeps deleted matters deleted (DR-018; [data.md](data.md), section 8) |
| 14 | UJ5 | What happens when a step keeps failing was set for a search and for the lead, not for Terra, the other side's case, or the look at a paper's seal | Each now has its answer. A reply that needs Terra is never shown without it (part 6, section 4) |

### B. Someone would have been told something untrue, or nothing

| # | In | What was wrong | Now |
|---|---|---|---|
| 15 | UJ10 | Money set aside for calls under way counted as spent. With several searches running and little left, the page would have said "used up" when it was not | The call waits for one under way to end, and is refused only when nothing is left (part 11, section 4) |
| 16 | UJ9 | Every deletion would have emailed the owner as if an intruder had called: the page asks once more about the matter, and any matter not found was treated as someone else's | The owner is emailed when the matter belongs to another account. A number that belongs to no one is only recorded, unless it repeats (part 5, section 2.1) |
| 17 | UJ4 | The board was to show every last day code had worked out, so also the one worked out from the wrong date. An advocate could have relied on it | The board shows only the last days that still hold, as the lead names them (DR-018; H15, H26, H7) |
| 18 | UJ8 | Nothing said what happens to a page in a language NM does not read, such as Marathi, which shares its script with Hindi | It is marked, and the advocate is told which page and which languages (`paper.language_not_read`; part 9, section 3.4) |
| 19 | UJ1, UJ8 | A paper was read or not read. One with two pages that could not be read had no state of its own, and the lead would not have known | *Read in part*, with the pages named to the advocate and to the lead (parts 5, 7 and 9, data) |
| 20 | All | When NM cannot open its store it does not start, and the advocate was to be told so, by a program that was not running | NM answers with one plain page, and tells the outside check that it is not working (part 2, section 3.8) |
| 21 | UJ1 | A paper that had to wait, and is read after NM has replied, was read for nobody | The conversation says that it has been read, and offers *Take it in* (DR-018; part 6, section 4) |
| 22 | UJ3 | With the page closed, nothing showed that NM had asked something | The list of matters shows a waiting question, a reply not opened, and a pause (H7) |
| 23 | UJ5 | Three files gave three answers on saved work that an update can no longer use: pause, do it again, or say so | The turn pauses and says why, and Continue does that step again (shared, data) |
| 24 | UJ2 | The lead would have read "nothing held" from months ago as if it were about today's library | Each answer in the ledger carries its date and the library's version (data) |
| 25 | UJ8 | A date on a Hindi page in Devanagari figures would have been faulted as not on the page | A figure may be found in the original or in the translation, and figures in those scripts are read as the same (part 8, section 3.1) |

### C. A card did not carry what the next part needs

| # | In | What was missing | Now |
|---|---|---|---|
| 26 | UJ1 | Code's checks must add FR-58's note for a user who is not an advocate, but no hand-over told them who is | H60 |
| 27 | UJ1 | The data keeps Terra's faults, the lead's answers and code's notes with each reply, but the card that saves the reply did not carry them | H24 hands them out and H26 takes them in |
| 28 | UJ1, UJ6 | The card that fills the page did not mention drafts, notes, how NM checked a reply, why a turn is paused, how many are ahead, or the board's time limits | H7 |
| 29 | All | The page followed the numbers of events, which belong to another file, are written after the work, and may be delayed | Each change the page shows takes the matter's own next number. The event's identifier stands beside it (H7, data) |
| 30 | UJ1, UJ4 | The label register did not know C labels. A worked-out date did not say what it was for, or where its starting date came from, though the accepted screens show both | H23, H50 |
| 31 | UJ6 | Feedback on a draft would have sent the owner the words about the draft, not the draft | H8 and H13 name the draft |
| 32 | UJ3 | The accepted screens have *Answer* and *Agree* beside each question, but nothing carried which question was answered. With two open, "yes" is a riddle | The message names the question (H2, H3) |
| 33 | UJ1 | The store expected the matter's name with the first reply, but the lead was never asked for it | The hand-in gives it. Until then the list shows the first words of the first message (H15, H7) |
| 34 | UJ1 | The lead's view needs the papers it does not have, with why, and export needs a file it already made; the reading card offered neither | H44 |
| 35 | UJ1 | The look at a paper's seal is a paid call that was not saved as a step, so it could have been paid for twice | H22 saves it |
| 36 | UJ7 | Every call at the front door writes an event, but an event had to belong to a turn or a job | Or to a request (H34) |
| 37 | UJ2 | If the sign-in had ended when Send was pressed, going to Google would have lost what was typed, and the files | Signing in again happens in a small window of its own, over the page (part 1, section 7) |
| 38 | UJ6 | The data said a template is a paper "marked as a template", and nothing marked it | The draft names its template. No mark is needed (data) |

### D. On the paths no journey takes

| # | In | What was wrong | Now |
|---|---|---|---|
| 39 | Web search | Official judgments on the web are mostly PDF files. NM would have fetched one and had no way to read it, and nothing said that it must be checked for malware first | A file opened from the web is kept and read as a paper is, its malware check first (H21, H46; part 10, section 4) |
| 40 | The folder | A file that waited because the allowance ran out was to be read "on Continue", but a file in the folder has no turn to continue | It is looked at again every hour (part 6, section 4) |
| 41 | Dictation | If the speech model failed, five minutes of speech were gone | The page keeps the recording until its words are in the box (H53) |
| 42 | Closing | Someone whose confirmation was lost, and who signed in to see whether the account was closed, would have had no answer | Signing in says that the account is being closed (H1) |
| 43 | NM's own jobs | Two jobs, clearing the store and keeping the records, could fail but had no code of their own | `store.clear_failed`, `records.keeping_failed` |
| 44 | NM's own jobs | Old sessions, codes and wrong tries, and an account left half closed, were to be dealt with "by the daily job". But they are in the accounts file, which only the front door writes, and nothing asked the front door to do it. A code would have been kept for ever, and an account could have stayed half closed | A daily job of the front door's own (H61) |

### What was looked for, and does fit

- **A question with no answer leaves nothing open.** The turn ends, and the answer starts the next one (UJ3).
- **A message never loses its turn,** because both are saved in one transaction (UJ1, UJ4).
- **The owner can follow a turn without a word of the matter,** from the email to the line that failed (UJ7).
- **A download needs nothing but what was saved with the reply** (UJ6).

### What this cannot show

It is a trace on paper. It shows whether the cards join, not how long anything takes, nor whether a model reads, searches and writes
well. The tests of section 5 show the first once the parts are built; the measures on test matters show the second.

## 7. What it means for the screens

What the tracing asked of the screens is drawn, and was accepted by the owner on 16 December 2026 (DR-019):
- *[Starting a matter](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-Start):* each file going up, one that is refused, and a connection that comes back in the middle.
- *[All matters, with the archive](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-Matters):* the marks of finding 22. The strip of recent work carries the same marks, on the workspace boards too.
- *[What can happen around a matter](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-Moments):* the plain page of finding 20; the notice after a restore; signing in again over the page; a paper
  read in part; a locked paper; and a paper read after the reply, with *Take it in* (DR-018).

**One accepted board was out of step, and is corrected.** On the [board of pauses and failures](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-States), a locked file stopped the turn. In the design it does
not: the advocate is asked for an unlocked copy, and the turn goes on without that paper. The board now shows Terra's review failing on each try,
which does stop a reply (part 6, section 4).

## 8. The three questions, and the owner's answers

The options are kept as they were put. The owner took (a) for each, on 15 December 2026 ([DR-018](../decisions/DR-018-late-papers-restores-last-days.md)).

**DQ-21. A paper that had to wait is read after NM has replied. What then?**
- *(a) Accepted:* NM says in the conversation that the paper has now been read, and offers a button, *Take it in*. Nothing is spent until the
  advocate asks.
- *(b)* NM starts a new turn by itself.

*Where:* [part-06-turn-runner.md](part-06-turn-runner.md), section 4.

**DQ-22. When NM is restored from a backup, how do deleted matters stay deleted?**
- *(a) Accepted:* each time something is deleted, NM also sends the backup storage a short locked list of what was deleted in the last 30 days:
  numbers only, no names. Restoring applies the list before anyone can sign in.
- *(b)* Nothing more is sent. After a restore, every user is asked to delete again what they deleted since that backup.

*Where:* [data.md](data.md), section 8; 02 sections 8 to 10, AD-12 and AD-19.

**DQ-23. Which last days does the board show?**
- *(a) Accepted:* only those that still hold, as the lead names them. Earlier ones stay in the replies that gave them.
- *(b)* Every one, as DR-014 said, nearest first, with its working.

*Where:* [part-05-matter-store.md](part-05-matter-store.md), H7 and H26; [part-07-engine.md](part-07-engine.md), H15.

01 and 02 now say "UJ1 to UJ10" where they still said "UJ1 to UJ9".

## 9. Traces

| Requirement or decision | Where |
|---|---|
| 02 section 15, journeys on paper | Section 2 |
| 02 section 15, a failure table; 02 section 7 | Section 4 |
| FR-56, FR-57, FR-68, FR-69, DR-014 | The end of section 2 |
| FR-67, AD-10 | Section 4 |
| DR-018 | Sections 2, 6 and 8 |
| DR-019 | The end of section 2; section 4 |
| FR-21, FR-24, FR-31, FR-32, FR-51, FR-62, FR-73 | Sections 2, 3 and 6 |
| The method, point 5: a few journeys end to end | Section 5 |
