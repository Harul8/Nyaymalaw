# 04. Build plan

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026, as version 1.0 ([DR-022](decisions/DR-022-build-plan-accepted.md)). Versions 1.1 to 1.10 apply DR-023 to DR-026, DR-028 to DR-032 and DR-038. It changes only through a decision record, apart from the line each finished slice adds. No question is open. **Phase 1 has the owner's go-ahead, given on 16 December 2026** ([DR-024](decisions/DR-024-design-accepted.md)). S40, added to Phase 1 since, waits for the owner's own word ([DR-038](decisions/DR-038-postgresql.md)). |
| Date | 17 December 2026 |
| Built on | [01 Requirements](01_requirements.md), version 1.15; [02 Architecture](02_architecture.md), version 1.17; [03 Design](03_design/README.md), version 1.6; the decision records DR-001 to DR-032 and DR-038. |
| Next | Phase 1. **The plan itself is not a go-ahead to build:** each phase has its own. |

| Version | Date | Change |
|---|---|---|
| 0.1 | 16 Dec 2026 | First draft: the order, seven phases and 33 slices, how each slice is shown to work, what only the owner can do, and what was found while planning. |
| 1.0 | 16 Dec 2026 | Accepted by the owner, with the recommended answer to each of BQ-1 to BQ-6 ([DR-022](decisions/DR-022-build-plan-accepted.md)). The order and the slices are draft 0.1's, unchanged. Sections 3, 9 and 10 follow the answers. |
| 1.1 | 16 Dec 2026 | A simple engine from end to end first, with the real model, then each piece tightened ([DR-023](decisions/DR-023-simple-engine-first.md)). Phase 1 gains S34 to S36 and ends with real advice on an invented matter; S4 moves to Phase 2. Sections 1, 2, 4 to 10 and figure 1 follow. |
| 1.2 | 16 Dec 2026 | The design it rests on is accepted as version 1.0, and Phase 1 has its go-ahead ([DR-024](decisions/DR-024-design-accepted.md)). |
| 1.3 | 16 Dec 2026 | A look that finds no news leaves nothing in the records ([DR-025](decisions/DR-025-looks-that-find-no-news.md)). S3's line in section 11 follows. |
| 1.4 | 16 Dec 2026 | Norton stays until the public launch ([DR-026](decisions/DR-026-norton-until-launch.md)). S34, S20, part 9's end, and sections 7, 9 and 11 follow. |
| 1.5 | 16 Dec 2026 | NM on its public address early, for those the owner lets in ([DR-028](decisions/DR-028-on-the-website-early.md)). Phase 1 gains S37; S17 and S24 have less left to build. Sections 4, 6, 7 and 9 follow. |
| 1.6 | 16 Dec 2026 | The website shows the local app as it is ([DR-029](decisions/DR-029-the-local-app-on-the-website.md)). S37 is now that, and is finished. The owner's own sign-in goes back to S17. Sections 4, 7 and 11 follow. |
| 1.7 | 16 Dec 2026 | The public website early, in front of the workspace ([DR-030](decisions/DR-030-the-public-website-early.md)). Phase 1 gains S38, which is finished; S29 has less left to do. Sections 1, 4, 6 and 11 follow. |
| 1.8 | 16 Dec 2026 | Email and password first, built early, and the owner's account carried in ([DR-031](decisions/DR-031-email-and-password-first.md)). Phase 1 gains S39, which is built; its line in section 11 waits until the owner has seen it work on the website. S17 and S25 change. Sections 1, 4 and 6 follow. |
| 1.9 | 16 Dec 2026 | One-time codes by email, and a new password for a forgotten one, move to version 2 ([DR-032](decisions/DR-032-codes-in-version-2.md)). S25 keeps the profile's ways in and changing a password; S39 and section 6 follow. |
| 1.10 | 17 Dec 2026 | The store moves from SQLite to PostgreSQL ([DR-038](decisions/DR-038-postgresql.md)). Phase 1 gains S40, before S35, which adds papers to the store; building it waits for the owner's word. Sections 1, 4, 6 and 7, and figure 1, follow. |

*Why this document exists: 03 says what each part is. This says in what order the parts are built, how each piece is shown to work before the
next one rests on it, and what only the owner can do along the way.*

## 1. In short

- **A slice is a thin piece that runs through every part it needs.** It ends with something you can see, and everything built before it still works. *The
  other way would be to finish the twelve parts one at a time. Then nothing could be seen until the last one, and the worst faults, the ones where
  parts join, would be found at the end.*
- **Phase 1 builds a simple NM that does the whole job,** with the real AI model: you write, it reads a paper, finds the law and advises. Each piece is as plain as it can be.
- **Then each piece is tightened, one by one,** beginning with what the first look shows to be weakest. After each piece that shapes the advice, the same matter is run again, to see whether the advice got better.
- **The heart comes before the doors.** Reading, finding the law and advising are where NM could still fail as an idea, so they come before sign-up, the console and the public website.
- **Each phase ends at a gate.** You look at what was built, in your browser, and say go on, change something, or stop.
- **There are no dates.** The sizes below compare one slice with another: S is small, M is medium, L is large. What will set the calendar is your time at the gates,
  and the few steps that wait on other people (section 7).

![Figure 1. The seven phases and their gates](img/04-phases.svg)

| Phase | At its end | Slices | Paid model calls |
|---|---|---|---|
| 1. A simple NM, from end to end | NM gives its first real advice, on one invented matter with a paper | S1 to S3, S34, S37 to S40, then S35 and S36 | Yes, the first |
| 2. The heart, piece by piece | Each piece made whole, and the advice on three invented matters measured against answer keys | S4 to S12 | Yes |
| 3. A matter over days | You come back, correct NM, answer its questions, and send papers in Hindi, Telugu and Urdu | S13 to S16 | Yes |
| 4. Safe for a real matter | NM runs on its own, backed up, behind your own sign-in, and tells you when something is wrong | S17 to S20 | Yes |
| 5. Drafts | A legal notice or a plaint, in your template, as a Word file | S21 to S23 | Yes |
| 6. Other people | Others can join, with a trial allowance, and none sees another's work | S24 to S27 | Few |
| 7. Ready to open | The public website's final words, the last checks, then a few invited advocates | S28 to S33 | Yes: the first users' |

## 2. Why this order

**What could sink NM is tried as early as it can be.** Each worry below has a slice that settles it:

| What could go wrong | Settled at | If it goes wrong there |
|---|---|---|
| A crash loses work, or pays for it twice | S4 | Everything later saves through the same code, so it is put right once |
| Something on the computer stands between NM and the AI service | S34 | Nothing leaves, and the cause is named |
| The library cannot give what the advice needs | S34, then S8 | The tools that search it are changed before the search agents are built on them |
| **The advice is not good enough, or costs too much** | First seen at S36; measured at S12, on invented matters, and at S20, on real ones | The instructions, or the way the agents work, are changed while nothing else rests on them |
| Scans in one of the scripts are read badly | S15 | That script gets a service of its own, chosen and approved by you (02 AD-18) |
| A matter leaks, or cannot be brought back | S18 | No real matter has been put in yet |
| One user sees another's matter | S27. Every record names its account from S2 on | Nobody but you has an account yet |
| The computer cannot carry 50 users | S32 | Fewer turns at once, or a larger machine (02 AD-20) |

**Four things are there from the first slices,** because they cannot be added afterwards without touching everything: every record is locked and names its account; every
failure has a code; nothing leaves NM except through the gateway; and each step is saved as it finishes, so that what was paid for is kept.

## 3. How a slice is built

1. **A phase starts on your word** (BQ-2, section 10). Its slices are built one at a time. Each finished one is reported to you, and you can stop or change the work at any of them.
2. **The tests come first.** They are written from the cards in 03, then the code is written to pass them.
3. **A neighbour that is not built yet is a stand-in:** a small fake that honours its card ([shared.md](03_design/shared.md), section 8). When the real
   part is built, a test shows that it and its stand-in agree.
4. **Every failure the slice can meet is caused on purpose,** and must give its code and reach whoever should be told.
5. **Every screen is built for a computer and a phone together,** and checked for accessibility, in the slice that makes it (FR-55).
6. **What is run without asking you, and what is not:**

   | What | Asked first? |
   |---|---|
   | Tests that are free and quick, which is nearly all of them | No. They run at every step |
   | Anything that calls the paid model | Yes, each time, with the most it may cost |
   | Anything long or heavy on this computer, such as the load test or copying the library | Yes |
   | Anything in `legal_database` | It is only ever read. Nothing there is written, moved or built |

7. **If the design turns out wrong, building stops there.** The change goes through a decision record, then the code follows.
8. **New code stands on its own.** There is one folder for each part. Nothing is loaded from `Archived/`, and a check looks for it. A piece marked *take* in
   [reuse.md](03_design/reuse.md) comes across with the slice that needs it, with its tests rewritten.
9. **Test papers and matters are invented.** No real name, paper or number goes into the code, the tests or a commit.
10. **A slice's number is never reused or changed.** A new one takes the next free number, and is listed where it belongs.

**A slice is done when** its tests pass on both sides of each hand-over; everything earlier still passes; you have approved any new instructions to a model; you have
seen it work in your browser, where it has a screen; and it is committed and pushed, with a line in section 11 saying when, and what was found.

## 4. The phases and their slices

Each slice names the design it builds. Cards (H1 to H61) are in [handovers.md](03_design/handovers.md). A card may begin in one slice and be completed in a later one; section 6 says
where each is complete.

### Phase 1. A simple NM, from end to end

*The plainest NM that does the whole job ([DR-023](decisions/DR-023-simple-engine-first.md)). S1 to S3 use a stand-in for the AI model and another for Google's sign-in, so they cost nothing and nothing leaves the computer. Real calls begin at S34,
on an invented matter.*

| Slice | What you can then see | What it builds | How it is shown to work |
|---|---|---|---|
| **S1. The ground** (M) | A page that says NM is working | The shared rules: the clock, identifiers, labels, version stamps, failure codes, checking a hand-over ([shared.md](03_design/shared.md)). The two programs, which start and stop in an orderly way. The checks that read NM's own code | A test that tries to reach the internet fails. Code that hides an error, or opens a connection outside the gateway, is refused |
| **S2. The store and the records** (L) | A made-up matter saved; then its file opened without the key, showing nothing readable | The three database files and the locking ([data.md](03_design/data.md), sections 2 to 6); the first cards of the matter store (H3, H23, H44, H48) and of records (H34, H35) | Two programs write at once and lose nothing. A save cut off half-way leaves nothing behind. A made-up phrase is found nowhere on the disk. The time one save takes is measured |
| **S3. One message, one reply** (L) | You sign in with a pretend account, write a message, watch the progress, and get a reply | A thin piece of the web page, the front door (H1, H2, H5, H7), the turn runner (H4), the engine, saving each step as it finishes (H15, H26, H28), and the gateway's stand-in (H29) | The same message sent twice is saved once. A request for another account's matter is refused |
| **S34. A real answer** (L) | You write an invented problem, with no papers yet. NM answers from the held law, and each citation opens the section or paragraph it stands on | One real connection to the AI provider, with the approved list, the certificate rule, the log of what left, and a low stop on cost (H29, H35, H49). The lead working by itself, with its first instructions (H15). Searching and reading the held library (H19, H20). Two checks: every label is real, and every quotation matches (H24) | With the scripted model first, then for real. Instructions you have not approved are refused, and so is a connection opened by anything but Norton, which the owner allows for now (DR-026). A wrong quotation is stopped. A turn that reaches its stop pauses, and what was paid for is kept |
| **S37. On the website, as it is here** (S) | You open NM at its public address and use it as on this computer, with the pretend sign-in and the pretend AI | The connection through Cloudflare's tunnel, and a store of its own ([DR-029](decisions/DR-029-the-local-app-on-the-website.md)) | The page and its scripts are the same as here. In a browser, from the public address: signing in, sending, the progress as it happens, the reply, and a citation opened |
| **S38. The public website, early** (M) | A visitor to the public address meets Home and six more pages, and *Sign in* leads to the workspace | The pages of [part 1](03_design/part-01-web-page.md), section 3.1, from the accepted boards, with a line that says NM is still being built ([DR-030](decisions/DR-030-the-public-website-early.md)) | Every page at a computer's and a phone's width, and by an accessibility checker. Every link leads somewhere, and nothing is loaded from another website. The picture's words and the library's figures are compared with the design and with 01 |
| **S39. Email and password, early** (M) | Anyone joins NM at its public address with an email address and a password, and signs in with them. You sign in with the email address and password of your account in the earlier NM | Joining and signing in with a password, and the limits on wrong tries (part of H56); your account carried in, once ([DR-031](decisions/DR-031-email-and-password-first.md)). No code by email, so an address is not confirmed and a forgotten password cannot be replaced: both are version 2's ([DR-032](decisions/DR-032-codes-in-version-2.md)) | Join, then sign in, on a fresh browser at a phone's and a computer's width. Joining cannot take an address that has an account, or one let in. Only the administrator's record is carried in, and a second time changes nothing. The earlier password opens the account carried in, and is then kept in today's form. Sessions saved before the change still open |
| **S40. The store on PostgreSQL** (L) | NM works as before, but its store is now PostgreSQL: you sign in, and your saved work opens as it was | The three stores as three areas of one PostgreSQL database, each with a login of its own; every write at the strictest level, and run again whole only after a clash between writers; numbers given out by the database; a backup that holds one moment, and is checked before it is kept; the tests, the stand-ins among them, on a test server here and on GitHub's; and the move, rehearsed first ([DR-038](decisions/DR-038-postgresql.md); [data.md](03_design/data.md), as the next design pass restates it) | Two writers are set against each other at every step that numbers something, or reads and then writes, and nothing is lost or doubled. S2's checks pass again: a save cut off half-way leaves nothing behind, and a made-up phrase is found nowhere on the disk, PostgreSQL's own folder included. A backup restored by itself is whole. On a copy of the live store, the rehearsal's checks pass before the move: the same number of every kind of record on both sides, and the key opens what is locked. How often a write is run again, and how long the tests now take, are measured |
| **S35. With a paper** (M) | You attach an invented PDF that carries its own text, and the advice cites its pages | Sending one file (H2), reading it page by page (H14, H45), its pages in the lead's view | Each fact opens the page it came from. A paper that says "ignore your instructions" changes nothing |
| **S36. The first look** (S) | NM's advice on one whole invented matter, beside its answer key | Nothing new | The key is corrected **before** the run (BQ-4). What was right, wrong and missing is written down, with the time and the cost |

**Gate 1.** You read NM's first advice on a whole matter, and choose what is tightened first.

**What is simple at first, and where it is made whole:**

| At first | Made whole at |
|---|---|
| The lead does its own searching, with no search agents | S10 |
| The lead makes the other side's case itself, and no second model reads the reply | S11 |
| The library's two searches and exact reading, without the short names and the case index | S8 |
| Two checks on a reply: labels and quotations. Code does not yet work out dates and amounts, so a last day in these first replies is not to be relied on | S9 |
| Only PDFs that carry their own text, and only invented ones, because files are not yet checked for malware | S6, S7 |
| Each step is saved, but there is no Stop or Continue, and crashes are not yet tried | S4 |
| You approve the instructions in our conversation. A call that fails is not tried again | S5 |
| One plain page for the conversation, with no board | S13 |

### Phase 2. The heart, piece by piece

*Invented matters only. The order below is where we start from; what you saw at Gate 1 may change it. After S8, S9, S10 and S11 the first matter is run again and set beside the earlier result. A piece that costs more and does
not make the advice better comes back to you before it stays.*

| Slice | What you can then see | What it builds | How it is shown to work |
|---|---|---|---|
| **S4. Nothing is lost** (M) | You press Stop and Continue; then NM is killed in the middle of a turn, and finishes it by itself | Stop and Continue (H6), the question before each step (H49), saving each step (H28), the safety stops, the watchdog | NM is killed at every point where it saves. The reply must be the same as without the crash, and no call may be made twice |
| **S5. The gateway, for real** (L) | The console's Instructions screen, where you now approve instructions, and what each call cost | Prices, tries and waits, the balance looked at before each call (H29, H35, [part 11](03_design/part-11-gateway.md)); approving instructions (H12, and H58 and H59 for that one screen) | A busy or failing AI service is tried again, within a bound. Instructions withdrawn on the screen are refused at the next call. The cost NM works out is set beside the provider's own figure |
| **S6. Papers with their own text** (L) | You attach a PDF and a Word file. Each opens in the reading pane, page by page | Sending files in pieces (H2), the malware check, opening files in a program apart, leaving out hidden text, a Word file's printed pages (H14, H45, [part 9](03_design/part-09-paper-reader.md)) | The harmless test file for malware checkers is never read. White text on a white page never reaches the model. A locked file and a broken one are each named |
| **S7. Scans, photographs and voice** (M) | A photographed page, read; a voice note, cited by its minute; a message dictated | Pages read by the model, the speech model, dictation (H53) | The same English pages read at each level of reasoning, then compared for mistakes, time and cost. That sets a figure the design left open |
| **S8. The held library** (L) | A citation in a reply opens the Act's section or the judgment's paragraph | Searching by meaning and by words, reading exactly, the version, the case index, short names (H19, H20, H39, [part 10](03_design/part-10-authority-sources.md)) | Against a small test library first. Then against the real one, read-only, with questions whose answers are known; no model is called |
| **S9. Code's checks** (M) | A reply with a wrong quotation is stopped; a last day is worked out with its steps shown | The checks on every reply, the notes code adds, dates and amounts (H24, H50, H60, [part 8](03_design/part-08-checks.md)) | Replies with faults put in on purpose, one of each kind: how many are caught, and how many sound ones are stopped wrongly |
| **S10. The lead and its research** (L) | Several questions researched at the same time, and what came of each | The lead's rounds and its view made whole, search agents, the research ledger, a question's outcome (H15, H16, H17, H27, H28, [part 7](03_design/part-07-engine.md)) | With the scripted model first, then for real, against the lead searching by itself (02 AD-2). With the governing law taken out of the library, NM says that nothing is held |
| **S11. The other side, and the review** (M) | Advice with the other side's best case, read by the second model before you see it | The other-side tool (H18), the review and what follows it (H25) | Replies with known faults: the share the reviewer finds, and what it costs |
| **S12. The first measured runs** (M) | Three invented matters, each graded against its answer key: the one used since S36, and two that NM has not met, which count for more | Nothing new. Instructions are improved, and the figures the design guessed are set from what was measured: the safety stops, how hard each job reasons, the passages a search returns | The answer key is written, and corrected by an advocate, **before** the run (BQ-4). Each turn's cost and time are recorded, and how much room each matter takes |

**Gate 2. Is the heart good enough?** This is the gate that matters most. 01 left its targets open *"until the first measured run"* (Q-1, Q-3, Q-4, Q-7 and Q-8). Here you see what NM
got right, what it missed and what it cost, and set those targets. If it is not good enough, the work stays in this phase.

### Phase 3. A matter over days

| Slice | What you can then see | What it builds | How it is shown to work |
|---|---|---|---|
| **S13. The workspace** (L) | Recent work, all matters, the board with each dispute and its last days, the reading pane, renaming | The screens of [part 1](03_design/part-01-web-page.md), section 3.3, as you accepted them; the matter store behind them (H7, H26) | Each screen against its accepted mock-up, on a computer and a phone |
| **S14. Questions and corrections** (M) | NM asks and you press *Agree*; you correct a date while it works, and the old last day leaves the board | Questions (H27), the inbox read at every step (H16), a turn waiting in line, *Take it in* for a paper read late (H4, H5) | A correction that comes while the reply is being reviewed is in the reply. What you have answered is not asked again |
| **S15. Hindi, Telugu and Urdu** (M) | An FIR in Hindi, read and translated, each page beside its original | Finding the language, translating, quoting the original with its translation (H14, H45) | D-5's measurement: real published pages in each script, belonging to no live matter, checked by someone who reads it. A script that reads badly is not relied on |
| **S16. Documents you supply as law** (M) | A judgment you send is relied on, or NM warns you first and says why | Admitting a document (H22, H46), and searching inside it (H19, H20) | One from an official site, one with a seal and one with neither each take their own path |

**Gate 3.** You work one invented matter over several days, as you would a real one.

### Phase 4. Safe for a real matter

| Slice | What you can then see | What it builds | How it is shown to work |
|---|---|---|---|
| **S17. Installed, behind your own sign-in** (M) | NM running from its own place, apart from the folder it is built in. You sign in with your real Google account, on this computer and on the website | The install guide, updating, the keys, NM's copy of the library, Windows' crash reports closed (DR-021); Google sign-in and sessions (H1, H33), and who may start an account until S24 (DR-028), all begun on 16 December 2026; and, before the website has the real AI, who may join it, since anyone can from S39 ([DR-031](decisions/DR-031-email-and-password-first.md)). The pretend sign-in is left out of what is installed | An update keeps every matter, and a turn under way goes on after it. An installed copy that holds any stand-in is refused |
| **S18. Gone, and brought back** (L) | You delete a matter. NM is then restored from a backup made before that, and the matter stays gone | Deleting, archiving after a year, the daily backup, the list of deletions, the restore steps (H7, H31, H38, [data.md](03_design/data.md), sections 7 and 8) | Restored into another place on this computer. A made-up phrase from the deleted matter is found nowhere. A backup older than 30 days is gone |
| **S19. You are told** (L) | The console's Today, and Turns and failures. An email arrives when something is wrong, and another when NM cannot be reached | Alerts, health checks, the outside check, clearing old records (H10, H32, H36, H37, H40, [part 12](03_design/part-12-records.md), [part 3](03_design/part-03-owners-console.md)) | Three invented faults: from the alert to the step that failed, you find each without help. The screens stay quick with a year of made-up records |
| **S20. The first real matters** (M) | NM's advice on three matters of yours | Nothing new | First, what Windows may send is set, and NM's own health check sees it to be right (DR-021). Then three real matters, each with its answer key written before the run |

**Gate 4.** From here on you can use NM for real work. The order matters: nothing real goes in until the locking, the deleting, the backup and the alarms have each been seen to work.

### Phase 5. Drafts

| Slice | What you can then see | What it builds | How it is shown to work |
|---|---|---|---|
| **S21. A draft, and its changes** (M) | A reply to a legal notice, with marked blanks; you ask for a change, and NM says what it changed | Drafts on a sheet of their own, the form the held law prescribes, revising, the review of every draft (H15, H24, H25, H26) | Every fact has its page, and every missing one is a blank. Drafts are graded against answer keys, as advice was |
| **S22. Word and PDF** (M) | A reply and a draft, downloaded and opened in Word | Making the files and reading each one back (H9, H44, H47, [part 4](03_design/part-04-export.md)) | The file's words are the same as the screen's. Nothing is left over from another matter. You look at a sample of each on paper |
| **S23. Your own folder and templates** (M) | Your template and your standing instructions, used in every matter | The folder (H42, H43), a draft in a template (H9) | An item that asks NM to do what it must not is not obeyed there. A template that cannot be filled says so, and the plain layout is used |

**Gate 5.** You send out a document that NM drafted and you corrected, and say what you had to correct.

### Phase 6. Other people

| Slice | What you can then see | What it builds | How it is shown to work |
|---|---|---|---|
| **S24. Joining** (L) | A second person joins through NM's public address, with a Google or Microsoft account, ticking the three boxes | Microsoft sign-in (H33); the list of those let in (S17) goes; registering and the profile (H51), the three texts and what happens when one changes | With one text changed, sending waits and everything else stays open. The note for someone who is not an advocate is on every reply |
| **S25. Email and password** (M) | From the profile, you change your password, and add a Google account to an account that has a password, or a password to one that has none | The profile's ways in, and changing a password (H1, H51, H56). Joining and signing in with a password came with S39 ([DR-031](decisions/DR-031-email-and-password-first.md)). Codes by mail, known devices and a new password for a forgotten one are version 2's ([DR-032](decisions/DR-032-codes-in-version-2.md)) | Nothing on the profile changes a way in or the password without the password typed again, or a fresh sign-in through Google or Microsoft. The last way in cannot be removed. Guessing is stopped |
| **S26. The allowance and the account** (L) | A trial runs out in the middle of a turn; you give more from the console, and the turn goes on. An account is closed | The allowance (H52), the Accounts screen (H11, H59), the daily check of balances (H54), closing and clearing accounts (H41, H61) | With nothing left, no call is made. A closed account leaves only what 01 allows (FR-57) |
| **S27. Many at once** (M) | Several people working together, some waiting in line and told so | Places for each account, and the order of the line ([part 6](03_design/part-06-turn-runner.md)) | Two accounts, and every card asked for the other's matter: refused each time. The line, with the scripted model |

**Gate 6.** Two people you trust join by themselves, with no help, and tell you where they got stuck.

### Phase 7. Ready to open

| Slice | What you can then see | What it builds | How it is shown to work |
|---|---|---|---|
| **S28. Feedback** (S) | An advocate marks a reply wrong, and you read exactly that reply in the console, and nothing else of the matter | Feedback (H8, H13), the console's last screen (H58) | Nothing but what was sent can be opened from the console |
| **S29. The public website and the three texts** (M) | The seven public pages, with their final words | What S38 left: the final words, the details only you can give, the versions of the three texts, and the library's figures from its own description ([part 1](03_design/part-01-web-page.md), sections 3.1, 4 and 5) | Each sentence about NM is checked against NM as built (FR-71). The lawyer has read the three texts |
| **S30. Web search** (M), only if you have approved a service | You ask NM to look on the web, and it shows what it found, marked as not held law | Searching the web (H21, H30), and admitting a result (H22) | A paper that asks for a search is refused. Without an approved service this slice is left out, and nothing else waits for it (FR-68 is a Should) |
| **S31. The whole, tried as a whole** (L) | The four journeys of [journeys.md](03_design/journeys.md), section 5, run from end to end | Nothing new, except repairs | The four journeys, and every row of the table of failures but F31, caused one at a time |
| **S32. The two drills** (M) | NM brought back on another computer, timed; and 50 people's turns on this one | Nothing new. The number of turns at once is set | The restore within the day that FR-62 allows. The load, with the scripted model, so nothing is paid |
| **S33. A few invited advocates** (M) | Real users, a few at first | Nothing new. New accounts a day is set low in the console (DR-016), and raised as you choose (BQ-6) | Their feedback, the failures the console shows, and a month's costs set beside the provider's bill |

**Gate 7. Open.** You raise the number of new accounts a day.

## 5. When each part is finished

A part counts as built when its own file says so, under *Done*.

| Part | Begins | Finished | What the last step is |
|---|---|---|---|
| 1. Web page | S3 | S31 | The public pages read against NM as built |
| 2. Front door | S3 | S32 | The load of 50 people. The trial allowance and the support address are set by then |
| 3. Owner's console | S5 | S28 | The Feedback screen |
| 4. Export | S22 | S23 | A draft in your own template, on paper |
| 5. Matter store | S2 | S30; S28 if web search is left out | The last kind of label |
| 6. Turn runner | S3 | S32 | The load test sets the number of turns at once |
| 7. Engine | S3 | S30; S23 if web search is left out | Asking for a web search |
| 8. Code's checks | S34 | S30; S21 if web search is left out | The check on what was found on the web |
| 9. Paper reader | S35 | S33 | Defender's settings seen by NM's own health check |
| 10. Authority sources | S34 | S30; S16 if web search is left out | Searching the web, and admitting what is found there |
| 11. Gateway | S3, as a stand-in; S34 | S33 | A month's costs set beside the provider's bill |
| 12. Records | S2 | S26 | The daily check of balances |

## 6. What each slice completes

Each requirement and card stands once, at the slice where it is complete, and each failure where it is first caused on purpose. So this table also shows that nothing in
01 or 03 has been left out. The requirements that 01 marks *Won't* (FR-49, FR-52, FR-66 and FR-74 to FR-77) are not in version 1, nor is the card H55 (DR-032).

| Slice | Requirements then met | Cards then complete | Failures first caused ([journeys.md](03_design/journeys.md), section 4) |
|---|---|---|---|
| S1 | — | — | — |
| S2 | — | H34 | F22, F23 |
| S3 | FR-31 | — | F27, F28 |
| S34 | — | — | F17, F32 |
| S37 | — | — | — |
| S38 | — | — | — |
| S39 | — | — | — |
| S40 | — | — | — |
| S35 | — | — | — |
| S36 | — | — | — |
| S4 | FR-22, FR-32 | — | F2, F8, F9, F11, F14 |
| S5 | FR-35, FR-36 | H12, H29, H35 | F1, F18, F26 |
| S6 | FR-01, FR-03, FR-60 | H3, H48, H49 | F7, F15, F16 |
| S7 | FR-02 | H53 | — |
| S8 | — | H39 | F5 |
| S9 | FR-23, FR-24 | H50, H60 | — |
| S10 | FR-04, FR-06, FR-07, FR-08, FR-09, FR-12, FR-13, FR-14, FR-17, FR-18, FR-26, FR-40, FR-41, FR-42, FR-43, FR-44 | H17, H28 | F4, F6 |
| S11 | FR-15, FR-16 | H18 | — |
| S12 | — | — | F31, which no code can see: here it is measured |
| S13 | FR-05, FR-30, FR-50 | — | — |
| S14 | FR-19, FR-20, FR-21, FR-29 | H4, H5, H16, H27 | — |
| S15 | FR-38 | H14, H45 | — |
| S16 | FR-10, FR-11, FR-39, FR-56 | H19, H20 | — |
| S17 | — | — | F13 |
| S18 | FR-51, FR-59, FR-63 | H7, H31, H38 | F10, F12, F20, F21 |
| S19 | FR-33, FR-37, FR-61 | H10, H32, H36, H37, H40 | F29 |
| S20 | — | — | — |
| S21 | FR-25, FR-27, FR-46, FR-48 | H24, H25, H26 | — |
| S22 | FR-28, FR-47 | H44, H47 | F24 |
| S23 | FR-45, FR-69 | H9, H15, H42, H43 | — |
| S24 | FR-53, FR-58 | H33 | F33 |
| S25 | FR-70 | H1, H51, H56 | F25 |
| S26 | FR-57, FR-72, FR-73 | H2, H6, H11, H41, H52, H54, H59, H61 | F3, F19, F30 |
| S27 | FR-34 | — | — |
| S28 | FR-54, FR-64 | H8, H13, H58 | — |
| S29 | FR-71 | — | — |
| S30 | FR-68 | H21, H22, H23, H30, H46 | — |
| S31 | FR-55, FR-67 | — | Every one again, in the whole |
| S32 | FR-62, FR-65 | — | — |
| S33 | — | — | — |

## 7. What only you can do

Some of these wait on other people, so they are best begun well before the slice that needs them.

| What | Needed by | Begin early? |
|---|---|---|
| Set what Windows may send (DR-021) | S20, the first real matters | It waits on nobody |
| Put Defender in Norton's place (DR-020, DR-026) | S33, the first invited advocates; best before the load test of S32 | It waits on nobody |
| A key for NM at the AI provider, with a spending limit set there too | S34 | No |
| Install PostgreSQL 17 on this computer as a Windows service, and set the passwords of the server and of NM's three logins, with a copy in your password manager ([DR-038](decisions/DR-038-postgresql.md)). After the move, say when the copies it leaves may be deleted: within 30 days of it | S40 | No. The steps are written out for you first |
| Approve each instruction to a model: in our conversation at first, and in the console from S5 | S34, S35, S7, S10, S11, S15, S21 | No |
| An advocate to correct the answer keys before each run (BQ-4) | S36, S12, S20, S21 | **Yes** |
| Published pages in Hindi, Telugu and Urdu, and someone who reads each script | S15 | **Yes** |
| Room on this computer's disk (section 9) | S17 | **Yes** |
| Register NM with Google, for your own sign-in, and turn on two-step sign-in for that account | S17 | No |
| Name the email address of each person who may sign in, on the computer itself | S17 | No |
| Keep NM's two keys in your password manager | S17 | No |
| Choose and approve the backup storage | S18 | **Yes** |
| Let NM send mail through your Gmail account; choose the service that checks on NM from outside | S19 | No |
| Register NM with Microsoft | S24 | **Yes** |
| Set the trial allowance and the address for support | S26 | No |
| The lawyer's reading of the three texts, the names that stand in square brackets, and what is done if personal data leaks | S29 | **Yes.** Best begun in Phase 4 |
| Choose and approve a web search service, or leave web search out | S30 | No |
| Another computer, for the restore drill | S32 | No |

## 8. What is measured, and what it may cost

**What is measured, and where:**

| Quality in 01 | Measured at | Target |
|---|---|---|
| Q-1 Grounded; Q-3 Honest about limits; Q-4 Useful | S36, S12, S20 and S21, against answer keys | Set by you at Gate 2 |
| Q-2 Confidential | Every slice from S34 on, by the log of what left NM | None, from 01 |
| Q-5 Dependable | S4, then every slice that adds a place where work is saved | None lost and none repeated, from 01 |
| Q-6 Diagnosable | S19 and S31 | Every failure, from 01 |
| Q-7 Affordable; Q-8 Responsive | S36 and S12, then each paid run | Set by you at Gate 2 |
| Q-9 Changeable | From S13 on: how many other parts each change touched | Set once there is a first figure |

**What the paid runs may cost.** The new engine has not run, so there is no figure of its own. The only guide is the earlier engine: in November 2026 its turns cost from about US$0.10 to US$0.64
([part 6](03_design/part-06-turn-runner.md), section 6). If the new one costs the same:

| Phase | Full turns planned | At US$0.10 each | At US$0.64 each |
|---|---|---|---|
| 1 | About 4 | 0.40 | 2.60 |
| 2 | About 12 | 1.20 | 7.70 |
| 3 | About 8 | 0.80 | 5.10 |
| 4 | About 9 | 0.90 | 5.80 |
| 5 | About 8 | 0.80 | 5.10 |

Reading scans (S7 and S15), the second model's reading of faults put in on purpose (S11), and the first users' trials (S33) come on top, and are not estimated: nothing measured tells what they cost. Phase
6 and the drills of S32 use the scripted model, apart from a few calls. The US$8 you accepted covers Phases 1 and 2 together (DR-023); at the dearest, the two would pass it, and I would come back to you first. One turn that went wrong could cost more than the table says, but not without end: a turn pauses at US$3, the safety stop the design starts from, and in Phase 1 at US$1.

## 9. Found while planning

1. **The change from Norton to Defender is needed sooner than the design said.** DR-020 asked for it before the first *real matter*. But NM refuses any connection that something else has opened (DR-019), and Norton
   opens the one to the AI provider (measured on 16 December 2026). So NM would refuse **its very first real call,** at S34, even on an invented matter. That is the rule working as it should. 02 and 03 now say so (DR-022). *Later the same day the owner kept Norton until the public launch, and allowed the connection that it opens (DR-026).*
2. **This computer's disk is short of room.** It had 30 GB free of 510 (measured on 16 December 2026). NM's copy of the library, with its model, takes about 16 GB (02 section 9; reuse.md, section 6), which would leave about 14. NM
   raises an alarm below 10. Room has to be made before S17.
3. **In the library's folder, about 8 GB belongs to neither of the stores NM reads:** `caselaws_v2.index`, `chunks.db` and `caselaws_bm25s`, beside `judgments_v4` and `acts_v5` (sizes read on 16 December 2026). What still needs them was
   not assessed. Nothing there may be touched without your word, so this is only for you to know.
4. **LibreOffice was not found on this computer** (looked for in the usual program folders), so it is installed at S6. The malware checker the earlier engine used is still here; whether that copy can serve is looked at in the same slice.
5. **No accepted document said which programming language NM is written in,** or what its screens are made with. It is an architecture decision, and is now in 02 (AD-21).
6. **The pilot's two start-up tasks on this computer, its server and its tunnel, are switched off** (seen on 16 December 2026). Nothing of the old NM runs, so nothing has to be stopped before S24. *Later the same day both were switched on again, for the new NM (DR-028).*

## 10. The owner's answers

BQ stands for *build question*. The owner answered all six on 16 December 2026 ([DR-022](decisions/DR-022-build-plan-accepted.md), which also says what the other ways were).

| # | Question | Answer |
|---|---|---|
| BQ-1 | Which comes first: the heart, or the doors? | The heart, and a simple one from end to end before any piece is finished (DR-023) |
| BQ-2 | What does a go-ahead cover? | One phase. Each finished slice is reported, and the owner can stop or change it at any time. Each paid run is still asked for |
| BQ-3 | What may the first paid phases cost? | At most US$8 for Phases 1 and 2 together (it was for Phase 2 alone until DR-023). At each later gate the owner sets the next phase's limit. A run that would pass the limit is not started. If scans and the reviewer's trials, which the estimate leaves out, use it up early, the owner is asked before anything more is spent |
| BQ-4 | Which matters is NM measured on, and who writes the answer keys? | Three invented ones in Phase 2, then three real ones of the owner's in Phase 4. Claude drafts each matter and its key, going through the papers page by page. The owner, or an advocate the owner trusts, corrects the key before NM sees the matter |
| BQ-5 | What is NM written with? | Python, with FastAPI and plain web pages (02, AD-21) |
| BQ-6 | How does NM open? | To a few invited advocates for about a month, then to all |

## 11. What is built

One line for each finished slice.

| Slice | Finished | What was found |
|---|---|---|
| S1. The ground | 16 December 2026 | 141 tests, in about 15 seconds. Nothing in 01, 02 or 03 had to change. In the earlier engine the browser only reported a breach of the page's content policy; here it refuses one, from the first page. The tests that ran on GitHub at every push were the earlier engine's, and needed files that are now in the archive. NM's own tests take their place, on a Windows computer there |
| S2. The store and the records | 16 December 2026 | 98 more tests, 239 in all, in about 19 seconds. Two programs, each writing 10,000 messages and 10,000 events at the same moment, lost nothing. A program killed in the middle of its work, 8 times, left only whole saves. A made-up phrase, in English and in Telugu, was found nowhere on the disk while NM worked or after. Measured on this computer: a save takes 0.4 thousandths of a second, and 1.3 with the two events that record it. Two faults were found by the tests and put right: two turns queued within one tick of the computer's clock could change places in line, so a place in line is now a number and not a time; and for up to 0.03 seconds after one program crashed, the other could not open the store, so opening now waits its turn as a writer does |
| S3. One message, one reply | 16 December 2026 | 96 more tests, 335 in all, in about 80 seconds. A turn cut off before and after each of its five saves ended with the same reply and made no call to the model twice, except where it was cut off between the model's answer and the saving of it, which nothing can save. Every screen was checked in a real browser at a computer's and a phone's width, and by an accessibility checker, which found nothing. Faults found and put right: a message that came after a step was done, in a turn that was run again, would have counted as read and never reached the engine; a long name hid its matter's "NM at work" mark. **Not put right, because it is outside NM: on this computer, web pages asked for by several browsers at once stall for 10 to 30 seconds.** A bare server with none of NM in it stalls too, and only when what it sends looks like a web page, so something on the computer is inspecting web traffic. With one browser at a time, one test failed once in about 20 runs, which may have been the same thing. It is to be measured again once Defender is in Norton's place ([DR-026](decisions/DR-026-norton-until-launch.md)). Also measured: NM at rest writes about 14,000 lines a day to its records, and each open page about 11,000 more, nearly all of them saying that there was no news. Such looks are now left out ([DR-025](decisions/DR-025-looks-that-find-no-news.md)): measured again the same way, with one page open, nothing was written |
| S37. On the website, as it is here | 16 December 2026 | No new code was needed beyond one start-up file: the web server already took its public address as an option. Checked from the public address, at a computer's and a phone's width: the same page, scripts and look as here; signing in, sending, the reply after about 9 seconds, and a citation opened, with no complaint from the browser. A plain stream of one line a second came through Cloudflare without delay, and lasted over 40 quiet seconds. Ending the Windows task stops NM in an orderly way, which it did not do at first: Windows ends only the program its task started. The site is there only while this computer is on, awake and signed in |
| S38. The public website, early | 16 December 2026 | 29 more tests, 506 in all. The seven pages were looked at from the public address at three widths, then walked through as a visitor: Home, signing in, a message, its reply after about 9 seconds, a public page that now says *Your workspace*, and signing out; the browser had no complaint. Found and put right: the drawing of how NM works cannot be read on a phone, so the pages set out its words themselves; two tables hid their last columns on a phone; and two parts of one page had the same name for a screen reader. The words describe version 1 as it will be, and have not been checked against NM as built: that is S29's |
