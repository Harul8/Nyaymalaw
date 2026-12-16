# 03 Design: part 2, the front door

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026, as version 1.0 ([DR-024](../decisions/DR-024-design-accepted.md)); its words are draft 0.12's. DQ-11 to DQ-13 accepted ([DR-015](../decisions/DR-015-sign-in-codes-and-allowance.md)). H11 changed with part 3 ([DR-016](../decisions/DR-016-owners-console.md)). DQ-29 accepted ([DR-019](../decisions/DR-019-reuse-connections-and-agreeing.md)): three texts to accept, and again when one changes. Version 1.5 applies [DR-031](../decisions/DR-031-email-and-password-first.md): an email address and password first (section 3.7). Version 1.6 applies [DR-032](../decisions/DR-032-codes-in-version-2.md): codes by email, and a new password for a forgotten one, in version 2 (sections 1, 2.2, 3.4, 3.7, 4, 5, 7, 9 and 10). Version 1.7 applies [DR-033](../decisions/DR-033-passwords-6-to-12.md): a new password has 6 to 12 characters (sections 3.7 and 5) |
| Date | 16 December 2026 |
| Part of | [03 Design](README.md) |
| Built on | 02 section 3 (part 2), sections 6 and 10; AD-15, AD-20; [DR-008](../decisions/DR-008-gateway-shared-code.md), [DR-012](../decisions/DR-012-joining-plans-and-payment.md), [DR-013](../decisions/DR-013-payment-in-version-2.md), [DR-014](../decisions/DR-014-archive-carry-overs.md), [DR-015](../decisions/DR-015-sign-in-codes-and-allowance.md), [DR-019](../decisions/DR-019-reuse-connections-and-agreeing.md) |

*Why this part exists: everything that reaches NM from outside comes through one place, and that place decides whether to let
it in. If every part had to check who was asking, one of them would one day forget. The front door checks once, the same way,
for every request, and the parts behind it never face the internet.*

## 1. Purpose

- **It owns:**
  - signing in through Google or Microsoft, or with an email address and password (DR-015); signed-in devices, and signing out
    (FR-34, AD-15);
  - registration, the profile and closing an account (FR-53, FR-57, FR-58, FR-70);
  - from version 2, confirming an email address with a one-time code, where Google or Microsoft has not done so (DR-015, DR-032);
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
| Output | The session, in a cookie the page's scripts cannot read; and whether the account still needs to register, is suspended, is being closed, or is ready. |
| Failures | `access.signin_failed`, `access.joining_full`; those of H33. |
| Side effects | An account and a session saved. |
| Bound | 30 seconds, most of it the provider's. |

*Why the account number and not the email address:* an email address can change hands, and Microsoft does not promise that
every work account's address is checked. The provider's account number stays the same for the life of the account. So the
number says who a person is, and the address is only kept and shown.

**H56. Email and password** *(DR-015; codes from version 2, DR-032)*

| | |
|---|---|
| Used by | Web page |
| Purpose | Let a person join, sign in and set a new password with an email address, without Google or Microsoft (FR-34). |
| Input | *In version 1 (DR-032).* *Join:* the email address and the password chosen, typed twice *(strict)*. *Sign in:* the address and the password *(strict)*. *From version 2.* *Join:* the email address; then the code sent to it, with the password chosen *(all strict)*. *Sign in:* the address and the password; and, on a device NM does not know, the code sent to the address *(strict)*. *Forgot:* the address; then the code sent to it and the new password *(strict)*. *In both.* *Change* or *add* a password, from the profile. *Add* or *remove* a Google or Microsoft account, from the profile. |
| Task | As section 3.7. *Join* starts an account in the state *registering*, once the code has shown the address is theirs (in version 1, at once, the address not confirmed), unless the day's number of new accounts is reached; registration then goes on as for anyone (H51). *Sign in* opens a session exactly as H1 does. |
| Output | As H1. Every answer about an address is the same whether NM knows the address or not. |
| Failures | `access.signin_failed`, `access.joining_full`, `access.password_weak`, `access.too_many_tries`; from version 2, `access.code_refused`, `access.codes_limit` and those of H55. |
| Side effects | An account, a session or a new password saved. After a new password, every session of the account ends, and its user is told on the page at the next sign-in, and from version 2 by email. |

**H51. Register and the profile**

| | |
|---|---|
| Used by | Web page |
| Purpose | Register a new user once, and let every user see and change their own details (FR-53, FR-58, FR-70). |
| Input | *From version 2 (DR-032): send a code* to the account's own email address, and *confirm* it *(strict)*. *Register:* the name *(free)*; whether they are an advocate enrolled with a Bar Council *(strict)*; if so, the Bar Council and enrolment number *(free)*; if not, their legal qualification, if any *(free)*; the versions of the terms of use, the privacy notice and the notice on sharing with the AI model provider they accepted, each on its own *(strict)*. *Accept:* the new version of any of these that has changed *(strict)* (DR-019). *See.* *Change:* any of the details. *Devices:* list the account's sessions, or sign one out *(strict)*. The request number, for a write. |
| Task | *Send a code* and *confirm:* as section 3.4. *Register:* from version 2, refuses until the email address is confirmed, by Google or Microsoft or by a code; in version 1 an address that neither has confirmed goes on unconfirmed (DR-032). Refuses unless all three are accepted, each in the version now in force. Saves the details and makes the account active. Gives the trial allowance (FR-72), unless this email address has already had one. *Accept:* as section 3.9. *Change:* saves the change as a new line; the old line is kept. Code's checks read the advocate statement to decide whether to add the notice of FR-58. |
| Output | The details as saved, which versions of the three texts were accepted and when, any that waits for the user's yes with what changed in it, and whether a trial was given. *Devices:* each session with its browser, system and last use, and which one is this one. |
| Failures | `handover.refused`, naming what is missing; from version 2, `access.code_refused`, `access.codes_limit` and those of H55. |

**H2. Send a message**

| | |
|---|---|
| Used by | Web page |
| Purpose | Take what the advocate sent, and say it was received only once it is saved (FR-01, FR-24). |
| Input | *A piece* of a file: the file's number, its whole size, which piece this is, and the piece *(strict)*. *Send:* the matter, or *new* *(strict)*; the words *(free; may be empty when papers are sent)*; each file that has gone up, by its number and fingerprint *(strict)*, with its name; the question of NM's that this answers, if any *(strict)*; the request number *(strict)*. |
| Task | *A piece:* refuses a file over the size limit at its first piece ([part-09-paper-reader.md](part-09-paper-reader.md), section 5), and passes the piece on (H3). *Send:* 1. Checks that some allowance is left (H52). 2. Passes the message, and the files by their numbers, to the matter store (H3), which saves them and queues or continues the turn. |
| Output | *A piece:* how much has arrived. *Send:* as H3: the matter; the entry; each paper; and whether a turn started, joined the open one, or waits in line (FR-65). |
| Failures | `access.allowance_used`, with how to ask for more; `access.terms_changed` (section 3.9); `upload.too_large`; those of H3. On any failure nothing is saved, and the page keeps the words in the message box. |
| Side effects | As H3. |

*Why in pieces:* the tunnel refuses any one request over 100 MB on the plans NM is likely to use
([Cloudflare](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/4xx-client-error/error-413/), seen in search
results on 15 December 2026), and it would refuse in its own words, with NM knowing nothing of it. NM takes one file of that size, and
several at once. In pieces, no request comes near the limit, the page can show how far each file has gone, and a phone that loses its
connection carries on where it was.

**H5. Progress**

| | |
|---|---|
| Used by | Web page |
| Purpose | Show the advocate what NM is doing, as it happens, and catch up after a break (FR-29, FR-65). |
| Input | The matter *(strict)*, and the number of the last change the page has shown ([part-05-matter-store.md](part-05-matter-store.md), section 3). |
| Task | Follows the matter through the matter store (H7, *open*, from that number onwards), and sends the page each new progress line, question, reply, change of a paper's state or of the turn's, in order and with its number. Failures go in the plain words of the shared list ([shared.md](shared.md), section 5). Says it is still there every so often, checks that the session is still live, and ends after a set time, when the page asks again from where it was (section 5). |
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
| Failures | `access.allowance_used`; `access.terms_changed` (section 3.9); those of H29. The page keeps the recording until its words are in the box, and offers to try again. |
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
| Task | 1. Marks the account *closing*, and ends all its sessions. 2. Marks every matter and the advocate's own folder deleted (H7, *delete all*). 3. Marks the account *closed*. The deletion job then removes everything ([data.md](data.md), section 7), and the account's number joins the list of deletions, so that a restore does not bring it back (DR-018). |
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
| Input | The owner's account *(strict)*. *List*, or *one account*. *Suspend* or *lift*, with the account. *Give*, with the account and an amount. *Plan*, with the account, an amount for each month, and its last month, at most a year ahead (DR-016). *Correct*, with the account and an amount to take back or add. *Joining*, with the trial's amount and the number of new accounts a day (DR-016). All strict. With every act, a note saying why *(free, required)* and the request number. |
| Task | *List:* each account's number, name, email address, advocate statement, state, when it joined and last signed in, and the share of its allowance left. *One account:* those, with the other details registered, each change of state, each amount given or taken back, and the plan, each with when and the note. *Suspend:* ends its sessions at once, and from then on nothing is spent for it (section 3.5); nothing is deleted. *Give:* adds to the balance, as a new line. *Plan:* section 3.5. *Correct:* changes the balance, as a new line marked a correction, never to below nothing. *Joining:* the new values hold for whoever joins next. Every act records who, when and why. |
| Output | The list or the account; after an act, the account as saved. |
| Failures | Any account other than the owner's is refused (`access.not_yours`), and the owner is emailed. `handover.refused` for an act with no note. |

**H37. Are you there?**

| | |
|---|---|
| Used by | The outside check ([part-12-records.md](part-12-records.md)) |
| Purpose | Let something outside the computer know that NM answers (AD-10). |
| Input | None. No session is needed. |
| Output | That NM is working; or that it is not: when the front door is closed (section 3.8), or when an alert to the owner has waited too long unsent ([part-12-records.md](part-12-records.md), section 3; DR-019). Nothing else: not which of the two, no version, no count, no name. |

**H60. What the user stated**

| | |
|---|---|
| Used by | Code's checks (part 8), in the worker program |
| Purpose | Say whether FR-58's note belongs on a reply or draft. The note is then saved with the reply (H26), and export finds it there. |
| Input | The account *(strict)*. |
| Task | Reads the statement of FR-53 as it stands now. It is the front door's own shared code, which the worker calls as the gateway does to read the balance. |
| Output | Whether the user has stated that they are an advocate *(strict)*. Nothing else of the account. |
| Failures | `store.busy`. If it cannot be read, the note is put in: one too many does no harm. |
| Side effects | None. |

**H61. Keep the accounts**

| | |
|---|---|
| Used by | The turn runner, each day; the restore steps, before NM starts ([data.md](data.md), section 8) |
| Purpose | Clear what the accounts file no longer needs, and finish what was left half done ([data.md](data.md), section 7). |
| Input | None; or *after a restore*, with the accounts on the list of deletions *(strict)*. |
| Task | Finishes closing any account still marked *closing* (H41). Once a closed account's matters are gone, asks records to remove its monthly totals (H40), and then removes the account. Removes sessions that have ended, codes and wrong tries a day old, devices not used for their time, accounts left *registering* for a day, and the marks of trials a year after their account closed. It finds its work in the file each time it runs, so running it twice is safe. It is the front door's own shared code, run in the worker, because only the front door writes these records. |
| After a restore | Ends every session, forgets every known device, and marks each account on the list *closing*, so that nobody can sign in to it (DR-018). The daily run then finishes closing it. |
| Output | How many of each were removed, and how many closings were finished. |
| Failures | `access.keeping_failed`: tried again within a bound; the owner is emailed. |

**Cards it uses:** H3, H7, H8, H9 and H42 (matter store and export), H6 (turn runner), H13 (feedback, for the console), H33
(sign in, gateway), H55 (a one-time code, gateway, from version 2), H29 (the speech model, gateway), H34 (events) and H36 (its own
health check).

## 3. Stages and rules

### 3.1 The states of an account

| State | What the user can do | How it changes |
|---|---|---|
| Registering | Register, or close | Registering makes it active. Left unfinished for a day, it is removed |
| Active | Everything | The owner suspends it, or the user closes it |
| Suspended | See that it is suspended and how to ask why; close it | The owner lifts the suspension |
| Closing | Nothing. Signing in says that the account is being closed | Becomes closed once its matters are marked deleted |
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
- **The owner's console asks for nothing beyond that sign-in in version 1** (DR-016). The owner's Google or Microsoft account is therefore
  its key, and should have two-step sign-in turned on there.

### 3.3 Requests from elsewhere

- **A change is taken only from NM's own page.** The front door refuses any request whose origin is another site, and requires
  the page's own anti-forgery value with every change. Both come from the archive, and each covers what the other misses.
- **The browser is told to refuse the rest.** Every answer carries headers that allow only NM's own files, scripts and
  connections, and refuse to be shown inside another site. The archive sent this policy in report-only form; NM enforces it.
  The sign-in buttons are links to NM's own address, which then sends the browser to Google or Microsoft, so the policy does
  not stop them.
- **No matter content in an address.** Addresses carry identifiers only, because addresses end up in logs and history.

### 3.4 One-time codes and new accounts

**Codes come in version 2, by email, and by SMS too** (DR-015, DR-032; FR-77). Version 1 sends none: it does not confirm an
address that Google or Microsoft has not confirmed, and asks for no second proof. What follows is version 2's, except the two rules
that guard the trial, which hold in version 1.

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
  at the same moment cannot all spend the same money. If all that is left is set aside, the call waits for one under way to end. If nothing
  is left, it is not sent.
- **After every call,** the true cost comes off the balance and what was set aside is let go. The page shows the new share when
  each message has been dealt with.
- **When it runs out during a turn,** the turn pauses. Everything done is kept (FR-31). The page says so and how to ask for
  more. Once the owner has given more, Continue carries on from where it stopped, with nothing paid for twice (FR-32).
- **A warning comes first,** when little is left (section 5), so that a pause is not a surprise.
- **It can pass zero by one call at most,** because a call is let through while anything is left.
- **It is checked against the records each day** (H54), because the same cost is also written there.
- **The share left is a share of what the balance was when it was last added to.** A trial starts at 100%. An account given more when it
  had little left is at 100% again.
- **A suspended account spends nothing.** The same check before every call also looks at the account's state. If it is suspended, the
  call is not sent, and a turn under way pauses with its work kept. Ending the sessions alone would not stop a turn that was already
  running. After the suspension is lifted, Continue carries on.
- **A plan of an account's own (DR-016)** gives an amount for each month until its last month. The first time the balance is
  read in a new month, it is brought up to that amount, in the same transaction, if it is below it. If it is above, it is left alone.
  What is unused is not carried over. No job does this, so none can fail to.

### 3.6 Uploads and downloads

- A file comes in pieces (H2). Each is passed to the matter store as it arrives, never held whole in memory, and the file is recorded only
  once it is whole ([data.md](data.md), section 3, rule 7). The files of the advocate's own folder (H42) go up the same way.
- A download is served as a file to save, never opened inside NM's own page. A paper someone uploaded could otherwise run as a
  page with the advocate's own access.

### 3.7 Email and password

*Why it needs more care than Google or Microsoft: with those, the provider guards the password, notices a strange sign-in and
asks for a second proof. With NM's own passwords, all of that is NM's work, and behind the password are privileged matters.*

- **Joining.** The address comes first. The code and the password chosen are then sent together, and NM looks at the password only
  once the code has shown that the address is theirs. If the address already has an NM
  account, the page says the same thing as for a new one, and the mail says instead that there is an account and which way to
  sign in. So the page never tells a stranger who uses NM. In version 1 there is no code and no mail: the address and the
  password come together, and joining with an address that has an account fails, so a stranger can learn that it has one (DR-032).
- **The password** has 6 to 12 characters, the owner's choice (DR-033), and is not one that many people use. There is no rule about capitals, numbers or symbols, and no
  forced change. The current standard says to impose neither
  ([NIST](https://pages.nist.gov/800-63-4/sp800-63b/authenticators), read 15 December 2026). Pasting one from a password manager
  works when it has 12 characters or fewer. A longer one is refused, never cut short. One made under earlier rules still opens its
  account.
- **What NM keeps** is a one-way result of the password, made slowly on purpose, so that guessing is slow and costly even for
  someone who stole the store. Nobody can read the password back, the owner included.
- **A device NM does not know** *(version 2, DR-032)* also needs a code sent to the email address. A password stolen or guessed, or reused from another
  website, therefore opens nothing by itself. A known device is remembered for a time by a secret of its own (section 5). The
  device someone joins on counts as known.
- **A forgotten password** *(version 2, DR-032)* is replaced with a code sent to the email address. NM sends a code, never a link (FR-23). Every
  session then ends, every known device is forgotten, and the next sign-in shows on the page when the password was changed. An
  account that has no password is not given one this way; the mail says which way to sign in. An address with no account is sent
  nothing. So the page says that *if* the address has an account, a message is on its way: that is true either way, and tells a
  stranger nothing.
- **In version 1 the password is the only key** (DR-032). Whoever has it can sign in from anywhere, and one forgotten cannot be
  replaced. **From version 2 the mailbox is the key.** Whoever controls a user's mailbox can set a new password and sign in. The page
  offers an email address and password first all the same, on the owner's word (DR-031), and asks a person who chooses a password to turn on two-step sign-in at their mail
  service. Version 2's second proof, which does not depend on the mailbox, closes this (FR-77).
- **The owner cannot open anyone's account,** and cannot be asked to. So in version 1 someone who has lost every way
  they have to sign in cannot be let back in: a Google or Microsoft account that is gone, or a password and the mailbox that
  would reset it; in version 1, a password alone (DR-032). Adding a second way in, below, is the protection, and the profile page says so.
- **More than one way in.** From the profile, with a code to the email address (in version 1, with the password typed again, or a
  fresh sign-in through Google or Microsoft, DR-032), a user may add a password, a Google account or a
  Microsoft account to the one they have. Someone who loses one can then use another. The last one cannot be removed.
- **Wrong tries are limited,** for each address and for each place they come from. Nothing is locked: the pause passes by itself,
  and the page says when. From version 2, tries from a known device are counted apart, so a stranger's guesses cannot keep the user out; in version 1
  they can pause the user's sign-in until the pause passes (DR-032).
- **The same words, in the same time,** whether the address or the password was wrong.
- **Accounts are never joined by themselves** because two addresses match. If they were, someone who set up an account with
  another person's address could wait for that person to arrive in it.

### 3.8 When NM cannot open its store

If a key is missing, or a file's version is not one this NM knows ([data.md](data.md), section 9), NM must not touch its data. But somebody
has to say so. So the web server starts *closed*:
- it answers every request with one plain page, which needs nothing from the store: NM is unavailable, the owner has been told, and nothing
  anyone saved has been changed;
- it takes no message, no file and no sign-in;
- it tells the outside check (H37) that NM is not working. The owner is then emailed from outside too, in case NM's own mail also fails.

When the computer itself is off, nothing of NM's can answer. A page already open says that it is reconnecting; one opened fresh shows the
tunnel's own error, in words NM cannot choose.

### 3.9 The three texts, and when one changes (FR-70, DR-019)

A user accepts three texts: the terms of use, the privacy notice, and the notice on sharing with the AI model provider. Their words, and where they are kept,
are in [part-01-web-page.md](part-01-web-page.md), section 5.

- **When a new version comes into force,** every user whose account holds an older one has something to accept. The page shows it at their next
  visit: which text, and what changed, with the whole of it one press away.
- **Until they accept,** whatever would send something of theirs to the AI model provider is refused with `access.terms_changed`: sending a message (H2),
  Continue (H6), dictating (H53), and adding to their own folder (H42).
- **Everything else stays open:** reading, the board, downloads, deleting a matter, the profile, and closing the account. *Why: what is theirs must
  never be held back to obtain a yes.*
- **A page that was open all along** learns of it from the refusal. What was typed stays in the box, and goes once the user has accepted and
  pressed Send again.
- **A turn already under way or in line goes on.** It was asked for under words the user had accepted.
- **Each acceptance is a new line,** with the version and when. Earlier lines are kept.

## 4. Failures

| Code | When | The user is told |
|---|---|---|
| `access.not_signed_in` | There is no live session | Please sign in. What was being written stays in the box |
| `access.signin_failed` | The provider refused, the person cancelled, the check value did not match, or the email address or password was wrong | Sign-in did not finish; for a password, that the address or the password is not right, never which |
| `access.password_weak` | A new password is too short, or one that many people use | Which of the two, and what would do |
| `access.too_many_tries` | Too many wrong passwords for one address, or from one place | That there were too many tries, when to try again, and that nothing is locked |
| `access.suspended` | The account is suspended, including when a model call is about to start | That it is, how to ask why, and that it can still be closed |
| `access.allowance_used` | A message or a dictation is sent, or a model call is about to start, with nothing left | That the allowance is used up, and how to ask for more. A message stays in the box; a turn under way is paused |
| `access.terms_changed` | A message, Continue, a dictation or something for the folder is sent while a new version of one of the three texts waits for the user's yes (section 3.9) | What changed, and that everything of theirs stays open meanwhile. What was being written stays in the box |
| `access.code_refused` *(version 2)* | The code typed is wrong, has run out, or was tried too often | That it did not match or has run out, and that a new one can be sent |
| `access.codes_limit` *(version 2)* | Too many codes were asked for | When to try again |
| `access.joining_full` | The day's number of new accounts is reached | That joining opens again tomorrow |
| `access.keeping_failed` | The daily job on the accounts failed | Nothing; the owner is emailed |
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
| Length of a new password | 6 to 12 characters (DR-033) | The owner's choice. The standard asks for at least 15 where there is no second check, as in version 1 (DR-032), and for at least 64 to be taken | Passwords refused; what users say |
| Passwords refused as common | A list kept with the installed code; also the user's own name and address | These are tried first by anyone guessing | Passwords refused |
| How passwords are made one-way | Argon2id, 19 MB of memory, 2 passes | The least that OWASP recommends ([its guide](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html), read 15 December 2026). The archive's setting is below today's least | Time for one sign-in |
| Wrong passwords before a pause | 5 for one address, 20 from one place, in 15 minutes, as the archive | A slip or two is normal, and chambers share one connection | Pauses |
| How long a known device is remembered *(version 2)* | 30 days since its last use, as the archive | A lost or sold device should not stay known | Codes asked for |
| How long a code lasts *(version 2)* | 15 minutes, as the archive | Long enough for slow mail | Codes that run out |
| Tries for one code *(version 2)* | 5, as the archive | A slip or two is normal; guessing is hopeless | Codes that die |
| Codes one address may ask for *(version 2)* | One a minute, 5 a day | A lost mail can be sent again | The limit being reached |
| Codes asked for from one place | 20 a day | Chambers share one connection; a script should not use up the day's codes | The limit being reached |
| Codes NM sends in a day | 200, of which joining may use 100 | Strangers joining cannot use up the codes that users need. Gmail stops an account at 500 mails a day ([Google](https://support.google.com/mail/answer/22839), seen in search results on 15 December 2026), and NM's alerts use the same account | The limit being reached |
| New accounts in a day | 20, then as the owner sets it in the console (DR-016) | Bounds what trials can cost the owner; raised as NM becomes known | People turned away |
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
  take it past zero by one call at most, and none is refused while there is some left. A turn that runs out pauses, and after more is given it finishes with no call repeated.
- **Codes** *(version 2, DR-032)*. A wrong, old or used code confirms nothing. The same address on a second account, or another form of it, gets no
  second trial. No code and no address appears in any event or log. When joining has used its share of the day's codes,
  or the day's new accounts are reached, the owner is emailed, alerts still go out, and people with accounts still get codes.
- **Passwords.** An address NM knows and one it does not get the same words in the same time. From version 2 (DR-032), a right password on an unknown
  device opens nothing without the code, and a new password needs the code, ends every session and forgets every
  device. The pause passes by itself, and, from version 2, a stranger's tries do not stop a known device. The
  password is in no event, log, file or answer.
- **Suspending.** An account suspended while a turn runs gets no further model call; the turn pauses, and finishes after the suspension
  is lifted, with no call repeated.
- **A text that changes** (DR-019). With a new version in force, a message, Continue, a dictation and an item for the folder are each refused, and
  everything else works. Accepting lets them through, and is saved once. A turn that was under way finishes. Registering with two of the three boxes is
  refused.
- **A plan's month.** A balance below the plan's amount is brought up to it once, however many calls read it at the same moment; one above
  it does not change; nothing is added after the last month.
- **Both sides of each card,** against the stand-ins above.
- **Each failure, forced:**
  - a session that has ended in the middle of a progress stream;
  - an account suspended while a turn runs: its stream ends, and its turn pauses and is kept;
  - a change sent from another site, and one without the anti-forgery value;
  - a provider that refuses, is slow, or returns someone else's check value;
  - an upload cut off halfway: nothing is recorded, and it carries on from its last piece; two files that together pass the tunnel's
    limit both arrive;
  - a store that will not open: every address gives the one plain page, nothing is taken, and the outside check is told;
  - NM stopped between each of the closing steps: the daily job finishes it.
- **Keeping users apart.** Two accounts with the same email address, one from Google and one from Microsoft, see nothing of
  each other's. One account asking for another's matter gets the same answer, in the same time, as for a matter that does not
  exist.
- **What leaves.** No answer carries a label, a code, a secret or another account's details. Every answer carries the security
  headers. No address carries matter words.
- **Load.** 50 people with a stream open each, sending messages and papers, within the bound of section 2.1.

## 8. Reuse

Under `Archived/nm/`. Each piece was inspected, and [reuse.md](reuse.md), section 3.2, gives the verdicts. The owner agreed to those marked *take* (DR-019), and
each brings only its mechanical work (AD-14).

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
- a test user has joined with an email address and signed in; from version 2, has also signed in on a second device and set a new password;
- the load test passes with 50 people connected;
- from version 2, codes have reached real mailboxes at Google, Microsoft and one other service, and were not taken for spam;
- the owner has set the support address and the trial allowance.

## 10. Traces

| Requirement or decision | Where |
|---|---|
| FR-01, FR-24 | H2 |
| FR-05, FR-50 | Through H2 and H7 |
| FR-22 | Through H6 |
| FR-29, FR-65, FR-67 | H5 |
| FR-23 | Sections 3.4 and 3.7 |
| FR-34, AD-15; FR-76 in version 2 | H1, H56; sections 3.1, 3.2 and 3.7 |
| FR-53, FR-58, FR-70 | H51, H60; sections 3.4 and 3.9 |
| FR-57, DR-009 | H11, H41, H61; sections 3.1, 3.4 and 3.5 |
| FR-31, FR-32 | Section 3.5 |
| FR-72, FR-73, DR-012 | H52, H2, H11; sections 3.4 and 3.5 |
| DR-015 | Sections 3.4, 3.5 and 3.7 |
| AD-10 | H37; section 2.1 |
| DR-019 | Section 3.9; H37; H51 |
| AD-20 | Through H3 and H5 |
| DR-014 | H53; the devices in H51 |
| Q-2 | Sections 2.1 and 3.3 |

## 11. Questions for the owner

None is open. The owner accepted all three on 15 December 2026 ([DR-015](../decisions/DR-015-sign-in-codes-and-allowance.md)). That record holds the
owner's answers, what each replaces, the new wording in 01 and what SMS needs in version 2.

**DQ-11. The allowance, checked before every model call.** Section 3.5; FR-73. A turn now pauses when the allowance runs out,
where DR-012 had it finish. The user sees the share left, never an amount of money: an amount would be NM's cost, not a price,
and prices come only in version 2.

**DQ-12. One-time codes: by email in version 1, by SMS in version 2.** Section 3.4; FR-57, FR-70, FR-72 and FR-77. With no
mobile number to guard it, the trial is guarded by one for each email address and a daily number of new accounts.

**DQ-13. Email and password, as a third way to sign in.** Section 3.7; FR-34 and FR-76. With it the owner accepted:
- a code by email when a password is used on a device NM does not know;
- long passwords with no rule about symbols, in place of the archive's rule of 6 September 2026 (8 characters, with four kinds of
  character);
- the owner's own account through Google or Microsoft only;
- that someone who has lost every way they have to sign in cannot be let back in, in version 1.

**For the owner to set before launch:** how much the trial gives.
