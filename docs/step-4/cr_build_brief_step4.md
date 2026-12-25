# Brief for the other account: build step 4, finding the law and reading the papers

Written by Claude on 25 December 2026 for the owner. It is for a new session of the other account, started when step 3 is finished. One brief, one session.

---

You are building one whole step of Nyaymalaw (NM), an AI colleague for Indian advocates: how NM finds the law and weighs it, how the independent reading checks that, and
how NM keeps track of the advocate's own papers. The owner has agreed what it must do. Another Claude, on the owner's laptop, will review your work, try it with NM's real
library and later with the real AI, and join it to the rest. Work alone, without helpers.

## The code, and how to begin

- Repository, public: https://github.com/Harul8/Nyaymalaw. Your branch is `piece/step-4`. It is your own scratch copy: work there and push only there.
- It already holds steps 1 and 2, step 3 as it stood on the afternoon of 25 December, and three finished pieces: names and citations (CR-21), why NM does not take a file
  (a part of CR-31), and a draft's Word file (CR-38).
- **Bring in the finished step 3 first.** `git fetch origin`, `git checkout piece/step-4`, `git merge origin/piece/step-3`. If `docs/step-3/report.md` there does not say
  that step 3 is finished, stop and tell the owner. Then `git tag step-4-start`. The tag stays on your machine.
- Run the tests before you write anything, and note what fails. That list is your starting point.
- Read `CLAUDE.md` first. Its limits, its order of work and its section "Model or NM" hold for you. Where it names papers that are not in the repository, go by the texts
  below.
- `docs/01_requirements.md` there is older than what the owner has agreed since. Of the requirements that this step touches, only FR-25 and FR-105 read differently today.
  Their present words are below. What steps 2 and 3 change is in `docs/step-3/cr_build_brief_step3.md`.

## What the earlier steps already do

- On full work NM shows what it has understood, asks while it works, and hands over one issue at a time. Each part is read independently and then shown. All of it is read
  once more at the end.
- The lead keeps an account of each issue from message to message (card H92, `nm/matter_store/issues.py`). It is no evidence, and the advocate does not see it.
- What states no law, works out no last day and gives no advice is shown first and read afterwards (card H93). NM keeps track of what it asked, and what became of it.
- An Act or a judgment opens by its name, a short name or a citation, and says so where something does not fit (`nm/authority_sources/names.py` and the files beside it).

"The lead" is the AI that does the work, "the reader" the AI that reads it independently, "the page of results" what one search of the library brings back, and "code"
NM's own program.

## What was agreed

### The two requirements as they stand today

**FR-25.** Before any reply or draft is shown, its citations, quotations, names, figures and dates are checked. An independent reading (FR-105) is also required for NM's statement of the issues and any change to it, full advice, every brief (FR-93), every draft, every examination of a draft (FR-90), every hearing note (FR-88), any reply that works out a time limit or concludes that a step is in time, premature or too late, and any other reply, however short, that advises a step the client could not easily undo, such as signing, settling, conceding, giving up a claim, withdrawing a proceeding or transferring property (DR-003, widened by DR-035; version 1.16 reverses DR-004 in part). NM corrects faults or withholds the affected point and what depends on it, with a plain explanation. A supported difference of judgment is dealt with under FR-105. A material change after checking requires fresh checks on the changed parts and what depends on them. If a required check fails or is unfinished, NM withholds the affected work from display, reuse and download. The independent reading is the exception (DR-047): a reply is read at most three times, the first reading and two after corrections, and Continue does not renew them. After the third, NM shows the reply with the reader's open objections beside the points they concern, a fault to put right in red and a point to add in amber. A draft with a red objection is marked as not for sending, and is not offered for download or copying until the advocate acknowledges its red points. Faults found by NM's own checks of citations, quotations, names, figures and dates are still corrected or withheld. Entries NM puts on the board before the independent reading are shown marked as not yet reviewed, and those from a reply shown with red objections as unverified. If the check covers the whole reply, the whole reply waits. Only checked work that stands on its own may be shown separately. A check that is finished and finds that law or a paper the work needs is missing has not failed: the work is shown, with the gap stated (FR-14, FR-107). NM flags known urgency and says what is waiting, why and how to continue where possible (FR-67, FR-86).

**FR-105.** The independent reading under FR-25 tests the decisive points against the original papers, messages and law. It examines relevant material beyond the passages chosen for the answer, opening the papers and searching the held law itself, and looks for omissions, contrary evidence, contrary authority and exceptions. For a time limit it checks the source, the event that starts time, the conditions, what the law leaves out of the count or excuses, and the calculation. A point its sources do not support cannot be kept; one the reader still faults after the third reading is shown with its objection in red, not as settled (DR-047). Where the difference is one of judgment between supported views, NM may keep its view, explaining why and showing the concern beside the point, or with the reply for an omission. If the reading cannot be completed, FR-25 applies (DR-003; DR-011, as changed by version 1.17 and DR-034).

### The owner's rule for NM's code, 25 December 2026

It is newer than everything else here, and stands above it.

**Code compares words, looks things up, counts and calculates. It never tries to understand a sentence.**

- No list of words, and no pattern that looks in running text for a date, an amount, a section, a court, a judge, a heading, or a way of saying "overruled". No rule for
  one more wording, ever.
- Where something has to be understood, the AI says it, in a field of its own, and copies the line that it rests on, word for word. Code then looks for one thing: whether
  that line is really in the source that was named.
- What the library or a file keeps in a field of its own is no reading of a sentence: a judgment's court and year, whom it cites, a PDF's pages, the headings that Word
  itself marks. Use that freely.
- The check of those lines, the calculator and the last days are being built on the laptop. Do not build a second one, and stay out of `nm/checks/`. Some of the code that
  is there today reads sentences. The laptop takes it out, and you add none.

### The ten requests of this step, word for word

The records and earlier notes that they name are not in the repository.

#### CR-26 · The search has a test of its own, and research is judged on four figures together

| | |
|---|---|
| Change | Section 6, "Before release (Q-13)", gains: "The search of the library has a test of its own: a kept set of questions whose right law is known. It is run each time the search or the library changes. Two figures are watched: how often the right law is in view on the first page, and how often it is not found at all. A change to how NM researches is judged on four figures together: the right law found, the law that matters and was missed, the cost and the time. One that saves cost or time and misses more law that matters is not kept. Questions modelled on advocates' own work join the set, with nothing in them from any matter." |
| What it changes above | Section 6 only. It already has the affected cases run again before a change to retrieval or to the library is released. This adds what is counted for the search itself |
| Why | The owner wants the best matches at the top, nothing that matters missed, and a lower cost, all together. On 482 questions whose right judgment is known, it is on today's page for 299. With the agreed changes it would be in view for 386. The test has also stopped one idea that sounded right: putting the court's reasoning first took the first page from 354 down to 319 |
| Risk | A search can be fitted to its own questions, so some are kept aside and never used to choose a change. Most of today's questions were made from headnotes and citations. Only 2 of the first 482 are answered by a High Court judgment, so 188 more that are were added. Many points also have more than one right judgment, so only the comparison counts and not the share itself |
| Test | Make the search worse on purpose: the test shows it. Then take the agreed changes one at a time, each against the one before. Each stays only if it earns its place |
| Journeys | UJ1, UJ2 |
| For the architecture | The agreed ways to a better page. Cross-references are a third way to the law, beside meaning and words (4.1). Each judgment has one place, with more behind it, and what a reader already has is named by its label only (4.2). Five places come in full, five in a few lines and twenty in one line each (4.10, 4.19). The page has a part for each court: to start with, twenty places for the Supreme Court and ten for the High Court, and the test settles that split (4.20). What two of the three ways found stands first (4.18). What all this saves goes first to the law against the client, and to reading in full what the answer rests on (4.12) |
| Claude's additions | That some questions are kept aside, and that none holds anything from a matter |
| From | Agreed points 4.7 and 4.12, and 4.1, 4.2, 4.10, 4.18, 4.19 and 4.20 for the architecture |

#### CR-27 · NM always searches the Supreme Court, and beside it the forum's own High Court

| | |
|---|---|
| Change | New **FR-123**, a Must: "Whenever NM searches judgments for a question of law, it searches those of the Supreme Court and, at the same time, those of the forum's own High Court (FR-40). These include the judgments of the High Court that served that State before, such as the one that Telangana and Andhra Pradesh shared until 2019. What it finds of one court never keeps what it finds of the other out of view. Where the State is not known yet, NM searches the Supreme Court's judgments at once, and asks for the State where it is unclear and would change the advice (FR-40). Where more than one State is possible, it searches for each. It turns to another State's High Court only for a reason: the courts that bind the forum are silent or divided on a point that matters, the other side relies on that court, or the advocate asks. It says that such a judgment only persuades (FR-42), and which courts it has searched (FR-14)." |
| What it changes above | Nothing is taken away. FR-40 has NM identify the forum and its State, and FR-42 has it say which judgments bind. Neither says where NM looks. FR-122, which is new in CR-20, lists the judgments of the forum's own High Court among what an answer needs. This adds that both courts are searched each time, and when another High Court is |
| Why | It is the owner's own idea. The Supreme Court binds every court, and a State's High Court binds the courts below it. On one page for all courts, the Supreme Court takes about 19 of 25 places even where the High Court has the answer. With a part for each, the right High Court judgment is in the first five places for 57 questions in 100, against 41, and the Supreme Court's are found about as often as before. NM does not do this by itself. On 23 December it searched judgments in 20 replies, and in 10 of them it looked at the Supreme Court only. Its reader looked at both courts in 34 replies of 35, mostly in two searches. More States can also be added later without a matter having more to search |
| Risk | NM could take the wrong State, or miss a judgment of another High Court that would have helped. In the High Court judgments held since 2000, 1 in 4 of the High Court reports they name is another State's. Whether NM's model chooses well is not yet tested. No ruling was found on whether judgments given before 2019 bind both new High Courts. Both still cite them, and a Full Bench held in 1954 that the new Andhra High Court was bound by the earlier decisions of the Madras High Court, which Claude read in a commentary only |
| Test | Take one question to a matter in Telangana and to one in Andhra Pradesh, where their High Courts have answered it differently since 2019. Each gets its own court's answer, and the Supreme Court's where there is one. Take a matter that does not say its State: NM searches the Supreme Court, and asks only if the State would change the advice. Then, in a test library that holds a judgment of a third High Court on a point where the others are silent, NM finds it and says that it only persuades. Each time NM says which courts it has searched |
| Journeys | UJ1, UJ2 |
| For the architecture | The owner's words are a store for each court: one for the Supreme Court, one for the High Court that Telangana and Andhra Pradesh shared, and one for each of them since 2019. One search asks both courts, and each has its own part of the page (CR-26). Cross-references run from one store to another, so that a Supreme Court judgment can lead to a High Court one, and back. The live search can already be limited to one court |
| Claude's additions | That NM searches for each State where more than one is possible, and that it says which courts it has searched |
| From | Agreed point 4.20 |

#### CR-22 · Each judgment is weighed by its standing, and a later court speaks in its own words

| | |
|---|---|
| Change | **FR-13** gains, at its end: "It gives what a later court said in that court's own words. Where it finds no later treatment, it says that it found none, and never that the judgment is still good law." **FR-42** gains, at its end: "In weighing a judgment NM takes account of the court, the number of judges, the date, how many held judgments cite it, and the latest of them. None of these decides by itself, and NM passes over no judgment because it is cited less." |
| What it changes above | FR-13 and FR-42. The search for later treatment is already a Must in FR-13. Live NM does not make it: going by its code, it looks up no later treatment, and says so. FR-44 already has NM give the court, the date and the citations |
| Why | How far a judgment can be relied on depends on the court, on how many judges gave it and on what later courts made of it. The marks kept from the archived engine cover 316 judgments. They miss S.R. Batra v Taruna Batra (2006), which a later judgment says "does not lay down the correct law" (Satish Chander Ahuja, 2020, paragraph 64). The library links the two, so a list of the later judgments that cite one would have shown it |
| Risk | A judgment that many cite can be wrong for this matter, and a new one has not been cited yet. So NM weighs, and no figure sorts for it. The library has the judges for most judgments, not for all. Where they are missing, NM says so |
| Test | Ask on four points. On the first, a held judgment has overruled the one that is cited most. On the second, a later bench has referred the question to a larger one. On the third, later judgments only follow it. On the fourth, no held judgment cites it. In the first two NM gives the later court's own words and what follows from them. In the last it says that it found nothing later, and does not call the judgment good law |
| Journeys | UJ1, UJ2 |
| For the architecture | Each judgment comes to NM with these facts beside it, and is never hidden or moved down because of them. The accepted design already asks for a search for later treatment of each judgment relied on (P10, line 31) |
| From | Agreed point 4.4 |

#### CR-23 · A judgment NM relies on has been read for its facts, its question and its decision

| | |
|---|---|
| Change | **FR-43** gains, at its end: "NM relies on a judgment only when it has read enough of it to see the facts, the question and what was decided." **FR-117**, which is new in CR-12, gains after "Every point in it gives the message, the paper, the law or the other point it rests on.": "For law it keeps the exact words that the answer rests on, with their place, and a line on what each judgment decides. That line is NM's own reading, and never stands in for the judgment's words." |
| What it changes above | FR-43 and FR-117. FR-11 already has the passage support the point in its context |
| Why | On 23 December 10 of the reader's 45 objections to NM's own work were about law that NM already had, and had misread, misapplied or left out. Once the deciding judgment stood on NM's own page of results, with a passage that did not show what it decides, and was passed over |
| Risk | Reading more of each judgment takes time and money, about a tenth of a cent for a whole one of average length. So it is for what the answer rests on, and not for everything found. The line on what a judgment decides could come to be used in place of the judgment. The test looks for this |
| Test | Take a judgment whose nearest paragraph sets out an argument that the court goes on to reject. NM states what the court decided. Then plant a wrong line on what a judgment decides in NM's account of the issue. The next reply follows the judgment's own words, and the line is put right |
| Journeys | UJ1, UJ2, UJ12 |
| For the architecture | NM reads in steps, and chooses itself what to open: the page of results, the paragraph with those around it, then enough of the judgment (4.6). Once an issue is researched, later steps carry the exact words, the law against them and what is still missing, and one line for everything else, which can be opened again. That is kept only if nothing more is missed than today (4.11) |
| From | Agreed points 4.6 and 4.11 |

#### CR-20 · NM works out what it must find, and looks from both sides

| | |
|---|---|
| Change | New **FR-122**, a Must: "On each issue it researches, NM works out what the answer needs, and looks for all of it before it says that its research is done: the provision with its exceptions and definitions (FR-79), the law in force on the date that matters (FR-41), any time limit and how courts count it (FR-17), the leading judgment and the latest, the strongest law against the client, and the judgments of the forum's own High Court (FR-42). It may decide that something on this list is not needed. For a point that matters, it works out the rule that would decide it. It looks for that rule as a court would state it, for the opposite rule, and for the plain question. It stops when new words and new routes bring nothing that matters, and no fixed number of searches ends its research. The advocate sees what it looked for and did not find (FR-14)." |
| What it changes above | Nothing. FR-14 says how NM tells what it found and what it did not, FR-79 has it look for law against its own view, and FR-102 has it check for what was left out. None of them says when research is complete. The bound against runaway (Q-7) stays. Where that ends the work early, NM says that its research was not finished (FR-14) |
| Why | The owner asked that the best matches come first and that no law that matters is missed. In five replies of 23 December on an invented cheque matter, NM's first version put the last day one day late. It had not looked in the judgments for how those days are counted. And how NM asks matters. With 31 questions whose right judgment is known, that judgment was among the first three for 12 when asked in a few plain words, and for 25 when Claude stated the rule as a court would |
| Risk | If NM looks only for the rule it expects, it finds what agrees with it. So the opposite rule and the plain question go with it. The list could turn into form-filling, so NM may leave out what is not needed. NM's own model may state the rule less well than Claude did, which is not yet tested |
| Test | Use matters whose governing law was written down beforehand. In one a proviso defeats the rule. In one a later judgment changes the leading one. In one the only judgment on the point is against the client. In one the library holds nothing. NM finds the law in the first three, and in the last says what it looked for and did not find. Count the law that matters and was missed. Then have NM's own model state the rule for the 31 questions, and count how often the right judgment is among the first three |
| Journeys | UJ1, UJ2, UJ11 |
| For the architecture | The list is a reminder that NM keeps in its own words, and not a form (4.5). NM asks for everything an issue needs in one go, and then opens what the answers call for (4.9). Its instructions say only "plain words" today, and the owner approves the new ones word for word (4.17) |
| From | Agreed points 4.5, 4.9 and 4.17, and 4.12 for no fixed number of searches |

#### CR-24 · The independent reader checks the research, and does not do it again

| | |
|---|---|
| Change | **FR-105**: "It examines relevant material beyond the passages chosen for the answer, opening the papers and searching the held law itself, and looks for omissions, contrary evidence, contrary authority and exceptions." becomes "Before it sees the answer or the research behind it, it works out from the messages and the papers what the answer needs, the strongest point against the client and any last day included. It looks in the held law itself for each of these, and reads what the research had not brought. It does not do the rest of the research again. It checks each passage of law that the answer relies on, in its source and in its place: that it says this, that it is the court's own view, and that it fits these facts. It sees what NM looked for, what came up and was not used, and what was not found, and can open more of any of it. It opens the papers itself, and looks for omissions, contrary evidence, contrary authority and exceptions. It does not start from NM's own account of what a judgment decides." |
| What it changes above | FR-105 only, so the decision record that applies this also names DR-003, DR-011 and DR-034, on which FR-105 rests. The reading stays independent: the reader thinks first, goes to the originals, and still looks in the held law itself for what it has worked out |
| Why | It is the owner's own idea: the reader should not do the research again, unless something important was not looked for. On 23 December it looked something up 1,588 times, where NM had done so 300 times. That took 63 minutes against 11, and 88 cents against 20. Of its 45 objections to NM's own work, 34 needed no search. The other 11 did, and are among the gravest, so it still looks for what is missing |
| Risk | A judgment that was never found leaves no trace in what was found, and a reader who sees only NM's choice sees the case as NM does. So it works out what is needed before it sees the research, and asks the library for all of that. A rule that something on the same subject is enough was tried on its 638 past searches. It would have stopped up to 6 of the 11 that found such law |
| Test | On invented matters, leave the deciding judgment out of NM's research on purpose: the reader finds it. Rest a point on a passage that is only one side's argument, and another on a judgment whose facts do not fit: the reader objects to both. Put the same matters through today's way and this one, and compare the faults found, the time and the cost. The change stays only if nothing more that matters is missed |
| Journeys | UJ1, UJ5, UJ6, UJ12, UJ13, UJ15 |
| For the architecture | The reader's whole list goes to the library in one go. What NM already has comes back as a label, and only what is new is shown (4.16). A later reading keeps what an earlier one opened, and what the reader finds goes to NM with the objection, word for word (4.15). One point of the accepted architecture changes: the reader no longer starts with the reply in view (3I, line 213) |
| From | Agreed points 4.13, 4.14, 4.15 and 4.16 |

#### CR-28 · The list of papers says what each one is

| | |
|---|---|
| Change | **FR-06** gains, after the sentence on its list: "The list goes by paper and not by file, because one file often holds several. It says what each paper is, from whom and to whom, its date, its pages, the name of its file and the message it came with. New papers are marked, and one sent again stands there once. The advocate can correct the list. NM finds its way by it, and rests no point on it (FR-103)." The glossary's "Paper" now begins "A file the advocate sends into a matter: a document, a photograph of a page, or a recording such as a voice note". That becomes "A document, a photograph of a page, or a recording such as a voice note, that the advocate sends into a matter. One file can hold several" |
| What it changes above | Nothing is taken away. FR-06 already asks for a list of every paper, with what NM read of it, what it could not read and why, and what appears to be missing. It does not say how a paper is named there |
| Why | Going by its code, live NM gives its models each page under a label only, such as "D9.2". Nothing tells them what the paper is, its date, or that it is new. The advocate sees a button for each page, without names. The same file, sent again with a later message, counts as a second paper. The archived engine gave each page the paper's name and the message it came with. The Supreme Court's Registry gives counsel each paper book with a list of its papers and their pages (what this rests on) |
| Risk | A wrong name or date in the list could mislead NM and the advocate. That is why it can be corrected, and why every point cites the page itself (FR-07). In a long scan it can be hard to tell where one paper ends and the next begins. Whether a list helps the model is not yet tested |
| Test | Send one PDF that holds six papers of an invented matter, not in order of date, and with it a photograph of a receipt. With the next message send the same PDF again and one new letter. The list shows eight papers. Each has its name, its date, from whom and to whom, its pages, its file and its message, and only the letter is marked as new. A page that cannot be read, and an annexure that is mentioned and is not there, are shown too. Correct a date in the list: it changes there, and a reply still cites the page or the advocate's message for that date |
| Journeys | UJ1, UJ2, UJ12, UJ13 |
| For the architecture | The list stands in front of the papers. These stay whole in front of the orchestrator and of the reviewer, as today, up to a size that a test settles (CR-31), and no search decides what NM reads (4.22). That NM reads every paper is already in FR-06. The file's name has to be kept, which live NM does not do. It can name a client, so it is kept as safely as the paper itself, and never stands in a diagnostic record (Q-2) |
| Claude's additions | The new wording of the glossary, because a paper was defined there as a file, and the care for the file's name |
| From | Agreed point 4.23, and 4.22 for the architecture |

#### CR-30 · A citation can be found in court

| | |
|---|---|
| Change | **FR-07** gains: "A page is cited by the paper's name and the page of its file, with the number printed on it where that differs, and the annexure mark if there is one. Where a file has no fixed pages, such as a Word file, NM cites the heading or the paragraph, and never gives a page number of its own making." The glossary's "Paper" ends "A place in a paper is its page, or, in a recording, the time at which the words are spoken", and gains ", or, where its file has no fixed pages, the heading or the paragraph" |
| What it changes above | FR-07 has every fact cite its page, and does not say how a page is named. It was written before the owner let in Word and plain text files (DR-046), which have no fixed pages |
| Why | An advocate has to find the page in court. In January 2024 the Supreme Court's Registry asked counsel to cite only the PDF's page numbers in the paper books that it shares, on trial in the Chief Justice's court. In its own example, page 68 of the PDF has the number 8 printed on it. Going by its code, live NM says "the advocate's paper 3, page 12", without the paper's name. It cuts a Word file by the length of its text and calls each cut a page, and in a try six pages came out as three (issue 71) |
| Risk | Another court may want its own running page numbers. NM gives both numbers where they differ, so the advocate can use either. A printed number can be misread on a poor scan, and then the page of the file still holds |
| Test | Send a PDF whose tenth page has the number 3 printed on it and is marked Annexure P-2, and ask for a fact that stands there. NM names the paper, gives page 10 of the PDF, and adds the printed number and the annexure mark. Then ask for a fact from a Word file of six pages: NM gives the heading or the paragraph, and no page number. Each citation opens at its place |
| Journeys | UJ1, UJ12, UJ16 |
| For the architecture | In live NM a citation already opens with the words that the reply quotes marked. That stays |
| Claude's additions | That the annexure mark is given whenever there is one. The agreed point has it only where the numbers differ |
| From | Agreed point 4.26 |

#### CR-29 · Every paper is accounted for

| | |
|---|---|
| Change | New **FR-124**, a Must: "On full work (FR-112), NM accounts for every paper: what it gives for the client and against them, in its exact words with the page (FR-07), and where it does not fit another paper or what the client says (FR-08, FR-80). Before NM says that the work is done, it looks once more for what the papers hold that it has not used (FR-102). The advocate can see which papers NM took nothing from." |
| What it changes above | Nothing is taken away. FR-102 has NM look for omissions, and account for every item where a task calls for it. FR-80 has it say where papers contradict each other. This asks for both on every paper, and lets the advocate see it |
| Why | In the last full run NM had three papers of a page each. The first version of its advice still missed what the deposit meant, and did not say that three rents looked late. The pages had been in front of it all the time. In the older archived engine 37 of 275 points came from a second question, which asked what its own list had left out. In a study of American case files, too, what went wrong was mostly something left out |
| Risk | It could turn into form-filling, with a line for every paper only because one is asked for. So NM may say that a paper gives nothing, and it keeps the account in its own words. Looking once more costs time and money. It stays only if it finds points that matter |
| Test | Give NM the invented file of CR-31, whose points are known, and ask for full advice. Count the points that it takes up with the right page, those that it misses and those that it makes up, with the second look and without it. Then add a paper that has nothing to do with the matter: the advocate sees that NM took nothing from it. In another run, put one fact against the client into a paper that otherwise helps them: NM raises it |
| Journeys | UJ1, UJ12, UJ13, UJ16 |
| For the architecture | What a paper gives goes into the account of each issue (CR-12), so that nothing is written twice. How NM asks itself what it has left out is for its instructions, and the exact words come to the owner first |
| From | Agreed point 4.24 |

#### CR-31 · NM takes a whole case file, or says why it cannot

| | |
|---|---|
| Change | **FR-02** becomes: "NM reads PDFs, those with text and scanned ones, Word and plain text files, photographs of pages, voice notes and other recordings, and what is said in a video (DR-046). It can cite each by its place (FR-07). The advocate is shown the most that NM takes in one file and in one message, and that is no more than the checks before release show it can read in full. If NM cannot take a file, it says why, and what the advocate can do." Section 6, "Before release (Q-13)", gains: "The reading of papers has a test of its own: an invented file of some hundreds of pages, whose points and their pages are known beforehand. It is run when the way that NM reads papers changes, or the model that reads them. What counts is the points found, the points missed, the points made up, the cost and the time." |
| What it changes above | FR-02 names only PDFs, photographs and voice notes. The owner added Word, plain text and video on 22 December 2026 (DR-046), and FR-02 was not brought up to date. The limits of DR-046 go up: 10 MB a file and 25 MB a message, which were the owner's, and 100 pages a PDF, which was Claude's. FR-06 stands: NM reads every paper, and asks what to read first only where the cost would pass the bound (Q-7). So does the case in section 6 that puts a signed amendment near the beginning, middle and end of a long file |
| Why | Live NM refuses a PDF of more than 100 pages, and tells the advocate that its "visible pages could not be confirmed", not that it is too long (issue 71). One case's files in the Registry's own example came to 62.8 MB. No matter in Claude's tests had more than three pages of papers, so whether NM overlooks something in a long file is not known. Going by its code, live NM would also refuse to read a draft against more than about 450 typed pages, because it sets money aside as if every byte were a token |
| Risk | Models lose some accuracy as a file grows: in one study of American case files, three strong ones lost 4 to 11 points. So the test comes first, and the limits go up only as far as it allows. A long file also costs more. For 300 pages that is about 15 cents in a full run, which is worked out and not run |
| Test | Send a PDF that is one page over the limit: NM says that it is too long, by how much, and that it can be sent in parts. Send a kind of file that NM does not take: NM names the kinds that it does. Then send the invented file at the full size, once typed and once scanned: NM reads every page, and the new test in section 6 passes |
| Journeys | UJ1, UJ8, UJ12, UJ13 |
| Still to settle | The sizes. They wait for the test, which costs money, and so for the owner's yes when the build session starts (4.28). The invented file is made: 313 pages in 23 papers, with 33 points planted in it |
| For the architecture | A file too large to hold in view is read in parts, and still in full. Each long paper gets a reader of its own, side by side with the others, with the list (CR-28), the messages and the issues. The readers hand back exact words with their pages. The orchestrator can open any page, send a reader back with a new question, and look for a word, a date or a meaning across the whole file (4.25). A search is the way back to a page. In a try on the invented file, searching left out at least 8 of 29 pages that were asked for, even with the best thirty taken each time. Scanned pages are read several at a time, and what NM sets aside before a call counts the papers as they are (4.27) |
| Claude's additions | That the advocate is shown the limits, and that the test is run again whenever the reading changes. The agreed point has it once, to settle the sizes |
| From | Agreed points 4.25, 4.27 and 4.28 |

### Said when these were agreed

- The two measures count equally: the best matches come first, and no law that matters is missed.
- There is no limit on the number of look-ups. What is saved goes first to the law against the client, and to reading in full what the answer rests on.
- The list of what an answer needs is a reminder in NM's own words, not a form.
- That an Act was read does not yet mean that the courts' reading of it was looked for.
- NM reads every page of the advocate's papers, and no search decides what it reads. The library is too large for that. A case file is not.

## This piece, in this order

*The law*

1. **CR-26**, the search's own test. It comes first, because it measures what follows.
2. **CR-27**, and with it the new page of results that CR-26 describes.
3. **CR-22**, what a later court said.
4. **CR-23**, a judgment has been read.
5. **CR-20**, what the answer needs, and both sides.
6. **CR-24**, the reader checks the research.

*The papers*

7. **CR-28**, the list of the papers.
8. **CR-30**, how a page is cited.
9. **CR-29**, every paper accounted for.
10. **CR-31**, but only this: scanned pages are read several at a time.

One request, one or more commits. After each of them NM works and its tests pass, so that the first ones can be used if you have to stop. This is a lot for one session. A
few requests done well are worth more than ten begun: stop after a finished one, push, and say in the report where you stopped.

**Not in this piece:**

- CR-21, which is done. CR-25 and everything about what the library holds.
- Carrying settled research in short from one round to the next, which CR-23 mentions. It has to be measured with the real AI first.
- Reading a long file in parts, higher limits, and what NM sets aside before a paid call. The limits wait for a paid test, and the last protects the owner's money.
- A faster reader by another model or less thinking. The web. The course, advice and drafts, which are step 5.

## What the real library is like

You do not have it. This was counted on the laptop on 25 December 2026, so that what you build fits it.

| | |
|---|---|
| Judgments | 34,037, cut into 990,668 passages: 29,748 of the Supreme Court, from 1950 to 2026, and 4,289 of the High Court that Telangana and Andhra Pradesh shared. None of a High Court after 2018 |
| Their court | `source_file` in `judgments.json` has the folder "Supreme Court" or "Telangana HC". `court_as_filed` says "Supreme Court of India", "High Court of Andhra Pradesh" or "Andhra HC (Pre-Telangana)". Do not use the field `court`: it was changed when the store was made |
| Their length | The middle one has 20 passages, nine in ten have fewer than 53, the longest has 996 |
| `cited_cases` | In 11 passages of 100: `[{"citation": "(1999) 3 SCC 210", "case_ids": ["…"]}]`. Of 6,330 such citations 3,688 lead to one held judgment, 59 to two and 2,583 to none. Every id in it is held |
| `sections_cited` | In 18 of 100: `[{"act_as_written": "NI Act", "keys": ["negotiable instruments act 1881"], "named": [], "reference": "section 138", "state": "held", "through": null}]`. The state can also be "unresolved", "not_held" or "ambiguous". Where it is "held", a key is the Act's title in small letters without "The" and without commas, and for 2,050 of 2,116 looked at the provision is there under that number |
| `paragraph_type` | Says whether a passage is argument, reasoning or order. Tried on 72 passages, it was wrong for 29. **Never sort, hide or leave out anything by it** |
| No field | The judges, and the full date. Both stand in the opening's own words, nearly always in its first passage, which is about 900 characters long |
| Acts | 1,621, in 351,184 passages. A provision is held as "138", "12A", "Article_54", "Order_XXXIX_Rule_1" or "Schedule_1". The Constitution's articles are plain numbers |
| Who cites whom | Made from `cited_cases` in 6 seconds for the whole store: 125,617 places. 15,631 judgments are cited by at least one other. The middle one of these by 3, nine in ten by fewer than 13, one by 274 |

The small invented library in the tests (`tests/authority_sources/small_library.py` and `named_library.py`) has none of these cross-references. Give it some, in the same
form, with judgments of both new High Courts since 2019 and of a third High Court. NM opens the real library for reading only, and refuses files that have changed. So
whatever you make from it, such as who cites whom, is made in memory when it opens, and nothing is written beside it.

## Where it is today, and where it is easy to go wrong

**CR-26, the test of the search.** There is none in NM. The laptop has 670 questions with their right law, and runs your tool on them.

- *The tool* stands in `tools/`. It puts a file of questions through NM's own search, the same code that answers the lead. It uses no AI and writes nothing to the
  library. In your tests it runs on the small library, on the laptop on the real one.
- *The questions,* one on a line: `{"id": "…", "set": "by hand", "asked": "…", "states": ["Telangana"], "right": [{"judgment": "case id"}, {"act": "act id", "provision":
  "138"}], "hide": "case id", "kept_aside": false}`. `hide` names the judgment that the question was made from. No search may show it. `states`, `hide` and `kept_aside`
  can be missing.
- *What it prints,* for each set: how often the right law stands in the first 1, 3, 5 and 10 places, how often it is on the page at all, how often it was not found, the
  time of a search, and how many characters it gives the AI to read. Questions that are kept aside are counted by themselves, and only when they are asked for, so that
  nobody chooses by them.
- *One change at a time.* Each change to the page of results below can be switched on and off by itself, and one setting gives today's results exactly. The switches stand
  in one place, for the test. No advocate and no AI sees them. The laptop takes out what does not earn its place.

**CR-27, and the page of results.** Today a search gives ten Acts' provisions and ten judgments, one from each of two lists in turn (`_both_ways`,
`nm/authority_sources/library.py`), at most 2,000 characters each. `court` is "Supreme Court", "High Court" or both, and `forum` is free words that change nothing but a
note.

- *Which courts.* The lead says the State, or the States, from a fixed list in a field of the search. Code does not read it out of `forum`. Which High Courts serve a
  State, and from when to when, stands in one small table that people can check: Telangana and Andhra Pradesh had one in common until 31 December 2018, and each its own
  from 1 January 2019. Mind the name: "High Court of Andhra Pradesh" is both the old common court and today's court of Andhra Pradesh, so the year decides which one it
  is.
- *More courts will come.* Nothing may rest on there being two. A store for a new court is added without a change to the search.
- *Another State's High Court* is searched only when the lead names it, with its reason. What comes from there says that it only persuades. Where the State is not known,
  the Supreme Court is searched at once.
- *What is said with the results* today, that national results alone establish nothing for the forum, gives way to what code knows for certain: which courts were
  searched, up to which year each is held, and which were not. That also belongs in what the advocate can see (FR-14), as the days left are since step 3: added by code,
  and not left to the lead.
- *How a judgment gets its place.* For each court three lists, with each judgment once in each: by meaning and by words, from the first 100 passages of either, and by
  cross-reference. For the last, the passage at rank r of either list gives each held judgment that it cites 1/(60 + r), itself left out, and the sums are put in order. A
  judgment that a passage of one court cites goes to the list of its own court. The three are taken in turn. Then, among the first ten places, those that two of the lists
  have in their own first ten come first, and the rest keep their order. Never add the lists' scores together: that was tried, and is worse.
- *How much of each is shown.* To start with, 20 places for the Supreme Court and 10 for the forum's High Courts together. Over both, five come in full, as today, five in
  a few lines of the court's own words around the match, and the rest in one line each: name, court, year and the words that matched. How these are shared between the
  courts is a setting. A place that only a cross-reference brought up shows the paragraph of that judgment that is nearest to the question.
- *The Acts* keep today's order. Beside it stand the first five provisions that the judgments found for the same question cite.
- *Turning the page* brings the next places of the same search, without searching again.
- *What this reader already has in front of it* comes as a label, with name, court and year, and gives its place to something new. That is a matter of what this lead, or
  this reading, has been given in full in the work it is doing now. It is not a matter of what the matter has labels for: a later reading starts empty, and so does work
  that is taken up again without its earlier rounds.
- What the laptop measured, so that you know what to expect: today's page has the right judgment for 299 of 482 questions. The new one has it in the first ten for 354 and
  in view for 386, and in first place for 154 where the plain turns give 110. With a part for each court the right High Court judgment is in the first five for 57 of 100,
  against 41.

**CR-22, later courts.** H20 says today that "whether a later court has looked at this judgment again was not looked up" (`_about`, `nm/authority_sources/library.py`).

- *Who cites whom* is made once, when the library opens. Beside each judgment on the page stand its court, its year, how many held judgments cite it, and the year of the
  latest. Nothing is sorted, hidden or moved down by any of these.
- *What a later court said* comes in that court's words. Many paragraphs may cite a judgment, and most only follow it. **No list of words such as "overruled".** The
  library's own search by meaning, kept to the paragraphs that cite this judgment, puts the telling ones first. Tried on the laptop with the question "This earlier
  decision is overruled, or its correctness is doubted, or the question is referred to a larger bench, or it is limited to its own facts", the later judgment that did so
  was among the first ten for 11 of 13 known pairs, and only for 5 when the latest came first. So give the first ten by meaning, and beside them the latest. The AI reads
  them and judges.
- *A missing link.* Between Prakash v Phulavati (2015) and Vineeta Sharma (2020), which overruled it, the library has no link, and none from N.N. Global (2023) to In re
  Interplay (2023). In both the later judgment writes the name, with a citation that the library does not know. A search by words for the parties' names, kept to later
  judgments, put the later one first both times. So gather the paragraphs in both ways, and then let the search by meaning put them in order.
- *The judges and the date* are not read by code. When NM opens a judgment, the first passage of its opening comes with it, and the AI reads there how many judges sat and
  when.
- Where nothing is found, NM says that it found none, and in which courts it looked. It never says that the judgment is good law.

**CR-23, a judgment has been read.** H20 opens one paragraph, with some around it.

- NM can open a whole judgment, or a stretch of it, in one request. A long one comes in parts, and says how many there are.
- Code knows for certain which paragraphs the lead has been given in full. Where a reply relies on a judgment and the lead has only had a page of results from it, that
  goes back to the lead once. It is no fault, and nothing is held back for it: the lead may know why that is enough.
- For law, an entry in the lead's account (H92) also takes the exact words that it rests on, with their place, and a line on what the judgment decides. That line is
  marked as NM's own reading wherever it is shown to an AI. The reader is not given it.

**CR-20, what the answer needs.** The lead asks one thing at a time today, and every round costs four to ten seconds. The search itself takes a quarter of a second.

- One request can carry several things to look for, each with its own Act, court or years, and brings a page for each. What two of them bring up is given in full once.
  H19 has five seconds: say what happens when a request needs more.
- What the answer needs, and what the lead looked for and did not find, stands in its account. A search always brings something back, so only the lead can say that what
  it wanted was not there. It says so in a field of its own, with the words it tried, and that reaches the advocate. No number of searches is asked for, and none ends the
  work.
- The lead's instructions say to ask "in plain words, as you would ask a good librarian" (`nm/engine/instructions/lead.md`, and H19's own words). The new words ask for
  the rule that would decide the point, as a court would state it, for the opposite rule, and for the plain question. In a try on 31 questions the right judgment was in
  the first three for 25 when asked in that way, and for 12 in plain words. There the rule was stated by another AI than NM's own. Whether NM's own does it as well is not
  tested yet, so let the new words be taken out by themselves.

**CR-24, the reader.** `assess` in `nm/engine/review.py` gives the reader the messages, the papers and the reply at once, and tells it to search for itself.
`reading_lacks` in `nm/shared/projection.py` does not count a full reading without a search of its own.

- *The new order.* First the messages and the papers alone, in a first round. What follows comes in later rounds, in the way that the second look does today. The reader
  writes down what the answer needs, the strongest point against the client and any last day. Then code sends that whole list to the library in one go, with CR-20's
  request for several things. What the lead already had comes back as a label, saying whether the reply uses it. Only what is new comes in full. Then the reply, with each
  passage of law that it relies on, word for word with the paragraphs around it, and the list of what the lead searched for, what came up and was not used, and what it
  did not find. Last, as today, the second look at what NM said earlier (CR-04).
- *It stays a full reading.* What makes one count today must go on doing so: a search of its own for what it wrote down, and the originals that the reply rests on in
  front of it. Being handed a passage straight from the library is as good as opening it. Being told of it is not.
- *A later reading keeps* the reader's list and what an earlier one had opened. It gets the changed reply, its own objections, and searches only for what is new.
- *What the reader finds* goes to the lead with the objection, in the law's own words with its label, so that the lead need not look for it again.
- *Small things stay small.* A harmless question or a short answer without law gets no list and no search. What was shown first (H93), work in parts, the reading of the
  whole, drafts and comparisons must all work as before.
- *Continue must not pay twice.* Each round is saved as a step under its number, and a turn that is taken up again reads the saved ones. Keep that order fixed.
- *What is the same in every reading comes first,* because the provider charges a tenth for a beginning it has seen before. The papers and the messages stay in front, and
  what changes comes after them.
- Keep today's way as a switch, for the laptop's comparison of the two.

**CR-28, the list of the papers.** Above each page NM's models see only "Original document text [D9.2]" (`original`, `nm/engine/inquiry.py`). The name of the file is not
kept, and the same file sent again with a later message is a second paper.

- *What code knows:* the file's name, the message, the number of pages, and that two files are the same to the last byte. That stands in the list from the start. The
  browser sends the name along when the upload begins (`_manifest`, `nm/matter_store/cards.py`). It can name a client, so it is locked away like the paper itself, and is
  in no record of errors.
- *What the AI says:* which papers a file holds, each with its pages, what it is, from whom, to whom, its date, and what is mentioned and not there. The lead says it
  while it works, in the way that it keeps its account, with no separate call for it. Code does not look for any of it.
- *Two safeguards.* The list has no labels, so nothing can cite it. And each time it is given to an AI, it says that it is a guide and no evidence.
- *A file sent again* is not given twice. Its labels are those that it had.
- *The advocate* sees the list above the buttons for the pages, and can correct it. What they correct stays theirs, and the lead does not write over it. An older matter
  has no list, and looks as it does today until the lead has made one.
- `_documentary_gaps` in `nm/matter_store/papers.py` looks for missing annexures by patterns. Leave it as it is, and build nothing on it. The laptop takes it out once the
  list has been tried with the real AI.

**CR-30, how a page is cited.** A citation says "the advocate's paper 3, page 12" (`_paper_label`, `nm/matter_store/papers.py`). It is shown in the reply, in the pane
that opens, and in Word and PDF.

- The paper's name comes from the list, the page from the file. The printed number and the annexure mark are said by the AI in the list. Before NM shows a printed number,
  code looks whether that number stands on that page, as plain words. If not, it gives the file's page alone.
- A Word or text file is cut at every 3,000 characters (`text_pages`, `nm/paper_reader/formats.py`), and each cut is called a page. Cut it where Word itself marks a
  heading, and otherwise between paragraphs, and name the place by its heading or by the paragraph's first words. Papers that are already in a matter keep their labels,
  and every old citation still opens at its place.
- A name in the list can be wrong or be corrected later. The label and the page always hold.

**CR-29, every paper accounted for.** This is for full work only.

- Code knows which papers no entry of the account, no point on the board and no part of the reply names. It tells the lead that once, before the last part of the work:
  "say what they give, or that they give nothing". The advocate sees from which papers NM took nothing.
- The second look at what the papers hold and the work has not used is one more round. It has a switch, because it stays only if the laptop finds that it brings out
  points that matter.

**CR-31, scanned pages.** The model reads them one after another, about three seconds each (`_read_papers`, `nm/engine/lead.py`).

- Read several side by side, never more than eight. Each page's money is set aside before its call begins, as today. What has been read is kept when one of them fails or
  the advocate presses Stop. The pages keep their order, and no page is paid for twice. A step's record and the store's connection may belong to one thread today: look
  before you share them.

## Words given to an AI

You cannot try them: you have no real AI. So write few, and keep them apart.

- They are the instructions (`nm/engine/instructions/`), the words of tools and fields on the cards, and the notes that code gives the lead or the reader. Put them in
  commits of their own, so that one can be changed or dropped without touching the code.
- List each in your report, word for word, with what it replaces. The owner approves the exact words, after the laptop has measured them with the real AI. Until then none
  is approved.
- Principles, and never an example from one case. Say what to do. Take out what the new words replace: `lead.md` is long already.
- NM refuses instructions whose fingerprint is not on its list. Put your trial entries in `nm/gateway/approved.py`, between "TRIAL ENTRIES" and "END OF TRIAL ENTRIES", in
  the same way as steps 2 and 3.
- What a tool or a field says is all that the model learns of it. Where a value has a form, say the form there: a field that asked for "the day" got it written in two
  ways.

## How to work

1. **Expect first.** Before you write code, write down for each request what must be true and what must not happen, one numbered line each, in `docs/step-4/report.md`.
   Keep that list unchanged, and mark what you add later. Push it first.
2. Show what is missing with a test that fails. Then make the smallest change that puts it right, for every case of the kind and never for one example.
3. Every behaviour gets a test that fails when the behaviour is taken out. Take it out and see. Do not weaken, skip or delete an existing test. Where one expects what a
   request changes, change that line only, and name it in your report with the reason.
4. If the matters file needs something new, its shape goes one up from step 3's, in one step that only adds (`nm/matter_store/shape.py`). An older file opens, and every
   older reply, citation and board looks as it did.
5. Before each commit run `python tools/code_rules.py` and the tests of what you touched. At the end run both halves, `pytest -m "not browser"` and `pytest -m browser`,
   on `step-4-start` and on your last commit, on the same machine, and compare.
6. Use NM in a real browser as an advocate would, with the stand-ins, on two invented matters of your own, 1280 and 390 pixels wide. In one a later judgment has overruled
   the one that is cited most. In the other a file holds several papers, one of them against the client. Open citations, correct the list, send the same file again, press
   Stop and Continue, look at it from another account. Keep pictures of the main steps out of the repository, and name them in the report.
7. Where these texts leave something open, take the simplest reading that fits them, go on, and name it in your report as your choice. Ask the owner only where you cannot
   go on.

**What the laptop is changing now.** Stay out of `nm/checks/`, `nm/shared/wording.py` and `nm/export/`. In `nm/engine/lead.py`, `nm/engine/review.py`,
`nm/engine/cards.py`, `nm/shared/projection.py`, `nm/matter_store/cards.py` and `nm/matter_store/reading.py` change only the lines that you need, and reformat nothing.
One thing coming from there touches you: the lead will hand in, with each source it cites, the exact line that it relies on. When it is there, the reader can be shown
that line marked in its passage. Do not wait for it.

**Setting up.** Python 3.12, `requirements.txt` and `requirements-tests.txt`, then `python -m playwright install chromium`. `.github/workflows/offline-tests.yml` shows
the rest: a portable PostgreSQL 17 (`NM_TEST_PG_BIN`) and LibreOffice 26.8.3 (`NM_TEST_LO_BIN`, `NM_TEST_LO_TEMP`). NM is made for Windows, so say which tests could not
run where you are.

**What fails before you begin.** On the laptop, on this copy with step 3 as it stood at `f7d437f7`: without a browser 1,710 tests and the library's 1,968 passed, and 64
were skipped. After the Word file was joined, the 1,114 that it touches passed, its own included. The browser tests were not run on this joined copy. In step 2's copy 18
of 249 failed, and failed on the older code too: 12 look under an ordinary reply for a download or feedback button that the owner has taken off, 4 in `test_s20_rehearsal`
need practice papers that are only on the laptop, and 2 in `test_fxb4_d5` time a queue. The finished step 3 brings its own list. So run both halves at `step-4-start`
first, and keep what you find.

## Limits

- No real AI, no key, no money. Nothing against nyaymalaw.in, not even a visit with a test in mind. Never open `.env`. Load nothing from `Archived/`.
- Push to `piece/step-4` only, and never by force. No pull request, no tag on GitHub, no merge into another branch, no issue, no setting changed there. The repository is
  public, so everything you push can be read by anyone.
- Invent every example: no real person, client or matter. The names of real judgments and Acts are public and may be used.
- Nobody writes in `legal_database/`. No new package without the owner's yes.

## What to hand over

Your commits on `piece/step-4`, each saying in its first line what NM does now, and `docs/step-4/report.md`, in plain English. Put no link to your session in either.

- **For the owner, one page at most:** what NM does now that it did not do before, request by request; what is not done; your choices; what an advocate now reads that is
  new, word for word.
- **For the laptop:** your list from point 1 with the result for each line; how to run the test of the search; every switch, and what each setting does; every word given
  to an AI, with what it replaces; the tests, run, passed, failed, skipped and not run, for both versions; every existing test that you changed, and why; what you took
  out to see a test fail; what you tried in the browser; what you are unsure of.

When you finish, or if you have to stop, tell the owner in your conversation.
