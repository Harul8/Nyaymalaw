# 03 Design: shared conventions

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026, as version 1.0 ([DR-024](../decisions/DR-024-design-accepted.md)); its words are draft 0.16's. Three codes added by [DR-019](../decisions/DR-019-reuse-connections-and-agreeing.md). Version 1.6: two codes in version 2 ([DR-032](../decisions/DR-032-codes-in-version-2.md)) |
| Date | 16 December 2026 |
| Part of | [03 Design](README.md) |

*Why this file exists: parts can be designed separately only if they agree on these few things first. Each is written here
once, and every part refers to it.*

## 1. The clock

- **One clock for all of NM, in Indian Standard Time** (02 section 10). Every date and time that NM shows, works out or saves
  is in Indian time.
- **A saved time carries its offset from UTC** (+05:30), so it can never be read as another zone's time.
- **A time limit is counted in Indian calendar days.**
- **Code asks one place for the current time.** Tests can set that clock to any moment, so deadlines can be tested on fixed
  dates.

Why: the earlier engine once took the machine's own clock. On a server set to UTC, that would have put a deadline worked out
after 6:30 pm a day out.

## 2. Identifiers

- **Every user, matter, paper, turn, step, job, event and model call has an identifier** that NM gives it.
- **An identifier is never reused, and means nothing outside NM.**
  - It holds no names and no matter details.
  - Records that carry identifiers therefore carry no matter content (Q-2).
- **It is written as a lowercase word for what it is, followed by a code,** such as `turn-7f3k9q`. It never looks like a label
  (section 3), so the two cannot be confused.
- **A step's identifier is a stable name.** It is built from what the step is, not from when it ran:
  - the turn;
  - the stage;
  - what the step works on.

  For example: the turn, then "research", then dispute X2, then question 1. A resumed turn recognises a step it has already
  done by this name (02 section 7, rule 3).

## 3. Labels

Every source a matter uses gets a short label that stays the same for the life of the matter. Agents cite labels; code turns
each one back into the exact text (02 section 5, AD-5).

| Label | Source | Form | Example |
|---|---|---|---|
| D | A page of the advocate's papers. For a voice note, its parts by time stand in for pages (FR-02) | D, the paper's number, a point, the page | D3.12: paper 3, page 12 |
| M | A message in the conversation | M and its number | M14 |
| P | A provision in the held library | P and its number | P5 |
| J | A passage of a judgment in the held library | J, the judgment's number, a point, the paragraph as the judgment numbers it | J4.17: judgment 4, paragraph 17 |
| S | A passage of a document admitted under FR-56 | S, the document's number, a point, the page or paragraph | S2.4 |
| X | A dispute | X and its number | X2 |
| W | A web page or search result the advocate asked for (FR-68) | W and its number | W3 |
| C | A date or amount worked out by code at the lead's request (H50; DR-011) | C and its number | C2 |

**Why some labels have two numbers.** Papers, admitted documents and judgments are documents with pages or paragraphs. "J4.17"
and "J4.18" read naturally to a model as neighbouring paragraphs of one judgment, and "D3.12" as page 12 of paper 3. That helps
the model reason without any extra rule. Provisions, messages, disputes and web results need only one number.

**Rules.**
- **Numbers follow the order of first use within the matter, and are never reused.** A paper's number is the order in which it
  arrived.
- **Code gives out every label, never a model.**
- **The matter's label register** records, for each label:
  - the exact source: what it is, where it is, and the version of the store it came from;
  - every agent it was shown to, and in which turn.

  The register is how code knows that a label was given to an agent (FR-11).
- **A label resolves to the same text for the life of the matter.** If the library changes later, the passage keeps the
  version it was read from.
- **How a model writes a label.** In square brackets, as *[D3.12]* or *[J4.17]*. A quotation is the words in quotation
  marks, followed by its label. This is the only form asked of a model's writing, because code must find each label and
  quotation to check it ([part-08-checks.md](part-08-checks.md)).
- **The advocate never sees a label.** Code writes each one out as a proper citation: the paper and page, the Act and section,
  or the case and paragraph (02 AD-5).
- **One piece of shared code writes labels out,** for the page and for export. What the advocate reads on the screen and what they
  download therefore never differ ([part-04-export.md](part-04-export.md), section 3).

## 4. Version stamps

Everything saved carries:
- the version of its own format;
- the version of NM's code that wrote it;
- for anything a model produced: the fingerprint of the instructions it was given, and the model actually used (FR-33);
- for a passage: the version of the library store it came from.

When saved work is read back by code of a different version, one of two things happens:
- it is converted by a step written for that change; or
- the turn pauses, the advocate is told why, and Continue does that step again.

Nothing is silently dropped (02 section 7, S7).

## 5. Failure codes

- **One list holds every failure code in NM** (02 AD-10). This section is its home. Each part's file names the codes it
  raises, and adds any new one here.
- **A code names the part and the kind of failure,** in lowercase, such as `gateway.provider_temporary`.
- **Each entry gives:**
  - the code and its part;
  - its meaning, in plain words;
  - what the advocate is told, if anything;
  - whether the owner is emailed;
  - what happens next: retried, paused, refused or stopped.
- **A failure with no code of its own is recorded as `unclassified`,** with where it happened, and the owner is told (FR-67).
  It is then given a code of its own.
- **Codes are for records and for the owner.** The advocate always gets plain words, never a bare code. The exact words are
  set with the screens.

The first codes, from the failures in 02 section 7. The parts' files will add more.

| Code | Part | Meaning | The advocate is told (in short) | Owner emailed | What happens next |
|---|---|---|---|---|---|
| `gateway.provider_temporary` | 11 | The provider was busy, a rate limit was hit, or the network failed, and the retries ran out | The AI service is busy; Continue tries again | No; in the daily summary | The turn pauses |
| `turn.safety_stop` | 6 | The turn reached a safety stop set by code (02 AD-8) | NM has paused; Continue carries on | No | The turn pauses; the stop resets on Continue |
| `turn.step_repeats` | 6 | The same step failed on each resume, past the set number | NM cannot get past this step, and why | Yes | The turn pauses; Continue does not replay the step. What happens instead depends on the step ([part-06-turn-runner.md](part-06-turn-runner.md), section 4) |
| `model.output_did_not_fit` | 7 | A model's output did not fit its card, after one round to correct it | This step could not be completed | No | The step pauses |
| `agent.code_error` | 7 | A programming error inside one agent | Part of the research could not be done | Yes | That agent's work fails; its siblings' finished work is kept |
| `handover.refused` | Any | A hand-over did not fit its card (section 6) | Only if it stops the work | Only if it repeats | Refused, with the field named |
| `library.unavailable` | 10 | The library could not be searched | The research says so (FR-14) | Yes | The search's status is "library unavailable" |
| `library.index_unusable` | 10 | The case index is missing, damaged, or not made from the judgments now held | The reply says that full dates and later treatment could not be looked up | Yes | Work goes on without it |
| `paper.unreadable_now` | 9 | A paper could not be read just now | This paper will be read again | No | It waits, and is tried again for a day; after that it is not read, and the advocate can send it again |
| `upload.malware` | 9 | A file appears to carry malware | This file was not read, and why | No | Not read (FR-60) |
| `paper.locked` | 9 | The file is locked with a password | This paper is locked; please send an unlocked copy. NM never asks for the password (FR-23) | No | Not read |
| `paper.damaged` | 9 | The file cannot be opened | This paper could not be opened | No | Not read |
| `paper.kind_not_read` | 9 | A kind of file NM does not read | This kind of file is not read, and which kinds are | No | Not read |
| `paper.language_not_read` | 9 | A page is in a language NM does not read | Which page it is, and which languages NM reads | No | That page is not read; the rest of the paper is |
| `web.not_asked` | 10 | A web search did not name the advocate's own message in this turn (02 AD-6) | Nothing directly; the lead is told why | No | Refused |
| `upload.unchecked` | 9 | The malware checker is unavailable | This file is waiting for its safety check | Yes | Waits unread; checked when the checker is back |
| `step.ended_without_record` | 12 | A step started and never ended: a crash, or a process killed | NM was interrupted, and is carrying on from its last save | Yes | The turn resumes from its last save |
| `store.backup_failed` | 5 | The daily backup failed, or the list of deletions could not be sent to the backup storage | Nothing | Yes | Tried again within a bound |
| `store.version_mismatch` | 5 | Saved work came from another version of the code, with no conversion | This step must start again after an update | No | The turn pauses; Continue does that step again |
| `store.busy` | 5 | A write waited past its bound for another write to finish ([data.md](data.md), section 3) | Nothing, unless it repeats | No; in the daily summary | The step is tried again |
| `store.write_failed` | 5 | A write could not be saved: the disk is full, or the file is damaged | NM could not save this, and has paused until it can | Yes | The turn pauses |
| `store.file_damaged` | 5 | A file or a locked field failed its check when read | This paper cannot be read just now | Yes | Not read; restored from a backup if needed |
| `store.key_missing` | 5 | The store key could not be found, or did not fit | NM is unavailable | Yes | NM does not open its store; every request gets one plain page ([part-02-front-door.md](part-02-front-door.md), section 3.8) |
| `store.file_missing` | 5 | A database file is not in its place | NM is unavailable | Yes | NM does not make a new, empty one. It opens nothing until the file is back or a backup is restored |
| `store.version_unknown` | 5 | A database file's version is not one this code knows | NM is unavailable | Yes | As for a missing key, and nothing is changed |
| `store.delete_failed` | 5 | The deletion job failed | Nothing: the matter is already gone from their list | Yes | Tried again |
| `store.archive_failed` | 5 | The archiving job failed | Nothing | Yes | Tried again |
| `store.clear_failed` | 5 | The clearing job failed | Nothing | Yes | Tried again |
| `access.keeping_failed` | 2 | The daily job on the accounts failed | Nothing | Yes | Tried again |
| `records.keeping_failed` | 12 | The daily job on the records failed | Nothing | Yes | Tried again |
| `records.unwritable` | 12 | The records file could not be written | Nothing | Yes | Events go to each program's own emergency file, and move across later |
| `records.balance_differs` | 12 | An account's balance does not agree with the recorded costs of its calls | Nothing | Yes | Nothing is changed by itself; the owner puts it right |
| `access.not_yours` | Any | A call named a matter, item or record the account may not see ([part-05-matter-store.md](part-05-matter-store.md), section 2.1) | This could not be found | Yes, when it belongs to another account, or someone else asks for the owner's console; otherwise only if it repeats | Answered as "not found" |
| `access.not_signed_in` | 2 | A request came with no live session | Please sign in | No | Refused; the page keeps what was being written |
| `access.signin_failed` | 2 | The provider refused, the person cancelled, the check value did not match, or the email address or password was wrong | Sign-in did not finish; for a password, that the address or the password is not right, never which | Only if it repeats | The sign-in page again |
| `access.password_weak` | 2 | A new password is too short, or one that many people use | Which of the two, and what would do | No | Nothing is changed |
| `access.too_many_tries` | 2 | Too many wrong passwords for one address, or from one place | When to try again, and that nothing is locked | Only if it repeats | No password is checked until the pause has passed |
| `access.suspended` | 2, 11 | A suspended account tried to do more than see that it is suspended, or a model call was about to start for one | That it is suspended, and how to ask why | No | Refused, apart from closing the account. A turn under way pauses with its work kept |
| `access.allowance_used` | 2, 11 | A message, a dictation or a model call was asked for with no allowance left | That it is used up, and how to ask for more | No; the console shows it | A new message is not taken, and stays in the box. A turn under way pauses with its work kept; Continue resumes it once there is more |
| `access.terms_changed` | 2 | A new version of the terms of use, the privacy notice or the notice on sharing waits for the user's yes, and they tried to send, continue, dictate or add to their folder | What changed, and that everything of theirs stays open meanwhile | No | Refused until they accept; a message stays in the box |
| `access.code_refused` | 2 | From version 2 (DR-032): a one-time code was wrong, had run out, or was tried too often | That it did not match or has run out, and that a new one can be sent | Only if it repeats | Nothing is confirmed |
| `access.codes_limit` | 2 | From version 2 (DR-032): too many one-time codes were asked for, for one address, from one place or in one day | When to try again | When the day's limit for all of NM is reached | No code is sent |
| `access.joining_full` | 2 | The day's number of new accounts is reached | That joining opens again tomorrow | Yes | No account is started; people with accounts are not affected |
| `access.other_site` | 2 | A change came from another website, or without the page's own check value | Nothing, or to reload the page | Only if it repeats | Refused |
| `upload.too_large` | 2 | A file is over the size limit | The limit | No | Not taken in |
| `gateway.provider_refused` | 11 | The provider refused the call as made, for example as too long | This step could not be completed, and why | Only if it repeats | The step fails; not tried again |
| `gateway.not_allowed` | 11 | A processor or kind of material not on the approved list, or a backup or list of deletions that is not locked | Only if it stops the work | Yes | Refused |
| `gateway.instructions_not_approved` | 11 | A model's instructions are not an approved version, were withdrawn, or were changed under an approved one | NM is being updated, and will carry on once that is done | Yes | Refused; the turn waits in its place, and carries on by itself once a version is approved (DR-016) |
| `gateway.page_not_allowed` | 11 | A web page not returned by a search in this turn, nor on the official list | Nothing directly; the lead says what it could not open | No | Refused, with the reason given to the lead |
| `gateway.key_missing` | 11 | A key to an outside service is missing or was refused | NM cannot reach that service just now | Yes | Refused |
| `gateway.connection_opened` | 11 | The certificate shown for a service is not its own: something between NM and the service is opening the connection | NM has stopped sending, to keep the matter private; everything is saved | Yes; through the outside check if mail cannot go either | Nothing is sent. The turn pauses; Continue resumes it once the connection is put right |
| `gateway.mail_failed` | 11 | An alert to the owner could not be sent | Nothing | Shown in the console, and named in the next mail that goes | Tried again |
| `export.failed` | 4 | A file could not be made, or its words did not read back the same as those saved | The file could not be made; the reply itself is safe | Yes | No file is given; they can try again |
| `export.pdf_failed` | 4 | The PDF converter failed, or passed its time | The PDF could not be made; the Word file is offered | Only if it repeats | The Word file is given |
| `export.template_not_used` | 4 | The template named for a draft cannot give its look: it is not a Word file, is damaged or locked, or was removed | The draft is in NM's plain layout, and why | No | The file is made without the template |
| `health.check_failed` | 12 | A health check failed: the worker, the gateway's reach, the malware checker, the tunnel, disk space or the last backup | Only if it affects their work | Yes | The check repeats; the owner acts |
| `unclassified` | Any | A failure with no code of its own | Something went wrong, and the owner has been told | Yes | The step pauses |

A research outcome (*complete*, *nothing held*, *cut short*, *library unavailable*, *passages dropped*, *failed*) is a status,
not a failure code. It belongs to the search agent's card (02 section 5).

## 6. Checking a hand-over

- **Every hand-over has a card** (section 7).
  - What a part sends is checked against the card before it leaves.
  - What a part receives is checked again when it arrives.
  - Both checks are made by code.
- **A hand-over that does not fit is refused.** The refusal gives:
  - the code `handover.refused`;
  - which hand-over, and which field;
  - what was wrong, and how to put it right.

  It is recorded as an event.
- **When the sender is a model,** the refusal goes back to it in plain words it can act on, with one round to correct. The
  parts of an order that do fit still go ahead (02 section 5; S1).
- **Only what the card makes strict is checked** (section 7). Free text is never checked for its form.

## 7. The call card

Every hand-over has one card, written once, in the file of the part that provides it.

| Field | What it says |
|---|---|
| Name | Short and unique |
| Provided by, used by | The parts on each side |
| Purpose | Why it exists, when to use it, and when not to |
| Input | Each field: what it is, whether it is required, whether it is strict or free, and an example |
| Task | What the provider does, what it may read, and its limits |
| Output | Each field, strict or free |
| Failures | Each code (section 5), and what the caller should do |
| Side effects | What it changes. "None" for a read |
| Bound | The most time and cost one call may take |
| Version | Changes when the card changes. Both sides check it |

**Strict and free.**
- **Strict fields** are the ones code acts on:
  - labels and identifiers;
  - dispute numbers;
  - statuses;
  - the name of the tool or agent called;
  - numbers that code checks.

  They are checked exactly.
- **Free fields** hold everything a model thinks or writes: its reasoning, its analysis, the reply, why a passage matters.
  - They are natural language, in one field, with no imposed headings, sections, lengths or templates.
  - They are never checked for form. Code checks only the labels and quotations inside them (02 AD-3, AD-5).
- **A card for a model asks for as few strict fields as code needs.** A new strict field, or a rule the model must follow, is
  added only when a measured fault shows it is needed, and the reason is recorded (the owner's rule, 15 December 2026).
- **When a card is given to a model as a tool or an agent,** its Purpose and Input are what the model reads. They are written
  as plain explanations with an example, not as rules.

## 8. Stand-ins

- **Every part offers a stand-in:** a small fake that honours its cards exactly, and can be told to fail with any of its
  codes. Its neighbours are tested against it.
- **The model provider's stand-in is the scripted model** (02 section 15). It returns set answers to set inputs, and can be
  told to be slow, to refuse, or to return output that does not fit.
- **A test checks that each stand-in and its real part agree on the cards.** A stand-in that drifts from its part would let
  the neighbours pass tests they should fail.

## 9. The layout of what the lead writes

*Why this section exists: the page shows a reply, and export makes a file of it. If the two read its layout differently, the file
would not be what the advocate saw.*

- **The lead writes in plain language, with the light marks that models use unasked** (a common way of writing called Markdown):
  - `#` at the start of a line for a heading, and `##` for a smaller one;
  - `**` around words in bold, and `*` around words in italics;
  - a number or a dash at the start of a line for a list;
  - `|` between the cells of a table;
  - `>` at the start of a line for a quotation set apart.
- **They are not asked for, and never checked** (section 7). The lead is only told how each one will look, so that it can use them
  where they help the reader.
- **A mark that is not understood is shown as it was written.** It is never dropped.
- **One set of sample texts,** kept with the tests, says how each mark is to look. The page and export are both tested against it.
