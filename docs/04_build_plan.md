# 04. Build plan

| | |
|---|---|
| Status | Draft 0.1, for the owner's review. Six questions are open (section 10). |
| Date | 16 December 2026 |
| Built on | [01 Requirements](01_requirements.md), version 1.14; [02 Architecture](02_architecture.md), version 1.12; [03 Design](03_design/README.md), draft 0.37; the decision records DR-001 to DR-021. |
| Next | Building, one slice after another, on the owner's word. **This plan is not a go-ahead to build.** |

| Version | Date | Change |
|---|---|---|
| 0.1 | 16 Dec 2026 | First draft: the order, seven phases and 33 slices, how each slice is shown to work, what only the owner can do, and what was found while planning. |

*Why this document exists: 03 says what each part is. This says in what order the parts are built, how each piece is shown to work before the
next one rests on it, and what only the owner can do along the way.*

## 1. In short

- **A slice is a thin piece that runs through every part it needs.** It ends with something you can see, and everything built before it still works. *The
  other way would be to finish the twelve parts one at a time. Then nothing could be seen until the last one, and the worst faults, the ones where
  parts join, would be found at the end.*
- **The first slices carry one message through the whole of NM,** with a stand-in for the AI model. It costs nothing, and proves the joints.
- **Then the heart:** reading papers, finding the law, advising. That is where NM could still fail as an idea, so it comes before sign-up, the console and
  the public website.
- **Each phase ends at a gate.** You look at what was built, in your browser, and say go on, change something, or stop.
- **There are no dates.** The sizes below compare one slice with another: S is small, M is medium, L is large. What will set the calendar is your time at the gates,
  and the few steps that wait on other people (section 7).

![Figure 1. The seven phases and their gates](img/04-phases.svg)

| Phase | At its end | Slices | Paid model calls |
|---|---|---|---|
| 1. A message goes through | You write a message, and a reply comes back, even if NM is stopped half-way | S1 to S4 | None |
| 2. The heart | NM reads an invented matter and gives sourced advice on it, measured against an answer key | S5 to S12 | Yes, the first |
| 3. A matter over days | You come back, correct NM, answer its questions, and send papers in Hindi, Telugu and Urdu | S13 to S16 | Yes |
| 4. Safe for a real matter | NM runs on its own, backed up, behind your own sign-in, and tells you when something is wrong | S17 to S20 | Yes |
| 5. Drafts | A legal notice or a plaint, in your template, as a Word file | S21 to S23 | Yes |
| 6. Other people | Others can join, with a trial allowance, and none sees another's work | S24 to S27 | Few |
| 7. Ready to open | The public website, the last checks, then a few invited advocates | S28 to S33 | Yes: the first users' |

## 2. Why this order

**What could sink NM is tried as early as it can be.** Each worry below has a slice that settles it:

| What could go wrong | Settled at | If it goes wrong there |
|---|---|---|
| A crash loses work, or pays for it twice | S4 | Everything later saves through the same code, so it is put right once |
| Something on the computer stands between NM and the AI service | S5 | Nothing leaves, and the cause is named |
| The library cannot give what the agents need | S8 | The agents' tools are changed before any agent is built on them |
| **The advice is not good enough, or costs too much** | S12, on invented matters; S20, on real ones | The instructions, or the way the agents work, are changed while nothing else rests on them |
| Scans in one of the scripts are read badly | S15 | That script gets a service of its own, chosen and approved by you (02 AD-18) |
| A matter leaks, or cannot be brought back | S18 | No real matter has been put in yet |
| One user sees another's matter | S27. Every record names its account from S2 on | Nobody but you has an account yet |
| The computer cannot carry 50 users | S32 | Fewer turns at once, or a larger machine (02 AD-20) |

**Three things are there from the first slice,** because they cannot be added afterwards without touching everything: every record is locked and names its account; every
failure has a code; and nothing leaves NM except through the gateway.

## 3. How a slice is built

1. **It starts on your word** (BQ-2, section 10), and one slice is built at a time.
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
seen it work in your browser, where it has a screen; and it is committed and pushed, with a line in this file saying when, and what was found.

## 4. The phases and their slices

Each slice names the design it builds. Cards (H1 to H61) are in [handovers.md](03_design/handovers.md). A card may begin in one slice and be completed in a later one; section 6 says
where each is complete.

### Phase 1. A message goes through

*A stand-in plays the AI model, and another plays Google's sign-in. Nothing leaves the computer, and nothing is paid.*

| Slice | What you can then see | What it builds | How it is shown to work |
|---|---|---|---|
| **S1. The ground** (M) | A page that says NM is working | The shared rules: the clock, identifiers, labels, version stamps, failure codes, checking a hand-over ([shared.md](03_design/shared.md)). The two programs, which start and stop in an orderly way. The checks that read NM's own code | A test that tries to reach the internet fails. Code that hides an error, or opens a connection outside the gateway, is refused |
| **S2. The store and the records** (L) | A made-up matter saved; then its file opened without the key, showing nothing readable | The three database files and the locking ([data.md](03_design/data.md), sections 2 to 6); the first cards of the matter store (H3, H23, H44, H48) and of records (H34, H35) | Two programs write at once and lose nothing. A save cut off half-way leaves nothing behind. A made-up phrase is found nowhere on the disk. The time one save takes is measured |
| **S3. One message, one reply** (L) | You sign in with a pretend account, write a message, watch the progress, and get a reply | A thin piece of the web page, the front door (H1, H2, H5, H7), the turn runner (H4), the engine (H15, H26) and the gateway's stand-in (H29) | The same message sent twice is saved once. A request for another account's matter is refused |
| **S4. Nothing is lost** (M) | You press Stop and Continue; then NM is killed in the middle of a turn, and finishes it by itself | Stop and Continue (H6), the question before each step (H49), saving each step (H28), the safety stops, the watchdog | NM is killed at every point where it saves. The reply must be the same as without the crash, and no call may be made twice |

**Gate 1.** You send a message, kill NM half-way, and see the reply arrive all the same.

### Phase 2. The heart

*Real model calls begin, on invented matters only.*

| Slice | What you can then see | What it builds | How it is shown to work |
|---|---|---|---|
| **S5. The gateway, for real** (L) | The console's Instructions screen, where you approve the first instructions; then one real call, with its cost | The approved list, the certificate rule, prices, tries and waits, the balance looked at before each call (H29, H35, [part 11](03_design/part-11-gateway.md)); approving instructions (H12, and H58 and H59 for that one screen) | Unapproved instructions are refused. A connection that something else has opened is refused. The cost NM works out is set beside the provider's own figure |
| **S6. Papers with their own text** (L) | You attach a PDF and a Word file. Each opens in the reading pane, page by page | Sending files in pieces (H2), the malware check, opening files in a program apart, leaving out hidden text, a Word file's printed pages (H14, H45, [part 9](03_design/part-09-paper-reader.md)) | The harmless test file for malware checkers is never read. White text on a white page never reaches the model. A locked file and a broken one are each named |
| **S7. Scans, photographs and voice** (M) | A photographed page, read; a voice note, cited by its minute; a message dictated | Pages read by the model, the speech model, dictation (H53) | The same English pages read at each level of reasoning, then compared for mistakes, time and cost. That sets a figure the design left open |
| **S8. The held library** (L) | A citation in a reply opens the Act's section or the judgment's paragraph | Searching by meaning and by words, reading exactly, the version, the case index, short names (H19, H20, H39, [part 10](03_design/part-10-authority-sources.md)) | Against a small test library first. Then against the real one, read-only, with questions whose answers are known; no model is called |
| **S9. Code's checks** (M) | A reply with a wrong quotation is stopped; a last day is worked out with its steps shown | The checks on every reply, the notes code adds, dates and amounts (H24, H50, H60, [part 8](03_design/part-08-checks.md)) | Replies with faults put in on purpose, one of each kind: how many are caught, and how many sound ones are stopped wrongly |
| **S10. The lead and its research** (L) | The first real advice, on the first invented matter | The lead's rounds and its view, search agents, the research ledger, a question's outcome (H15, H16, H17, H27, H28, [part 7](03_design/part-07-engine.md)) | With the scripted model first, then for real. A paper that says "ignore your instructions" changes nothing. With the governing law taken out of the library, NM says that nothing is held |
| **S11. The other side, and the review** (M) | Advice with the other side's best case, read by the second model before you see it | The other-side tool (H18), the review and what follows it (H25) | Replies with known faults: the share the reviewer finds, and what it costs |
| **S12. The first measured runs** (M) | Three invented matters, each graded against its answer key | Nothing new. Instructions are improved, and the figures the design guessed are set from what was measured: the safety stops, how hard each job reasons, the passages a search returns | The answer key is written, and corrected by an advocate, **before** the run (BQ-4). Each turn's cost and time are recorded, and how much room each matter takes |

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
| **S17. Installed, behind your own sign-in** (M) | NM running from its own place, apart from the folder it is built in. You sign in with your real Google account | The install guide, updating, the keys, NM's copy of the library, Windows' crash reports closed (DR-021); Google sign-in and sessions (H1, H33). The pretend sign-in is left out of what is installed | An update keeps every matter, and a turn under way goes on after it. An installed copy that holds any stand-in is refused |
| **S18. Gone, and brought back** (L) | You delete a matter. NM is then restored from a backup made before that, and the matter stays gone | Deleting, archiving after a year, the daily backup, the list of deletions, the restore steps (H7, H31, H38, [data.md](03_design/data.md), sections 7 and 8) | Restored into another place on this computer. A made-up phrase from the deleted matter is found nowhere. A backup older than 30 days is gone |
| **S19. You are told** (L) | The console's Today, and Turns and failures. An email arrives when something is wrong, and another when NM cannot be reached | Alerts, health checks, the outside check, clearing old records (H10, H32, H36, H37, H40, [part 12](03_design/part-12-records.md), [part 3](03_design/part-03-owners-console.md)) | Three invented faults: from the alert to the step that failed, you find each without help. The screens stay quick with a year of made-up records |
| **S20. The first real matters** (M) | NM's advice on three matters of yours | Nothing new | First, your settings on this computer are seen to be right by NM's own health check (DR-020, DR-021). Then three real matters, each with its answer key written before the run |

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
| **S24. Joining** (L) | A second person joins through NM's public address, with a Google or Microsoft account, ticking the three boxes | The public address through the tunnel, Microsoft sign-in (H33), registering and the profile (H51), the three texts and what happens when one changes | With one text changed, sending waits and everything else stays open. The note for someone who is not an advocate is on every reply |
| **S25. Email and password** (M) | Someone joins with an email address, signs in on a new device with a code, and sets a new password | Codes by mail (H55), passwords, known devices (H1, H51, H56) | Codes reach real mailboxes at Google, Microsoft and one other, and are not taken for spam. Guessing is stopped |
| **S26. The allowance and the account** (L) | A trial runs out in the middle of a turn; you give more from the console, and the turn goes on. An account is closed | The allowance (H52), the Accounts screen (H11, H59), the daily check of balances (H54), closing and clearing accounts (H41, H61) | With nothing left, no call is made. A closed account leaves only what 01 allows (FR-57) |
| **S27. Many at once** (M) | Several people working together, some waiting in line and told so | Places for each account, and the order of the line ([part 6](03_design/part-06-turn-runner.md)) | Two accounts, and every card asked for the other's matter: refused each time. The line, with the scripted model |

**Gate 6.** Two people you trust join by themselves, with no help, and tell you where they got stuck.

### Phase 7. Ready to open

| Slice | What you can then see | What it builds | How it is shown to work |
|---|---|---|---|
| **S28. Feedback** (S) | An advocate marks a reply wrong, and you read exactly that reply in the console, and nothing else of the matter | Feedback (H8, H13), the console's last screen (H58) | Nothing but what was sent can be opened from the console |
| **S29. The public website and the three texts** (M) | The seven public pages, with their final words | The pages of [part 1](03_design/part-01-web-page.md), sections 3.1, 4 and 5 | Each sentence about NM is checked against NM as built (FR-71). The lawyer has read the three texts |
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
| 8. Code's checks | S9 | S30; S21 if web search is left out | The check on what was found on the web |
| 9. Paper reader | S6 | S20 | Defender's settings seen by NM's own health check |
| 10. Authority sources | S8 | S30; S16 if web search is left out | Searching the web, and admitting what is found there |
| 11. Gateway | S3, as a stand-in; S5 | S33 | A month's costs set beside the provider's bill |
| 12. Records | S2 | S26 | The daily check of balances |

## 6. What each slice completes

Each requirement and card stands once, at the slice where it is complete, and each failure where it is first caused on purpose. So this table also shows that nothing in
01 or 03 has been left out. The requirements that 01 marks *Won't* (FR-49, FR-52, FR-66, FR-74, FR-75 and FR-77) are not in version 1.

| Slice | Requirements then met | Cards then complete | Failures first caused ([journeys.md](03_design/journeys.md), section 4) |
|---|---|---|---|
| S1 | — | — | — |
| S2 | — | H34 | F22, F23 |
| S3 | FR-31 | — | F27, F28 |
| S4 | FR-22, FR-32 | — | F2, F8, F9, F11, F14, F17 |
| S5 | FR-35, FR-36 | H12, H29, H35 | F1, F18, F26, F32 |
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
| S25 | FR-70, FR-76 | H1, H51, H55, H56 | F25 |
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
| **Put Defender in Norton's place, and set what Windows may send** (DR-020, DR-021) | **S5,** not S20 (section 9) | It waits on nobody |
| A key for NM at the AI provider, with a spending limit set there too | S5 | No |
| Approve each instruction to a model, in the console | S5, S7, S10, S11, S15, S21 | No |
| An advocate to correct the answer keys before each run (BQ-4) | S12, S20, S21 | **Yes** |
| Published pages in Hindi, Telugu and Urdu, and someone who reads each script | S15 | **Yes** |
| Room on this computer's disk (section 9) | S17 | **Yes** |
| Register NM with Google, for your own sign-in, and turn on two-step sign-in for that account | S17 | No |
| Keep NM's two keys in your password manager | S17 | No |
| Choose and approve the backup storage | S18 | **Yes** |
| Let NM send mail through your Gmail account; choose the service that checks on NM from outside | S19 | No |
| Register NM with Microsoft; make NM's public address ready | S24 | **Yes** |
| Set the trial allowance and the address for support | S26 | No |
| The lawyer's reading of the three texts, the names that stand in square brackets, and what is done if personal data leaks | S29 | **Yes.** Best begun in Phase 4 |
| Choose and approve a web search service, or leave web search out | S30 | No |
| Another computer, for the restore drill | S32 | No |

## 8. What is measured, and what it may cost

**What is measured, and where:**

| Quality in 01 | Measured at | Target |
|---|---|---|
| Q-1 Grounded; Q-3 Honest about limits; Q-4 Useful | S12, S20 and S21, against answer keys | Set by you at Gate 2 |
| Q-2 Confidential | Every slice from S5 on, by the log of what left NM | None, from 01 |
| Q-5 Dependable | S4, then every slice that adds a place where work is saved | None lost and none repeated, from 01 |
| Q-6 Diagnosable | S19 and S31 | Every failure, from 01 |
| Q-7 Affordable; Q-8 Responsive | S12, then each paid run | Set by you at Gate 2 |
| Q-9 Changeable | From S13 on: how many other parts each change touched | Set once there is a first figure |

**What the paid runs may cost.** The new engine has not run, so there is no figure of its own. The only guide is the earlier engine: in November 2026 its turns cost from about US$0.10 to US$0.64
([part 6](03_design/part-06-turn-runner.md), section 6). If the new one costs the same:

| Phase | Full turns planned | At US$0.10 each | At US$0.64 each |
|---|---|---|---|
| 2 | About 12 | 1.20 | 7.70 |
| 3 | About 8 | 0.80 | 5.10 |
| 4 | About 9 | 0.90 | 5.80 |
| 5 | About 8 | 0.80 | 5.10 |

Reading scans (S7 and S15), the second model's reading of faults put in on purpose (S11), and the first users' trials (S33) come on top, and are not estimated: nothing measured tells what they cost. Phases
1 and 6, and the drills of S32, use the scripted model, apart from a few calls. One turn that went wrong could cost more than the table says, but not without end: a turn pauses at US$3, the safety stop the design starts from.

## 9. Found while planning

1. **The change from Norton to Defender is needed sooner than the design says.** DR-020 asks for it before the first *real matter*. But NM refuses any connection that something else has opened (DR-019), and Norton
   opens the one to the AI provider (measured on 16 December 2026). So NM would refuse **its very first real call,** at S5, even on an invented matter. That is the rule working as it should.
2. **This computer's disk is short of room.** It had 30 GB free of 510 (measured on 16 December 2026). NM's copy of the library, with its model, takes about 16 GB (02 section 9; reuse.md, section 6), which would leave about 14. NM
   raises an alarm below 10. Room has to be made before S17.
3. **In the library's folder, about 8 GB belongs to neither of the stores NM reads:** `caselaws_v2.index`, `chunks.db` and `caselaws_bm25s`, beside `judgments_v4` and `acts_v5` (sizes read on 16 December 2026). What still needs them was
   not assessed. Nothing there may be touched without your word, so this is only for you to know.
4. **LibreOffice was not found on this computer** (looked for in the usual program folders), so it is installed at S6. The malware checker the earlier engine used is still here; whether that copy can serve is looked at in the same slice.
5. **No accepted document says which programming language NM is written in,** or what its screens are made with. It is an architecture decision, so it is asked here (BQ-5).
6. **The pilot's two start-up tasks on this computer, its server and its tunnel, are switched off** (seen on 16 December 2026). Nothing of the old NM runs, so nothing has to be stopped before S24.

## 10. Questions for the owner

BQ stands for *build question*. Each has a recommendation. Nothing below is settled until you answer.

**BQ-1. Which comes first: the heart, or the doors?**
- *(a) Recommended:* the order above. The heart comes before sign-up, the console and the website. *Why:* it is the one thing nobody can promise will work, and it is cheap to change while nothing rests on it. *The
  cost:* for five phases only you can use NM.
- *(b)* Sign-up, the allowance and the website first, then the heart. There is something to show people sooner, but it all rests on advice nobody has seen yet.

**BQ-2. What does your go-ahead cover?**
- *(a) Recommended:* one phase. Within it, each finished slice is reported to you, you can stop or change it at any time, and the next one begins. At the gate, everything waits for you. A paid run is still asked for
  each time.
- *(b)* One slice. Everything waits for your word 33 times. You have the closest hold on the work, and it will take longer.

**BQ-3. What may the first paid phase cost?**
- *(a) Recommended:* at most US$8 for Phase 2, which is the dearer end of the estimate in section 8. At each gate you set the next phase's limit from what was measured. A run that would pass the limit is not started. If scans and the reviewer's trials, which the estimate leaves out, use it up early, I come back to you before anything more is spent.
- *(b)* Another figure of yours.

**BQ-4. Which matters is NM measured on, and who writes the answer keys?** A key written by whoever built NM would miss what NM misses.
- *(a) Recommended:* three invented matters in Phase 2, then three real ones of yours in Phase 4. I draft each matter and its key, going through the papers page by page. You, or an advocate you trust, correct the key **before** NM
  sees the matter.
- *(b)* Real matters from the start. They are the better test, but then the whole of Phase 4 has to come before the heart can be measured.

**BQ-5. What is NM written with?**
- *(a) Recommended:* Python for both programs, with FastAPI, a widely used tool for web servers. The screens are plain web pages with a little script, and no larger toolkit. *Why:* every piece you agreed to take from the archive is in Python,
  and so are the library's search tools; the accepted mock-ups are already plain pages; and one language is the least for a very small team to look after. Every outside package is fixed to one exact version, with a note saying why NM needs it.
- *(b)* The same programs, with the screens in a larger toolkit such as React. It makes complicated screens easier to build, and brings a second language and several hundred more packages to keep safe.

Your answer goes into 02 through a decision record.

**BQ-6. How does NM open?**
- *(a) Recommended:* to a few advocates you invite, for about a month, with new accounts a day set low. It then opens to all. *Why:* their first mistakes and NM's are found while they are few, and one month's bill is seen before there are many.
- *(b)* To everyone at once, at the 20 new accounts a day the design starts from.
