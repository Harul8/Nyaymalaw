# 03 Design: part 2, the front door

| | |
|---|---|
| Status | Draft 0.1, for the owner's review. DQ-11 and DQ-12 proposed |
| Date | 15 December 2026 |
| Part of | [03 Design](README.md) |
| Built on | 02 section 3 (part 2), sections 6 and 10; AD-15, AD-20; [DR-008](../decisions/DR-008-gateway-shared-code.md), [DR-012](../decisions/DR-012-joining-plans-and-payment.md), [DR-013](../decisions/DR-013-payment-in-version-2.md), [DR-014](../decisions/DR-014-archive-carry-overs.md) |

*Why this part exists: everything that reaches NM from outside comes through one place, and that place decides whether to let
it in. If every part had to check who was asking, one of them would one day forget. The front door checks once, the same way,
for every request, and the parts behind it never face the internet.*

## 1. Purpose

- **It owns:**
  - signing in through Google or Microsoft, signed-in devices, and signing out (FR-34, AD-15);
  - registration, the profile and closing an account (FR-53, FR-57, FR-58, FR-70);
  - the allowance: how much is left, and whether a new turn may start (FR-72, FR-73);
  - receiving messages and papers, and telling the page they were received only once they are saved (FR-24);
  - passing progress to the page as it happens (FR-29, FR-65);
  - turning speech from the microphone into words (DR-014);
  - the owner's account list (FR-57, FR-72), for the console.
- **It never:**
  - does any model work, or reads a paper. It passes a recording to the gateway, and nothing more;
  - decides anything about law or facts;
  - stores a matter. The matter store does that (part 5).
- **It runs in the web server** (02 figure 2). It is the only part of NM that the tunnel reaches.

## 2. Cards

Every card here is at version 1. What every card shares is written once, in 2.1.

### 2.1 What every card here shares

1. **Who is asking comes from the signed-in session, never from the request.** A request that names an account is ignored; the
   account is the session's.
2. **Before anything else, the front door checks, in this order:** that the session is live; that the account may do what is
   asked (section 3.2); and, for anything that changes NM, that the request came from NM's own page (section 3.3).
3. **Every refusal reads the same to the outside** where telling more would help an intruder. A matter that does not exist and
   a matter that is someone else's both answer "not found" ([part-05-matter-store.md](part-05-matter-store.md), section 2.1).
4. **Every call writes its start and end as events** (H34), with the account's number, the card and the outcome, and never a
   name, an email address or a word of a matter.
5. **Bound:** answers within one second, apart from uploads, downloads, dictation and the progress stream. To be measured
   with 50 users.

### 2.2 The cards

**H1. Sign in**

| | |
|---|---|
| Used by | Web page |
| Purpose | Let a person in through their Google or Microsoft account, and nobody else (FR-34, AD-15). |
| Input | *Start*, with the provider *(strict: Google or Microsoft)*. *Return*, with what the provider gave the browser *(strict)*. *Sign out.* |
| Task | *Start:* sets a one-use check value in a short-lived cookie, and sends the browser to the provider's own sign-in page. *Return:* checks the value, asks the gateway who the person is (H33), and finds their account by the provider's account number, as a keyed fingerprint ([data.md](data.md), section 5.2). If there is none, starts an account in the state *registering*. Then opens a session, with the browser and system it was opened from (DR-014). *Sign out:* ends this session. |
| Output | The session, in a cookie the page's scripts cannot read; and whether the account still needs to register, is suspended, or is ready. |
| Failures | `access.signin_failed`; those of H33. |
| Side effects | An account and a session saved. |
| Bound | 30 seconds, most of it the provider's. |

*Why the account number and not the email address:* an email address can change hands, and Microsoft does not promise that
every work account's address is checked. The provider's account number stays the same for the life of the account. So the
number says who a person is, and the address is only kept and shown.

**H51. Register and the profile**

| | |
|---|---|
| Used by | Web page |
| Purpose | Register a new user once, and let every user see and change their own details (FR-53, FR-58, FR-70). |
| Input | *Register:* the name *(free)*; whether they are an advocate enrolled with a Bar Council *(strict)*; if so, the Bar Council and enrolment number *(free)*; if not, their legal qualification, if any *(free)*; the versions of the terms of use and the privacy notice they accepted *(strict)*. *See.* *Change:* any of the details. *Devices:* list the account's sessions, or sign one out *(strict)*. The request number, for a write. |
| Task | *Register:* saves the details, starts the trial allowance (FR-72), and makes the account active. Refuses if either version is not the one now in force. *Change:* saves the change as a new line; the old line is kept. Code's checks read the advocate statement to decide whether to add the notice of FR-58. |
| Output | The details as saved. *Devices:* each session with its browser, system and last use, and which one is this one. |
| Failures | `handover.refused`, naming what is missing. |

**H2. Send a message**

| | |
|---|---|
| Used by | Web page |
| Purpose | Take what the advocate sent, and say it was received only once it is saved (FR-01, FR-24). |
| Input | The matter, or *new* *(strict)*. The words *(free; may be empty when papers are sent)*. Each file, with its name. The request number *(strict)*. |
| Task | 1. Refuses a file over the size limit before taking it in ([part-09-paper-reader.md](part-09-paper-reader.md), section 5). 2. If the message would start a new turn, checks the allowance (H52); a message to a matter with an open turn goes through, because a turn already begun is finished (FR-73). 3. Passes the message and files to the matter store (H3), which saves them and queues or continues the turn. |
| Output | As H3: the matter; the entry; each paper; and whether a turn started, joined the open one, or waits in line (FR-65). |
| Failures | `access.allowance_used`, with how to ask for more; `upload.too_large`; those of H3. On any failure nothing is saved, and the page keeps the words in the message box. |
| Side effects | As H3. |

**H5. Progress**

| | |
|---|---|
| Used by | Web page |
| Purpose | Show the advocate what NM is doing, as it happens, and catch up after a break (FR-29, FR-65). |
| Input | The matter *(strict)*, and the number of the last event the page has shown. |
| Task | Follows the matter through the matter store (H7, *open*, from that number onwards), and sends the page each new progress line, question, reply, or change of the turn's state, in order and with its number. Failures go in the plain words of the shared list ([shared.md](shared.md), section 5). Says it is still there every so often, checks that the session is still live, and ends after a set time, when the page asks again from where it was (section 5). |
| Output | A stream. Never a label, a code or an internal name. |
| Failures | `access.not_signed_in`; `access.not_yours`. |
| Side effects | None. |

**H53. Dictate a message**

| | |
|---|---|
| Used by | Web page |
| Purpose | Turn speech into words for the message box (DR-014). Not for voice notes sent as papers, which the paper reader hears (part 9). |
| Input | One recording, up to the limit in section 5. |
| Task | Passes it to the approved speech model through the gateway (H29), and gives back the words. Saves neither the recording nor the words. The outgoing-data entry records its size, its length and the time. |
| Output | The words *(free)*, for the advocate to correct before sending. |
| Failures | `access.allowance_used`; those of H29. |
| Side effects | The call's cost counts towards the allowance. |

**H52. The allowance**

| | |
|---|---|
| Used by | Web page; the front door itself, before a new turn (H2) |
| Purpose | Say how much of the user's allowance is left (FR-73). |
| Input | None beyond the session. |
| Task | Takes what the account has been given (the trial, the owner's gifts, or a plan) and what it has spent since then (H54). |
| Output | The share left, as a percentage, never an amount of money; whether a new turn may start; and, if not, how to ask for more. |
| Failures | If H54 cannot answer, a new turn is let through and the failure is recorded: the advocate's work comes before a counter. |

**H41. Close my account**

| | |
|---|---|
| Used by | Web page |
| Purpose | Carry out the user's own request to close their account (FR-57, DR-009). |
| Input | *Confirm* *(strict)*, sent only after the page has said what will be deleted. The request number. |
| Task | 1. Marks the account *closing*, and ends all its sessions. 2. Marks every matter and the advocate's own folder deleted (H7, *delete all*). 3. Marks the account *closed*. The deletion job then removes everything ([data.md](data.md), section 7). |
| Output | Closed, once saved. |
| Side effects | As the task. If NM stops between the steps, the daily job finds the account marked *closing* and finishes it. |

*Why three steps and not one:* the accounts and the matters are kept in two files, and no single transaction covers both. So the
order is chosen to be safe at every point: from the first step nobody can open the account, and the last step is reached only
when its matters are gone.

**H11. Accounts**

| | |
|---|---|
| Used by | Owner's console |
| Purpose | Let the owner see every account, and act on one (FR-57, FR-72). |
| Input | The owner's account *(strict)*. *List.* *Suspend* or *lift*, with the account *(strict)* and a note *(free)*. *Give*, with the account, and either more allowance or a plan of its own: an amount, and, for a plan, its period, at most a year *(strict)*; and a note *(free)*. The request number, for a write. |
| Task | *List:* each account's name, email address, advocate statement, state, when it joined and last signed in, its allowance and how much is left. *Suspend:* ends its sessions at once; nothing is deleted. *Give:* adds to what the account has been given, as a new line. Every act records who, when and why. |
| Output | As asked. |
| Failures | Any account other than the owner's is refused (`access.not_yours`), and the owner is emailed. |

**H37. Are you there?**

| | |
|---|---|
| Used by | The outside check ([part-12-records.md](part-12-records.md)) |
| Purpose | Let something outside the computer know that NM answers (AD-10). |
| Input | None. No session is needed. |
| Output | That NM is there, and nothing else: no version, no count, no name. |

**Cards it uses:** H3, H7, H8, H9 and H42 (matter store and export), H6 (turn runner), H13 (feedback, for the console), H33
(sign in, gateway), H29 (the speech model, gateway), H34 (events), H36 (its own health check) and H54 (what an account has
spent, records).

## 3. Stages and rules

### 3.1 The states of an account

| State | What the user can do | How it changes |
|---|---|---|
| Registering | Register, or close | Registering makes it active. Left unfinished for a day, it is removed |
| Active | Everything | The owner suspends it, or the user closes it |
| Suspended | See that it is suspended and how to ask why; close it | The owner lifts the suspension |
| Closing | Nothing | Becomes closed once its matters are marked deleted |
| Closed | Nothing. It is gone once its matters are deleted | — |

*Why a suspended user may still close:* only the user can close their own account (FR-57), and being suspended does not take
that away.

### 3.2 Sessions

- **A session is a random secret.** The browser holds it in a cookie that scripts cannot read, sent only over a secure
  connection, and only to NM. The store keeps only its fingerprint, so a stolen store is not a set of keys.
- **It ends** at its longest length, after a set time without use, when the user signs out, and when the account is suspended
  or closed (section 5). An open progress stream counts as use, so a long turn does not sign anyone out.
- **A restart signs no one out,** because sessions are kept in the store.
- **The owner's account is marked once, on the computer itself,** and never from the web, so no sign-in can make someone the
  owner.

### 3.3 Requests from elsewhere

- **A change is taken only from NM's own page.** The front door refuses any request whose origin is another site, and requires
  the page's own anti-forgery value with every change. Both come from the archive, and each covers what the other misses.
- **The browser is told to refuse the rest.** Every answer carries headers that allow only NM's own files, scripts and
  connections, and refuse to be shown inside another site. The archive sent this policy in report-only form; NM enforces it.
  The sign-in buttons are links to NM's own address, which then sends the browser to Google or Microsoft, so the policy does
  not stop them.
- **No matter content in an address.** Addresses carry identifiers only, because addresses end up in logs and history.

### 3.4 Uploads and downloads

- A file is passed to the matter store as it arrives, never held whole in memory, and is recorded only once written whole
  ([data.md](data.md), section 3, rule 7).
- A download is served as a file to save, never opened inside NM's own page. A paper someone uploaded could otherwise run as a
  page with the advocate's own access.

## 4. Failures

| Code | When | The user is told |
|---|---|---|
| `access.not_signed_in` | There is no live session | Please sign in. What was being written stays in the box |
| `access.signin_failed` | The provider refused, the person cancelled, or the check value did not match | Sign-in did not finish |
| `access.suspended` | The account is suspended | That it is, how to ask why, and that it can still be closed |
| `access.allowance_used` | A new turn was asked for, or dictation, with nothing left | That the allowance is used up, and how to ask for more |
| `access.other_site` | A change came from another site, or without the anti-forgery value | Nothing useful to an intruder; on NM's own page, to reload |
| `upload.too_large` | A file is over the limit | The limit, before anything is sent |

Those of the cards it uses pass through in plain words ([shared.md](shared.md), section 5). The new codes are added there.

## 5. Settings

| Setting | Starting value | Why | Measured by |
|---|---|---|---|
| Longest session | 12 hours | A working day; signing in again takes one press. As the archive | How often people sign in |
| Time without use before a session ends | 2 hours | A computer left open in chambers should not stay signed in; the archive's 30 minutes is short for someone reading long papers | The owner's use; complaints |
| How long a sign-in may take | 10 minutes | Long enough for a second step at the provider | Sign-ins that fail for time |
| How often the progress stream looks for news | Every half second, as the archive | Feels immediate; costs one short read | Load test with 50 streams open |
| How often it says it is still there | Every 15 seconds | Keeps the tunnel from closing a quiet stream | Dropped streams |
| How long one stream lasts | 30 minutes, as the archive | Then the page asks again from where it was, so nothing is lost | — |
| Longest dictation | 5 minutes, as the archive's page | A message, not a hearing; longer recordings are voice notes | Recordings cut short |
| An account left registering | Removed after a day | It holds a person's address for nothing | — |
| How to ask for more allowance | [NM's support address] | Set by the owner before launch | — |

## 6. Running it alone

- **The stand-ins it needs:**
  - the matter store and records, as their own stand-ins;
  - a gateway that answers sign-in with a set person, and dictation with set words;
  - no real provider is called in a test.
- **The stand-in it offers:** a front door that answers every card from a script, including each refusal and a progress stream
  that breaks and comes back. Part 1 builds and tests its screens against it.

## 7. Tests

- **Its own logic.** Each account state allows exactly what section 3.1 says. The allowance is counted the same by H52 and by
  H2. A new turn is refused at nothing left; a message to an open turn is not.
- **Both sides of each card,** against the stand-ins above.
- **Each failure, forced:**
  - a session that has ended in the middle of a progress stream;
  - an account suspended while a turn runs: its stream ends, and its turn is kept;
  - a change sent from another site, and one without the anti-forgery value;
  - a provider that refuses, is slow, or returns someone else's check value;
  - an upload cut off halfway: nothing is recorded;
  - NM stopped between each of the closing steps: the daily job finishes it.
- **Keeping users apart.** Two accounts with the same email address, one from Google and one from Microsoft, see nothing of
  each other's. One account asking for another's matter gets the same answer, in the same time, as for a matter that does not
  exist.
- **What leaves.** No answer carries a label, a code, a secret or another account's details. Every answer carries the security
  headers. No address carries matter words.
- **Load.** 50 people with a stream open each, sending messages and papers, within the bound of section 2.1.

## 8. Reuse

Under `Archived/nm/`. Each piece is inspected before it is taken (AD-14), and brings only its mechanical work.

| Archived code | What it does | Candidate for |
|---|---|---|
| `app/api.py`, lines 100 to 114 | The security headers and the content policy | Section 3.3, enforced from the start |
| `app/api.py`, lines 403 to 413, and 1317 to 1363 | Allowed origins; the session cookie's settings; the anti-forgery value | Sections 3.2 and 3.3 |
| `app/api.py`, lines 1863 to 1899 | The progress stream: half-second looks, a sign of life, 30 minutes at most, the session checked as it runs | H5 |
| `arrive/advocate_contracts.py`, lines 532 to 609 | A session: only the fingerprint kept, a longest length, an idle limit, and the reason it ended | Section 3.2 |
| `app/api.py`, from line 2932 | Dictation in the mode where words appear when the speaker stops | H53. The live mode and the settings page for it are not taken (DR-014) |
| `arrive/` (the rest) | Passwords, reset links, confirming email addresses, approving professionals | Not taken: none of it is needed (AD-15, DR-012) |
| `app/api.py` (the rest, 3,163 lines) | Routes for the archived engine | Not taken (02 section 12) |

## 9. Done

The part counts as built when:
- every card above passes its tests from both sides;
- the stand-in front door drives part 1's screens through every Playwright scenario;
- the owner has registered NM with Google and with Microsoft, and signed in with each;
- the load test passes with 50 people connected;
- the owner has set the support address and the trial allowance.

## 10. Traces

| Requirement or decision | Where |
|---|---|
| FR-01, FR-24 | H2 |
| FR-05, FR-50 | Through H2 and H7 |
| FR-22 | Through H6 |
| FR-29, FR-65, FR-67 | H5 |
| FR-34, AD-15 | H1; sections 3.1 and 3.2 |
| FR-53, FR-58, FR-70 | H51 |
| FR-57, DR-009 | H11, H41; section 3.1 |
| FR-72, FR-73, DR-012 | H52, H2, H11; DQ-11 and DQ-12 |
| AD-10 | H37; section 2.1 |
| AD-20 | Through H3 and H5 |
| DR-014 | H53; the devices in H51 |
| Q-2 | Sections 2.1 and 3.3 |

## 11. Questions for the owner

**DQ-11. How the allowance is shown, and where it is worked out.** That it is measured by what the account's work costs at
the provider is already decided ([DR-012](../decisions/DR-012-joining-plans-and-payment.md)). Two things are open.
- *Proposed, 1:* the user sees only the share left, such as "60% left", never an amount of money. Reading papers, research,
  writing, reviewing and dictation all count towards it.
- *Why:* an amount would be NM's cost, not a price, and prices come only in version 2.
- *Proposed, 2:* the account keeps what has been given, and what has been used is worked out from the records each time (H54).
  02 section 8 says the account holds "the plan and the allowance used"; that would become "the plan and the allowance given",
  by a decision record.
- *Why:* the cost is already recorded for every call. A second count on the account could drift from it (one fact, one home).
- *The owner sets, before launch:* how much the trial gives. The measured costs of real turns will help choose it.

**DQ-12. A guard on new trial accounts.**
- *The gap:* anyone with a Google account can register and spend a trial allowance at the owner's cost. One person with many
  Google accounts, or a script, could take as many trials as they like.
- *Proposed:* a daily number of new accounts, to start at 20. Past it, new people see that registration opens again tomorrow,
  and the owner is emailed at once. People already registered are not affected, so this is no limit on how many can use NM
  (FR-65).
- *Not proposed:* asking for a phone number or approving each person by hand, because both stand between an advocate and their
  first matter.
