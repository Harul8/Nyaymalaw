# 03 Design: part 12, records

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026, as version 1.0 ([DR-024](../decisions/DR-024-design-accepted.md)). Version 1.1 applies [DR-025](../decisions/DR-025-looks-that-find-no-news.md): H34 and section 3. Version 1.2 applies [DR-026](../decisions/DR-026-norton-until-launch.md): section 3. The rule for a health check that goes on failing (section 3) accepted by the owner on 15 December 2026. The outside check is told when an alert cannot be sent ([DR-019](../decisions/DR-019-reuse-connections-and-agreeing.md)). The health check looks at Defender's settings ([DR-020](../decisions/DR-020-defender-on-nms-computer.md)) and at Windows' crash reports ([DR-021](../decisions/DR-021-what-windows-may-send.md)) |
| Date | 16 December 2026 |
| Part of | [03 Design](README.md) |
| Built on | 02 section 3 (part 12), section 7, AD-10; [data.md](data.md), section 5.3 |

*Why this part exists: nothing may fail silently (FR-67). Records is how every failure leaves a trace, how the owner reads
one turn from end to end, and how the owner is told at once when something needs them.*

## 1. Purpose

- **It owns:**
  - the records file ([data.md](data.md), section 5.3);
  - the event log of every turn and job;
  - the outgoing-data log;
  - the watchdog, which finds steps that never ended;
  - the health checks;
  - alerts to the owner;
  - the monthly totals.
- **It never holds matter words.** Its records have no field where words could go ([data.md](data.md), section 6).
- **It runs in both programs.** Like the gateway (DR-008), its writing code is shared code. Every part, in either program,
  writes its events through it. The watchdog and the health checks run in the web server. The jobs that keep the records
  run in the worker (H40).

## 2. Cards

Every card here is at version 1. The rules every write follows are those of the matter store's section 2.1, points 2 to 7
([part-05-matter-store.md](part-05-matter-store.md)). Records add one: an event that cannot be written goes to the program's
own emergency file ([data.md](data.md), section 3, rule 6). It is never dropped.

**H34. An event**

| | |
|---|---|
| Used by | Every part, in either program |
| Purpose | Record that a step started or ended, and how (AD-10, points 1 to 3). |
| Input | All strict; there is no free field. The event's own identifier, which the caller makes first. The turn, the job or the request it belongs to, and the step's stable name. The reading of a paper belongs to the turn the paper was sent to, so the console shows the two together; that of a file in the advocate's own folder is a job. The part and the agent. The model and the approved version's fingerprint, if a model was called. *Start* or *end*. For a start: the step's bound, in seconds, from its card. For an end: the outcome (done, paused, refused, stopped or failed) and its code. Tokens, cost and how long it took. The account and the matter, as numbers only. Labels, where useful. For a failure: the kind of error and the place in the code, never the error's message. |
| Task | Takes the time from NM's one clock ([shared.md](shared.md), section 1), and writes the event. |
| Output | Written. A progress line for the advocate carries the same identifier (AD-10, point 10). *The caller makes it, because the line is saved first, with the work, and must not wait for the records file, which may be busy or closed.* |
| Failures | `records.unwritable`, after which the event goes to the emergency file. `handover.refused` for a field that does not fit. |

*Why the error's message is not kept:* a message can quote the data that caused the error, and that may be the words of a
matter. The kind of error and the place in the code are enough to find the fault, and they carry no words.

**A look that finds no news is not recorded (DR-025).** NM looks for work and for news all day. A call that only looks writes its end when it finds some or when it fails, and nothing
otherwise.

**H35. Outgoing data**

| | |
|---|---|
| Used by | Gateway, in either program |
| Purpose | Record what went where, for every call that leaves NM (FR-35). |
| Input | All strict, as [data.md](data.md), section 5.3, gives them. A web search appears by its number only (DD-3). |
| Task | Writes the entry, including for a call that was refused or failed. |
| Output | The entry's number. |

**H10. Turns and failures**

| | |
|---|---|
| Used by | Owner's console |
| Purpose | Let the owner see what NM did, what it cost and what went wrong, without seeing any matter (FR-37, FR-57, FR-67). |
| Input | The owner's account *(strict)*. What is wanted *(strict)*: the turns over a period, narrowed to an account, a matter, a state or a code; one turn's timeline; failures over a period, or with a given code; a day's summary; costs over a period, by day, model, account, matter or turn; an account's monthly totals; the outgoing-data log over a period, or for one processor; the alerts sent and not sent; each health check's last answer; what the owner did in the console over a period. |
| Task | Returns the events asked for, in order. Each code comes with its plain meaning from the one list ([shared.md](shared.md), section 5), and each step with its plain name, which is kept beside its stable name in the code. |
| Output | As asked. One turn reads from end to end across both programs and the gateway, because every event carries the turn's number (AD-10, point 6). Accounts and matters are given by number only; the console puts the names beside them ([part-03-owners-console.md](part-03-owners-console.md)). |
| Failures | Any account other than the owner's is refused (`access.not_yours`). |

**H54. Check the balances**

| | |
|---|---|
| Used by | The turn runner, each day, after H40 |
| Purpose | Find any account whose balance does not agree with the recorded costs of its calls (FR-73, DR-015). |
| Input | None. |
| Task | For each account, adds up the recorded cost of the calls charged since the last check, and compares it with what came off the balance in that time ([part-11-gateway.md](part-11-gateway.md), section 4). |
| Output | The accounts that differ, and by how much. |
| Failures | `records.balance_differs`: the owner is emailed. Nothing is changed by itself; the owner can put it right with *Correct* (H11). |

*Why the cost is kept twice:* the balance has to be read before every model call, so it must be one number on the account, not
a sum over a year of events. The events stay the full account of where it went, and this check keeps the two honest.

**H36. A health check**

| | |
|---|---|
| Used by | Records asks; every part answers |
| Purpose | Find a part that has stopped working before an advocate does (AD-10, point 8). |
| Input | None. |
| Task | The part checks itself and answers. Each part's file says what it checks. Records checks the free disk space, the age of the last good backup, that the data folder is where [data.md](data.md), section 2, says, that the malware checker's list of known malware is not old (section 5), and that Windows' Defender is live and set as [part-09-paper-reader.md](part-09-paper-reader.md), section 3.1, says (DR-020), and that Windows' crash reports are set as [data.md](data.md), section 2, says (DR-021). What cannot be read counts as *not working*. |
| Output | *Working*, or *not working* with its code; and the measure, where there is one, such as the free space. |
| Bound | 10 seconds. No answer counts as *not working*. |

Every part provides this card, in the shape above. That is why the map says its card is in every part.

**H40. Keep the records**

| | |
|---|---|
| Used by | The turn runner, each day; the accounts job (H61), for one account |
| Purpose | Remove what has passed its year (FR-61), and keep each account's monthly totals (FR-57). |
| Input | None; or an account whose monthly totals are to go, because it was closed. |
| Task | Adds each day's events to each account's monthly totals, once per day, marking the day as added ([data.md](data.md), section 5.3). Then removes events, outgoing-data entries and alerts older than a year. |
| Output | Days added, and entries removed. |
| Failures | `records.keeping_failed`: tried again; the owner is emailed. |

## 3. Stages and rules

**The watchdog (AD-10, point 2).**
- It runs every minute in the web server, and once whenever either program starts.
- It looks for any step whose start event has no end, and whose own bound has passed.
- It writes `step.ended_without_record` for each step it finds, and the owner is emailed.
- It does not restart the turn. The turn runner resumes turns whose hold ran out, from their last save (H48). The watchdog
  makes sure the failure is recorded, whatever caused it.

**Alerts (AD-10, point 7).**
- A failure whose code says the owner is emailed ([shared.md](shared.md), section 5) is sent at once, through the gateway
  (H32). The mail carries the code, its meaning, the time and how many times it happened. It holds no matter words and no
  link.
- If the same code repeats within an hour, one more mail goes at the end of the hour with the count, so a repeating fault
  does not flood the owner's inbox.
- **A health check that goes on failing is one failure,** not a new one every five minutes. The owner is mailed when it starts, once a day
  while it lasts, and when it works again. Each check is counted apart from the others. *Why: every check shares one code. Without
  this, an old backup would send a mail every hour all night, and a worker that stopped meanwhile would be hidden inside that
  mail's count.*
- A mail that cannot be sent (`gateway.mail_failed`, `gateway.connection_opened`) is tried again. Every alert not sent is shown at the top of the
  console, and is named in the next mail that does go.
- **An alert that has waited too long unsent** (section 5) makes NM tell the outside check that it is not working (H37), and that check emails the
  owner from outside (DR-019). *Why: what stops NM's work can also stop its mail, as when something on the computer opens both connections. Without
  this, nobody would be told.* Once the alert has gone, NM answers as before.

**Health checks (AD-10, point 8).**
- They run every five minutes in the web server.
- They cover the worker, the gateway's reach to the provider, the malware checker and the age of its list, the PDF converter (part 4), the
  tunnel, free disk space, the age of the last backup, the data folder's place, and
  Windows' Defender and its crash reports being set as part 9, section 3.1, and [data.md](data.md), section 2, say. Until Defender is in Norton's place (DR-026), the check looks only that
  an antivirus program is live and watching.
- Each writes an event. A check that fails writes `health.check_failed`, and the owner is emailed.
- The check of the worker has a sign of life of its own to look at, and not the worker's events: a worker with nothing to do writes none (DR-025).
- The outside check (H37) covers what no check on the computer can: that the computer itself is off.

**The daily summary** is on the console's first screen, Today, built from the day's events
([part-03-owners-console.md](part-03-owners-console.md), section 3.1). Nothing is mailed for it.

**No failure caught and ignored (AD-10, point 5).** A check reads NM's code. Every place that catches an error must either
record an event with a code, or pass the error on. A place that does neither fails the check. Any error that reaches the top
of a program without a code is recorded as `unclassified`, with its kind and its place in the code, and the owner is emailed.

**The emergency files.**
- Each program has its own, which no other program writes.
- When the records file can be written again, the entries are moved across in order and the file is emptied.
- The owner is emailed when the move-across starts and when it ends.

## 4. Failures

| Code | When | What happens |
|---|---|---|
| `step.ended_without_record` | The watchdog finds a step with no end | Recorded; the owner is emailed; the turn runner resumes the turn |
| `health.check_failed` | A health check fails | Recorded; the owner is emailed; the check repeats |
| `records.unwritable` | The records file cannot be written | Events go to the emergency file; the owner is emailed |
| `records.keeping_failed` | The daily job on the records failed (H40) | Tried again; the owner is emailed |
| `unclassified` | An error with no code of its own | Recorded with its kind and place; the owner is emailed |
| `gateway.mail_failed` | An alert could not be sent | Tried again; shown in the console |

## 5. Settings

| Setting | Starting value | Why | Measured by |
|---|---|---|---|
| How often the watchdog runs | Every minute | A step left open is found within minutes of its bound | Crash tests |
| How often the health checks run | Every five minutes | "Every few minutes" (AD-10); cheap checks | Their own events |
| The window for repeated alerts | One hour | One mail per fault, then a count | Alert tests |
| How long an alert may wait unsent before the outside check is told | One hour | Long enough for a short break in the mail, short enough for a working day | Alert tests |
| How often a health check that goes on failing is mailed again | Once a day | Enough to remind, too few to be ignored | Alert tests |
| Free disk space that raises an alert | Below 10 GB | The library copy alone takes about 15 GB (02 section 9), and the store grows | The store's measured growth |
| Age of the last good backup that raises an alert | Over 26 hours | A daily backup, with two hours' grace | The backup's own events |
| Age of the malware checker's list that raises an alert | Over 3 days, as the archive | A checker with an old list still says "clean", so nothing else would show it | The list's own dates |
| How long records are kept | One year | FR-61 | — |

## 6. Running it alone

- **What it needs:** a folder on the disk and NM's clock, set by the test.
- **The stand-in it offers:** records held in memory. It refuses any event that does not fit the card, so a part that tries
  to put words into an event fails its own tests at once. It can be told to be unwritable, to test the emergency file.

## 7. Tests

- **No words, ever.** The made-up phrase test of [data.md](data.md), section 6, run across both programs, the gateway and the
  emergency files.
- **Every failure reaches the right person.** Each failure in 02 section 7 is caused on purpose. It must produce its code, an
  event, and the alert or message [shared.md](shared.md) says (02 section 15).
- **A killed step is found.** A program is killed during a step. The watchdog records it within its interval after the
  step's bound, and the owner is emailed.
- **An unknown error is reported** as `unclassified`, with its kind and its place in the code, and without its message.
- **One turn, end to end.** A turn's events from the web server, the worker and the gateway read in order under one number.
- **Alerts.** One mail per fault, then one with a count; nothing in the mail but the code, its meaning, the time and the
  count. A mail that fails is retried and shown in the console. A health check failing all night sends one mail, a second check failing
  in that time sends its own, and each sends one when it works again.
- **No way to mail.** With mail refused for over an hour, H37 says that NM is not working; once the mail has gone, it says that it is.
- **The emergency file.** With the records file made unwritable, events go to each program's own file, and move across in
  order afterwards. None is lost or doubled.
- **Keeping.** With the clock set forward, a year's records are removed, and the monthly totals stay. Run twice, the totals
  job adds each day once.
- **The code check** finds a catch that neither records nor passes on its error, and a step with no plain name.

## 8. Reuse

02 section 12 names no candidate for this part. While part 3 was written, one was found: `Archived/nm/arrive/admin_checks.py`, lines 100
to 112 and 140 to 152, which read the free disk space and the age of the malware checker's list. It is taken (DR-019; [reuse.md](reuse.md), section 3.3).
The rest is new.

## 9. Done

The part counts as built when:
- every card works as written, checked on both sides;
- the tests in section 7 pass;
- the stand-in agrees with the real part;
- the time an event write takes has been measured (AD-10).

## 10. Traces

| Requirement or decision | Where |
|---|---|
| FR-29, FR-67, AD-10 | H34; section 3 |
| FR-35 | H35 |
| FR-37, FR-57 | H10; H40 |
| FR-61 | H40 |
| Q-2 | H34 (no free field); section 7 |
| Q-6 | Sections 3 and 7 |
