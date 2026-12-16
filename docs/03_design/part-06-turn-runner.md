# 03 Design: part 6, the turn runner

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026, as version 1.0 ([DR-024](../decisions/DR-024-design-accepted.md)); its words are draft 0.8's. DQ-21 accepted ([DR-018](../decisions/DR-018-late-papers-restores-last-days.md)). H6 and updates changed by DQ-29 ([DR-019](../decisions/DR-019-reuse-connections-and-agreeing.md)) |
| Date | 16 December 2026 |
| Part of | [03 Design](README.md) |
| Built on | 02 section 3 (part 6), sections 6 and 7, AD-7, AD-8, AD-13, AD-20 |

*Why this part exists: the owner's condition on AD-7 is that no turn is lost and no paid work is lost. The turn runner is
where that condition is kept. It decides which turn runs when, carries Stop and Continue, stops a runaway turn, and brings
every interrupted turn back to where it was.*

## 1. Purpose

- **It owns:**
  - the worker program's work loop;
  - which waiting turn starts next, and how many run at once (AD-20);
  - Stop, Continue and the safety stops (AD-8);
  - resuming turns after a crash, a restart or a pause;
  - starting the reading of papers as they arrive (02 section 6, step 2);
  - starting NM's own jobs on their schedules (H38, H40).
- **It never:**
  - answers a web request;
  - does legal work, which is the engine's;
  - keeps a turn only in its memory. Every turn is a record in the store (H48), so a restart loses none (AD-7).
- **It runs in the worker program** (AD-7).

## 2. How a turn runs, and how it resumes

This is the heart of the part, so it comes before the cards.

**A turn is run by running the engine for it** (H15). The engine works in steps, each with a stable name
([shared.md](shared.md), section 2), and saves each paid step as it finishes (H28).

**Resuming a turn means running it again from its start.**
- Every step that was already saved returns its saved result at once, with no model call (H28, *find*).
- The first step not saved is where the work carries on.
- A resumed turn and a fresh one therefore run the same code. There is no separate path for resuming, which would be
  rarely used and so rarely tested.

**For this to work, a step must see on resuming exactly what it saw the first time.** So everything a step uses that could
change is saved with it:
- the date it worked from;
- the library's version;
- the approved versions of instructions, which the turn runner asks for when a turn starts or carries on (H12);
- the inbox entries it read (H16 gives the same entries to the same step).

A step resumed days later then repeats nothing and contradicts nothing. A new step, after the resume, uses today's date.
This rule binds the engine too, and its file repeats it.

**If NM was updated in between** (02 section 7), a saved step whose version stamp no longer matches is converted explicitly
where its file says how. Otherwise the turn pauses with `store.version_mismatch`, and the advocate is told plainly that the
step must start again. A saved step is never read as if it matched when it does not.

**Before each step, the engine asks the turn runner whether it may go on** (H49). That one question covers:
- whether the advocate has pressed Stop;
- whether a safety stop has been reached;
- renewing the worker's hold on the turn.

**What a resume does with orders already given.** The lead's orders to search agents are saved before any agent starts (02
section 7, rule 1). On a resume, orders already given are carried out first. The lead reads any new message at its next
round.

## 3. Cards

Every card here is at version 1. The rules every write follows are the matter store's, section 2.1
([part-05-matter-store.md](part-05-matter-store.md)).

**H4. Queue a turn**

| | |
|---|---|
| Kind | A record: the front door writes it, the turn runner reads it |
| Purpose | Say that a matter has work for NM: a new message with no open turn. |
| What it holds | The matter and the account; the entry that started the turn; its state, *waiting*; when it was queued ([data.md](data.md), section 5.1). |
| Who writes it | The matter store, inside H3: the message and its turn are saved in one transaction. |
| Rule | **A matter has at most one open turn:** one that is waiting, running, paused or stopped. A message to a matter that has an open turn goes to that turn's inbox. If that turn was paused or stopped, the message also continues it, as Continue would. |

*Why a message continues a stopped turn:* an advocate who presses Stop and then writes a correction wants NM to carry on with
the correction (FR-21, FR-22). Starting a new turn instead would leave the stopped turn's paid work unused (FR-32).

**H6. Stop and Continue**

| | |
|---|---|
| Used by | Front door |
| Purpose | Let the advocate stop NM at any time, and continue later (FR-22). |
| Input | The account and the matter; *stop* or *continue* *(strict)*; the request number. |
| Task | *Stop:* marks the matter's open turn *stopped*, in one transaction (H48). From that moment the page shows it stopped, no new step starts, and no new page of the matter's papers is read. Calls already under way finish, and their results are saved, because they are paid for either way (02 section 6). *Continue:* marks a paused or stopped turn *waiting*. It takes its place in line by when Continue was pressed. The matter's papers that are *waiting* go back to be read, and the turn waits for them as it does at its start (section 4). Its safety stops start again from zero; its cost totals and each step's resume count carry on (AD-8). |
| Output | The turn's state. |
| Failures | `handover.refused` if the matter has no open turn, or the turn is already in the state asked for. `turn.step_repeats` for *continue*, if the turn waits for the advocate to write (section 4); the page then offers the message box, not Continue. `access.allowance_used` for *continue*, if nothing is left. `access.terms_changed` for *continue*, if a new version of a text waits for the user's yes (part 2, section 3.9); the front door looks before it passes the request on. `access.not_yours`. |

**H49. May I go on?**

| | |
|---|---|
| Used by | The engine, before each step; the paper reader, before each page |
| Purpose | One check before each step: Stop, the safety stops, and the worker's hold. |
| Input | The turn, or the paper being read; the worker's hold; the name of the step about to start *(all strict)*. |
| Task | 1. Renews the worker's hold (H48). If another has claimed the turn or paper since, or the matter was deleted, answers *stopped*. 2. If the turn is stopped, or the turn the paper was sent to is, answers *stopped*. For a paper, the check ends here: the safety stops are a turn's. 3. Compares the turn's counts since the last Continue with the safety stops (section 6). If one is reached, marks the turn *paused* with `turn.safety_stop` and answers *paused*. 4. Counts the step's attempts. If they pass the limit, answers *give up* (section 4). 5. Otherwise answers *go on*. |
| Output | *Go on*, *stopped*, *paused* or *give up*. |
| Bound | A fraction of a second: one read and one write of the turn's record. |

*The safety stops are never mentioned to a model* (AD-8). The engine sees only the answer, and stops; the model is not told
why.

**H36. A health check** (the shape is in [part-12-records.md](part-12-records.md))

The worker answers *working* if its work loop has run within the last minute. With it go the number of turns running and
waiting, and the papers waiting to be read.

## 4. Stages and rules

**A turn's states.**

| From | To | When |
|---|---|---|
| *waiting* | *running* | A worker claims it (H48), by the order below, and no instructions are waiting for the owner |
| *waiting* | *stopped* | The advocate presses Stop before it starts |
| *running* | *done* | The reply is saved (H26) |
| *running* | *paused* | A failure with a code pauses it, such as `gateway.provider_temporary`, `turn.safety_stop`, `access.allowance_used` (DR-015), `access.suspended`, `turn.step_repeats`, `store.write_failed` or `unclassified`. The advocate is told why, in plain words |
| *running* | *stopped* | The advocate presses Stop |
| *running* | *waiting* | The worker's hold runs out (a crash), or the worker is being restarted on purpose, or a version of the instructions it needs was withdrawn (`gateway.instructions_not_approved`). The turn keeps its place in line |
| *paused* or *stopped* | *waiting* | Continue, or a new message from the advocate |
| Any of these but *done* | *done*, with no reply | The advocate deletes the matter. The turn's record goes with it |

**Which turn starts next (AD-20).**
- Up to a set number of turns run at once (section 6).
- One account may hold only part of those places, so no one waits behind another's many matters.
- The next turn to start is the one that has waited longest, among accounts below their share.
- While a turn waits, the page shows that it is waiting and how many are ahead (FR-65).

**Papers before the turn.**
- Papers are read as they arrive, apart from turns, a set number at a time (section 6).
- Reading a scan is paid work, so it is saved page by page, as any step is (H28). A reading cut off halfway carries on from
  its last saved page.
- **The store keeps the list of papers to be read,** as it keeps the turns (H48). The turn runner takes the next one, claims it, and
  holds it while it is read. After a crash the hold runs out, and the reading goes on from its last saved page. The papers of a stopped turn
  are passed over until it continues.
- A turn starts once every paper sent with its messages has finished its check and its reading, or is marked as waiting,
  with the reason (FR-60).
- The lead is told which papers it does not have, and why. It never goes on as if they did not exist (Q-3).
- **A paper that waits is tried again:**
  - when the AI service was busy, after a few minutes, then less and less often for a day (section 6). After that it is *not read*, and
    the advocate is told that they can send it again;
  - when the malware checker was down, as soon as it answers again;
  - when the account had no allowance left, or was suspended, with Continue or the advocate's next message. A file in the advocate's own
    folder has no turn to continue, so it is looked at again every hour; looking costs nothing.
- **Continue sends every waiting paper of the matter to be read first,** and the turn waits for them as it does at its start. *Why: without
  this, a turn paused because the allowance ran out while a paper was being read would go on without that paper.*
- **A paper sent while a turn runs** is read at once. The lead is told at its next round that it is being read, and again when it has
  been (H16). The reply is not saved until it has been read, or is marked with why not ([part-07-engine.md](part-07-engine.md), section 2.4).
- **A paper that is read only after NM has replied** (DR-018). The page says in the conversation that the paper has now been read, and offers
  *Take it in*: a message that names the paper, which starts a turn like any other. The list of matters shows that something waits. Nothing is
  spent until the advocate asks. Any other message does the same, because the lead sees every paper of the matter, and the offer then goes.

**Steps that keep failing (02 section 7; C4).**
- Each time a step starts again after failing or being cut off, its attempt count goes up (H28).
- Past the limit, H49 answers *give up*, and the turn pauses with `turn.step_repeats`. The advocate is told plainly that NM
  cannot get past this step, and why. The owner is emailed.
- After that, Continue does not replay the step:
  - a search agent's step is recorded as *failed* in the research ledger, and the lead carries on without it;
  - if it is the lead's own step, the turn stays paused until the advocate writes again. Their message gives the lead a new
    round;
  - the same if it is Terra's reading of a reply. A reply that FR-25 names is never shown without that reading. It is kept, and the owner,
    who is emailed, can see what stops it;
  - if it is the other side's case (H18), or the look at a paper's seal (H22), the lead is told that it could not be had, and carries on
    without it;
  - if it is one page of a paper, that page is marked as not read, with why, and the paper is *read in part*.

**Restarts.**
- *Planned* (an update, 02 section 9):
  1. The worker stops starting new steps.
  2. It lets calls under way finish, and saves them. The longest a call may take is the gateway's bound, so this ends.
  3. It puts its running turns back to *waiting*, in their places.
  4. It stops. After the restart, those turns carry on by themselves; no one has to press Continue.
- *An update that sends matter material to a service the accepted words do not name* (DR-019) is installed only once no turn is under way or in line. The installation
  looks, and waits. *Why: those turns were asked for under the earlier words. A paused turn needs no such care, because its user accepts the new words before Continue.*
- *Unplanned* (a crash, a power cut): the worker's holds run out. When it starts again, it finds those turns (H48) and puts
  them back to *waiting* in their places. The watchdog records each step left open (`step.ended_without_record`).
- *A computer that slept.* On waking, the worker finds that its own holds have run out. It does not go on where it was: it claims each
  turn again, like any other, and an answer that comes back for the old claim is kept as a saved step, never as a second reply (H48).

**A matter deleted while NM works on it.** H49 answers *stopped* before the next step or page, and nothing more starts. A call already under
way finishes. Its cost is recorded and comes off the balance, but nothing of it is saved. The turn is over, and is never taken up again.

**While new instructions wait for the owner (DR-016).**
- Before it starts a turn, the turn runner asks which version each job uses (H12). If any job's version is not approved, no turn starts.
- Turns stay *waiting*, in their places. The page says that NM is being updated, and messages are still taken.
- Papers go on being read, unless it is the instructions for reading or translating that wait.
- Once the owner approves, the turns start by themselves, in their order. No one has to press Continue.

**NM's own jobs.**
- The turn runner starts each job on its schedule ([data.md](data.md), sections 7, 8 and 12): the backup, deleting,
  archiving, clearing (H38), keeping the accounts (H61), keeping the records (H40) and checking the balances (H54).
- Like the jobs themselves, the schedule keeps no state of its own. When a job last ran well is read from its events.
- A job missed while the computer was off runs as soon as NM starts.
- Jobs do not take a turn's place.

## 5. Failures

| Code | When | What happens |
|---|---|---|
| `turn.safety_stop` | A turn reaches a safety stop | The turn pauses; Continue resets the stops |
| `turn.step_repeats` | A step fails past its limit | The turn pauses; Continue does not replay the step; the owner is emailed |
| `step.ended_without_record` | A step was left open by a crash | Recorded by the watchdog; the owner is emailed; the turn resumes from its last save |
| Any code from the engine, the gateway or the store | During a step | The turn pauses with that code |
| `unclassified` | An error with no code of its own reaches the turn runner | The turn pauses; the owner is emailed |

What the advocate is told for each is in [shared.md](shared.md), section 5.

## 6. Settings

The safety stops must sit well above what normal turns use (AD-8). There is no measured turn of the new engine yet. For
reference, turns of the earlier engine measured in November 2026 cost from about US$0.10 to US$0.64, and one took about 25
minutes. The starting values below sit well above that, and are set again from the first measured runs.

| Setting | Starting value | Why | Measured by |
|---|---|---|---|
| Turns at once | 4 | The owner's computer and the provider's rate limits (AD-20) | The load test of 50 users (02 section 15) |
| Places one account may hold | 2 | No one waits behind another's many matters | The load test |
| Papers read at once | 2 | Reading scans uses the same provider as turns | The load test |
| How often the worker looks for new work | Every second | A turn starts at once when there is a place | The time from send to start |
| How long the worker's hold lasts unless renewed | 2 minutes | Long enough for a slow model call; short enough that a dead worker's turn resumes soon | Crash tests |
| How often the hold is renewed | Before each step, and every 30 seconds during a long call | The hold never runs out while the worker lives | Crash tests |
| Safety stop: model calls since the last Continue | 300 | Well above a normal turn | The first measured turns |
| Safety stop: cost since the last Continue | US$3 | Well above a normal turn | The first measured turns |
| Safety stop: time running since the last Continue | 60 minutes | Well above a normal turn; time spent waiting does not count | The first measured turns |
| Safety stop: the lead's rounds since the last Continue | 40 | A lead going round in circles | The first measured turns |
| Attempts before a step is given up | 3 | A temporary failure passes in one or two; a lasting one fails every time | Failure tests |
| How long a planned restart waits for calls under way | Until they finish: at most 10 minutes, the gateway's bound for a call | A call cut off is paid for and lost, and must be paid for again (FR-32) | Restart tests |
| When a paper is tried again, after the AI service was busy | After 5 and 30 minutes, then every hour for a day | Most busy spells are short. After a day, the advocate should know | How long papers wait |

## 7. Running it alone

- **What it needs:**
  - the matter store's stand-in;
  - records' stand-in;
  - NM's clock, set by the test;
  - an engine stand-in that runs set steps and can be told to fail, hang, take long, or ask to give up;
  - a paper reader stand-in.
- **The stand-in it offers:** answers H49 with set answers (*go on*, *stopped*, *paused*, *give up*), so the engine can be
  tested against each; and carries out H6 on the store's stand-in.

## 8. Tests

- **Crash at every save point (02 section 15).** With the scripted model, a crash is forced at each save point of a turn.
  The resumed turn must end exactly as an uninterrupted one, and the scripted model must count no call made twice.
- **Stop.** The page shows *stopped* at once. No new step starts. Calls under way finish and are saved. Continue redoes
  nothing.
- **A message after Stop** continues the stopped turn, with the message in its inbox. No second turn opens for the matter.
- **Safety stops.** Each one, when reached, pauses the turn with `turn.safety_stop`. Continue resets the stops, and the cost
  totals carry on.
- **A step that always fails** is given up after its attempts. Continue does not replay it. A search step's outcome is
  *failed* and the lead carries on. A lead step waits for the advocate's next message.
- **Fair places.** One account with ten matters holds no more than its places, and other accounts' turns start. Waiting turns
  start in order, and the page shows how many are ahead.
- **Papers first.** A turn starts only once its papers are read or marked waiting, and the lead is told which it does not
  have.
- **Waiting for the owner.** With a version not yet approved, no turn starts and messages are still taken. On approval the turns start
  in their order.
- **Restarts.** A planned restart puts turns back in their places, and they carry on by themselves. A killed worker's turns
  are found and resumed when it starts again.
- **Papers that waited.** The allowance runs out on page 5 of 9. After more is given, Continue reads pages 6 to 9, and only then does the turn
  start. A busy service is tried again by itself. A paper sent during a turn is in the reply.
- **Stop while a paper is read.** The page under way is kept, the next is not read, and Continue goes on from it.
- **Asleep.** A worker paused for longer than its hold, while a second claims the turn: one reply is saved, and no finished call is made
  twice.
- **Deleted at every point.** The same turn is run many times, and its matter deleted before a different step each time. Nothing is saved afterwards, no file is left, and
  nobody is emailed.
- **Jobs.** Each runs on its schedule. A job missed while the computer was off runs when NM starts.
- **A step resumed later sees what it saw.** A step saved on one date and replayed on a later date returns its saved result,
  and a new step after it uses the later date.
- **Load (02 section 15).** The turns of 50 users, with the scripted model, set the number of turns at once and show how
  long a turn waits.

## 9. Reuse

Inspected in [reuse.md](reuse.md), section 3.6. Taken (DR-019): `app/activity.py`, which knows what is at work and lets NM stop in an orderly way.
`step_jobs.py` and `step_worker.py` are guides: the rule for who is next, and how often a worker says that it is alive. Their line of waiting
work was kept in memory, and NM's is in the store (AD-7).

## 10. Done

The part counts as built when:
- its cards work as written, checked on both sides;
- the tests in section 8 pass, the crash test at every save point above all;
- the stand-in agrees with the real part;
- the load test has set the number of turns at once.

## 11. Traces

| Requirement or decision | Where |
|---|---|
| FR-21, AD-13 | H4 (a message continues the open turn) |
| FR-22 | H6 |
| FR-29, FR-65, AD-20 | Section 4, which turn starts next |
| FR-32, AD-7, AD-8 | Section 2; H49; section 4, restarts |
| FR-60, Q-3 | Section 4, papers before the turn |
| FR-61, FR-62, FR-63 | Section 4, NM's own jobs |
| FR-67 | Section 5 |
| Q-7 | The safety stops (section 6) |
