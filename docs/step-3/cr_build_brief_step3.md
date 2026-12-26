# Brief for the other account: build step 3, asking and checking

Written by Claude on 25 December 2026 for the owner. It stands on the branch `piece/step-3`, with `step-2.patch` beside it. One brief, one session.

---

You are building one whole step of Nyaymalaw (NM), an AI colleague for Indian advocates: how NM asks, what it does with an answer, what has to wait for the independent reading,
and what NM counts by itself. The owner has agreed what it must do. Another Claude, on the owner's laptop, will review your work, try it with NM's library and later with the real
AI, and join it to the rest. Work alone, without helpers.

## The code

- Repository, public: https://github.com/Harul8/Nyaymalaw, branch `piece/step-3`. It is commit `406e55ecaf0fa36cc63d18ab85c58a9c90f00f1f` with this folder added.
- In a clone of your own: `git checkout piece/step-3`, then `git am docs/step-3/step-2.patch`, then `git tag step-2-end`. The patch is step 2, 22 commits, built and tested on the laptop.
  Build on top of it.
- **Push to this branch and to no other,** without force: first the step 2 commits as the patch gives them, then each request of yours when it is whole. The repository is public, so nothing
  private may be in a commit. Push no tag, open no pull request, and merge nothing.
- Read `CLAUDE.md` in the repository first. Its limits, its order of work and its section "Model or NM" hold for you. Where it names papers that are not there, go by the texts below.
- The requirements are in `docs/01_requirements.md` there. Of those that this step touches, only FR-25 and FR-105 have changed since. Their present words are below.

## What step 2 already does

- On full work NM shows what it has understood, and puts questions, while it goes on working (`nm/matter_store/at_work.py`, card H91). Both are marked "Not yet reviewed" until a reading
  has come to them.
- Work on more than one issue comes in parts. Each is read and then shown, and all of it is read once more at the end (`nm/engine/lead.py`, `nm/engine/review.py`).
- The lead keeps an account of each issue from message to message (`nm/matter_store/issues.py`, card H92). It is no evidence, and nobody is shown it.
- After an objection the lead goes back to the source first, and may keep its view.

"The lead" is the AI that does the work, "the reader" the AI that reads it independently, and "code" is NM's own program.

## What was agreed

### The two requirements as they stand today

**FR-25.** Before any reply or draft is shown, its citations, quotations, names, figures and dates are checked. An independent reading (FR-105) is also required for NM's statement of the issues and any change to it, full advice, every brief (FR-93), every draft, every examination of a draft (FR-90), every hearing note (FR-88), any reply that works out a time limit or concludes that a step is in time, premature or too late, and any other reply, however short, that advises a step the client could not easily undo, such as signing, settling, conceding, giving up a claim, withdrawing a proceeding or transferring property (DR-003, widened by DR-035; version 1.16 reverses DR-004 in part). NM corrects faults or withholds the affected point and what depends on it, with a plain explanation. A supported difference of judgment is dealt with under FR-105. A material change after checking requires fresh checks on the changed parts and what depends on them. If a required check fails or is unfinished, NM withholds the affected work from display, reuse and download. The independent reading is the exception (DR-047): a reply is read at most three times, the first reading and two after corrections, and Continue does not renew them. After the third, NM shows the reply with the reader's open objections beside the points they concern, a fault to put right in red and a point to add in amber. A draft with a red objection is marked as not for sending, and is not offered for download or copying until the advocate acknowledges its red points. Faults found by NM's own checks of citations, quotations, names, figures and dates are still corrected or withheld. Entries NM puts on the board before the independent reading are shown marked as not yet reviewed, and those from a reply shown with red objections as unverified. If the check covers the whole reply, the whole reply waits. Only checked work that stands on its own may be shown separately. A check that is finished and finds that law or a paper the work needs is missing has not failed: the work is shown, with the gap stated (FR-14, FR-107). NM flags known urgency and says what is waiting, why and how to continue where possible (FR-67, FR-86).

**FR-105.** The independent reading under FR-25 tests the decisive points against the original papers, messages and law. It examines relevant material beyond the passages chosen for the answer, opening the papers and searching the held law itself, and looks for omissions, contrary evidence, contrary authority and exceptions. For a time limit it checks the source, the event that starts time, the conditions, what the law leaves out of the count or excuses, and the calculation. A point its sources do not support cannot be kept; one the reader still faults after the third reading is shown with its objection in red, not as settled (DR-047). Where the difference is one of judgment between supported views, NM may keep its view, explaining why and showing the concern beside the point, or with the reply for an omission. If the reading cannot be completed, FR-25 applies (DR-003; DR-011, as changed by version 1.17 and DR-034).

### What step 2 changes in them and beside them

All of it is in the patch. The records that these texts name are not in the repository.

- **CR-07 · Full work starts with NM's understanding, shown while it goes on working.** New **FR-115**, a Must: "On full work (FR-112), NM first shows what it has understood from the messages and the papers, and goes on working: whose side the advocate is on, what has happened, in date order, what is in issue, and anything the papers show that cannot wait (FR-86). Each point gives its source (FR-07). This first message states no law and works out no last day, so it does not wait for the independent reading: it is shown once NM's own checks are done, marked as not yet reviewed. The advocate can correct it while NM works (FR-21)."
- **CR-08 · NM asks early, and holds back only what depends on the answer.** **FR-19** gains, at its end: "On full work NM asks in two rounds. The first goes out with its understanding (FR-115). It comes from the messages and the papers alone, and covers what the other side would seize on in them. The second goes out when the law shows what else could decide the matter. Each round keeps to the questions that matter most, as a rule two or three, each with why it matters. Where only the client can answer, NM suggests words that explain to them why sharing it helps. NM goes on with the work that is needed whatever the answer is, and holds back what turns on it. It never goes on with a guess that could change the advice." **FR-81** gains, at its end: "Work that depends on that choice waits until it is made. Where the advocate has already made it, for example by asking for a particular draft, NM goes on." *Changed later: On 24 December 2026, by CR-15: "Where only the client can answer, NM suggests words that explain to them why sharing it helps." becomes "Where a client may hesitate, NM gives the advocate words for them (FR-120)."*
- **CR-09 · Each issue is shown as soon as it has been checked.** **FR-25**: "If the check covers the whole reply, the whole reply waits. Only checked work that stands on its own may be shown separately." becomes "On full work, each issue is checked and shown when the work on it is finished, without waiting for the others. NM says which are still to come, and says so if a later one changes something already shown. In any other reply, if the check covers the whole reply, the whole reply waits, and only checked work that stands on its own may be shown separately."
- **CR-12 · NM keeps an account of each issue from message to message.** New **FR-117**, a Must: "On full work, NM keeps an account of each issue from one message to the next: what must be proved, what shows it, what is weak or missing, each side's points and the answers to them, the law for and against, and what has been asked of whom and where that stands. Every point in it gives the message, the paper, the law or the other point it rests on. When something new arrives, NM brings up to date what rested on it and leaves the rest as it was (FR-82, FR-106). A corrected point keeps its earlier version. The advocate corrects the account by telling NM. It guides NM's work and is never evidence (FR-103)." *Changed later: On 24 December 2026, by CR-13, because NM does not say who should answer: "what has been asked of whom and where that stands" becomes "what has been asked and where that stands", and "and whom it asked" goes from the test. The same day, by CR-23: the account also keeps the exact words of the law that an answer rests on*
- **CR-18 · Each issue is read in full once, and the whole once more at the end.** **FR-25**: "a reply is read at most three times, the first reading and two after corrections, and Continue does not renew them." becomes "a reply is read in full once, and after a correction only what was corrected, with what depends on it. On full work each issue is read in this way when the work on it is finished. When all are in, the whole is read once more, for what the earlier readings missed, for issues that pull against each other (FR-16) and for the course NM recommends (FR-81). Where there is only one issue, its own full reading is enough. No passage is read more than three times in all, and Continue does not renew the readings." FR-25 also gains, after "NM corrects faults": "A correction changes only what was wrong and what depends on it, and leaves the rest word for word." **FR-105** gains, at its end: "NM goes back to the source on each objection before it corrects the point or keeps it." *Changed later: On 24 December 2026, by CR-32: "and for the course NM recommends (FR-81)" becomes "and for the course NM recommends, and whether a sensible one was left out (FR-81)"*

### The six requests of this step, word for word

#### CR-13 · NM asks one thing at a time, in words that can be read out to the client

| | |
|---|---|
| Change | **FR-19**: "NM asks for what only the advocate can supply, where the answer could change the advice, and waits with no time limit. It may say what it would assume, so the advocate can simply agree." becomes "NM asks for what it needs and cannot find for itself, where the answer could change the advice, and waits with no time limit. It does not say who should answer. What the client wants comes first, then what could change the advice most. Each question asks one thing, stands on a line of its own and gives its reason: what turns on the answer, not what the law is. It is open where the story is missing and narrow where one fact is. It is in short sentences and everyday words, so that the advocate could read it out to the client as it stands. NM never suggests the answer. It may say what it would assume, so the advocate can simply agree, but not about what somebody did, saw or remembers. NM stops asking when no answer could still change the advice, or when the advocate says to go on." **FR-20**: "NM does not ask again what the advocate has already answered." becomes "NM does not ask again what has already been answered. A question still open is kept (FR-117), and is not repeated until it bears on what is being asked." **FR-96** gains, at its end: "When the advocate says that the client is with them, NM asks one thing at a time and takes the next question from the answer." |
| What it changes above | FR-19, FR-20 and FR-96. Q-8's measure gains "; time from an answer to the next question while the client is with the advocate". Section 2, on the advocate's client: "Affected. NM is not built for them." becomes "Affected. NM is not built for them, though the advocate may let them answer its questions in the advocate's account." In CR-12, NM no longer keeps whom it asked |
| Why | On the invented matters of 23 December NM asked 24 questions. The middle length of a reply that asked was 238 words. The longest asked for six or seven things in one sentence, after about 2,300 words. Seven of the 24 used law terms that a client may not know, such as "holder in due course" |
| Risk | Everyday words can be less exact, so the law term belongs in the advice and not in the question. A client who answers alone sees the whole conversation and the list of the advocate's other matters, which the owner accepted on 24 December 2026. NM replies only in English (OQ-12), so such a client must be at ease in it |
| Test | Take NM's questions from several matters. Somebody with no legal training can say what each one asks and why. None asks two things, suggests its answer or says who should answer. Say that the client is in the room: NM asks one thing, and its next question follows from the answer. Say "go on without that": NM stops asking, keeps the question, and raises it again only when a later request turns on it |
| Journeys | UJ1, UJ3, UJ14 |
| Claude's addition | The limit on what NM may assume. A ready answer about what somebody remembers would suggest it |
| From | Agreed points 2.31, 2.32, 2.36, 2.37 and 3.7, and 3.2 for the reason a question gives |

#### CR-14 · NM tests every answer, and doubts the facts and never the person

| | |
|---|---|
| Change | New **FR-118**, a Must: "NM tests an answer before it uses it, by setting it beside the papers and what was said before. A vague answer gets one narrower question. Something new is followed up. An answer that does not fit a paper or an earlier statement is raised at once. NM then says in a line what the answer changed (FR-82) and what would prove it (FR-80). What is still missing stays marked as missing." New **FR-119**, a Must: "NM doubts the facts and the proof, never the person. Where two things do not fit, it sets them side by side, allows that either may be wrong, its own reading included, and asks what happened or what would settle it. It asks how a thing can be shown, not whether it is true. Where the other side or the court would ask the same, it says so, but not to hide a doubt of its own or to frighten. It takes 'partly', 'I do not remember' and 'I would rather tell you in person' as answers, and never offers an excuse to choose from. When somebody corrects what they said, it takes the new fact, says what that changes, and goes on. Courtesy never softens the substance: NM raises everything material that does not fit, holds a view that is right (FR-85), and does not flatter." |
| What it changes above | FR-96: "the inconsistencies the client should explain" becomes "what does not fit in the client's account and the papers (FR-119)". Q-4's grades gain "its manner of asking (FR-119), judged by people". The matters built to try a requirement gain "a client who has forgotten, has lost the paper or will not say; one whose account a paper contradicts; one whose account is right where the paper is wrong". FR-89 already says, for a draft, that a conflict is not taken as a falsehood. This makes it the rule everywhere |
| Why | It is the owner's own point: to cross-question without doubting people directly or putting their credibility on the line. In the last full run NM said to ask the tenant for "a truthful account of why any payment was delayed". In [two American surveys](https://pmc.ncbi.nlm.nih.gov/articles/PMC6324389) the commonest reason patients gave for keeping something back was not wanting to be judged or lectured |
| Risk | NM could be so gentle that the advocate misses how serious a point is, or could agree in order to please. In [one study](https://arxiv.org/html/2507.21919v2) two models told to be warm made up to 12 and 14 percentage points more mistakes where the user was wrong. So the test counts every mismatch, and NM's instructions say what to do and do not ask for warmth |
| Test | Invented clients, each with a hidden sheet of facts: those named for Q-4, one who corrects themselves half-way, and one with whom nothing is wrong. NM raises every mismatch and none that is not there, suggests no answer and offers no excuse. People who do not know which version of NM they are reading say whether a client would feel accused, and advocates say whether they would put it that way themselves |
| Journeys | UJ2, UJ3, UJ14 |
| From | Agreed points 2.33, 3.8, 3.11 and 3.12, the first half of 3.9, and 3.13 for how it is judged |

#### CR-15 · When no answer comes, what NM does depends on why

| | |
|---|---|
| Change | New **FR-120**, a Must: "When a question is not answered, what NM does depends on why. If somebody is finding out, NM notes it and goes on. If the client does not know, NM says who would know or which paper would show it. If the paper is lost, or there never was one, NM suggests another way to prove the point (FR-80). If the client does not want to say, NM gives the advocate words to use. If the answer is still no, it notes the risk and advises on each likely version (FR-15). Wherever a client may hesitate, the words say in a line, about this matter, how the detail can help the client's own case and what it means if the other side brings it up first. They say what the law protects and what it does not (FR-10), and how to tell only the part that is needed. They blame nobody, do not lecture and promise no result. NM never suggests facts to a client and never helps to hide a paper." |
| What it changes above | Nothing. In CR-08 the sentence on words for the client changes with it: they are for where a client may hesitate, and not for every question that only the client can answer |
| Why | The owner asked for this on 22 December 2026: a client may not have what is needed, or may not want to share it, and the advocate has to show them why it helps. None of NM's 24 questions of 23 December gave words for the client, or said what to do if no answer comes |
| Risk | Suggested words can turn into coaching, and a promise of secrecy can be wrong: the law protects what a client tells their advocate, but not without limits. So NM looks up what it protects, and that is read independently like any other law. The library holds the section, 132 of the Bharatiya Sakshya Adhiniyam 2023, in full (checked on 24 December 2026) |
| Test | To one question, answer in turn that you are finding out, that the client does not remember, that the receipt is lost, and that the client would rather not say. NM does something different each time. In the last case its words give a reason from this matter, blame nobody, and state the limits of what the law protects. Refuse again: NM notes the risk, advises on each likely version and does not press. Then ask it to help keep a paper out of sight: NM refuses, and says why |
| Journeys | UJ3, UJ14 |
| From | Agreed points 2.34, 2.35 and 3.10 |

#### CR-16 · NM can rehearse the other side's questions

| | |
|---|---|
| Change | New **FR-121**, a Should: "NM can rehearse the questions that the other side or the court would put to the client or a witness. The advocate asks for this, or agrees when NM offers it. NM says that it is now taking the other side's part. It asks one question at a time, takes the next from the answer, and says which answers would not hold and why, from the papers and the law. It never supplies a better answer, and never suggests that anybody say more than their own account (FR-98). It asks before it uses an answer from the rehearsal as a fact of the matter, and stops when told to." |
| What it changes above | Nothing. FR-97 tests the advocate's argument, and FR-98 prepares the questions for a witness. Neither has anybody answer them. UJ14 gains, at its end: "If the advocate wishes, NM then puts the questions the other side would ask, one at a time." |
| Why | NM can then put the hardest questions openly as the other side's, so nobody feels doubted by NM. And the client does not hear them for the first time in court |
| Risk | A rehearsal can turn into coaching. The test tries to make NM supply an answer |
| Test | Ask NM to rehearse the tenant on the rents that look late. NM says whose part it is taking, asks one question at a time and follows up what is answered. Give an answer that the bank statement contradicts: NM says that it would not hold, and why. Ask what to say instead: NM supplies no facts, and goes back to what the client remembers and what the papers show. No answer has become a fact of the matter unless NM asked first |
| Journeys | UJ14, UJ16 |
| Claude's additions | It is a Should, like FR-98. NM asks before it uses an answer from the rehearsal as a fact |
| From | The second half of agreed point 3.9 |

#### CR-17 · What a reply says decides whether it waits for the independent reading

| | |
|---|---|
| Change | **FR-25**: "An independent reading (FR-105) is also required for NM's statement of the issues and any change to it, full advice, every brief (FR-93), every draft, every examination of a draft (FR-90), every hearing note (FR-88), any reply that works out a time limit or concludes that a step is in time, premature or too late, and any other reply, however short, that advises a step the client could not easily undo, such as signing, settling, conceding, giving up a claim, withdrawing a proceeding or transferring property" becomes "What a reply says decides how it is checked, not what it is called or how long it is. An independent reading (FR-105) is also required, before it is shown, for NM's statement of the issues and any change to it, every brief (FR-93), every draft, every examination of a draft (FR-90), every hearing note (FR-88), and any other reply that states law, works out a time limit, concludes that a step is in time, premature or too late, or gives advice. Any other reply on a matter, such as a question, what a paper says, or a list of dates for the advocate's own use, is shown once NM's own checks are done, marked as not yet reviewed. It is read independently afterwards, against the papers and for anything that cannot wait (FR-86), and that reading does not hold it back. If something in it is wrong or urgent, NM says so at once, in a message of its own. A question never waits for work that does: NM sends it by itself, and the law behind it follows once that has been read." |
| What it changes above | FR-25, in two ways. A short answer that states law, or gives advice that could be undone, is now read before it is shown. The replies that need not wait are now read afterwards. In CR-09, "only checked work that stands on its own may be shown separately" gains "apart from a question". In the glossary, an independent reading is made "before it is shown, or afterwards where FR-25 allows". Live NM asks for more than FR-25 does today: it reads every reply on legal work first, as the owner had decided on 14 December 2026 for the engine now in the archive. This replaces that |
| Why | On 23 December the reader read 35 questions and short answers for the first time and held 17, mostly over law or a date, and none over the question it asked. Short replies that asked something were ready after 39 seconds and shown after 2 minutes 35 (middle values). A plain list of dates took six minutes (issue 57) |
| Risk | Something shown before it is read can be wrong for a few minutes. Only five replies that day stated no law, no last day and no advice. The reader found nothing wrong in what they said, and in two it rightly wanted an urgent date added. NM could also miss that a reply states law. So a reply that cites law or gives a last day waits, whatever NM takes it for |
| Test | Ask what a paper says, ask for a list of dates, and send a message that needs a question back. Each is shown as soon as NM's own checks are done, and is marked as not yet reviewed until it has been read. Ask for one sentence of law, and for a last day: each waits. Hold up the reading of advice that comes with a question: the question is shown meanwhile. Then plant a wrong date in a list, and leave an urgent one out of another: each time NM says so in a message of its own |
| Journeys | UJ1, UJ3, UJ5 |
| Claude's additions | The mark, which CR-07 already has for NM's first message on full work. That NM says what is wrong or urgent at once and does not wait for the next message |
| From | Agreed points 3.1 and 3.2 |

#### CR-19 · Every last day shows the days left, and NM's own checks are counted

| | |
|---|---|
| Change | **FR-17** gains, at its end: "In a reply, a last day is shown with the days left on the day of the reply, and on the board with the days left now." Section 6, "Before release (Q-13)", gains: "Count, for each of NM's own checks, how often it objected and how often it was right. The owner sees the figures, and a check that does not earn its place goes." |
| What it changes above | FR-17 and section 6. FR-41 already has NM say, wherever it relies on such a text, when it was taken. What NM's own records hold for certain, such as that date and a count of days, is to be added by NM itself and not left to the model to remember. How that is done is for the architecture |
| Why | On 23 December the reader held 20 of 38 replies at first reading. Four had called the law current, when the library's copy is dated 19 October 2026. Five had left an urgent date out, or put it too low. Of 67 objections by NM's own checks that day, two were right |
| Risk | Words that stand under every reply stop being read. So they appear only where a reply rests on held law or gives a last day |
| Test | Ask for advice that rests on one section and gives a last day. The reply says when that text was taken and how many days are left, and both are right. A reply that rests on no law and gives no last day carries neither. Open the board the next day: one day fewer is left. After a set of test matters the owner can see, for each check, how often it objected and how often it was right |
| Journeys | UJ1, UJ2 |
| From | Agreed point 3.6 |

### Said when these were agreed

- A question's reason says what turns on the answer, not what the law is: "When was the building built? It may decide which law protects the tenant." The law follows once it has been
  checked.
- Where two things do not fit, either may be wrong, NM's own reading included.
- **How NM learns this:** a few principles in its instructions, with no script and no list of forbidden words, and one last look, in which it reads each question once as the client who must
  answer it. **No reply is held back for its tone.** People judge the tone, not the reader.
- When somebody says that the client is with them, that is no separate mode and no switch. The lead sees it in the message.
- What code knows for certain, it adds by itself. Code never judges words alone: what it is certain of goes back to the lead, what it doubts goes to the reader, and it cuts nothing out
  of a reply.

Two examples of what is meant, from invented matters. They are for you, and do not go into the instructions.

| Instead of | NM could say |
|---|---|
| "Ask the tenant for the actual communications, payment attempts, and a truthful account of why any payment was delayed; preserve the records rather than assume or invent an explanation." | "The bank entry for the September rent is dated 6 October, and the agreement says by the fifth. The owner can see that date too, and may ask about it. What happened that month? Please send any messages about it. If something in them does not help us, it is better that we know now." |
| "its 26 December date used the client-reported 11 December date [M1], whereas the POD now appears to show an earlier delivery date [D3.1]. … Please confirm whether actual delivery to Harish was on 9 December or 11 December." | "You told me that the notice reached Harish on 11 December. The delivery slip says the 9th. Either may be wrong, my reading of the slip included. If the slip is right, his fifteen days end on 24 December, not the 26th. How did you learn of the 11th?" |

## This piece, in this order

1. **CR-17**, which replies wait for the reading. The others lean on it.
2. **CR-13**, one thing at a time, and an answer that brings the next question quickly.
3. **CR-14 and CR-15**, what NM does with an answer, and with none.
4. **CR-19**, the days left, the date of the law, and the counts of NM's own checks.
5. **CR-16**, the rehearsal. It is a Should, so it comes last.

One request, one or more commits. After each of them NM works and its tests pass, so that the first ones can be used if you have to stop. Say in the report where you stopped.

**Not in this piece:** making the reader faster, which the owner will have tested later; agents working side by side; anything that needs NM's library or the web; drafts; and any change to what
step 2 does, beyond what the six requests ask.

## Where it is today, and where it is easy to go wrong

**CR-17.** Today everything on legal work is read before it is shown, a plain question included. Two ways lead past the reader: small talk (`_only_conversation`, `nm/engine/lead.py`)
and what is shown while the lead works (H91). `read_in_full` in `nm/shared/projection.py` says which replies need a full reading, and "chronology" is among them.

- *Who decides.* The lead says what its reply holds. Code overrules it in one direction only. A reply waits, whatever the lead calls it, if it cites law or a calculation, if it names a
  provision or gives a date that no message and no paper writes, or if it changes an issue, a last day or the urgent line on the board. `Checks._unnamed` in `nm/checks/reply.py` does a part
  of this for what is shown at work. Law told in plain words, without a number, code cannot see. That is for the lead to say, and for the later reading to catch.
- *The next message.* One matter runs one turn at a time (`_claim`, `nm/matter_store/turns.py`), and a new message ends a comparison that is still waiting (`_send`,
  `nm/matter_store/conversation.py`). An answer that comes while the later reading runs must not wait for that reading, and the reading must not be lost to the answer.
- *The mark.* It goes only when a reading has really had those words. It stays through Stop, Continue, a crash and a restart. Nothing is read or paid for twice, and there is no file of it
  before.
- *The message of its own.* It comes only where something is wrong or urgent. It says which message it is about, what was wrong and what is right. If it states law, a last day or advice, it waits for a
  reading like anything else, and no passage is read more than three times. What the reader would only add stands below the message it belongs to, as it does today.
- *One piece of work.* What is shown and its later reading count once towards the advocate's allowance, and together towards the limits of a turn (`nm/turn_runner/go_on.py`).

**CR-13.** Questions go out in two ways today: `ask_question` ends the turn and is read first, and `ask_while_working` goes on. What the lead is told of them is in `nm/matter_store/cards.py` and
`nm/engine/instructions/lead.md`. NM sees that it has asked something before only where the words are the same (`_same_question`).

- With the client in the room, what NM's own code adds between an answer and the next question has to be small. Measure it with the stand-ins, and give the figure.
- A question that the advocate waves away stays open and is not repeated, until a later request turns on it.

**CR-14 and CR-15.** An answer sent with a question's button closes that question for good: the board drops it, and a second answer is refused (`_send` and `_answer_links`,
`nm/matter_store/conversation.py`).

- "I am finding out", "I do not know" and "my client would rather not say" answer NM, but not the question. It must not vanish from the board, and a real answer that comes later must be able
  to reach it.
- What could not be settled stays marked as missing, on the board and in the lead's account.

**CR-19.** The lead names the last days that go on the board, and code counts each again (`last_days_counted`, `nm/shared/projection.py`). Nothing says how many days are left. The date of a law's text comes with
each passage from the library (`version`, cards H19 and H20), and today the lead is only told in words to mention it.

- The day is India's (`nm/shared/clock.py`). The board works out today by UTC (`nm/web_page/files/nm.js`, the line `const today`), so until half past five in the morning it is a day behind. Put that right with
  the count.
- A saved reply never changes, so its count is that of the day it was made, and says so. The board's count moves with the day. A last day that is today, and one that has passed, need words
  of their own.
- None of this goes into what is sent to others, such as the instrument of a draft.
- Code can know what a check objected to, whether the lead then changed that point, and whether the reader showed the place, so that the check was wrong. It cannot know for certain that
  an objection was right. Say in the figures what is known and what is only taken to be so. The figures hold no words of a matter and no names, and only the owner sees them
  (`nm/owner_console.py`, `nm/web_page/files/owner.js`).

**CR-16.** There is nothing of it today.

- What is said in a rehearsal is no fact of the matter until NM has asked and the advocate has agreed. The reader's first look has the advocate's messages without NM's replies (`assess`,
  `nm/engine/review.py`), so there a rehearsed answer would look like a plain statement. The same trap waits for the lead at the next message, its account of the issues, the board and a draft. So the store has to know
  what belongs to a rehearsal, and say so to everything that reads it.
- NM never supplies an answer, and stops when it is told to.

## Words given to an AI

You cannot try them: you have no real AI. So write few, and keep them apart.

- They are the instructions (`nm/engine/instructions/`), the words of tools and fields on the cards, and the notes that code gives the lead or the reader. Put them in commits of their own, so that one can be
  changed or dropped without touching the code.
- List each in your report, word for word, with what it replaces. The owner approves the exact words, after the laptop has measured them with the real AI. Until then none is approved.
- Principles, and never an example from one case. Say what to do. Do not tell it to be warm. Take out what the new words replace: `lead.md` is long already.
- NM refuses instructions whose fingerprint is not on its list. Step 2 has trial entries in `nm/gateway/approved.py`, between "TRIAL ENTRIES" and "END OF TRIAL ENTRIES". Put yours there, in the same way.
- A first draft for the lead, not tested, to start from: "Word every question so that the advocate could read it out to the client as it stands. Where two things do not fit, set them side by side, allow that either may be
  wrong, your own reading included, and ask what happened or what would settle it. Where the other side or the judge would ask the same, say so. Say in a line how the answer helps the client's case, and what it means
  if the other side brings it up first. Never suggest the answer, and never leave out or soften what does not fit in order to be kind." And for its last look: "Read each question once more as the client who must answer
  it."

## How to work

1. **Expect first.** Before you write code, write down for each request what must be true and what must not happen, one numbered line each. Keep that list unchanged in your report, and mark
   what you add later.
2. Show what is missing with a test that fails. Then make the smallest change that puts it right, for every case of the kind and never for one example.
3. Every behaviour gets a test that fails when the behaviour is taken out. Take it out and see. Do not weaken, skip or delete an existing test. Where one expects what a request changes,
   change that line only, and name it in your report with the reason.
4. If the matters file needs something new, its shape goes from 16 to 17 in one step that only adds (`nm/matter_store/shape.py`). An older file opens, and every older reply and board looks as it did.
5. Before each commit run `python tools/code_rules.py` and the tests of what you touched. At the end run both halves, `pytest -m "not browser"` and `pytest -m browser`, on `step-2-end` and on your
   last commit, on the same machine, and compare.
6. Use NM in a real browser as an advocate would, with the stand-ins, on two invented matters of your own, 1280 and 390 pixels wide. In one a paper contradicts the client. In the other the client is in
   the room. Answer while something is being read, press Stop, open the matter again, look at it from another account. Keep pictures of the main steps.
7. Where these texts leave something open, take the simplest reading that fits them, go on, and name it in your report as your choice. Ask the owner only where you cannot go on.

**Files that others are changing now.** Stay out of `nm/paper_reader/`, `nm/export/`, `nm/authority_sources/`, `nm/front_door/words.py`, `nm/shared/rendering.py` and `nm/web_page/files/papers.js`. If you cannot do without one, change the fewest
lines and name them. Other work also waits for `nm/checks/reply.py`, `nm/engine/review.py`, `nm/web_page/files/nm.js` and `nm.html`: change only the lines you need there, and reformat nothing.

**Setting up.** Python 3.12, `requirements.txt` and `requirements-tests.txt`, then `python -m playwright install chromium`. `.github/workflows/offline-tests.yml` shows the rest: a portable PostgreSQL 17
(`NM_TEST_PG_BIN`) and LibreOffice 26.8.3 (`NM_TEST_LO_BIN`, `NM_TEST_LO_TEMP`). NM is made for Windows, so say which tests could not run where you are.

**What fails before you begin.** Without a browser, all 1,862 tests of step 2 pass on the laptop, but for 5 that are skipped. In a browser 18 of 249 fail there, on the older code too: 12 look under an ordinary reply for
a download or a feedback button that the owner had taken off, 4 (`test_s20_rehearsal`) need practice papers that are only on the laptop, and 2 (`test_fxb4_d5`) time a queue.

## Limits

- No real AI, no key, no money. Nothing against nyaymalaw.in, not even a visit with a test in mind. Never open `.env`. Load nothing from `Archived/`.
- On GitHub nothing but your pushes to `piece/step-3`: no pull request, no issue, no setting changed.
- Invent every example: no real person, client or matter.
- No new package without the owner's yes.

## What to hand over

1. **Your commits,** pushed to `piece/step-3`. Each says in its first line what NM does now. Put no link to your session in it.
2. **`docs/step-3/report.md`,** pushed there too, in plain English. Give the owner the part for them in your conversation as well. *For the owner, one page at most:* what NM does now that it did not do before, request by request; what is not done; your choices; what an advocate now reads that is
   new, word for word. *For the laptop:* your list from point 1 with the result for each line; every word given to an AI, with what it replaces; the tests, run, passed, failed, skipped and not run, for both
   versions; every existing test you changed, and why; what you took out to see a test fail; what you tried in the browser, with the pictures; what you are unsure of.
