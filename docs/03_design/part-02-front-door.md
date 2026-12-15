# 03 Design: part 2, the front door

| | |
|---|---|
| Status | Draft 0.4, for the owner's review. DQ-11 to DQ-13 written on the owner's answers of 15 December 2026, with codes by email only in version 1; their wording awaits the owner's yes |
| Date | 15 December 2026 |
| Part of | [03 Design](README.md) |
| Built on | 02 section 3 (part 2), sections 6 and 10; AD-15, AD-20; [DR-008](../decisions/DR-008-gateway-shared-code.md), [DR-012](../decisions/DR-012-joining-plans-and-payment.md), [DR-013](../decisions/DR-013-payment-in-version-2.md), [DR-014](../decisions/DR-014-archive-carry-overs.md) |

*Why this part exists: everything that reaches NM from outside comes through one place, and that place decides whether to let
it in. If every part had to check who was asking, one of them would one day forget. The front door checks once, the same way,
for every request, and the parts behind it never face the internet.*

## 1. Purpose

- **It owns:**
  - signing in through Google or Microsoft, or with an email address and password (DQ-13); signed-in devices, and signing out
    (FR-34, AD-15);
  - registration, the profile and closing an account (FR-53, FR-57, FR-58, FR-70);
  - confirming an email address with a one-time code, where Google or Microsoft has not done so (DQ-12);
  - the allowance: what has been given, how much is left, and whether NM may go on (FR-72, FR-73);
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
2. **Before anything else, the front door checks, in this order:** that the session is live (except for signing in, H1 and H56,
   and H37); that the account may do what is
   asked (section 3.2); and, for anything that changes NM, that the request came from NM's own page (section 3.3).
3. **Every refusal reads the same to the outside** where telling more would help an intruder. A matter that does not exist and
   a matter that is someone else's both answer "not found" ([part-05-matter-store.md](part-05-matter-store.md), section 2.1).
4. **Every call writes its start and end as events** (H34), with the account's number, the card and the outcome, and never a
   name, an email address, a password, a code or a word of a matter.
5. **Bound:** answers within one second, apart from uploads, downloads, dictation and the progress stream. To be measured
   with 50 users.

### 2.2 The cards

**H1. Sign in**

| | |
|---|---|
| Used by | Web page |
| Purpose | Let a person in through their Google or Microsoft account (FR-34, AD-15). With an email address and password: H56. |
| Input | *Start*, with the provider *(strict: Google or Microsoft)*. *Return*, with what the provider gave the browser *(strict)*. *Sign out.* |
| Task | *Start:* sets a one-use check value in a short-lived cookie, and sends the browser to the provider's own sign-in page. *Return:* checks the value, asks the gateway who the person is (H33), and finds their account by the provider's account number, as a keyed fingerprint ([data.md](data.md), section 5.2). If there is none, starts an account in the state *registering*, unless the day's number of new accounts is reached (section 3.4). Then opens a session, with the browser and system it was opened from (DR-014). *Sign out:* ends this session. |
| Output | The session, in a cookie the page's scripts cannot read; and whether the account still needs to register, is suspended, or is ready. |
| Failures | `access.signin_failed`, `access.joining_full`; those of H33. |
| Side effects | An account and a session saved. |
| Bound | 30 seconds, most of it the provider's. |

*Why the account number and not the email address:* an email address can change hands, and Microsoft does not promise that
every work account's address is checked. The provider's account number stays the same for the life of the account. So the
number says who a person is, and the address is only kept and shown.

**H56. Email and password** *(DQ-13)*

| | |
|---|---|
| Used by | Web page |
| Purpose | Let a person join, sign in and set a new password with an email address, without Google or Microsoft (FR-34). |
| Input | *Join:* the email address; then the code sent to it, with the password chosen *(all strict)*. *Sign in:* the address and the password; and, on a device NM does not know, the code sent to the address *(strict)*. *Forgot:* the address; then the code sent to it and the new password *(strict)*. *Change* or *add* a password, from the profile. *Add* or *remove* a Google or Microsoft account, from the profile. |
| Task | As section 3.7. *Join* starts an account in the state *registering*, once the code has shown the address is theirs, unless the day's number of new accounts is reached; registration then goes on as for anyone (H51). *Sign in* opens a session exactly as H1 does. |
| Output | As H1. Every answer about an address is the same whether NM knows the address or not. |
| Failures | `access.signin_failed`, `access.joining_full`, `access.password_weak`, `access.too_many_tries`, `access.code_refused`, `access.codes_limit`; those of H55. |
| Side effects | An account, a session or a new password saved. After a new password, every session of the account ends, and its user is told, by email and on the page at the next sign-in. |

**H51. Register and the profile**

| | |
|---|---|
| Used by | Web page |
| Purpose | Register a new user once, and let every user see and change their own details (FR-53, FR-58, FR-70). |
| Input | *Send a code:* to the account's own email address. *Confirm:* the code *(strict)*. *Register:* the name *(free)*; whether they are an advocate enrolled with a Bar Council *(strict)*; if so, the Bar Council and enrolment number *(free)*; if not, their legal qualification, if any *(free)*; the versions of the terms of use and the privacy notice they accepted *(strict)*. *See.* *Change:* any of the details. *Devices:* list the account's sessions, or sign one out *(strict)*. The request number, for a write. |
| Task | *Send a code* and *confirm:* as section 3.4. *Register:* refuses until the email address is confirmed, by Google or Microsoft or by a code. Refuses if either version is not the one now in force. Saves the details and makes the account active. Gives the trial allowance (FR-72), unless this email address has already had one. *Change:* saves the change as a new line; the old line is kept. Code's checks read the advocate statement to decide whether to add the notice of FR-58. |
| Output | The details as saved, and whether a trial was given. *Devices:* each session with its browser, system and last use, and which one is this one. |
| Failures | `handover.refused`, naming what is missing; `access.code_refused`; `access.codes_limit`; those of H55. |

**H2. Send a message**

| | |
|---|---|
| Used by | Web page |
| Purpose | Take what the advocate sent, and say it was received only once it is saved (FR-01, FR-24). |
| Input | The matter, or *new* *(strict)*. The words *(free; may be empty when papers are sent)*. Each file, with its name. The request number *(strict)*. |
| Task | 1. Refuses a file over the size limit before taking it in ([part-09-paper-reader.md](part-09-paper-reader.md), section 5). 2. Checks that some allowance is left (H52). 3. Passes the message and files to the matter store (H3), which saves them and queues or continues the turn. |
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
| Side effects | The call's cost comes off the balance, as every model call's does. |

**H52. The allowance**

| | |
|---|---|
| Used by | Web page; the front door itself, before a message or a dictation is taken (H2, H53) |
| Purpose | Say how much of the user's allowance is left (FR-73). |
| Input | None beyond the session. |
| Task | Reads the account's balance (section 3.5). |
| Output | The share left, as a percentage, never an amount of money; whether it is low; whether NM may go on; and, if not, how to ask for more. |
| Failures | `store.busy`. Without a balance nothing new starts, because the check comes before the work. |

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
(sign in, gateway), H55 (a one-time code, gateway), H29 (the speech model, gateway), H34 (events) and H36 (its own
health check).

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
  owner. It is opened only through Google or Microsoft, never with a password, because it reaches every account.

### 3.3 Requests from elsewhere

- **A change is taken only from NM's own page.** The front door refuses any request whose origin is another site, and requires
  the page's own anti-forgery value with every change. Both come from the archive, and each covers what the other misses.
- **The browser is told to refuse the rest.** Every answer carries headers that allow only NM's own files, scripts and
  connections, and refuse to be shown inside another site. The archive sent this policy in report-only form; NM enforces it.
  The sign-in buttons are links to NM's own address, which then sends the browser to Google or Microsoft, so the policy does
  not stop them.
- **No matter content in an address.** Addresses carry identifiers only, because addresses end up in logs and history.

### 3.4 One-time codes and new accounts

**Codes go by email only in version 1** (the owner, 15 December 2026). Codes by SMS come in version 2 (DQ-12).

- **When one is sent:** when someone joins with an email address; when Google or Microsoft has not itself confirmed an address,
  which can happen with a Microsoft work account; when a password is used on a device NM does not know; and for a new password
  (section 3.7).
- **A code** has six digits, works once, and runs out (section 5). NM keeps only its keyed fingerprint. After a few wrong tries
  it is dead, and a new one must be asked for.
- **Asking is limited,** for each address, each place it is asked from and the whole of NM in a day. Codes go out through the
  owner's Gmail account, which also carries NM's alerts, and Gmail stops an account that sends too many. At the day's limit the
  owner is emailed.
- **A code is typed on NM's own page only.** NM still never asks for a code in a reply, a draft or a question, and the mail that
  carries it has no link (FR-23).

**Guarding the trial.** An emailed code proves that an address works, not that the person is new: anyone can make more addresses.
So two other rules guard the trial until SMS comes.
- **One trial for each email address.** NM remembers an address that had one by a keyed fingerprint, which cannot be turned back
  into the address without NM's key. Forms of one address that reach the same mailbox, such as a Gmail address with and without
  dots, count as one.
- **A daily number of new accounts** (section 5). Past it, new people are told that joining opens again tomorrow, and the owner
  is emailed. People who already have an account are not affected, so this puts no limit on how many can use NM (FR-65).

### 3.5 The balance

- **The account keeps one balance:** what has been given, less what its work has cost.
- **Before every model call,** the gateway checks it (H29). It sets aside the most the call could cost, so that several calls
  at the same moment cannot all spend the same money. If nothing is left beyond what is set aside, the call is not sent.
- **After every call,** the true cost comes off the balance and what was set aside is let go. The page shows the new share when
  each message has been dealt with.
- **When it runs out during a turn,** the turn pauses. Everything done is kept (FR-31). The page says so and how to ask for
  more. Once the owner has given more, Continue carries on from where it stopped, with nothing paid for twice (FR-32).
- **A warning comes first,** when little is left (section 5), so that a pause is not a surprise.
- **It can pass zero by one call at most,** because a call is let through while anything is left.
- **It is checked against the records each day** (H54), because the same cost is also written there.

### 3.6 Uploads and downloads

- A file is passed to the matter store as it arrives, never held whole in memory, and is recorded only once written whole
  ([data.md](data.md), section 3, rule 7).
- A download is served as a file to save, never opened inside NM's own page. A paper someone uploaded could otherwise run as a
  page with the advocate's own access.

### 3.7 Email and password

*Why it needs more care than Google or Microsoft: with those, the provider guards the password, notices a strange sign-in and
asks for a second proof. With NM's own passwords, all of that is NM's work, and behind the password are privileged matters.*

- **Joining.** The address comes first, and a code proves it before a password is chosen. If the address already has an NM
  account, the page says the same thing as for a new one, and the mail says instead that there is an account and which way to
  sign in. So the page never tells a stranger who uses NM.
- **The password** must be long, and not one that many people use. There is no rule about capitals, numbers or symbols, and no
  forced change. The current standard says to impose neither
  ([NIST](https://pages.nist.gov/800-63-4/sp800-63b/authenticators), read 15 December 2026). Pasting one from a password manager
  always works.
- **What NM keeps** is a one-way result of the password, made slowly on purpose, so that guessing is slow and costly even for
  someone who stole the store. Nobody can read the password back, the owner included.
- **A device NM does not know** also needs a code sent to the email address. A password stolen or guessed, or reused from another
  website, therefore opens nothing by itself. A known device is remembered for a time by a secret of its own (section 5). The
  device someone joins on counts as known.
- **A forgotten password** is replaced with a code sent to the email address. NM sends a code, never a link (FR-23). Every
  session then ends, every known device is forgotten, and the next sign-in shows on the page when the password was changed. An
  account that has no password is not given one this way; the mail says which way to sign in.
- **In version 1 the mailbox is the key.** Whoever controls a user's mailbox can set a new password and sign in. The page
  therefore offers Google and Microsoft first, and asks a person who chooses a password to turn on two-step sign-in at their mail
  service. Version 2's second proof, which does not depend on the mailbox, closes this (DQ-12).
- **The owner cannot open anyone's account,** and cannot be asked to. So in version 1 someone who has lost every way
  they have to sign in cannot be let back in: a Google or Microsoft account that is gone, or a password and the mailbox that
  would reset it. Adding a second way in, below, is the protection, and the profile page says so.
- **More than one way in.** From the profile, with a code to the email address, a user may add a password, a Google account or a
  Microsoft account to the one they have. Someone who loses one can then use another. The last one cannot be removed.
- **Wrong tries are limited,** for each address and for each place they come from. Nothing is locked: the pause passes by itself,
  and the page says when. Tries from a known device are counted apart, so a stranger's guesses cannot keep the user out.
- **The same words, in the same time,** whether the address or the password was wrong.
- **Accounts are never joined by themselves** because two addresses match. If they were, someone who set up an account with
  another person's address could wait for that person to arrive in it.

## 4. Failures

| Code | When | The user is told |
|---|---|---|
| `access.not_signed_in` | There is no live session | Please sign in. What was being written stays in the box |
| `access.signin_failed` | The provider refused, the person cancelled, the check value did not match, or the email address or password was wrong | Sign-in did not finish; for a password, that the address or the password is not right, never which |
| `access.password_weak` | A new password is too short, or one that many people use | Which of the two, and what would do |
| `access.too_many_tries` | Too many wrong passwords for one address, or from one place | That there were too many tries, when to try again, and that nothing is locked |
| `access.suspended` | The account is suspended | That it is, how to ask why, and that it can still be closed |
| `access.allowance_used` | A message or a dictation is sent, or a model call is about to start, with nothing left | That the allowance is used up, and how to ask for more. A message stays in the box; a turn under way is paused |
| `access.code_refused` | The code typed is wrong, has run out, or was tried too often | That it did not match or has run out, and that a new one can be sent |
| `access.codes_limit` | Too many codes were asked for | When to try again |
| `access.joining_full` | The day's number of new accounts is reached | That joining opens again tomorrow |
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
| When the allowance counts as low | 20% left | Time to ask for more before a turn pauses | How often turns pause for it |
| Shortest password | 12 characters; up to 256 taken | The standard asks for 15 with no second check and 8 with one. NM's second check comes only on a new device, so it sits between | Passwords refused; what users say |
| Passwords refused as common | A list kept with the installed code; also the user's own name and address | These are tried first by anyone guessing | Passwords refused |
| How passwords are made one-way | Argon2id, 19 MB of memory, 2 passes | The least that OWASP recommends ([its guide](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html), read 15 December 2026). The archive's setting is below today's least | Time for one sign-in |
| Wrong passwords before a pause | 5 for one address, 20 from one place, in 15 minutes, as the archive | A slip or two is normal, and chambers share one connection | Pauses |
| How long a known device is remembered | 30 days since its last use, as the archive | A lost or sold device should not stay known | Codes asked for |
| How long a code lasts | 15 minutes, as the archive | Long enough for slow mail | Codes that run out |
| Tries for one code | 5, as the archive | A slip or two is normal; guessing is hopeless | Codes that die |
| Codes one address may ask for | One a minute, 5 a day | A lost mail can be sent again | The limit being reached |
| Codes asked for from one place | 20 a day | Chambers share one connection; a script should not use up the day's codes | The limit being reached |
| Codes NM sends in a day | 200, of which joining may use 100 | Strangers joining cannot use up the codes that users need. Gmail stops an account at 500 mails a day ([Google](https://support.google.com/mail/answer/22839), seen in search results on 15 December 2026), and NM's alerts use the same account | The limit being reached |
| New accounts in a day | 20 | Bounds what trials can cost the owner; raised as NM becomes known | People turned away |
| How to ask for more allowance | [NM's support address] | Set by the owner before launch | — |

## 6. Running it alone

- **The stand-ins it needs:**
  - the matter store and records, as their own stand-ins;
  - a gateway that answers sign-in with a set person and dictation with set words, and takes a code without sending it;
  - no real provider is called in a test.
- **The stand-in it offers:** a front door that answers every card from a script, including each refusal and a progress stream
  that breaks and comes back. Part 1 builds and tests its screens against it.

## 7. Tests

- **Its own logic.** Each account state allows exactly what section 3.1 says. A message is refused when nothing is left,
  and stays in the box.
- **The balance.** It falls by each call's cost, once, even when a step is replayed. Ten calls started together at a low balance
  take it past zero by one call at most. A turn that runs out pauses, and after more is given it finishes with no call repeated.
- **Codes.** A wrong, old or used code confirms nothing. The same address on a second account, or another form of it, gets no
  second trial. No code and no address appears in any event or log. When joining has used its share of the day's codes,
  or the day's new accounts are reached, the owner is emailed, alerts still go out, and people with accounts still get codes.
- **Passwords.** An address NM knows and one it does not get the same words in the same time. A right password on an unknown
  device opens nothing without the code. A new password needs the code, ends every session and forgets every
  device. The pause passes by itself, and a stranger's tries do not stop a known device. The
  password is in no event, log, file or answer.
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
| `arrive/store_pending_accounts.py` (230 lines) and `arrive/account_confirmation_contracts.py` | Six-digit codes: made, sent again, tried at most five times, gone after 15 minutes | Section 3.4. It keeps the code itself, locked; NM keeps only a fingerprint |
| `arrive/attempts_contracts.py` (112 lines) | Limits on wrong tries, for one person and for one place, that pass by themselves | Sections 3.4 and 3.7 |
| `arrive/mail_gmail.py` (105 lines) | Mail through the owner's Gmail account | H55, for an email code |
| `arrive/advocate_contracts.py`, lines 221 to 300 and 465 to 471 | A password made one-way with its settings kept beside it; a compare that takes the same time; the same work done for an address nobody has | Section 3.7, with today's settings. Its rule (8 characters with four kinds of character) is not taken |
| `app/api.py`, lines 1193 to 1257 | Asking for a new password: the same answer either way, every try counted, all sessions ended | Section 3.7. Its emailed link is replaced by codes (FR-23) |
| `arrive/` (the rest) | Emailed reset links, approving professionals, the file-based account store | Not taken (DR-012, DD-1) |
| `app/api.py` (the rest, 3,163 lines) | Routes for the archived engine | Not taken (02 section 12) |

## 9. Done

The part counts as built when:
- every card above passes its tests from both sides;
- the stand-in front door drives part 1's screens through every Playwright scenario;
- the owner has registered NM with Google and with Microsoft, and signed in with each;
- a test user has joined with an email address, signed in on a second device, and set a new password;
- the load test passes with 50 people connected;
- codes have reached real mailboxes at Google, Microsoft and one other service, and were not taken for spam;
- the owner has set the support address and the trial allowance.

## 10. Traces

| Requirement or decision | Where |
|---|---|
| FR-01, FR-24 | H2 |
| FR-05, FR-50 | Through H2 and H7 |
| FR-22 | Through H6 |
| FR-29, FR-65, FR-67 | H5 |
| FR-23 | Sections 3.4 and 3.7 |
| FR-34, AD-15 | H1, H56; sections 3.1, 3.2 and 3.7; DQ-13 |
| FR-53, FR-58, FR-70 | H51 |
| FR-57, DR-009 | H11, H41; sections 3.1 and 3.4 |
| FR-31, FR-32 | Section 3.5 |
| FR-72, FR-73, DR-012 | H52, H2, H11; sections 3.4 and 3.5; DQ-11 and DQ-12 |
| AD-10 | H37; section 2.1 |
| AD-20 | Through H3 and H5 |
| DR-014 | H53; the devices in H51 |
| Q-2 | Sections 2.1 and 3.3 |

## 11. Questions for the owner

**DQ-11. The allowance, checked before every model call.** That it is measured by what the work costs NM was decided in
[DR-012](../decisions/DR-012-joining-plans-and-payment.md).
- *The owner's answer, 15 December 2026:* costs are counted and the balance brought up to date after every message, and what is
  left is checked before every model call.
- *How it works:* section 3.5.
- *What it changes:* DR-012 said a running turn is always finished. Now a turn pauses when the allowance runs out, perhaps
  before its answer is written. Nothing is lost, and the warning at 20% is there to make it rare.
- *Still proposed:* the user sees the share left, such as "60% left", never an amount of money. An amount would be NM's cost,
  not a price, and prices come only in version 2.
- *Proposed FR-73, a Must:* "The user can see how much of their allowance is left, brought up to date after every message. NM
  checks what is left before every model call. When it runs out, NM says so and tells them how to ask for more; a turn under
  way pauses with its work kept, and can be continued once there is more."
- *In 02:* section 6, step 1, and what pauses a turn.
- *The owner sets, before launch:* how much the trial gives.

**DQ-12. One-time codes: by email in version 1, by SMS in version 2.**
- *The owner's answers, 15 December 2026:* first a mobile number and an email address, each checked by a code; then, once the
  costs were known, codes by email only in version 1, with SMS parked for version 2.
- *How it works:* section 3.4. Version 1 does not ask for a mobile number, because NM asks only for details it uses (FR-70).
- *What it costs:* nothing through the owner's Gmail account, up to its limit.
- *The gap it leaves:* the mobile number was what stopped one person taking many trials. *Proposed for version 1 instead:* one
  trial for each email address, and at most 20 new accounts a day to start, which the owner can raise.
- *Proposed FR-70, a Must:* "At their first sign-in, a user registers: their name, the statement FR-53 asks for, and their
  acceptance of the terms of use and the privacy notice. An email address that Google or Microsoft has not confirmed is confirmed
  by a one-time code first. They can see and change their details at any time on their profile page. NM asks only for details it
  uses."
- *Proposed FR-72, first sentence:* "Every new account starts with a trial allowance, given once for each email address."
- *Proposed FR-57, added:* closing an account also leaves, for one year, the keyed fingerprint of an email address that had a
  trial. *Why:* without it, a person could close the account, register again and take a new trial, as often as they liked.
- *Proposed, a new requirement for version 2:* "A user confirms a mobile number with a code sent by SMS. It guards the trial
  allowance, and is a second proof for a new device and a new password."
- *In 02:* sections 2 and 10 and AD-15: the owner's mail account may also send a code, or a notice about an account, to a user.
- *For version 2, found on 15 December 2026:*
  - a sender of SMS codes must first be registered, with its sender name and the wording of each message
    ([TRAI](https://trai.gov.in/advice-to-senders));
  - one provider asks for a PAN card, proof of the business and a letter of authority, says an individual may register, and
    gives the fee as Rs. 5,900, once ([Infobip](https://www.infobip.com/docs/essentials/asia-registration/dlt-registration)).
    Another's is given as yearly;
  - each SMS costs about 10 to 45 paise on providers' own pages;
  - a code from an authenticator app on the phone costs nothing and needs no registration. It is worth weighing beside SMS as the
    second proof, though it does not guard the trial.

**DQ-13. Email and password, as a third way to sign in.**
- *The owner's answer, 15 December 2026:* people may also register with an email address and password, along with Google and
  Microsoft. This replaces the answer in DR-002 and DR-012 that NM keeps no passwords.
- *How it works:* section 3.7. A code by email sets a new password, as the owner asked.
- *What NM takes on:* guarding passwords and noticing guesses, which Google and Microsoft otherwise do. The sign-in page
  therefore still offers those two first.
- *What codes by email alone mean:* the user's mailbox becomes the key to their account until version 2. The standard does not
  accept email for sign-in codes, for that reason. It is still much better than a password alone, and people who want more have
  Google and Microsoft.
- *Added for the owner to accept:*
  - a code by email when a password is used on a new device;
  - long passwords with no rule about symbols. This replaces the owner's rule of 6 September 2026 in the archive (8 characters
    with four kinds of character), which the standard now says not to impose;
  - the owner's own account stays with Google or Microsoft only;
  - someone who has lost every way they have to sign in cannot be let back in, in version 1.
- *Proposed FR-34, a Must:* "Users sign in with their Google or Microsoft account, or with an email address and password, and each
  sees only their own matters. NM never keeps a password in a form that can be read back."
- *Proposed, a new requirement, a Must:* "A user who has forgotten their password can set a new one with a one-time code sent to
  their email address."
- *FR-23 stands as written:* NM still never asks for a password or a code in a reply, a draft or a question, and sends no link.
- *In 02:* AD-15; section 3, the front door's row; section 8, the accounts row; section 10, signing in; and section 12, where the
  archive's password code becomes a candidate.
- *Mail:* 200 codes a day is enough to start. Well before NM nears Gmail's limit it will need a mail service of its own, at about
  1 to 3 paise a mail on the services' list prices of 15 December 2026.
