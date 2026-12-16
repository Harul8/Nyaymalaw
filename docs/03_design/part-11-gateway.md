# 03 Design: part 11, the gateway

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026, as version 1.0 ([DR-024](../decisions/DR-024-design-accepted.md)); its words are draft 0.15's. H55, with the mail that says what its code is for, and the balance check accepted ([DR-015](../decisions/DR-015-sign-in-codes-and-allowance.md)). H12 changed with part 3, and NM waits until a new version is approved ([DR-016](../decisions/DR-016-owners-console.md)). DQ-22 accepted: H31 also carries the list of deletions ([DR-018](../decisions/DR-018-late-papers-restores-last-days.md)). DQ-28 accepted: nothing opens a connection on the way ([DR-019](../decisions/DR-019-reuse-connections-and-agreeing.md)). Version 1.1 applies [DR-026](../decisions/DR-026-norton-until-launch.md): the one exception, in section 4. Version 1.6 applies [DR-032](../decisions/DR-032-codes-in-version-2.md): mail to a user, and H55, from version 2 |
| Date | 16 December 2026 |
| Part of | [03 Design](README.md) |
| Built on | 02 section 3 (part 11), section 10, AD-6, AD-11, AD-15, AD-19; [DR-008](../decisions/DR-008-gateway-shared-code.md), [DR-015](../decisions/DR-015-sign-in-codes-and-allowance.md), [DR-018](../decisions/DR-018-late-papers-restores-last-days.md), [DR-019](../decisions/DR-019-reuse-connections-and-agreeing.md) |

*Why this part exists: confidentiality is decided by what leaves NM. If every call that leaves passes through one place, that
place can refuse what is not allowed, record what went where, and a test can prove nothing leaves any other way (AD-11).*

## 1. Purpose

- **It owns every call that leaves NM,** from either program, signing in included (DR-008):
  - the approved list of processors, and what each may receive;
  - the check that a model is given only instructions the owner approved (FR-36);
  - metering every call's tokens and cost;
  - trying temporary failures again, within a bound;
  - writing every call in the outgoing-data log (H35).
- **It never:**
  - sends anything to a processor not on the list;
  - sends a processor a kind of material the list does not allow it;
  - decides what to send. The parts decide; the gateway allows, refuses and records.
- **It is shared code,** used by both programs, with one list and one log (DR-008).
- **It is the only code that reads the keys** to outside services. The keys are kept protected by Windows for the account
  NM runs under. The owner enters them once, when NM is installed. They are never written in a record, a log or a file of
  the code.

## 2. The approved list

02 section 10 is the one home for which processors are approved. The gateway's list, kept in NM's installed code, must match
it; a test compares the two. Changing the list is therefore an update, installed on purpose with the owner's yes.

The list also says what kind of material each processor may receive. The gateway refuses any other kind:

| Processor | May receive | Approved |
|---|---|---|
| OpenAI: Luna, Terra and its speech model | Matter text, page images and recordings, for each call | DR-002 |
| Cloud storage for backups | Locked backups, and the locked list of recent deletions (DR-018) | To be chosen and approved before launch (AD-19) |
| A web search service | Search queries, and requests to open a page | A separate service, chosen as [part-10-authority-sources.md](part-10-authority-sources.md) section 4 says (DQ-6, DR-011), and approved by the owner before web search is switched on (AD-6) |
| The owner's Gmail account | Alerts: a code, its meaning, a time and a count | DR-002, AD-10 |
| The owner's Gmail account, for a user *(version 2)* | To the user's own email address, in fixed words: a one-time code, or a notice about their account | DR-015, DR-032 |
| An SMS service *(version 2)* | A mobile number and a one-time code, in fixed words (FR-77) | To be chosen and approved by the owner before version 2 |
| Google and Microsoft sign-in | The steps of signing in only | AD-15 |

The tunnel (02 section 9) carries the page's traffic into NM. NM never calls it, so it is not on this list. It stays on 02's
list of processors because it can see that traffic.

## 3. Cards

Every card here is at version 1. Every call through the gateway:
- names its turn or job, its step, and the account and matter as numbers *(strict)*, so that the outgoing-data log and the
  events read under one number (AD-10, point 6);
- is checked against the list: processor and kind (section 2);
- goes only over a connection that nothing has opened on the way (section 4);
- writes its outgoing-data entry (H35) and its events (H34), whether it succeeds, fails or is refused.

**H29. A model call**

| | |
|---|---|
| Used by | The engine (the lead, search agents, the reviewer, the other-side tool) and the paper reader (reading scans, hearing voice notes, translating) |
| Purpose | Every call to a model. |
| Input | The approved version's fingerprint *(strict)*. The instructions. The material: the matter's text, page images or recordings, with papers inside a block marked as evidence, as the calling part built it (02 section 10). In a turn's later rounds, the model's own working from the earlier ones, locked, as the provider gave it. The tools offered, by their card names *(strict)*. Where code will act on the output, the shape it must have *(strict)*. The numbers of the turn, step, account and matter *(strict)*. |
| Task | 1. Checks the processor and the kind. 2. Works out the fingerprint itself, from the instructions, the model and how hard it reasons, and refuses the call unless that fingerprint is approved (FR-36). Instructions changed under an approved fingerprint are refused too. 3. Checks that the account is not suspended, and its balance, and sets aside the most the call could cost; with nothing left, refuses the call (section 4; DR-015). 4. Sends the call, asking the provider not to keep it, so matter text is not stored with the provider (Q-2, 02 section 7). 5. Tries temporary failures again (section 4). 6. Meters the tokens and cost, takes the cost off the balance, and records the model the provider actually used (FR-33). |
| Output | The model's output, as it came. Its working, locked by the provider so that only its models can read it, for the caller to keep and send back (part 7, section 2.2). Tokens, cost, the model actually used, and the provider's own request number. |
| Failures | `access.allowance_used`, `access.suspended`, `gateway.provider_temporary`, `gateway.provider_refused`, `gateway.instructions_not_approved`, `gateway.not_allowed`, `gateway.key_missing`, `gateway.connection_opened`. |
| Side effects | The provider is paid for the call. The caller saves the output at once (H28), because the provider keeps no copy. |
| Bound | 10 minutes, as an assumption. Long reasoning can take minutes; past the bound, the call counts as a temporary failure. |

*What the gateway does not do:* it does not check whether the output fits what the caller asked for. The caller checks that
on its side ([shared.md](shared.md), section 6).

*Stop:* a call already under way is not cut off. Its result is returned and saved, because it is paid for either way (02
section 6).

**H30. A web search**

| | |
|---|---|
| Used by | Authority sources |
| Purpose | Search the web, or open a page, when the advocate has asked (FR-68, AD-6). |
| Input | *Search* or *open a page* *(strict)*. The query *(free)*, or the page's address *(strict)*. The search's number *(strict)*. The numbers of the turn, step and matter. |
| Task | Checks the processor and the kind. A page may be opened only if a search made through the gateway in this turn returned its address, or it is on the approved list of official sites (AD-6). The gateway keeps the addresses each search returned for the rest of the turn. After a restart that list is empty; opening an earlier result is then refused with that reason, and the search is run again. |
| Output | For a search: each result's address, title and summary. For a page: the page as received, up to a size limit. Authority sources reads its text; a file, such as a PDF, goes to the paper reader first ([part-10-authority-sources.md](part-10-authority-sources.md), section 4). |
| Failures | `gateway.page_not_allowed`, `gateway.provider_temporary`, `gateway.not_allowed`, `gateway.connection_opened`. |
| Side effects | The outgoing-data log records the search by its number. Its words stay with the matter (DD-3). |
| Bound | 30 seconds a call. |

The check that the search was asked for by the advocate's own message in the same turn is made by authority sources, and
again by the matter store when it saves the search (H46). The gateway cannot read the matter, so it makes the checks it can
make itself: the processor, the kind, and that a page was returned by a search.

**H31. A backup, and the list of deletions**

| | |
|---|---|
| Used by | The matter store's backup and deletion jobs (H38) |
| Purpose | Send each day's locked backup to cloud storage, and check that no copy older than 30 days is left (FR-62, FR-63). Send the locked list of recent deletions, so that a restore does not bring back what was deleted (DR-018). |
| Input | *Send* (the package and its date), *send the list of deletions* (the locked list and when it was made), *list*, or *remove* (a copy) *(strict)*. |
| Task | *Send*, for either: refuses anything that does not carry the backup lock's mark, so nothing unlocked can ever leave. Sends it, then checks that the storage holds it whole, by size and fingerprint. A new list of deletions takes the old one's place only once it is there whole. *List* and *remove:* as named, for backups only. |
| Output | Stored, with its fingerprint; or the list of copies. |
| Failures | `gateway.not_allowed` (not locked), `gateway.provider_temporary`, `gateway.connection_opened`. |
| Bound | One hour to send a backup, as an assumption; one minute for the list. |

**H32. An alert**

| | |
|---|---|
| Used by | Records |
| Purpose | Tell the owner at once of a failure that needs them (FR-67, AD-10, point 7). |
| Input | The code, the time and the count *(all strict)*. |
| Task | Writes the mail from fixed words, the code, its meaning from the one list ([shared.md](shared.md), section 5), the time and the count. Nothing else can be put in. There is no link. Sends it through the owner's Gmail account to the owner. |
| Output | Sent, or failed. |
| Failures | `gateway.mail_failed`, `gateway.key_missing`, `gateway.connection_opened`. |
| Bound | 30 seconds. |

*Why the mail is built from fixed words:* a field the caller could fill freely is a way for matter words to reach an inbox.
With fixed words and a code, there is none.

**H33. Signing in**

| | |
|---|---|
| Used by | Front door |
| Purpose | Learn who the user is from Google or Microsoft (FR-34, AD-15). |
| Input | The provider *(strict: Google or Microsoft)*; the code the provider gave the user's browser; and the check value NM set when the sign-in began *(strict)*. |
| Task | Exchanges the code with the provider, and receives the email address, whether the provider has itself confirmed it, and the provider's account number, nothing more. The outgoing-data entry records a sign-in, without the email address. |
| Output | The provider's account number, the email address and whether it is confirmed, to the front door only, which locks the address (data.md, section 5.2). |
| Failures | `gateway.provider_temporary`, `gateway.provider_refused` (the provider refused the code), `gateway.key_missing`, `gateway.connection_opened`. |
| Bound | 30 seconds. |

**H55. A one-time code or account notice** *(DR-015; version 2, DR-032)*

| | |
|---|---|
| Used by | Front door (H51, H56) |
| Purpose | Send a code that proves an email address is the user's, or tell a user of something done to their account. By SMS too in version 2. |
| Input | The email address; which message, *a code*, with what it is for *(joining, a new device, a new password, another way in)*, *you already have an account* (and which way to sign in), or *your password was changed*; the code, for the first *(all strict)*. |
| Task | Writes the message from fixed words and the code. Nothing else can be put in, and there is no link. Sends it through the owner's mail account. The outgoing-data entry records which message was sent, without the address or the code. |
| Output | Taken by the service, or failed. It does not say the message arrived; only the code typed back shows that. |
| Failures | `gateway.provider_temporary`, `gateway.provider_refused`, `gateway.mail_failed`, `gateway.not_allowed`, `gateway.key_missing`, `gateway.connection_opened`. |
| Bound | 30 seconds. |

*Why the mail says what the code is for (accepted by the owner, 15 December 2026):* a code for a new device is sent only
after the right password was given. Someone who gets one they did not ask for learns from it that their password is known, and is
told to set a new one. A mail that said only "your code" would look like a mistake, and be ignored.

**H12. Model instructions**

| | |
|---|---|
| Used by | Owner's console; the turn runner, for *in use* |
| Purpose | Let the owner approve the exact instructions given to models (FR-36), and say which approved version each job uses. |
| Input | The owner's account *(strict)*, and *list*, *approve* or *withdraw*, with the fingerprint and, for the last two, a note saying why *(free, required)*. Or *in use*, which names no account. |
| Task | *List:* every version in the installed code, each with its job, model, how hard it reasons, its instructions in full, its fingerprint, whether it is approved or waiting, and the note kept beside it in the code: what changed, why, and what was measured. With each one waiting, the approved version it would replace, so that the console can show what changed. And what would happen if each were withdrawn. *Approve* and *withdraw:* saves the owner's decision and note ([data.md](data.md), section 5.2). *In use:* the version each job uses now, by the rule below. The gateway works out each fingerprint itself. |
| Output | As asked. |
| Failures | *List*, *approve* and *withdraw* by any account other than the owner's are refused (`access.not_yours`). `gateway.instructions_not_approved` for *in use*, naming the job, if the version it should use is not approved. |

**Which version a turn uses (DR-016).**
- **Each job uses the newest version in the installed code that the owner has not withdrawn.** If the owner has approved it, work goes on.
  If not, NM waits.
- **An update that changes instructions is not finished until the owner approves them.** Its last step shows the owner every new version
  and what changed. Until then no turn starts ([part-06-turn-runner.md](part-06-turn-runner.md), section 4), and the advocate is told
  that NM is being updated. Waiting turns carry on by themselves once the owner approves.
- **The owner may turn a new version down,** by withdrawing it. The job then goes back to the last approved version, which the update
  carries beside the new one. Where the code cannot work with the old version, for example because a tool it names has changed, the
  update says so before it is installed.
- **A withdrawn version is refused from the next call.** The turn goes back to its place in line, and carries on with the version then in
  use, or waits if there is none.

## 4. Stages and rules

**Temporary and lasting failures.**
- *Temporary:* the provider is busy, a rate limit is hit, the network fails, or the provider has its own error. The gateway
  tries again, waiting longer each time, or as long as the provider asks. After the last try it returns
  `gateway.provider_temporary`, and the turn pauses with that reason (02 section 7).
  When it says that it is busy, every call NM has under way waits until that time, not only the one that was refused. All NM's users share one account
  with the provider, so calls that each tried again by themselves would keep it busy.
- *Lasting:* the provider refuses the call as made, for example because it is too long or malformed. It is not tried again,
  because it would fail the same way. It returns `gateway.provider_refused`.

**Metering.** Each call's cost is worked out from the tokens the provider reports and the price list kept in the installed
code, with the date of its prices. The cost goes into the call's event and its outgoing-data entry. The turn runner holds
the safety stops (AD-8) and reads the cost from there. Each month the totals are compared with the provider's bill.

**An answer that never came.** If the connection is lost, or the call passes its bound, the provider may have done the work and charged for it, and NM cannot
know. That try is recorded as *cost not known*. It is counted apart in the totals, so they never look complete when they are not, and it is never
taken off the advocate's balance. The monthly comparison with the bill shows what such tries cost.

**The balance (FR-73, DR-015).** Every model call passes through here, so this is the one place where the check cannot be missed.
- *Before the call,* in one transaction on the accounts file: a suspended account is refused with `access.suspended`. If the balance, less what is already set aside for calls under
  way, is above nothing, the most this call could cost is set aside. If all that is left is
  set aside, the call waits for one of those under way to end, and looks again: most cost far less than was set aside for them, and
  "used up" must not be said while there is some left. Only when nothing is left, and nothing is set aside, is the call refused with
  `access.allowance_used`, and nothing is sent.
- *After the call,* in one transaction: the true cost comes off, and what was set aside is let go. Each call has its number, so
  it is charged once, however often its end is recorded. A call that failed costs what the provider charged for it, if
  anything.
- *After a crash,* what was set aside for a call that never ended is let go once the call's bound has passed.

**Nothing opens the connection on the way (DR-019).** An encrypted connection begins with the service showing its certificate, which says who it is
and who vouches for it. An antivirus program that looks inside such connections shows a certificate of its own in its place. On this computer Norton does that, for
the AI model provider and for the mail service alike (measured on 16 December 2026).
- The gateway accepts a certificate only if an authority on the public list vouches for it. That list is kept with NM's installed code. The computer's own list is
  not used, because an antivirus program adds itself to it.
- If the certificate does not pass, nothing is sent: `gateway.connection_opened`. It is not tried again by itself, because it would fail the same way.
- **One exception, until the public launch (DR-026).** The owner allows the connection that Norton opens on this computer. NM then accepts, beside its public list, the one certificate that Norton made for itself here. It lies in a
  file of its own in the data folder, put there by a step of the installation and by nothing else. Without the file there is no exception. NM says in its records, each time it starts, that the exception is in force.
- The rule is the same for every service: models, mail, signing in, backups and the web.
- Mail fails with the rest, so the owner is told another way: the outside check learns that an alert could not be sent
  ([part-12-records.md](part-12-records.md), section 3).
- What the owner sets on the computer, so that this does not happen, is in [part-09-paper-reader.md](part-09-paper-reader.md), section 3.1.

**Nothing leaves any other way.** No code outside the gateway opens a network connection. A check reads the code for this.
While tests run, any connection not made by the gateway fails the test (02 section 15). What Windows itself may send is not NM's code, and is set on the computer:
the antivirus program in [part-09-paper-reader.md](part-09-paper-reader.md), section 3.1, and crash reports in [data.md](data.md), section 2 (DR-021).

## 5. Failures

| Code | When | What happens |
|---|---|---|
| `gateway.provider_temporary` | Retries ran out | The turn pauses; Continue tries again |
| `gateway.provider_refused` | The provider refused the call as made | The step fails with the reason; the owner is emailed if it repeats |
| `gateway.not_allowed` | A processor or a kind of material not on the list, or an unlocked backup | Refused; the owner is emailed |
| `gateway.instructions_not_approved` | Instructions not approved, withdrawn, or changed under an approved fingerprint | Refused; the turn waits until a version is approved; the owner is emailed |
| `gateway.page_not_allowed` | A page not returned by a search in this turn, nor on the official list | Refused; the lead is told why |
| `gateway.key_missing` | A key to an outside service is missing or refused | Refused; the owner is emailed |
| `gateway.connection_opened` | The certificate shown is not the service's own, nor the one the owner has allowed (section 4) | Nothing is sent. A turn pauses, and Continue resumes it once the connection is put right; the owner is emailed, or told through the outside check |
| `gateway.mail_failed` | An alert could not be sent | Tried again; shown in the console |
| `access.allowance_used` | The account has nothing left before a call | The call is not sent. A turn pauses, and Continue resumes it once there is more |
| `access.suspended` | The account was suspended before a call | The call is not sent. A turn pauses with its work kept, and Continue resumes it once the suspension is lifted |

What the advocate is told for each is in [shared.md](shared.md), section 5.

## 6. Settings

| Setting | Starting value | Why | Measured by |
|---|---|---|---|
| Tries for a temporary failure | 3, waiting 2, 10 and 30 seconds, or longer if the provider asks | Most busy spells pass within a minute | The provider's rate-limit events |
| Calls out to the provider at once | 16 | Several users' turns share one account with the provider. The earlier engine's number | The provider's rate-limit events |
| Bound for a model call | 10 minutes | Long reasoning takes minutes | The calls' own durations |
| Bound for a search or a page | 30 seconds | A search service answers in seconds | Their durations |
| Largest page taken | 5 MB; for a file, 25 MB | A legal page is far smaller; larger ones are usually not text. A scanned judgment is larger | Pages and files refused for size |
| Bound for sending a backup | One hour | The store's size, over a home connection | The backup's own events |
| The approved list of official sites | Chosen in part 10's file | AD-6 | — |
| The price list | The provider's published prices, with their date | Metering | The monthly bill |
| The public list of certificate authorities | Kept with the installed code, and brought up to date with each update of NM | The computer's own list can be added to by any program installed on it | Connections refused |

## 7. Running it alone

- **What it needs:** stand-ins for every outside service. The scripted model (02 section 15) answers model calls; a fake
  search service, fake storage, fake mail and fake sign-in answer the rest. All run on the computer, with no network.
- **The stand-in it offers its neighbours:** a gateway that returns set answers for each card, writes outgoing-data entries
  as the real one does, and can be told to fail with any of its codes.

## 8. Tests

- **Nothing leaves any other way:** the code check, and the network guard while tests run.
- **The list matches 02 section 10,** and each processor receives only its kinds.
- **Approval.** An unapproved fingerprint is refused, and so are instructions changed under an approved one. With a new version waiting,
  nothing is sent for a turn; a version turned down gives way to the last approved one; a withdrawn version is refused from the next
  call.
- **Suspension.** A suspended account's call is refused, and nothing is sent.
- **Nothing opens the connection.** A service that shows a certificate from an authority not on NM's list is sent nothing, though the computer trusts it. The turn
  pauses, the alert waits, and after its time the outside check is told that NM is not working. With one certificate allowed, a connection opened with that one passes, and one opened
  with any other is still refused.
- **The provider keeps nothing.** Every model call asks the provider not to keep it.
- **Temporary and lasting.** A scripted busy spell is retried and then reported. A refused call is not retried. While one call waits out a busy spell, no
  other goes out.
- **The model's working** goes back with the next round exactly as it came, and to the same model only.
- **Pages.** A page not returned by a search in this turn, nor on the official list, is refused.
- **Alerts.** The made-up phrase never reaches a mail; the mail holds only the fixed words, code, meaning, time and count.
- **Backups.** An unlocked package is refused, and so is an unlocked list of deletions. A sent package is checked whole at the storage. A list cut off
  while it was being sent leaves the one before it in place.
- **Every call is in the log,** including those refused and failed, with no matter words (the made-up phrase test of
  [data.md](data.md), section 6).
- **Metering.** The cost recorded matches the tokens reported times the price list. A call cut off before its answer is counted as *cost not known*, and the
  balance does not change.
- **The balance.** Calls started together cannot spend the same money twice; a call is charged once; with nothing left, nothing is
  sent.
- **Keys.** No key appears in any record, log or file of the code.

## 9. Reuse

Inspected in [reuse.md](reuse.md), section 3.11. Taken (DR-019): the approved list's checks (`shared/egress_contracts.py`), what is tried again and how long NM
waits (`model_transport.py`), the price of a call (from `model_config.py`), and mail through Gmail (`arrive/mail_gmail.py`). The calls themselves
(`model_openai_adapter.py`) are a guide. The wrappers that metered, traced and guarded each call are not taken: the gateway does that work in one place.

## 10. Done

The part counts as built when:
- every card works as written, from both programs;
- the tests in section 8 pass, including the permanent test that nothing leaves any other way;
- the stand-in agrees with the real gateway;
- on NM's computer, with the exception taken away, each service has been reached and has shown its own certificate (DR-019, DR-026);
- metering has been compared with one month's bill.

## 11. Traces

| Requirement or decision | Where |
|---|---|
| FR-33, FR-36 | H29, H12 |
| FR-34, FR-70, AD-15; FR-76 in version 2 | H33; H55 in version 2 |
| FR-73, DR-015 | The balance (section 4) |
| FR-35, AD-11, DR-008 | Sections 1 to 3 |
| FR-35, DR-019 | Section 4, nothing opens the connection |
| FR-37, FR-57 | Metering (section 4) |
| FR-62, FR-63, AD-19, DR-018 | H31 |
| FR-67, AD-10 | H32 |
| FR-68, AD-6, DD-3 | H30 |
| Q-2 | H29 (the provider keeps nothing), H32 (fixed words), section 4 |
| Q-7 | Metering |
