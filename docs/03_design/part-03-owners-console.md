# 03 Design: part 3, the owner's console

| | |
|---|---|
| Status | Draft 0.1, for the owner's review. DQ-14 to DQ-17 proposed (section 12) |
| Date | 15 December 2026 |
| Part of | [03 Design](README.md) |
| Built on | 02 section 3 (part 3), sections 8 and 10; AD-10, AD-15; [DR-009](../decisions/DR-009-data-decisions.md), [DR-013](../decisions/DR-013-payment-in-version-2.md), [DR-015](../decisions/DR-015-sign-in-codes-and-allowance.md) |

*Why this part exists: the owner answers for NM, but must never need to open a matter to do so. The console is where they see
what NM did, what it cost and what went wrong, and where they make the few decisions that are theirs. It has to be enough. If it
were not, the only way to find a fault would be to look inside someone's matter.*

## 1. Purpose

- **It owns:**
  - what each of the owner's screens holds, put together from the parts that keep the facts;
  - the joining of numbers to names. Records knows an account only by its number, and the front door knows whose number it is.
    The console is the only place the two meet;
  - the path every act of the owner's takes.
- **It never:**
  - opens a matter. The only words of a matter it shows are feedback an advocate chose to send (FR-64);
  - keeps anything of its own. Every fact it shows is read from the part that owns it, and every decision is saved by the part
    that acts on it;
  - does anything by itself. It shows, and the owner decides.
- **It runs in the web server.** Like everything else there, it is reached only through the front door (part 2).

## 2. Cards

### 2.1 What every card here shares

1. **The front door decides who may ask.** A request reaches the console only if the session is the owner's and the console is
   open (H57, [part-02-front-door.md](part-02-front-door.md)). Each card the console then uses checks the owner's account again for
   itself.
2. **Anyone else gets the answer of an address that does not exist.** It is recorded as `access.not_yours`, and the owner is
   emailed.
3. **Missing is never shown as nothing.** If one source cannot be read, its block says so, and the rest of the screen stands. A
   screen that showed "0 failures" because the records could not be read would be the silent failure FR-67 forbids.
4. **Every block says when it was read,** in Indian time. A day runs from midnight to midnight in India.
5. **No words of a matter, except in Feedback.** A check reads every other answer before it leaves and refuses one that has a field
   where such words could sit.
6. **Nothing is left behind in the browser.** Every answer tells the browser not to keep a copy, and addresses carry numbers only,
   never a name or an email address.
7. **Every call writes its start and end as events** (H34), so what the owner opened and did is itself on record for a year.

### 2.2 The cards

**H58. See the console**

| | |
|---|---|
| Used by | Web page, through the front door |
| Purpose | Give one screen of the console what it shows (FR-37, FR-54, FR-57, FR-64, FR-67, FR-72). |
| Input | All strict. Which screen: *Today, Turns and failures, Accounts, Instructions* or *Feedback*. What is chosen on it: a period, an account, a matter's number, a turn, a state, a code, a processor. |
| Task | Asks the parts that keep the facts: records (H10), the front door (H11), the gateway (H12) and the matter store (H13). Puts each account's name beside its number. Sends back what section 3 says the screen shows. |
| Output | The screen's blocks, each with when it was read, or that it could not be read and why. |
| Failures | Those of the cards it asks, each kept to its own block; `access.console_closed`. |
| Side effects | None. Looking changes nothing. |
| Bound | 2 seconds for a screen. To be measured with a year of records. |

**H59. Act from the console**

| | |
|---|---|
| Used by | Web page, through the front door |
| Purpose | Carry out one decision of the owner's (FR-36, FR-57, FR-72). |
| Input | Which act, and on what *(strict)*: *suspend, lift, give, plan* or *correct*, with the account; *joining*; *approve* or *withdraw*, with the fingerprint as it was shown. The figures the act needs *(strict)*. A note saying why *(free, required)*. The request number. |
| Task | Section 4. Then hands the act to the part that owns it: the front door for accounts and joining (H11), the gateway for instructions (H12). |
| Output | The new state, as that part saved it. |
| Failures | Those of H11 and H12; `access.console_closed`; `handover.refused` for a missing note or a figure that does not fit. On any failure nothing has changed, and the page says so. |
| Side effects | As the card it uses. |
| Bound | 2 seconds. |

**Cards it uses:** H10 (records), H11 (front door), H12 (gateway), H13 (matter store), H34 (events) and H36 (its own health check:
it answers *working* if each of those four answers).

## 3. The five screens

Part 1 lists the screens and keeps the archive's look ([part-01-web-page.md](part-01-web-page.md), section 3.4). This section says
what each one shows, and why.

### 3.1 Today

*Why it is the first screen: the owner should learn in a few seconds whether anything needs them. Without it they would have to open
every other screen to find out.*

- **Needs you.** What is true at this moment and waits on the owner: a health check that is failing; an alert that could not be
  emailed; a new version of the instructions waiting for approval; an account whose balance does not agree with its costs; the day's
  new accounts all taken. Below them, the failures emailed in the last 24 hours. Each opens the place to look. When nothing waits,
  it says so.
- **Is NM working?** Each health check, its last answer and when; how many turns are running and how many are waiting; how full the
  disk is; how old the last good backup is.
- **The day.** This is the daily summary of AD-10: how many turns there were and how each ended; how long they took, in the middle and
  for the slowest tenth; the cost, by model; failures by code, each with its plain meaning; new accounts; feedback received; and what
  the owner did. Any earlier day within the year can be opened the same way.

*Nothing has to be ticked off.* An item leaves "Needs you" when it stops being true, not when someone dismisses it. So a fault cannot
be hidden by a careless press.

### 3.2 Turns and failures

*Why: FR-37 asks that the owner can see why a turn stopped without running it again (UJ7).*

- **The list of turns,** newest first: when, whose account, the matter's number, how it ended or that it is still open, how long it
  took, its cost, and whether anything failed. It can be narrowed to a period, an account, a matter, a state or a code. When an
  advocate writes "something went wrong on Tuesday afternoon", the owner finds the turn by the account and the time, and never needs
  to know what the matter is about.
- **One turn, from end to end.** One line for each step, in order, across the web server, the worker and the gateway. Each has its
  plain name, when it began, how long it took, the model and the version of its instructions where one was called, its cost, and how it
  ended. Work done side by side, such as three search agents, is shown under the step that asked for it. A failure is marked in its
  place, with its meaning, what happened next, and where in the code it arose. What left NM in that step is shown beside it: to whom,
  what kind of material and how much.
- **Copy for diagnosis.** One press copies the turn's lines, the codes, the places in the code and the version stamps, with no name and
  no email address. The owner can hand that to whoever is mending NM, an AI coding assistant included, because it holds no word of the
  matter.
- **Failures by code,** over a period: how many, the first and the last, the meaning and what NM does about it. The code in an alert
  can be typed in to find the turns behind it, because the alert itself carries no link (AD-10).
- **What left NM,** over a period, by processor: the outgoing-data log (FR-35).
- **Costs,** by day, model and account, and for a month, to compare with the provider's bill.

An example, invented, of what one turn looks like:

| When | Step | Took | Cost | Ended |
|---|---|---|---|---|
| 15:02:10 | Message received, 2 papers | 1 s | — | Done |
| 15:02:12 | Read paper 1, 14 pages | 38 s | $0.02 | Done |
| 15:02:12 | Read paper 2, 3 pages | 4 s | — | **Failed:** `paper.locked`. The file has a password. The advocate was asked for an unlocked copy. The turn went on |
| 15:02:51 | Lead, first round | 41 s | $0.03 | Done: 3 questions sent out |
| 15:03:33 | — Research, question 1 | 64 s | $0.04 | Done: complete |
| 15:03:33 | — Research, question 2 | 71 s | $0.04 | Done: nothing held |
| 15:03:33 | — Research, question 3 | 9 min | $0.01 | **Failed:** `gateway.provider_temporary`. The AI service stayed busy through 3 tries. The turn paused, and the advocate was told |
| 15:20:07 | Continued by the advocate | — | — | Questions 1 and 2 not run again |

### 3.3 Accounts

*Why: FR-57 and FR-72. The owner sees who uses NM and what it costs, can stop misuse, and can give more.*

- **The list:** name, email address, whether they stated they are an advocate, the account's state, the share of allowance left, turns
  and cost this month, and the last turn. It can be searched by name or email address.
- **One account:** the details the user registered; its states, each with when and the owner's note; every amount given or taken back;
  its plan; its turns and cost by month; its failures. From here, its turns open in 3.2.
- **What the owner can do with an account:**

  | Act | What happens |
  |---|---|
  | Suspend | Every device is signed out at once, and no model call is made for the account from then on. A turn under way pauses, with its work kept. Nothing is deleted (FR-57) |
  | Lift the suspension | They can sign in again, and continue where they stopped |
  | Give more allowance | An amount is added to the balance |
  | Give a plan of its own | An amount for each month, up to a last month the owner chooses, at most a year ahead (DQ-17) |
  | Correct | Takes back an amount given by mistake, or settles a difference the daily check found. It never takes the balance below nothing, so nobody ends up owing |

- **Joining** *(proposed, DQ-16)*. What the trial gives, and how many new accounts a day. Both are read when someone joins, so a change
  needs no restart, and it changes nothing for people who have already joined. Setting the number to nothing closes joining.

*Amounts are in US dollars of model cost,* because that is what the provider charges and what the balance counts. Users see only a share
(DR-015).

### 3.4 Instructions

*Why: FR-36. The models do what their instructions say, so a change to the instructions is a change to NM.*

- **By job:** the lead, a search agent, the reviewer, the other-side tool, reading, translating. For each: the version in use, any
  version waiting, and the earlier ones.
- **A version waiting is shown beside the one in use,** with what was added and removed marked, and any change of model or of how hard it
  reasons stated first. With it comes the note kept beside it in the code: what was changed, why, and what was measured. The owner is
  then approving a change they can see, not a fingerprint.
- **Approve** puts it in use for turns that start or are continued from then on.
- **Withdraw** stops a version at once. Before the press, the page says what will follow: which approved version takes over, or, if there
  is none, that every turn needing that job will pause. Withdrawing the lead's only version is therefore also the quickest way to stop
  all of NM's paid work.
- **The words cannot be edited here.** They are files in the code (02 section 8), so that every version is kept and tested before the
  owner sees it.

### 3.5 Feedback

*Why: FR-54. A reply marked wrong is the best evidence of where NM falls short.*

- **The list,** newest first: when, whose account, the matter's number, *wrong* or *helpful*, the reply in full and the note. It can be
  narrowed to *wrong* or to a period.
- **What produced the reply:** the versions of the instructions, the models and the library's version (FR-33), and a way into the turn's
  lines (3.2). So a wrong reply leads to what made it.
- **These are a client's matters, and the page says so at its top.** It offers no download and no copy button. What is copied out would
  outlive the matter: if the advocate deleted the matter, the copy would stay, and FR-51's promise would be broken. Giving it to an AI
  coding assistant would send matter material to someone who is not an approved processor (FR-35). To learn from a wrong reply, the
  owner writes a new example with invented facts.

## 4. How an act is carried out

1. **The page says what will happen, in plain words, and asks.** For example: "Suspend this account? They will be signed out on every
   device, and their running turn will pause. Nothing is deleted."
2. **A note says why.** It is required, is kept with what was changed, and is locked, because it may name someone. The user never sees
   it. It is never written in an event or an email.
3. **The start is recorded first** (H34), then the act is done, then its end is recorded with how it ended. The event names the act and
   the account it was about, by number, or the fingerprint. An act cut off half-way is found by the watchdog, like any other step.
4. **The part that owns the thing does the work, in one transaction,** so an act is done or not done, never half. The request number
   makes a second press harmless.
5. **The page shows the state as saved,** read back from the part, not what was asked for.

*Why a note for every act:* with one owner it can look like ceremony. But a year on, "why did this account get a second trial?" has no
other answer, and an act the owner does not remember making is the first sign that someone else made it. "What the owner did" is in
each day's summary for the same reason.

## 5. What the console cannot do, on purpose

| It cannot | Why |
|---|---|
| Open a matter, a paper or an advocate's own folder | FR-64, FR-69 |
| Close an account, or delete anything | Only the user can (FR-57, DR-009) |
| Sign in as a user, or let back in someone who lost every way in | DR-015. A way in for the owner would be a way in for an intruder |
| Make someone the owner | This is done only on the computer itself ([part-02-front-door.md](part-02-front-door.md), section 3.2) |
| Change the approved processors, a safety stop or any other setting | Each is an update, made and tested in the code, installed with the owner's yes |
| Restore a backup, or restart NM | Done at the computer, by the steps of the install guide |
| Take a payment, or show payment records | Version 2 (FR-74, FR-75, DR-013) |

**When the console itself cannot be opened,** because NM is off or its store will not open: the outside check or the last alert has
emailed the owner (AD-10), and each program's emergency file on the computer says why it stopped. That file holds no matter words, so it
can be read as it is.

## 6. Failures

| Code | When | The owner sees |
|---|---|---|
| `access.console_closed` | The console is not open: its code has not been given, was wrong or already used, or the time without use has passed | The page that asks for the code; what was being written stays |
| `access.not_yours` | Anyone but the owner asks for the console | Nothing. The asker is told the address does not exist, and the owner is emailed |
| `store.busy`, `store.file_damaged` and the other codes of the parts it asks | One source cannot be read | That block says so, with Try again. The rest of the screen stands |
| `handover.refused` | An act with no note, or with a figure that does not fit | Which field, and that nothing was changed |

`access.console_closed` is new, and is in the one list ([shared.md](shared.md), section 5).

## 7. Settings

| Setting | Starting value | Why | Measured by |
|---|---|---|---|
| The period a list opens on | The last 7 days | Most questions are about this week | What the owner changes it to |
| Lines on one page of a list | 50 | Quick to read and to send | Time to answer |
| Longest note | 500 characters | Room for a reason; the archive allowed 200 | Notes cut short |
| How long after opening the console closes by itself | [part-02-front-door.md](part-02-front-door.md), section 5 | The front door keeps the sessions | — |

## 8. Running it alone

- **The stand-ins it needs:** records, the front door, the gateway and the matter store, each as that part's own stand-in. Records'
  stand-in holds a made-up month: ordinary turns, each code at least once, a turn still running, a step that never ended.
- **The stand-in it offers:** a console that answers every screen from a script, including a block that could not be read. Part 1
  builds and tests its screens against it.

## 9. Tests

- **No way into a matter.** A check reads the console's code: of the matter store's cards it may use H13 alone. A unique made-up phrase
  is sent through a whole turn, its papers, its folder item and its note of a suspension. It must appear in no screen but Feedback, and
  there only when it was in a reply that was marked.
- **No one but the owner.** An ordinary account, a suspended account and no account at all each ask for every screen and every act. Each
  gets the answer of an address that does not exist, and the owner is emailed.
- **The console must be open.** The owner's own session, without the code, gets no screen and no act. A code used once does not work a
  second time.
- **Missing is not zero.** Each source is made unreadable in turn. Its block says so, the others stand, and no figure reads 0 for it.
- **Figures agree.** The cost of the day, the sum of its turns and the sum of its model calls are the same number. A month's total is the
  same before and after its events expire.
- **One turn, end to end.** A turn that is paused, continued and finished, with a failure in one search agent, reads in order, with
  nothing missing or doubled.
- **Each act:** done once when pressed twice; not done without a note; not done, and said so, when the part refuses; found afterwards in
  "what the owner did". After a suspension, no model call is sent for the account. After the suspension is lifted, Continue finishes the
  turn with no call repeated.
- **Approving.** The words on the screen are the words whose fingerprint is approved: one changed letter between showing and approving is
  refused.
- **Copy for diagnosis** holds no name, no email address and no word of the matter.
- **In the browser (Playwright):** from an alert's code to the step that failed; from a wrong reply to the version that produced it;
  suspending, lifting, giving and correcting; approving a version after reading what changed. Each at the width of a desk screen and of a
  phone, because an alert often arrives on a phone.

## 10. Reuse

Under `Archived/nm/`. Each piece is inspected before it is taken (AD-14), and brings only its mechanical work.

| Archived code | What it does | Candidate for |
|---|---|---|
| `app/admin.css` (142 lines) | The look of the Admin area | Every screen |
| `app/admin.js`, lines 21 to 60 and 125 to 247 | Dates and money in Indian form; tiles, chips, the allowance meter, tables, and a bar chart that can be read as a table | Every screen |
| `app/admin_views.py`, lines 45 to 57 | Refuses an answer that has a field where an advocate's words could sit | Section 2.1, point 5, with its list of fields made from [data.md](data.md) |
| `app/admin_views.py`, lines 91 to 123; `arrive/admin_usage.py`, lines 35 to 48 | Counting by Indian day, with quiet days shown; grouping only by a fixed list | Today; Costs |
| `arrive/admin_turns.py`, lines 40 to 45 | The middle and the slow end of how long turns took | Today |
| `app/admin_changes.py`, lines 51 to 76 | One path for every change: the start recorded, then the change, then how it ended | Section 4 |
| `arrive/admin_access.py`, `admin_directory.py`, `admin_library.py`, `admin_staging.py`; the rest of `admin_api.py` | Levels of admin, changing a user's type, closing an account, emailed reset links, staging Acts | Not taken: there is one owner; DR-009 and DR-015; and the library is built by its own job |
| `arrive/store_admin.py` | A separate record of what admins did, each entry chained to the last | Not taken: the events already hold it (section 4). Its ten-minute password check is replaced by H57 |

The code map was used to find what calls what, and the files were then read. The map was last built on 14 December 2026; these files
have not changed since.

## 11. Done, and traces

The part counts as built when:
- both cards pass their tests from both sides;
- the stand-in console drives part 1's screens through every Playwright scenario;
- the owner, given three invented faults, has found each from its alert to the step that failed, without help;
- the screens answer within their bound with a year of made-up records for 50 users.

| Requirement or decision | Where |
|---|---|
| FR-33, FR-36 | Section 3.4; section 3.5 |
| FR-35 | What left NM (section 3.2) |
| FR-37, FR-67, UJ7, AD-10 | Sections 3.1 and 3.2; section 2.1, point 3 |
| FR-54, FR-64 | Section 3.5; section 5 |
| FR-57, DR-009 | Section 3.3; section 5 |
| FR-61 | Sections 2.1 and 3.1 (a year) |
| FR-72, DR-013, DR-015 | Section 3.3 |
| AD-15 | H57, in part 2 |
| Q-2 | Section 2.1, points 5 and 6; section 9 |
| Q-6 | Section 3.2 |

## 12. Questions for the owner

Until they are answered, this file and the ones it changes are written as proposed below.

**DQ-14. What should the console ask for, beyond signing in?**

*Why it matters:* the console shows every user's name and email address and the feedback they sent, and can stop NM for everyone. The
owner's Google account is likely to stay signed in on their computer, so anyone at an unlocked screen could walk in. The obvious answer,
asking Google to check the person again, does not work: Google says it "does not support Google Account reauth requests"
([its guide](https://developers.google.com/identity/siwg/security-bundle), read 15 December 2026). A code by email would go to the same
open mailbox.

- **(a) A code from an authenticator app, proposed.** An app on the owner's phone shows six digits that change every 30 seconds. They
  are typed once, when the console is opened; it closes after 30 minutes without use. It costs nothing, needs no outside service, and
  holds even if the Google account itself is taken. It is set up at the computer NM runs on, and a lost phone is replaced there.
- (b) Nothing more. Simplest, and as safe as the owner's Google account and their locked screen.
- (c) The console opens only on NM's own computer. Safest, but an alert that arrives elsewhere could not be looked into.

It adds to AD-15, so a yes needs a decision record.

**DQ-15. When an update brings new instructions, what does NM do until the owner approves them?**

*Why it matters:* part 11 said that NM refuses the calls until then. Every update to the instructions would stop NM for everyone, from the
moment it is installed until the owner reads and approves.

- **(a) Carry on with the approved version, proposed.** The update brings the new version and keeps the old one beside it. Turns move to
  the new one when it is approved. Where the code cannot work with the old version, for example because a tool it names has changed, the
  update says so before it is installed, and approving is then its last step.
- (b) Stop until approved, as part 11 had it.

**DQ-16. May the trial's amount and the number of new accounts a day be set from the console?**

*Why it matters:* both were settings in the code, so changing either would need an update. The day's number is one the owner will want to
raise as NM becomes known, or bring to nothing if strangers are joining to use up trials.

- **(a) Yes, proposed,** with a note each time, like any other act. All other settings stay in the code, where they are tested.
- (b) No: they stay settings, changed by an update.

**DQ-17. In a plan of an account's own, is unused allowance carried to the next month?**

*Why it matters:* DR-013 lets the owner give such a plan, but nothing said what happens when a month begins.

- **(a) Brought up to the plan's amount, proposed.** If the balance is below the month's amount, it is raised to it. If it is above,
  because more was given, it is left alone. So the most a plan can cost in a month is known in advance, and nobody loses what they were
  given.
- (b) Added each month on top of what is left. Kinder to a quiet month, but an account that is quiet for half a year could then spend all
  six months in one day.
