# 03 Design: part 1, the web page

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026, as version 1.0 ([DR-024](../decisions/DR-024-design-accepted.md)); its words are draft 0.23's. DQ-10 accepted ([DR-014](../decisions/DR-014-archive-carry-overs.md)), and the screens for DQ-11 to DQ-13 ([DR-015](../decisions/DR-015-sign-in-codes-and-allowance.md)). DQ-21 and DQ-23 accepted ([DR-018](../decisions/DR-018-late-papers-restores-last-days.md)). DQ-29 accepted, and the ten boards drawn last ([DR-019](../decisions/DR-019-reuse-connections-and-agreeing.md)); the registration screen and three others changed with it wait for the owner's look. Version 1.4 applies [DR-030](../decisions/DR-030-the-public-website-early.md) (sections 3.1 and 4), and version 1.5 [DR-031](../decisions/DR-031-email-and-password-first.md) (sections 2 and 3.2), and version 1.6 [DR-032](../decisions/DR-032-codes-in-version-2.md) (sections 2, 3.2, 5, 11 and 14) |
| Date | 16 December 2026 |
| Mock-ups | [Nyaymalaw screens, version 1 mock-ups](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5), a private design canvas the owner can comment on and edit: twenty-nine boards, covering the screens in section 3. The first were accepted by the owner on 15 December 2026, with the board on the left and the reading pane on the right. Redrawn the same day for DR-015, and accepted by the owner: signing in and joining, email and password step by step, what the page says when either cannot go on, and "How you sign in" on the profile. The owner's console was drawn the same day from part 3, and accepted by the owner: its other four screens, and Accounts redrawn for DR-016. A draft's own sheet, its download step by step, and both on a phone were drawn the same day from part 4, and accepted by the owner, with the workspace's reply now offering a PDF too. Drawn last, the same day, and accepted by the owner on 16 December: starting a matter; all matters, with the archive; what can happen around a matter; both on a phone; and the six public pages other than Home (sections 3.1, 3.3 and 7). With them, two changes to accepted boards: the strip of recent work carries its marks, and the board of pauses and failures has another example in place of the locked file. On 16 December four boards were changed for DR-019: registration has its third box, the profile lists the three texts accepted, the Legal page gives the notice on sharing a version of its own, and *What can happen around a matter* shows what a user sees when a text has changed. Later that day Trust and Legal gained what Microsoft may receive (DR-021) |
| Part of | [03 Design](README.md) |
| Built on | 02 section 3 (part 1), sections 2 and 9; AD-5, AD-15, AD-16; DD-4; [DR-012](../decisions/DR-012-joining-plans-and-payment.md), [DR-013](../decisions/DR-013-payment-in-version-2.md), [DR-014](../decisions/DR-014-archive-carry-overs.md), [DR-015](../decisions/DR-015-sign-in-codes-and-allowance.md), [DR-018](../decisions/DR-018-late-papers-restores-last-days.md), [DR-019](../decisions/DR-019-reuse-connections-and-agreeing.md) |

*Why this part exists: everything the advocate and the owner see is drawn here, and nothing else. Keeping the screens apart
from the work means a screen can be redrawn without touching how NM thinks, and the work can change without breaking a screen.
The owner's instruction (DD-4) is to keep the archived look, which was already signed off, and to change its content only where
the requirements have changed.*

## 1. Purpose

- **It owns** every screen:
  - the public pages, which anyone can read before signing up (FR-71);
  - joining: signing in, registering, and the profile (FR-34, FR-53, FR-58, FR-70, FR-73);
  - the advocate's workspace: the list of matters, the conversation, progress, the matter board, the reading pane and the
    advocate's own folder;
  - the owner's console screens. What the console does is part 3's; how it looks is here.
- **It never:**
  - keeps state of its own beyond the screen. A reload, or a second device, shows the same thing, because everything comes
    from the front door (02 section 3);
  - decides anything. It shows what the front door sends, and sends what the user does;
  - shows a label. Code writes every citation out in full, linked to its passage (AD-5);
  - loads anything from another website. Its fonts, styles and scripts all come from NM's own server, so no outside service
    learns who is reading what (Q-2).
- **It is served by the web server** (02 figure 2), and works in a phone's browser as well as on a computer (FR-55).

## 2. The look (DD-4)

The look is the archive's, unchanged: `Archived/nm/app/app.css` for the app and the console, and `Archived/nm/site/site.css`
for the public pages. Its main values are held here, so that the screens agree.

| Name | Value | Used for |
|---|---|---|
| Ink | #1B2029; softer #39424F and #5A6573 | Text, from main to quiet |
| Blue | #1F4B8F; darker #163A70; wash #E6EEF8; border #B9CBE6 | Links, buttons, the advocate's own messages, the citation that is open |
| Deep blue | #12305A | Headings on the public pages, the closing bands |
| Brass | #8A6A22; wash #F4ECD6 | Small labels, and points that need the advocate's attention |
| Ivory | #F3EFE4 | Text and buttons on deep blue |
| Signal red | #9A3328; wash #F7E6E2 | Something failed or was withheld |
| Amber | #7A5A12; wash #F6ECD2 | Something is waiting, or a time limit is close |
| Green | #2B6A4C; wash #DCEBE2 | Done, checked, in time |
| Rules | #E1E6ED (site) and #E4DECF (app); stronger #C8D1DC | Lines and borders |
| Paper tiles | PDF #A8443A, Word #2F5D9A, image #2F6B4F, audio #6A4E1F, other #5D6366 | The tile beside each paper |
| Fonts | Source Serif 4 for headings; Source Sans 3 for text; served from NM's own server, under their open licence (`Archived/nm/app/fonts/`) | Every screen |

**Kept from the archive:** the top bar that stays in place; the workspace's three columns, as the archive's grid set them
out (`Archived/nm/app/app.css`): the matter board on the left of the conversation, the conversation in the middle with the
advocate's messages in the blue wash, and the reading pane on its right, which opens a passage from the reply that cites it,
with the words that matter marked; the public pages' layout, with the sample answer whose parts are numbered and explained.

**Changed, because the requirements changed:**
- **Recent work** sits in a strip under the top bar, the open matter marked, with all matters and the archive one step
  away. The archive kept it in a list of its own on the left (the owner, 15 December 2026).
- **Signing in** offers an email address and password first, and Google and Microsoft below them (DR-015, DR-031). The
  archive's screens for this return (`app/index.html`): sign in and join in version 1; forgot password, set a new password and
  confirm by code in version 2 (DR-032).
  Codes take the place of its emailed links.
- **The matter board** shows each dispute and the sentence that says where it now stands (FR-30, AD-16).
- **The reading pane** also shows a web result marked as found on the web and not held law (FR-68); code's working for a date or
  sum (H50); and a translated page beside its original (FR-38).
- **New on screen:** Stop and Continue (FR-22); that a turn is waiting in line (FR-65); a pause at a safety stop with Continue
  (02 AD-8); NM's questions as they come, while it carries on (FR-19); code's notes in a reply: research not completed (FR-14),
  Terra's concern beside a point the lead kept (FR-25), a point withheld (FR-25), and the notice of FR-58; the advocate's own
  folder (FR-69); the archive of older matters (FR-59); how much allowance is left (FR-73).
- **"Advice preferences"** become items in the advocate's own folder (FR-69), which can hold standing instructions of any kind.
- **Not carried over:** "Recently deleted", because a deleted matter leaves the list at once and is not brought back (FR-51);
  choosing and paying for a plan, which comes in version 2 (DR-013); the "Particulars" panel, which no requirement now asks for;
  the warnings for the archive's test and rehearsal modes.

## 3. Screens

### 3.1 The public pages (FR-71)

Each page is the archive's page, with its words brought up to date. They read no matter, and ask the front door only who, if
anyone, is signed in, so the top bar can show them.

| Page | What it says | Archived page |
|---|---|---|
| Home | What NM is for, a sample answer with its parts explained, what it holds, how matters are kept private, the trial, and what advocates ask first | `site/home.html` |
| How it works | The picture of how NM works (section 4), the sample answer, the checks on every reply, and what NM does not do | `site/how-it-works.html` |
| What it holds | The law NM holds, from the library's own description; what NM says when its law or the facts run out (FR-12, FR-14) | `site/what-it-holds.html` |
| Trust | How matters are kept: locked, seen by no one else, the services that receive them, how long things are kept, and the user's rights | `site/trust.html` |
| Plans | What the trial allowance gives, and how to ask for more (FR-72). Plans with prices come in version 2 | `site/plans.html` |
| About | Who NM is for, and what it is | `site/about.html` |
| Legal | The privacy notice, the notice on sharing with the AI model provider, and the terms of use (section 5) | `site/legal.html` |

All seven are in the mock-ups: [Home](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-Main), [How it works](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-HowItWorks), [What it holds](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-WhatItHolds),
[Trust](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-Trust), [Plans](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-Plans), [About](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-About) and
[Legal](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-Legal).

- **Home is at NM's address itself, and the workspace at `/app`** (DR-030). Until NM is as these pages describe it, a line at the top of each says that it is still being built.
- **What it holds gives figures,** as 01 Appendix A counted them on 14 December 2026. When NM is built, the page takes them from the library's own
  description, so that they change when the library does (FR-71).
- **It says where the holdings stop, beside the figures.** The Supreme Court's judgments run from 1950 to 2026, but only 8 are from 2026, so
  "to 2026" alone would mislead.

### 3.2 Joining and the profile

| Screen | What it shows | Cards | Serves |
|---|---|---|---|
| Sign in | An email address and password first, with *Join*, *Forgot password* from version 2, and a button to show the password (DR-015, DR-031, DR-032). Below them, two buttons: continue with Google, continue with Microsoft. From version 2, on a device NM does not know, the code sent to that address. When the day's new accounts are used up, a new person is told that joining opens again tomorrow (DR-015) | H1, H56 | FR-34 |
| Forgot password *(version 2, DR-032)* | The address; then the code sent to it and the new password, with what a good one needs said beside it. After the address, the page says that if it has an account, a message is on its way (DR-015) | H56 | FR-76 |
| When signing in or joining cannot go on | One plain message for each failure of part 2, section 4, with what to do next. Also, at the next sign-in after a new password, when it was changed; and, for an address that has had its trial, that the account is open without a new one | H1, H51, H56 | FR-34, FR-67, FR-72 |
| Register | Shown once, after the first sign-in: the name; from version 2, where the email address is not yet confirmed, the code sent to it (DR-015, DR-032); whether the user is an advocate enrolled with a Bar Council, and otherwise their legal qualification, if any; acceptance of the terms of use, the privacy notice and the notice on sharing with the AI model provider, each with a box of its own and its version (DR-019). None is ticked beforehand. A user who is not an advocate is told, before going on, that NM is built for lawyers (FR-58) | H51 | FR-53, FR-58, FR-70 |
| Profile | The user's details, to see and change; the email address, shown but not changed; the ways they sign in, to add one, remove one or change the password (DR-015), in version 1 after the password is typed again or a fresh sign-in through Google or Microsoft (DR-032); which versions of the three texts they accepted, and when; how much allowance is left, and how to ask for more; each device signed in to the account, named as its browser names it, and signing one out (DR-014); closing the account, after the page says plainly what will be deleted | H51, H52, H41, H56 | FR-57, FR-70, FR-73 |
| A text has changed | At the next visit after a new version of any of the three comes into force: which text, in a sentence or two what changed, and the whole of it one press away; a box, and *Accept and go on*. *Not now* leaves everything open to read, download and delete, with a line above the message box saying why nothing can be sent yet (DR-019; [the mock-up](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-Moments)) | H51 | FR-70 |

### 3.3 The advocate's workspace

| Screen or element | What it shows | Cards | Serves |
|---|---|---|---|
| Recent work | In a strip under the top bar: the advocate's latest matters, newest first, the open one marked; all their matters and the archive one step away, each to open and carry on. A mark shows where something waits: a question of NM's with no answer, a reply not yet opened, a paper read since the last reply, a pause; and where NM is at work ([journeys.md](journeys.md), finding 22). The strip shows as many matters as fit on one line | H7 | FR-50, FR-59 |
| Start a matter | One message box, to write the matter in their own words and attach papers, photographs or voice notes. Beside it, what NM reads and how large a file may be. Until NM has named the matter, the list shows the opening words of the message ([the mock-up](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-Start)) | H2 | FR-01, FR-02 |
| All matters | The current matters, the latest first, each with the time of its last message and the marks of recent work, said in a few words; below them the archive. Beside each, *Rename* and *Delete*. Before a matter is deleted, the page names it and says what goes, that it is gone from the backups too within 30 days, and that nobody can bring it back ([the mock-up](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-Matters); [on a phone](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-MattersPhone)) | H7 | FR-50, FR-51, FR-59 |
| The conversation | The advocate's messages and NM's replies and questions, in order. When a paper that had to wait is read after NM has replied, a line says so and offers *Take it in* (DR-018). A reply shows its citations written out in full; code's notes beside the points they concern; the FR-58 notice where it applies. Under each reply, folded, "How NM checked this reply": what code checked, whether Terra reviewed it, and whether any research was not completed, from what is saved with the reply (DR-014). Each reply can be marked wrong or helpful, with a note, and downloaded as a Word file or a PDF. A draft stands apart from what NM says about it, as a sheet of its own, with its blanks highlighted, its sources beside it and its own download | H7, H8, H9 | FR-05, FR-19, FR-25, FR-26, FR-28, FR-47, FR-54, FR-58 |
| The message box | Always open, even while NM works (FR-21). *Answer* and *Agree* beside a question of NM's write a message that names that question; choosing which papers to work from writes one that names them, and so does *Take it in*. Each file goes up as soon as it is attached, with how far it has gone. Papers show their state as they go: sent, checking for malware, reading, read, read in part and which pages are missing, waiting and why, or not read and why. The microphone dictates: the words appear in the box for the advocate to correct before sending (DR-014) | H2, H5, H53 | FR-01, FR-21, FR-60 |
| Progress | What NM is doing now, in plain words; that a turn is waiting in line; that NM is paused, and why, with Continue; Stop while it works | H5, H6 | FR-22, FR-29, FR-65, FR-67 |
| The matter board | On the left of the conversation: each dispute, and the sentence that says where it now stands; then the last days that still hold, as the latest replies name them, nearest first, each with what it is for, and opening code's working in the reading pane (DR-014, DR-018). One that a correction replaced is not shown. A Papers button lists the matter's papers in the reading pane, as the archive's Files button did | H7 | FR-30, AD-16 |
| The reading pane | On the right of the conversation. Opened from a citation, or from the board: the passage, with the words relied on marked; for a provision or judgment, the whole of it to scroll; for a page of the papers, the page, and beside a translated page its original; for a web result, the page as found, marked as not held law; for a date or sum, code's working | H7 | FR-11, FR-38, FR-68 |
| The advocate's own folder | The items, each with its name and when to use it; add, change or remove an item and its files | H42 | FR-69 |
| Usage | How much allowance is left, brought up to date after every message; a warning when little is left; when it is used up, a plain message, a turn under way shown as paused, and how to ask for more (DR-015) | H52 | FR-73 |

### 3.4 The owner's console screens

What each screen holds and does is in [part-03-owners-console.md](part-03-owners-console.md), section 3. Its look is the archive's
admin area (`Archived/nm/app/admin.html`, `admin.css`). The screens come from H58, and what the owner
does goes through H59.

| Screen | What it shows |
|---|---|
| Today | What needs the owner now, whether NM is working, and the day's summary (FR-67, AD-10) |
| Turns and failures | Each turn from end to end, every failure with its reason, what left NM, and what it cost, with no matter content (FR-35, FR-37, FR-67) |
| Accounts | Each account with its usage and cost; suspending and lifting; giving more allowance, or a plan of the user's own (FR-57, FR-72) |
| Instructions | Each version of the model instructions, what changed, and approving or withdrawing it (FR-36) |
| Feedback | Replies and drafts the advocates sent as feedback, the only matter content the owner sees (FR-54, FR-64) |

All five are in the mock-ups, on their last row: [Today](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-ConsoleToday), Turns and failures on two boards
([turns](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-ConsoleTurns); [failures, what left NM and costs](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-ConsoleFailures)), [Accounts](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-Console),
[Instructions](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-ConsoleInstructions) and [Feedback](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-ConsoleFeedback). They show one invented afternoon, the same one on every board, so the
owner can follow a fault from one screen to the next.

- **The first thing named in a row opens it:** a turn's time, an account's name, a version's date. What opens is shown below the list,
  not inside it. *Why: on a phone a wide list scrolls sideways, and a button at its far end, or a form inside it, would be out of
  sight.*

## 4. How NM works: the picture

![How NM works: six stages, and what NM adds at each](../img/03-how-nm-works.svg)

The picture is drawn once and used inside the app, from the help in the top bar. Home and "How it works" set out its words
themselves, in the same six boxes, so that they can be read on a phone; a test compares the two (DR-030). Its words follow the owner's rules (DR-012):
- **No other product is named.** Each line says what NM does, so nothing on it is a claim about someone else's product.
- **What NM does well, compared with general-purpose and legal AI tools,** is said as what NM adds around the AI model it uses:
  the held library, sources cited for every statement, checks by code, a separate review, and a full record.
- **Every line is true of NM as built** (FR-71). For example, it says that the statement of the disputes, full advice and
  drafts get a separate review, not every reply (DR-003). It does not mention web search, which stays off until a service is
  approved (DR-011).
- **When NM changes, the picture changes with it.** It is drawn from a short script, kept with the design, whose stages and lines
  are checked against the requirements at each review.

## 5. The privacy notice and the terms of use

They start from the archive's (DR-013): `Archived/nm/site/legal.html`, which holds the privacy notice (version of
21 September 2026), the notice on sharing with the AI model provider (15 October 2026) and the terms of use, and
`Archived/nm/site/trust.html`. Each new version is dated, and the registration records which version a user accepted (FR-70).
The owner approves the words, and should have them checked by a lawyer before launch.

**How they are kept (DR-019).** The three texts, the terms of use, the privacy notice and the notice on sharing, are files in NM's installed code. Each version has its date, and a
sentence or two on what changed, which is what a user is shown. The owner approves both before they are installed. Earlier versions can still be read from the Legal
page, because some user accepted each of them. A correction that changes no meaning, such as a spelling, is not a new version; the owner says which it is.

What must change from the archive's words:
- **Signing in.** NM learns from Google or Microsoft only which account is the user's, its email address and whether they have
  confirmed it (AD-15). For those who choose a password, NM
  keeps it only in a form that cannot be read back, and sends codes, never a link. To stop guessing, it keeps for one day a
  coded mark of the network address a wrong password came from, not the address itself (DR-015). For a year after an account is
  closed, it keeps a coded mark of the email address, so that a trial is given once (FR-57).
- **What NM keeps about the user:** the email address, the name, the statement of FR-53, which notices were accepted and when,
  signed-in sessions, and how much allowance has been used (FR-70, FR-73).
- **Where matters are kept and who sees them:** on NM's own computer, locked (DD-2); daily backups, locked, in cloud storage, with a locked list
  of what was deleted in the last 30 days, by number only, so that a restore does not bring it back (DR-018);
  seen by no one but the user, and by the owner only when the user sends feedback (FR-64).
- **The services that receive matter material,** as 02 section 10 lists them: the AI model provider, the tunnel's provider and
  the backup storage, each named, and that dictation sends the advocate's voice to the AI model provider (DR-014); the web search service once it is approved, and only when the user asks (FR-68). Google and
  Microsoft learn only who the user is when they sign in. And Windows' own protection on NM's computer may send Microsoft facts about a file it finds suspicious, such as its size and
  fingerprint, and never the file (DR-021). The Trust page lists the same services, and says that there are no others.
- **How long things are kept:** a matter until the user deletes it, archived after a year without a message (FR-51, FR-59); a
  deleted matter gone within 30 days, backups included; NM's records of its work one year, with no matter content (FR-61).
- **The user's rights:** to see and correct their details on the profile (FR-70); to delete a matter or close the account
  (FR-51, FR-57); the grievance contact, as in the archive; and complaint to the Data Protection Board of India.
- **The terms:** NM supports an advocate's work and is not advice to act on without one (FR-58); the user must be 18 or older and
  entitled to share the matter material they send, as the archive's terms said; the trial allowance and asking for more (FR-72).
- **From version 2:** payment, and payment records kept permanently (DR-012, DR-013).

**The words are drafted** on the [Legal board](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-Legal), for the owner to approve. What is still missing stands in square brackets:
who is responsible and where, the grievance contact, the dates, and the backup storage's name.

**For the lawyer, before launch:**
- the limits of NM's responsibility, the governing law and the courts, which the draft leaves blank;
- within how many days a grievance is answered. The Digital Personal Data Protection Rules, 2025 allow at most 90;
- what NM must do if personal data leaks. Those rules ask that the people affected, and the Data Protection Board, be told. NM can write to a
  user only in fixed words (H55), and only from version 2 (DR-032), and has no way yet to write to all of them, so the owner would have to. Who writes, and how, must be settled before launch;
- whether three boxes at registration, and asking again when a text changes (DR-019), are what the law asks for, given that nobody can use NM without accepting the notice on sharing.

*Read on the web on 15 December 2026, and to be read again before launch:* [what OpenAI says it keeps](https://developers.openai.com/api/docs/guides/your-data)
(up to 30 days to watch for misuse, longer where the law requires; no training unless the customer agrees), and
[the government's note on the 2025 rules](https://pib.gov.in/PressReleasePage.aspx?PRID=2190655). Most of the rules take effect eighteen months after they were
published in November 2025, so in May 2027.

## 6. Cards

This part provides no cards: it only uses the front door's.

**Cards it uses:** H1 (sign in), H56 (email and password), H2 (send a message), H5 (progress), H6 (Stop and Continue), H7 (matters, the board and the
reading pane's passages), H8 (feedback), H9 (download), H41 (close my account), H42 (the advocate's own folder), H51 (register
and the profile), H52 (the allowance), and H53 (dictate a message, DR-014). The console's screens use H58 and H59.
H51 to H53 are new; their cards are written with part 2.

## 7. Stages and rules

- **"Received" only when it is saved** (FR-24). The page shows a message as sent only once the front door confirms it is saved.
  If the answer never comes, the page asks the front door for the conversation and shows what is there, rather than guessing.
- **Send waits for the files** ([the mock-up](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-Start)). A message can be saved only when its files have arrived whole (H3). If the advocate presses
  Send before that, the page says that the message will go by itself once they are up, how many are, and that the page must stay open until
  then. *Do not send yet* takes it back. *Why: otherwise the advocate would have to watch the files and press again, or would believe that a
  message had gone when it had not.*
- **Signing in again over the page** ([the mock-up](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-Moments)). If the sign-in has ended, for example overnight, the page covers the matter and asks the person to sign in
  in a small window of its own. What was typed, and the files attached, are still there afterwards. If someone else signs in, the page
  starts afresh and shows nothing of the first person's. Nothing typed is kept in the browser's own storage, because chambers share
  computers.
- **After a restore,** every user sees one notice, until they close it: up to when their work is there, that anything later must be sent
  again, and that they should check anything deleted shortly before ([data.md](data.md), section 8).
- **Progress catches up** (FR-29). If the connection drops, the page says it is reconnecting, and on reconnecting shows what
  happened meanwhile. Work never depends on the page being open.
- **A citation opens its passage, not a website.** The reading pane shows what NM holds. A link out of NM appears only for a web
  result the advocate asked for, marked as such (FR-68).
- **Code's notes look like code's notes.** Research not completed, a point withheld, and Terra's concern are shown in their own
  plain style beside the point they concern, never mixed into the reply's words.
- **A draft on its sheet** ([the mock-up](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-Draft)). The screen
  is the one place a draft is checked, because its file holds the document alone (DR-017). So:
  - What is still open is listed above the sheet as well as before a download, so that nobody has to press Download to see it.
  - Each paragraph's sources stand beside it, and so do the reviewer's concern and the note on a passage left out. Pressing a source
    opens it in the reading pane, which says which paragraph it was opened from. On a phone they fold under the paragraph
    ([the mock-up](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-DraftPhone)).
  - The template's name stands under the draft's name, and opens the paper or the folder item it came from.
  - A draft that a later one revises folds to one line in the conversation. It opens whole, with its own sources and its own download.
- **Downloading a draft** ([the mock-up](https://claude.ai/artifact/1hLmeAaiHT3qZ1wRBgrLy5#artboard-DraftDownload); [part-04-export.md](part-04-export.md), section
  3.3). Before it, the page says what is still open: blanks, passages withheld, the reviewer's concerns, and research that was not
  complete, each leading to its place. With it stands the sentence DR-017 gives on checking the draft and on declaring the use of
  AI. After the file is made, the page says whether the template was used, and shows the words that came from the template's header
  and footer.
- **The layout of a reply** is read as [shared.md](shared.md), section 9, says, the same way as in a file.
- **Failures in plain words.** For each failure code the front door sends, the page shows the words the shared list gives for
  the advocate ([shared.md](shared.md), section 5), never the code itself (FR-67).
- **Nothing outside NM is loaded,** and the page's security settings tell the browser to refuse anything that tries.
- **Phones** (FR-55). The archive's layouts for narrow screens are kept: the board and the reading pane open over the
  conversation instead of beside it, and recent work becomes a menu.

## 8. Failures

| What happens | What the page shows |
|---|---|
| The connection to NM drops | That it is reconnecting; then what happened meanwhile |
| A message's receipt never comes | "Checking whether your message was saved", then the conversation as the front door has it |
| Google or Microsoft refuses or the user cancels | The sign-in screen again, saying sign-in did not finish |
| The email address or password is wrong | That one of them is not right, never which. The address stays filled in |
| A file stops half-way up | That it is waiting for the connection; then it carries on from where it was. A message waiting to go waits with it (section 7) |
| The sign-in has ended | The matter covered, and a small window to sign in again; what was typed stays (section 7) |
| NM cannot open its store | One plain page: NM is unavailable, and nothing saved has been changed ([part-02-front-door.md](part-02-front-door.md), section 3.8) |
| A file is larger than NM reads | Refused before it is sent, with the limit ([part-09-paper-reader.md](part-09-paper-reader.md), section 5) |
| A failure code from the front door | The plain words for that code (section 7) |

## 9. Settings

| Setting | Starting value | Why | Measured by |
|---|---|---|---|
| Accessibility | The Web Content Accessibility Guidelines, version 2.2, level AA | Advocates of every age read long replies on small screens | An automated check on every screen in the Playwright runs |
| Trying to reconnect | After 2 seconds, then doubling to every 30 seconds | Quick after a blip, gentle during an outage | Reconnection times in the runs |
| Text size | 17 points of body text, as the archive | Long replies are read in full | The owner's review of the mock-ups |

## 10. Running it alone

The page runs against a stand-in front door that answers every card from a script: a matter with papers, a reply with
citations, a question, a pause, a failure. The screens can therefore be built, shown and tested before any other part exists.
The page offers no stand-in of its own: the front door's tests drive it through the cards, not through the screens.

## 11. Tests

**Playwright scenarios,** against the stand-in front door, on a computer's screen and a phone's:
- Joining (UJ10): sign in with a stand-in Google account, register, and, as a user who is not an advocate, see the notice.
- A new matter (UJ1): send a message with papers; "received" appears only after the receipt; progress shows; the reply's
  citations open their passages; the board shows each dispute and where it stands.
- Send pressed while files are still going up: the message goes by itself when the last has arrived, and once only; *Do not send yet* takes it back;
  the connection drops in between, and nothing is lost.
- NM needs something (UJ3): a question appears while work goes on; answering it continues the turn. With two questions open, *Agree* beside
  one answers that one. With the page closed, the list of matters shows that a question waits.
- A correction mid-work (UJ4): the message box stays open while NM works.
- A paper read late (DR-018): after the reply, a line offers *Take it in*, and the list of matters shows it. Pressing it sends a message that names
  the paper. Sending any other message instead also takes the offer away.
- Interrupted (UJ5): Stop, then Continue; a pause at a safety stop, then Continue.
- A draft (UJ6): each source beside a paragraph opens its passage. After a revision the first draft is folded, and still opens whole.
  The blanks and the reviewer's concerns are counted before the download, and each leads to its place; download as
  Word; a template that could not be used is said so; a PDF that fails offers the Word file.
- A paper in another language (UJ8): the translated page opens beside its original.
- Coming back and finishing (UJ2, UJ9): reopen a matter from the archive; delete one, and it leaves the list at once.
- The allowance: the warning when little is left; a message refused with nothing left, its words still in the box; a turn paused
  when it runs out, and continued after the owner gives more.
- Joining: *Continue* waits for all three boxes. From version 2, a code typed wrong, one that has run out, and the right one (DR-032).
- A text that changes (DR-019): with a new version in force, the page shows what changed. *Not now* leaves the matters open to read and download, and a message typed then
  stays in its box. After *Accept and go on* the same message goes. A page that was open all along shows it when Send is pressed.
- Email and password (DR-015, DR-032): join; a wrong password, then a pause; a password added to a Google account; joining on a
  day when it is full. From version 2: signing in on a second device with a code, and forgot password with the code.
- The folder: add an item with a file, change it, remove it.
- From the archive (DR-014): dictate a message and correct it before sending; open "How NM checked this reply"; the
  board's last days match code's worked-out dates, and after a correction the one it replaced is gone; sign out another device from the profile.
- Code's notes and failures: each note, and each failure code's words, as the shared list gives them.
- The owner's console: approve an instruction version, give an account more allowance, read a turn's failures.
- **Nothing leaves for another site:** every request in every scenario goes to NM's own address.
- **Accessibility:** the automated check passes on every screen.

## 12. Reuse

Under `Archived/nm/`. Only the look and the markup are candidates (D486's rule: the mechanical work, nothing of the old
features). Each was inspected, and [reuse.md](reuse.md), section 3.1, gives the verdicts. The owner agreed to those marked *take* (DR-019).

| Archived file | What it is | Candidate for |
|---|---|---|
| `site/*.html` (7 pages), `site/site.css` (250 lines), `site/site.js` (236), `app/person.js` (18) | The public pages, their style, and the top bar's "who is signed in" | The public pages, with their words brought up to date |
| `app/fonts/` | Source Serif 4 and Source Sans 3, with their open licence | Every screen |
| `app/index.html` (873 lines), `app/app.css` (1,731) | The app's markup and style | The workspace, joining and the profile |
| `app/app.js` (8,756 lines) | The app's behaviour, written for the archive's routes | Not taken whole. Small pieces of screen behaviour (the message box, the reading pane's marking) only if inspected and clean |
| `app/brain-sources.js` (930 lines) | The archive's source pane | The reading pane's markup |
| `app/admin.html`, `admin.css`, `admin.js` (46, 142 and 765 lines) | The admin area | The console screens' look |

## 13. Done

The part counts as built when:
- every screen above works against the stand-in front door, and then against the real one;
- the Playwright scenarios pass on a computer's screen and a phone's;
- the owner has seen the mock-ups and the built screens, and accepted them;
- the privacy notice, the notice on sharing and the terms of use are approved by the owner;
- the public pages have been checked, line by line, against NM as built (FR-71).

## 14. Traces

| Requirement or decision | Where |
|---|---|
| FR-01, FR-02, FR-21, FR-60 | Section 3.3, start a matter and the message box |
| FR-05, FR-19, FR-26, FR-47, FR-28, FR-54 | Section 3.3, the conversation |
| FR-11, FR-38, FR-68, AD-5 | Section 3.3, the reading pane; section 7 |
| FR-14, FR-25, FR-58 | Section 3.3, the conversation; section 7, code's notes |
| FR-22, FR-29, FR-65, FR-67 | Section 3.3, progress; sections 7 and 8 |
| FR-24 | Section 7, "received" only when saved, and Send waits for the files |
| FR-30, AD-16 | Section 3.3, the matter board |
| FR-34, FR-53, FR-57, FR-58, FR-70, AD-15; FR-76 in version 2 | Section 3.2 |
| FR-36, FR-37, FR-54, FR-64, FR-72 | Section 3.4 |
| FR-50, FR-51, FR-59 | Section 3.3, recent work and all matters |
| FR-55 | Section 7, phones; section 11 |
| FR-69 | Section 3.3, the folder |
| FR-71 | Sections 3.1, 4 and 5 |
| FR-72, FR-73 | Sections 3.1, 3.2 and 3.3 |
| Q-2 | Section 1, nothing loaded from another website |
| DD-4 | Section 2 |
| DR-019 | Section 3.2: the three boxes, the profile, a text that has changed; section 5, how the texts are kept |
| DR-021 | Section 5, what Microsoft may receive |
| DR-014 | Sections 3.2 and 3.3: dictation, the fold under each reply, time limits on the board, signed-in devices |
| DR-018 | Section 3.3: *Take it in*, and the last days on the board; section 5, the privacy notice; section 7, the notice after a restore |
| DR-015 | Section 3.2: an email address and password, the code, a forgotten password; section 3.3: the usage screen |

## 15. Four things carried over from the archive (DQ-10, accepted)

The owner asked for anything that could be better to be proposed. These four were in the archive, and are not required by 01;
each fits the new design without changing 01 or 02. The owner accepted all four ([DR-014](../decisions/DR-014-archive-carry-overs.md)), and each now has its place in
section 3.
1. **Dictation.** The microphone in the message box records, the approved speech model (AD-18) turns it into words, and the words
   appear in the box for the advocate to correct before sending. It goes through the gateway like any other model call, as a new
   hand-over (H53). Only the archive's first mode is kept, where the words appear when the advocate stops speaking. Its live
   mode, which streamed the voice while speaking, is left out to keep it simple.
2. **"How NM checked this reply,"** folded under each reply. It says what code checked, whether Terra reviewed the reply, and
   whether any research was not completed. Everything in it is already saved with the reply (H26), so nothing new is worked out.
3. **Time limits on the board.** Beside the disputes, each last day code worked out (H50) that still holds (DR-018), with its working, nearest first. The
   archive had a "Time limits" panel; with the C label, each date on it is code's own.
4. **Signed-in devices on the profile,** where the user can see each device signed in and sign one out. The archive had it, and
   the signed-in session record already holds what it needs ([data.md](data.md), section 5.2).

## 16. What a user agrees to (DQ-29, accepted)

The options are kept as they were put. The owner took (a) on 16 December 2026 ([DR-019](../decisions/DR-019-reuse-connections-and-agreeing.md)), and it now has its place in sections 3.2 and 5, and in
[part-02-front-door.md](part-02-front-door.md), section 3.9.

**DQ-29. What does a user agree to about the AI model provider, and what happens when the words change?**

Drafting the Legal page showed two gaps. At registration a user accepted the terms of use and the privacy notice, but not the notice on sharing with the AI model
provider, which is what an advocate most needs to have agreed to: their client's papers go to another company, outside India. And nothing said what happens to people
already using NM when a new version comes into force.
- *(a) Accepted:* a third box at registration, for that notice, its version recorded like the other two. When a new version of any of the
  three comes into force, each user is shown what changed at their next visit, and accepts it before they can send a message, press Continue or
  dictate. Until then they can still open, read, download and delete everything that is theirs. *The cost:* one more box for everyone, and one
  press when the words change.
- *(b)* Two boxes, as before, with the notice on sharing as a part of the privacy notice. A new version is announced on the page, and going on using
  NM counts as accepting it.

*Added while writing it in:* adding to the advocate's own folder waits too, because NM reads those files with the same provider.
