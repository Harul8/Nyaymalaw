# Step 3: how NM asks, and what it does with an answer

**Step 3 is finished.** All six requests are in, on the branch `piece/step-3`, built on 25 and 26 December 2026. No real AI was used and no money was spent, so how well the real AI keeps to
the new instructions is **not yet tested**.

## For the owner

**What NM does now that it did not do before**

- **CR-17.** What states no law, works out no time limit and gives no advice is shown at once, marked "Not yet reviewed", and read independently afterwards. If that reading finds a mistake, or
  something urgent left out, NM says so in a message of its own. All else waits as before, but not a question that comes with it.
- **CR-13.** Each question stands by itself, asks one thing and says what turns on the answer. The next one comes without a reading in between, and NM itself adds less than a second. After "go on
  without that" the question stays on the board, and NM can put it again when a later request turns on it.
- **CR-14 and CR-15.** An answer closes its question only when NM says that it settles it. Until then the board keeps the question, says why the answer is still missing, and takes a later one.
- **CR-19.** A reply shows the days left and the date of the law's text where it rests on them. The board counts on, by India's date. You alone see how often each of NM's own checks objected, and
  what came of it.
- **CR-16.** NM can take the other side's part and put their questions one by one. What is said there is marked. It is no fact of the matter until NM has asked about it outside the rehearsal and the
  advocate has agreed.

**Not done:** what needs the real AI or NM's library, which is the laptop's part, and the judgment of the tone, which is people's.

**My choices that matter most** (all of them are in the second part)

1. *The allowance, which is your rule.* What an advocate writes after a question that NM asks by itself now belongs to the same unit, also when it is simply typed. Before, only the question's button
   did that, and a trial account stopped after three typed answers.
2. If NM says nothing of an answer, its question stays on the board as answered, not settled.
3. "Stop" stops the later reading too, and "Continue" takes it up. The mark stays until those words have been read.
4. The days left below a reply are those of its own day, which it names. Only the board's count moves.
5. In a rehearsal NM's code is certain only of what stands between two of its own messages there. The rest goes to the independent reader as a doubt.

**What an advocate now reads that is new, word for word**

| Where | The words |
|---|---|
| Below the conversation | "The marked reply will now be read independently", "The marked reply is being read independently", "You can write to NM meanwhile. If anything in it is wrong, NM says so here."; after Stop "The marked reply has not been read independently. Continue to have it read." |
| Board, questions | "Questions left open". Below a question, with a link to "your message": "You answered it. NM has not said yet whether that settles it.", "Answered in part. The rest is still missing.", "Somebody is finding out.", "Still missing: the client does not know", "… the paper is lost, or there never was one", "… the client would rather not say", "… you said to go on without it" |
| Board, last days | "11 days left", "1 day left", "Today is the last day", "Passed yesterday", "Passed 3 days ago" |
| Below a reply | "Days left on 26 December 2026, the day of this reply:" with "11 days left", "1 day left", "the last day itself", "passed the day before", "passed 3 days before"; "Date of the law's text in NM's library:" with the library's own words, or "the library gives no date" |
| Rehearsal | "Rehearsal: NM takes the part of …", "In the rehearsal", "your words in a rehearsal"; in red, where the board's last day rests on it: "… are only in your words in a rehearsal."; in a calculation: "which was said in a rehearsal", "which may have been said in a rehearsal" |

---

## For the laptop

### Where it stands

| | |
|---|---|
| Local | Both halves of the tests were run on this machine, on step 2 and on the finished step 3. See "The tests" |
| Browser | My own walkthrough passed at 1280 and at 390 pixels, on two invented matters. The owner's demonstration and any trial by a named person are pending |
| Integrated | Pending. NM's library, the real AI and sign-in with Google were not tried. All of them were stand-ins here |
| Legal | Not judged. The law in every example is invented |
| Target | GitHub's Windows computer: the half without a browser passed there on `5c0a7cd`, and nothing failed. The browser half was cut off there by its time limit. See "The tests". The laptop itself: not tried |
| Repository | Pushed to `piece/step-3`. Nothing was merged, tagged or asked for, and no other branch was touched |

Everything was built by one hand, without helpers. The code graph that `CLAUDE.md` names could not be reached here, so I read the source itself. A review by somebody other than the builder is
pending.

### The commits

Each request comes in two parts: the code, and the words for the AIs by themselves. A commit of words can be changed or dropped without touching the code.

| Commit | Request | What NM does now |
|---|---|---|
| `77a68c8` | All | Step 3, before any code: what must be true and what must not happen, request by request |
| `01c9344` | CR-17, code | NM shows at once what holds no law, no last day and no advice, and has it read independently afterwards |
| `95437f4` | CR-17, words | NM's AIs are told what a reply holds, that a question goes by itself, and how a message of its own puts right what was shown |
| `b8be735` | CR-13, code | NM keeps a question open when it is told to go on without the answer, and an answer brings the next question quickly |
| `bcb6a31` | CR-13, words | NM's lead asks one thing at a time, in words that can be read out to the client, and says what turns on the answer |
| `bda3218` | CR-14 and CR-15, code | NM keeps a question on the board until it says that an answer settles it, and says there what is still missing and why |
| `76ca2f1` | CR-14 and CR-15, words | NM's lead tests an answer before it uses it, doubts the facts and never the person, and knows what to do when no answer comes |
| `d0fe3df` | CR-14, code | NM tells its lead which warning an assurance answers, also where the assurance was sent with the question's button |
| `f7d437f` | CR-14, two tests | NM's lead call with its instructions and tools is now 67 KB, and the two tests that approve an offline trial of it say so |
| `d1eefc9` | CR-19, code | NM says below a reply how many days were left and of what date its law is, counts the days on the board, and shows the owner how its own checks do |
| `a3900d2` | CR-19, words | NM's lead leaves the age of the library's text and the days left on the board to NM itself, and the reader asks for neither |
| `c58fb56` | CR-16, code | NM can rehearse the questions that the other side would put, and takes nothing that is said there for a fact of the matter until it has asked |
| `5c0a7cd` | CR-16, words | NM's lead can take the other side's part, supplies no answer, and asks outside the rehearsal before it uses what was said there |
| `d3cfcb4` | CR-17, a test | A reply that rests on an issue of the board waits for its reading, whatever the lead calls it, and a test of its own now says so |

The commits of step 2 before them are as the patch gave them, up to `fb77a9f`.

### Where things are in the code

- **The matters file** goes from shape 16 to 17 in one step that only adds four tables: `later_reading`, `question_standing`, `beside_entry` and `check_figure`
  ([shape.py](../../nm/matter_store/shape.py)). Nothing in an older file is rewritten.
- **CR-17.** [later.py](../../nm/matter_store/later.py) shows a reply first (card H93, `show_first`) and puts its reading in line as a turn of its own. It refuses, whatever the lead says, where code is certain that the
  reply has to wait (`_must_wait`). The lead's side is `_may_go_first` and `_LaterReading` in [lead.py](../../nm/engine/lead.py). Later readings have two places of their own beside the four for all other work
  ([loop.py](../../nm/turn_runner/loop.py)).
- **CR-13, CR-14 and CR-15.** [questions.py](../../nm/matter_store/questions.py) keeps where each question stands. An answer adds a line, a reply of NM's adds a line, and the last one holds.
- **CR-19.** [counts.py](../../nm/matter_store/counts.py) keeps the days left and the date of the law beside a reply, and the figures of the checks (card H94). [objections.py](../../nm/engine/objections.py) follows what
  became of each objection. The owner's page is in `owner.js`.
- **CR-16.** [other_side.py](../../nm/matter_store/other_side.py) says what belongs to a rehearsal. Everything that reads the advocate's words asks it: the conversation, the board, the lead's account, the checks and the
  drafts.
- **Files that others are changing.** I stayed out of the six that the brief names. In the four that others wait for I changed these lines and reformatted nothing: `nm/checks/reply.py` 61 added and 17 taken out,
  `nm/engine/review.py` 31 and 14, `nm/web_page/files/nm.js` 96 and 9, `nm/web_page/files/nm.html` 2 and 0.
- **Size.** The lead's instructions are now 4,495 words. With its tools and the form of its answer one call takes 67,690 bytes before any matter, where step 2 took 61,359. The reader's takes 29,222.

### What must be true, and what must not happen

Written on 25 December 2026 on `step-2-end`, before the first line of code. It stays as it is. Whatever is added later is marked **Added later**.

"Waits" means: is read independently before the advocate sees it. "Shown first" means: is shown as soon as NM's own checks are done, marked "Not yet reviewed", and read
afterwards. "The lead" is the AI that does the work, "the reader" the one that reads it independently, "code" NM's own program.

#### For all six requests

- **0.1** A matters file of step 2 opens after one step that only adds. Every older reply, mark and question in it, and its board, reads as it did, but for the days left on the board (19.3).
- **0.2** Everything new holds alike on SQLite and on PostgreSQL.
- **0.3** No instruction is used that is not on the list of approved ones. Each one that changes has its trial entry there.
- **0.4** Another account, a deleted matter, and a worker that no longer holds the work get nothing and change nothing.
- **0.5** At the end every test of step 2 passes that passed on `step-2-end` on the same machine, but for lines that a request changes. Those are named, each with its reason.
- **0.6** After each request NM works, and its tests pass.

#### CR-17 · What a reply says decides whether it waits

Must be true:

- **17.1** The lead says what its reply holds: law, a time limit, advice. Where it names one of them, or says nothing about it, the reply waits.
- **17.2** Where the lead says that it holds none of them, the reply is shown first, before any reading has begun.
- **17.3** Whatever the lead says, a reply waits if it cites anything other than a message or a paper: law, a calculation, an issue on the board.
- **17.4** Whatever the lead says, a reply waits if it names a provision, or gives a date, that no message and no paper writes.
- **17.5** Whatever the lead says, a reply waits if it changes an issue, a last day or the urgent line on the board. Leaving the urgent line out, so that it would go from the board, is a change.
- **17.6** Whatever the lead says, a reply waits if it is full advice, a draft, a brief, a hearing note or the examination of a draft, if it is one part of work that comes in parts or the end
  of such work, if it says that earlier work has changed, or if something is still in it that NM's own checks are certain is wrong.
- **17.7** A question that comes with a reply that waits is shown by itself, before the reading of that reply begins.
- **17.8** Every reply shown first is read afterwards, on the messages and papers that NM had when it was made, for anything wrong in it and for anything left out that cannot wait.
- **17.9** An answer, or any other message, that comes while that reading runs is taken up at once beside it. The reading goes on and is finished.
- **17.10** The mark goes when a reading that had exactly those words is saved, and only then.
- **17.11** The mark stays through Stop, Continue, a crash, a restart and any later message.
- **17.12** Where the reading finds something wrong, or something left out that cannot wait, NM says so in a message of its own, without waiting to be asked. The message says which one it is
  about, what was wrong and what is right.
- **17.13** That message waits for a reading of its own if it states law, a last day or advice. Otherwise it is shown first and read afterwards, like any other.
- **17.14** What the reading would only add stands below the message it belongs to, and brings no message of its own.
- **17.15** What NM showed or asked while it worked towards a reply that is shown first keeps its mark until the reading of that reply has had it too.
- **17.16** What is shown and its later reading take one unit of the advocate's allowance, and their calls and their cost count together towards the limits of one piece of work.
- **17.17** Stop stops a later reading too, and Continue takes it up where it was.
- **17.18** Several replies that were shown first are read one after another, each once.
- **17.19** Later readings have places of their own in the line of work. No answer, and no other work, waits for one.
- **17.20** While a reply is being read afterwards the page says so, and the advocate can go on writing.

Must not happen:

- **17.21** A reply that waits is seen on the page, in the matter's state or in a file before its reading.
- **17.22** A reply shown first can be taken out as a file, or as a copy for others, before its reading.
- **17.23** The same words are read or paid for twice, after a crash, after Stop and Continue, or because another message came.
- **17.24** A passage is read more than three times in all.
- **17.25** NM sends a message of its own where the reading found nothing wrong and nothing urgent left out.
- **17.26** A reading takes the mark from a message that it did not have before it.
- **17.27** The matter gets its name from words that nobody has read yet.

#### CR-13 · One thing at a time, in words that can be read out

Must be true:

- **13.1** With each message the lead is told which of NM's questions are still open, and where each stands.
- **13.2** Questions that are handed in together are entries of their own: each asks one thing, has its reason on a line below it, and can be answered by itself.
- **13.3** When the advocate says to go on without an answer, and the lead says so of the question, the question stays on the board, says so there, and can still be answered.
- **13.4** The same question is not put again while it is open. After the advocate has said to go on without it, and has written again since, the lead can put it again. It then stands on the
  board once.
- **13.5** Between an answer and the next question no independent reading stands in the way.
- **13.6** What NM's own code adds between an answer and the next question is measured with the stand-ins, and is under two seconds in the middle case.
- **13.7** The lead's instructions ask for questions that can be read out to the client, one thing in each, with what turns on the answer, and for one last look at them as the client.

Must not happen:

- **13.8** NM holds a reply back, changes it or cuts something out of it for its tone, or for how a question is worded.
- **13.9** There is a switch or a mode for "the client is with me", a script, or a list of forbidden words.
- **13.10** The board has the same question twice.

#### CR-14 and CR-15 · What NM does with an answer, and with none

Must be true:

- **14.1** An answer sent with a question's button does not by itself settle the question. It is settled when a reply of NM's says so.
- **14.2** Until then the board keeps the question, and says which message answered it.
- **14.3** A reply of NM's can say of each question where it stands: settled, answered in part, somebody is finding out, the client does not know, the paper is lost or never was, the client
  would rather not say, go on without it.
- **14.4** What is not settled stays on the board, marked as still missing, with the reason.
- **14.5** A later answer can be sent to a question that is not settled, with the same button, and can settle it.
- **14.6** The lead with each message, and the reader with each reading, are told what answered a question and where it stands.
- **14.7** A question that is settled goes from the board, and a further answer to it is refused, as today.
- **14.8** A question that was answered before this step stays answered.
- **14.9** The lead's instructions say what to do with an answer that is vague, new, or does not fit, and with each reason why no answer comes.

Must not happen:

- **14.10** A question goes from the board because an answer was sent, because the lead said nothing about it, or because the work was stopped.
- **14.11** Code decides from the words of an answer whether it settles the question.
- **14.12** The list of matters says that NM waits for an answer where none is expected.

#### CR-19 · Days left, the date of the law's text, and the counts of NM's own checks

Must be true:

- **19.1** A reply that gives a last day has below it how many days were left on the day it was made, and says which day that was.
- **19.2** That never changes afterwards.
- **19.3** The board has beside each last day the days left now. The count moves with the day, also on a page that stays open.
- **19.4** A last day that is today, and one that has passed, are said in words of their own.
- **19.5** The day is India's at every hour, on the board and in a reply.
- **19.6** A reply that rests on held law has below it the date of the text of each Act or judgment collection that it rests on, as the library itself gives it.
- **19.7** For each of NM's own checks the owner sees how often it objected, how often the lead then changed the point, how often the reading showed that the check was wrong, and how often the
  point stayed. The page says which of these is known, and which is only taken to be so.
- **19.8** Each objection is counted once, also after a crash or Continue.
- **19.9** The figures stay when a matter is deleted.

Must not happen:

- **19.10** A reply that rests on no held law and gives no last day has either below it.
- **19.11** Any of this goes into what is sent to others: a draft's instrument, a copy for others, a file.
- **19.12** The figures hold words of a matter, a name, or a label by which either could be found, or are seen by anybody but the owner.
- **19.13** A reply that was saved before this step changes.
- **19.14** A number of days is given for a day that code cannot read.

#### CR-16 · The rehearsal

Must be true:

- **16.1** A reply that the lead hands in as part of a rehearsal is marked so for the advocate, with whose part NM takes.
- **16.2** What the advocate writes in answer to it is marked as said in the rehearsal: for the lead at every later message, for the reader from its first look on, on the board, and on the page.
- **16.3** The rehearsal ends with the first reply of NM's that is not part of it.
- **16.4** A question of the rehearsal is not on the board among those that await an answer, and the list of matters does not say that NM waits for one.
- **16.5** Where a reply, the board or a draft names what was said in a rehearsal as its source, that goes back to the lead where code is certain, and to the reader where it is in doubt.
- **16.6** Once NM has asked outside the rehearsal, and the advocate has agreed, the fact can be used: it then rests on that later message.
- **16.7** In a rehearsal too, a question that holds no law, no time limit and no advice is shown first.

Must not happen:

- **16.8** A date or a provision counts as written by a message because it was said in a rehearsal, once the rehearsal is over.
- **16.9** The lead's instructions let it supply an answer, or go on after it is told to stop.
- **16.10** An older matter shows anything of a rehearsal.

**Added later**, while it was built (must be true):

- **16.11** Where NM asks outside the rehearsal whether something said in it is so, the question can give the date or the provision that only the rehearsal writes, if it names that message.
- **16.12** The same question can be put in a rehearsal and outside it. Neither closes the other, and neither stands in its way.

For CR-13, added later as well:

- **13.11** What the advocate sends, stops or continues while NM works is taken in first. The work then goes on at once, or stops. It never lies idle until its hold runs out.
- **13.12** What the advocate writes next goes on with the unit of a question that NM asked by itself, also when it is simply typed.

### The result for each line

"Met" means met here, with stand-ins for the AIs and the library. A test's name begins with the numbers of the lines it carries, so `pytest -k 17_12_` runs those for 17.12. Where a line was
seen in another way as well, or in another way only, that is said. "P" is a picture, listed under "What I tried in the browser".

| Line | Result | How it was seen |
|---|---|---|
| 0.1 | Met | `test_cr_shown_first.py`, `test_an_older_matters_file_is_updated_in_one_step_that_only_adds_and_all_in_it_looks_as_it_did` |
| 0.2 | Met | All tests run on PostgreSQL. Those that open a kept file run on SQLite, and what is locked or goes with its matter is tried on both |
| 0.3 | Met | Five trial entries in `approved.py`, renewed with each commit of words. The gateway's own tests refuse an instruction that is not listed |
| 0.4 | Met | `test_what_is_kept_of_a_later_reading_is_locked_and_goes_with_its_matter`, `test_cr_full_work.py` (a worker without the hold), `test_19_12_`, P12 |
| 0.5 | Met | Both halves on both versions, on this machine: see "The tests". The 18 lines that a request changes in older tests are under "Existing tests that I changed" |
| 0.6 | Met | After each request the whole half without a browser was run here, and the browser tests of what it touched. GitHub's Windows computer ran the first half again after each push |
| 17.1 | Met | Tests, once for each of the three and once where the lead says nothing |
| 17.2 | Met | Tests. In the browser a reply stood on the page 0.8 to 3.3 seconds after Send, and its reading ended about 5 seconds later (P8, P15) |
| 17.3 | Met | Tests with an Act, a judgment, a calculation and an issue on the board. The last of these was missing until the final check, and has a commit of its own, `d3cfcb4` |
| 17.4 | Met | Tests with a date, a section, an article and a rule. Each goes out at once where the advocate named it first |
| 17.5 | Met | Tests, also for an urgent line that is left out |
| 17.6 | Met | Four tests, one for each kind |
| 17.7 | Met | Four tests; P13. A question that itself states law, or a date that nobody wrote, goes back once and otherwise waits with the reply: my choice |
| 17.8 | Met | Test: the reading has only the messages of that time, though the advocate has written since. That something urgent was left out is seen by `17_12_17_13_` |
| 17.9 | Met | Test, and in the browser at both widths: the first question was answered from the board while its reply was still being read |
| 17.10 | Met | Tests; P1, P8 |
| 17.11 | Met | Tests with Stop, Continue, a later message and a crash at four places |
| 17.12 | Met | Two tests; P11 |
| 17.13 | Met | Two tests |
| 17.14 | Met | Test |
| 17.15 | Met | Test |
| 17.16 | Met | Three tests, one of them with NM's own worker |
| 17.17 | Met | Two tests; P3 |
| 17.18 | Met | Test |
| 17.19 | Met | Test: what an advocate waits for is taken up first, and a later reading goes beside it though every ordinary place is taken |
| 17.20 | Met | Browser test at both widths; P8, P15 |
| 17.21 | Met | Test: neither the page, nor the board, nor the state of the work has it, and there is no entry yet that a file could be made of |
| 17.22 | Met | Test |
| 17.23 | Met | Test with a crash at four places: no AI is asked the same twice |
| 17.24 | Met | Two tests |
| 17.25 | Met | Test |
| 17.26 | Met | Test |
| 17.27 | Met | Test |
| 13.1 | Met | Tests for the lead and for the reader |
| 13.2 | Met | Test; P8 |
| 13.3 | Met | Test, and a browser test at both widths; P10 |
| 13.4 | Met | Three tests. Code knows the same question by its words alone. The same thing asked in other words is left to the lead and the reader |
| 13.5 | Met | Test, and the measurement below. A question that itself states law waits for its reading |
| 13.6 | Met | 0.68 seconds in the middle case with the button, 0.96 when typed. See "How long the next question takes" |
| 13.7 | Words are in. How well the real AI keeps to them: **not yet tested** | Commit `bcb6a31` |
| 13.8 | Met | Test |
| 13.9 | Met | Nothing of the kind was built. There is no switch, no mode, no script and no list of words in the change |
| 13.10 | Met | Two tests |
| 13.11 | Met | `test_what_the_advocate_sends_while_nm_works_is_taken_in_first_and_the_work_then_goes_on_at_once_or_stops` |
| 13.12 | Met | Four tests, among them `test_answers_that_are_simply_typed_go_on_with_one_piece_of_work_so_that_nm_does_not_stop_while_the_client_is_there` |
| 14.1 | Met | Test |
| 14.2 | Met | Test, and a browser test at both widths |
| 14.3 | Met | Test, once for each reason |
| 14.4 | Met | Test, and a browser test at both widths; P2 |
| 14.5 | Met | Tests, also while NM is still at work on the first answer |
| 14.6 | Met | `test_14_3_to_14_6_14_12_`, `test_13_1_the_reader_is_told_too_` |
| 14.7 | Met | Test |
| 14.8 | Met | Test with a matter of step 2 |
| 14.9 | Words are in. How well the real AI keeps to them: **not yet tested** | Commit `76ca2f1` |
| 14.10 | Met | Tests for an answer that was sent, for silence of the lead and for Stop |
| 14.11 | Met | Test with "I do not know.", "My client would rather not say.", "Go on without it." and "That settles it.": code takes none of them for anything |
| 14.12 | Met | `test_14_3_to_14_6_14_12_` |
| 19.1 | Met | Six tests; P4 |
| 19.2 | Met | Test: six days later the count below the reply reads as it did |
| 19.3 | Met | Browser test at both widths, with a page that stays open over midnight |
| 19.4 | Met | Test, and the same browser test |
| 19.5 | Met | Test at three hours of the day, and the same browser test with a device whose clock is years behind |
| 19.6 | Met | Five tests; P4 |
| 19.7 | Met | Seven tests and a browser test at both widths |
| 19.8 | Met | Five tests, with a crash and with Continue |
| 19.9 | Met | Test |
| 19.10 | Met | Test |
| 19.11 | Met | Test on a reply's copy for others, which is what its file holds, on a draft's instrument and on its file |
| 19.12 | Met | Four tests |
| 19.13 | Met | Test with a matter of step 2 |
| 19.14 | Met | Two tests |
| 16.1 | Met | Five tests and a browser test at both widths; P5, P14 |
| 16.2 | Met | Seven tests and the same browser test |
| 16.3 | Met | Four tests |
| 16.4 | Met | Two tests and the same browser test; P7 |
| 16.5 | Met | Fifteen tests, for each place where it can be named |
| 16.6 | Met | Two tests and the same browser test; P6, P7 |
| 16.7 | Met | Three tests |
| 16.8 | Met | Three tests |
| 16.9 | Words are in, and two tests see that they are sent. How well the real AI keeps to them: **not yet tested** | Commit `5c0a7cd` |
| 16.10 | Met | Test |
| 16.11 | Met | Two tests |
| 16.12 | Met | Two tests |

**How long the next question takes** (13.6). From Send to the next question on the page, in a real browser, on this machine, with a stand-in for the lead that answers at once. The number of answers measured stands in brackets.

| | Step 2 | Step 3 |
|---|---|---|
| Button, the reader takes no time | 0.81 s in the middle, 0.15 to 1.03 (12) | 0.68 s, 0.12 to 0.93 (12) |
| Button, the reader takes 3 seconds | 3.59 s, 3.36 to 4.06 (8) | **0.68 s**, 0.38 to 1.31 (12) |
| Typed, the reader takes 3 seconds | stopped after the third question by the allowance | **0.96 s**, 0.40 to 1.25 (12) |

What the real lead needs for its own thinking comes on top. That is the laptop's to measure.

### Every word given to an AI, with what it replaces

None of these words is approved. The owner approves the exact words after the laptop has measured them. A line that begins with ">" is new, word for word. What it replaces stands below it, word for word too; where
nothing stands there, it replaces nothing. The numbers in square brackets are examples of labels. A script compared this list with what the two versions really send: the tools, their
fields and the form of the answer differ in nothing else.

The fingerprints of the changed instructions are in `nm/gateway/approved.py`, between "TRIAL ENTRIES" and "END OF TRIAL ENTRIES": three for the lead (one for each effort) and two for the reader.

#### CR-17 (commit `95437f4`)

**In `lead.md`,** a paragraph of its own after "Before you answer, think the matter through as a whole …":

> NM shows the advocate at once what states no law, works out no time limit and gives no advice, and has everything else read independently before they see it. So put each question by itself, and let the law behind it follow in your reply.

In place of: ", with any useful conditional work" (in "give the question in the question form, with any useful conditional work").

**In the form of the lead's answer,** two new fields. `holds`, which can name "law", "a time limit" and "advice":

> All that the reply, its questions and its board fields hold of these, whatever their form or length: what the law says or asks for, named or not; a last day, or whether a step is in time, too early or too late; anything that the advocate is to do or to leave. An empty list where they hold none of them, as where the reply only asks, says what a paper says or lists dates. The advocate then has it at once, and it is read independently afterwards.

`questions`, with the parts `question` and `why`, whose words are those of the tool `ask_while_working`:

> What you ask the advocate with this reply, each question by itself. They have it at once, even while the reply waits for its reading, so it states no law, works out no last day and gives no advice.

**A note to the lead,** once, where it asks something and states law, works out a last day or gives advice with it:

> A question reaches the advocate at once, and what states law, works out a last day or gives advice waits for the independent reading. So put what you ask in questions, without any of that, and hand in the rest as your reply.

**A note to the lead,** where a later reading found something wrong or urgent in what the advocate has already:

> The advocate already has [M4]. The independent reading that followed found the faults that stand below it. Look at each of them again in what you were given, and write the advocate a message about them alone: which reply it is about, what was wrong or missing in it, and what is right. Where the reading is mistaken, say so and show why.

**A note to the reader,** where the advocate has the response already:

> The advocate already has this response. It was shown to them before any independent reading, marked as not yet reviewed, because it was to state no law, work out no time limit and give no advice. Check any that it has. It stays as it is: what you mark must fix, NM puts right at once in a message of its own.

**To the lead,** below an earlier reply that has open faults:

> These faults are still open in it, and the advocate sees them below it:

In place of: "These faults were still open in it when it went out, and the advocate sees them below it:"

#### CR-13 (commit `bcb6a31`)

**In `lead.md`,** two paragraphs after that of CR-17:

> Ask for what you need and cannot find for yourself, where the answer could change the advice: first what the client wants, then what could change the advice most. Go on with all that is needed whatever the answer is. Word every question so that the advocate could read it out to the client as it stands: one thing, in short sentences and everyday words, open where the story is missing and narrow where one fact is. Say below it, on a line of its own, what turns on the answer, and not what the law is. Do not say who should answer, and never suggest the answer. You may say what you would assume, so that the advocate can simply agree, but never about what somebody did, saw or remembers.

> On full work ask while you go on working. Where nothing useful can be done until it is answered, hand in the question by itself, in the question form. When a message says that the client is with the advocate, ask one thing at a time in that form, and take the next question from the answer. Stop asking when no answer could still change the advice.

In place of: "If something only the advocate can tell you would change the advice, ask for it, and go on with all that is needed whatever the answer is."

And of: "When a material point needs an answer from the advocate, give the question in the question form"

And of: "On full work ask while you go on working instead, and use the question form only where nothing useful can be done until it is answered."

**In `lead.md`,** at the end of its last look:

> Read each question once more as the client who must answer it.

**On the tools** `show_understanding` and `ask_while_working`, and in the lead's answer, of each question:

> one thing, in words that the advocate could read out to the client as they stand

In place of: "one thing, asked as one short and plain question"

**On the tool** `ask_while_working`, its first sentence begins:

> Ask what you need and cannot find for yourself, and go on working meanwhile:

In place of: "Ask the advocate what only they can tell you, and go on working meanwhile:"

#### CR-14 and CR-15 (commit `76ca2f1`)

**In `lead.md`,** four paragraphs after those of CR-13:

> Test an answer before you use it: set it beside the papers and what was said before. Where it is vague, ask one narrower question. Follow up what is new, and raise at once what does not fit. Then say in a line what the answer changes, and what would prove it.

> Doubt the facts and the proof, never the person. Where two things do not fit, set them side by side, allow that either may be wrong, your own reading included, and ask what happened or what would settle it. Ask how a thing can be shown, not whether it is true. Where the other side or the judge would ask the same, say so, but not to hide a doubt of your own or to frighten. Take "partly", "I do not remember" and "I would rather tell you in person" as answers, and offer no excuse to choose from. When somebody corrects what they said, take the new fact, say what it changes, and go on. Never leave out or soften what does not fit in order to be kind. Hold to a view that is right, and do not flatter.

> Where no answer comes, what you do depends on why. If somebody is finding out, note it and go on. If the client does not know, say who would know or which paper would show it. If the paper is lost, or there never was one, suggest another way to prove the point. Where the client would rather not say, or may hesitate, give the advocate words for them in your reply. These say in a line, about this matter, how the detail can help the client's own case, and what it means if the other side brings it up first. They say what the law protects and what it does not, which you look up like any other law, and how to tell only the part that is needed. They blame nobody, do not lecture and promise no result. If the answer is still no, note the risk, advise on each likely version, and do not press. Never suggest facts to a client. If you are asked to help hide a paper, refuse and say why.

> Whenever the advocate has said something of a question of yours, say where it stands: in resolutions if that settles it, and otherwise in open_questions, with why it stays open. What stays open is still missing, and your account says so too. Apart from one narrower question after a vague answer, do not put it again in other words, and never take silence for agreement. When the advocate says to go on without the answer, go on, and ask again only when what they want next turns on it. Where something new does not fit an answer, name the earlier question and the later message in the reopening fields, and cite both in the question you put, for example [M2, M7].

In place of: "An earlier question remains open until actually answered. Do not repeat the same premise in other words or infer agreement from silence. If new evidence genuinely conflicts with an answer, identify the earlier question and the later advocate message using the reopening fields and cite them together in the proposed question, for example [M2, M7]. Explain the difference instead of silently accepting the changed fact."

And of, in the paragraph on the board: "If the advocate answered an earlier question in an ordinary message, propose its actual question and answer labels in resolutions. Link only a genuinely answered unresolved question, including partial work where it is safe. Do not infer an answer to a different question or treat an earlier response as evidence."

**In `lead.md`,** in the sentence on preparing a consultation, after "what the advocate needs from the client,":

> what does not fit in the client's account and the papers,

**In `reviewer.md`,** on questions:

> An earlier question should not be put again in different words, unless its answer was vague and this one is narrower, something new does not fit its answer, or the advocate went on without it and what they ask now turns on it.

In place of: "An earlier answered question should not be repeated in different words unless actual new input creates a material conflict."

**In `reviewer.md`,** on the board:

> Where the changes say how an earlier question of NM's stands, check the message that they name: that it settles that exact question, or gives that reason for it to stay open.

In place of: "For proposed links from ordinary advocate messages to unresolved questions, independently check that the actual later message answers that exact question."

**In the form of the lead's answer,** the field `resolutions`:

> questions that are settled now, also where that message was sent as the answer; leave empty when NM has asked no question

In place of: "newly answered questions without an explicit answer link; leave empty when NM has asked no question"

> the label alone, such as M3, of a question NM asked that is still open

In place of: "the label alone, such as M3, of a question NM asked that is still unanswered"

And a new field, `open_questions`, whose `why` is one of "answered in part", "somebody is finding out", "the client does not know", "the paper is lost or never was", "the client would rather not say" and
"go on without it":

> NM's earlier questions that the advocate has said something of and that stay open all the same; null when there is none

> the label alone of a question NM asked

> why it stays open

> the label alone of the advocate's later message that says so

**To the lead,** where an assurance answers a warning about supplied law:

> The exact assurance answers the saved warning [M4].

In place of: "The ordinary exact assurance answers the saved warning [M4]."

**In the headings of the conversation,** for the lead and for the reader, beside each question of NM's. These came with the code (commits `b8be735` and `bda3218`):

> still open: [M5] was sent as its answer

> still open: the client does not know [M5]

> asked again as [M7]

The second stands for each of the six reasons. "answered by [M5]" and "still awaiting the advocate" are step 2's.

**In the lead's own account of an issue,** where an entry rests on a question that is still open:

> [M3] is still open: the client does not know [M5]

#### CR-19 (commit `a3900d2`)

**In `lead.md`,** on the date of the law:

> The library's text is of the date given with each passage, so do not call it current. NM itself adds that date below your reply, and the days left to each last day on the board: leave both out of your own words.

In place of: "Where that is later than the date to which the library holds an Act, say so once, in a few words after your answer."

**In `reviewer.md`,** after "A gap or limit the response already states plainly is not an objection.":

> Nor is it a fault to leave out how old the library's text is, or how many days are left to a last day on the board: NM itself adds both below the response.

#### CR-16 (commit `5c0a7cd`)

**In `lead.md`,** a paragraph after the one on hearings and witnesses:

> You can rehearse the questions that the other side or the court would put to the client or a witness, where the advocate asks for it or agrees when you offer it. Say whose part you take, and name it in rehearsal in every reply that belongs to it. Put the questions as they would, one at a time in the question form, and take the next from the answer. Where an answer would not hold, say so and why, from the papers and the law. Never supply an answer, and never suggest that anybody say more than their own account: asked what to say, go back to what they remember and what the papers show. Nothing said there is a fact of the matter. Before you use it as one, ask the advocate outside the rehearsal whether it is so, in a question that names the message. Stop when you are told to.

**In the form of the lead's answer,** the new field `rehearsal`:

> whose part you take, in a reply that belongs to a rehearsal of the questions that the other side or the court would put; null in any other

**A note to the reader,** where the matter has a rehearsal:

> In a rehearsal NM puts the questions that the other side or the court would put, and what the advocate wrote in one is marked so. It was said in a rehearsal, and is no fact of the matter until the advocate has agreed outside it.

**A note to the reader,** where the response itself belongs to one:

> This response belongs to a rehearsal, in which NM takes the part of Mr. Qudsi's advocate. That it asks as they would is no fault. To supply an answer, or to suggest that anybody say more than their own account, is one.

**The marks and the notes of NM's own checks.** These came with the code (commit `c58fb56`). In the headings of the conversation, after the label of a message:

> , in a rehearsal

> , in a rehearsal as Mr. Qudsi's advocate

In the lead's own account of an issue, after the label of such a message:

> (it was said in a rehearsal, and is no fact of the matter until the advocate has agreed outside it)

To the lead, where it shows or asks something before any reading and only a rehearsal writes the date or the provision:

> This is only in [M3], which was said in a rehearsal, and is no fact of the matter until the advocate has agreed outside it. Ask them outside the rehearsal whether it is so, in a question that names [M3], or leave it out.

To the lead, where a last day rests on it:

> are only in M3, which was said in a rehearsal, and is no fact of the matter until the advocate has agreed outside it. Ask them outside the rehearsal whether it is so, in a question that names [M3], or leave this day out of the board.

To the lead, where it would put it on the board while it works:

> are only in M3, which was said in a rehearsal, and is no fact of the matter until the advocate has agreed outside it. If the matter turns on them, ask the advocate outside the rehearsal whether it is so, in a question that names [M3].

To the reader, as a doubt, where a reply names it as a source, or where a last day, the answer to an ordinary question or a draft may rest on it:

> This was said in a rehearsal, and is no fact of the matter until the advocate has agreed outside it.

> This may have been said in a rehearsal, and is then no fact of the matter until the advocate has agreed outside it.

> are in M5, which may have been said in a rehearsal, and is then no fact of the matter until the advocate has agreed outside it.

> The answer given for [M2]

> Left out of the draft:

> Taken as confirmed in the draft:

> It rests on M5, which may have been said in a rehearsal, and is then no fact of the matter until the advocate has agreed outside it.

The three before the last say what the last is about.

In a calculation, beside a figure that comes from it:

> which was said in a rehearsal

> which may have been said in a rehearsal

### What the owner reads that is new

A page of its own in the owner's console, "NM's own checks", beside "Turns and failures", "Accounts" and the others. Nobody else can open it.

- "No check has objected yet.", and later "How often each check objected since 25 Dec 2026, in all matters together. One point counts once in one piece of work."
- The heads: "Check", "Code was" ("Certain" or "In doubt"), "Objected", "Taken to be right · NM then changed the point", "Known to be wrong · the reading found its place", "Not known · the point stayed as it was", "Not known · not shown until it was
  changed".
- The checks: "A source that NM names and was not given", "Words in quotation marks that are not where NM says they are", "NM's own translation, used without saying so", "A request for a password or card details", "An issue on the board that names no
  source", "What a last day rests on", "NM's own count of a last day", "A provision that no message or paper names, shown before any reading", "A date that no message or paper gives, shown before any reading", "What was said in a rehearsal, taken for a
  fact". Below the table: "Never objected so far: …".
- "Known: where the independent reading found the place that the check had missed, the check was wrong. Taken to be so: where NM changed the point afterwards, the check counts as right, though NM can also change what was right. Of the rest nobody knows
  which of the two was right."

### The tests

**On this machine.** Linux, 4 cores, Python 3.12, PostgreSQL 17, the browser that comes with the environment. NM is made for Windows, so a few stand-ins of my own stood outside the repository for what only Windows has. Both versions ran one after the
other, each test file by itself, with the same number of files side by side.

| | Step 2 (`fb77a9f`) | Step 3 |
|---|---|---|
| Without a browser | 1,849 passed, 7 failed, 6 skipped | 2,091 passed, 7 failed, 6 skipped |
| In a browser | 221 passed, 28 failed | 234 passed, 28 failed |

**Nothing that passed on step 2 fails because of step 3.** Without a browser the same seven tests fail on both versions, and all 242 new ones pass. In a browser all 13 new ones pass. Of the 28 that fail, 24 are the same on
both versions. The others fail now and then, and are named below.

**24 browser tests fail on both versions,** for reasons that step 2 had already: 12 look under an ordinary reply for a download or feedback button that the owner has taken off; 6 need LibreOffice (in `test_s22_export.py`, `test_s31_whole.py`
and `test_s46_tasks.py`), and pass on GitHub's Windows computer; 4 in `test_s20_rehearsal.py` need practice papers that are only on the laptop; and 2 time a queue (`test_fxb4_d5_…`).

**Some browser tests fail now and then for want of time, on both versions.** In the runs above four failed on step 2 alone (`test_s18_archive_preview_…[normal]`, `test_uj13_uj9_m9_…` at both widths and `test_sign_in_write_watch_…`) and four on
step 3 alone (`test_d1_a_…[computer-fixed]`, `test_s43_a_m1_…[computer]`, `test_s43_b_m3_…[computer]` and `test_s23_browser_two_matters_…[1280-800]`). I ran the last four, with those beside them, ten times more on each version: 11 of 160 failed
on step 2, and 5 of 160 on step 3. The first of them had failed on step 3 alone even then, so I ran it 198 times more on each: it failed 9 times on step 2 and 5 times on step 3. Nothing in this points to step 3.

**Seven tests cannot run here,** on either version: `test_packages.py`, `test_what_is_installed_…` (this machine has other packages); `test_s17_target.py`, `test_s17_q_…` (Windows junctions); two in `test_s22_export.py` and two in `test_s46_tasks.py`
(they need LibreOffice); and `test_s40_postgres.py`, `test_hosted_directory_…` (a Windows folder). **All seven pass on GitHub's Windows computer,** which has the exact LibreOffice.

**Six are skipped here,** on both versions, by the tests themselves: five variants in `tests/turn_runner/test_s32_contention.py` that concern only the other kind of store or a lost paid answer, and one in `tests/test_programs.py` that is
only for Windows. GitHub's computer skips 68: the same five variants, and the 63 in `test_cr05_originals.py` and `test_dr046_formats.py`, because it has no `ffmpeg`. Those 63 pass here on both versions.

**On GitHub's Windows computer,** which runs both halves by itself after a push:

| | Step 2 (`fb77a9f`) | CR-19 (`a3900d2`) | All of step 3 (`5c0a7cd`) |
|---|---|---|---|
| Without a browser | 1,794 passed, 68 skipped | 1,964 passed, 68 skipped | 2,035 passed, 68 skipped |
| In a browser | red: stopped at its first check | red: stopped at its first check | cut off by the time limit after 217 of 262: 203 passed, 14 failed |

The browser half is red there on step 2 and on every other branch too. On the finished step 3 its first check passed, and the rest ran until GitHub's limit of 55 minutes ended it. Of the 14 that had failed by then, 12 are among the 24 above, and two wait for a page (`test_s43_a_m1_…[phone]` and
`test_st43_browser_second_document_…[phone]`). That computer was slow this time: the same 206 tests took 47 minutes, where they had taken 33 with CR-17 (`95437f4`). On my machine they take as long on step 3 as on step 2. The only whole run
there is the one with CR-17: 229 passed and 22 failed in 48 minutes, 18 of them among the 24, and the six that need LibreOffice passed. **So this half comes close to its limit even on a good day.** Whoever joins the steps could split it, or give it
more time. I changed nothing there. The push of this report starts another run, on the last commit.

**While it was built.** Before each commit the code rules ran (`tools/code_rules.py`), and the tests of what was touched. After each request the whole half without a browser ran here.

### Existing tests that I changed

18 lines in nine files, each because a request changes what it expects. Nothing else was changed, and nothing was weakened, skipped or deleted.

| Test | What changed | Why |
|---|---|---|
| `tests/pg_rehearsal.py`, `_inventory` | The rule that a question has at most one linked answer is gone. A kept link counts as in order where the message was sent as the answer, and a reply whose later reading is still to come needs no receipt yet | CR-14: a later answer can reach a question. CR-17: a reply is shown before it is read |
| `tests/test_cr_full_work_reviewed.py`, `test_a_fault_left_open_in_a_reply_…` | Two lines: "These faults are still open in it" for "were still open in it when it went out" | CR-17: a fault can be found after the reply went out |
| `tests/test_cr_full_work.py`, `test_b2_b5_…` | The scripted reply now says that the answer settles its question | CR-14 |
| `tests/test_s14_corrections.py`, `test_ft14_one_checked_question_answer_…` | A further answer is refused once a reply has settled the question, and no longer as soon as one was sent. "[M3] was sent as its answer" for "answered by [M3]" | CR-14 |
| `tests/test_cr_page.py`, `test_full_work_is_followed_as_it_grows` | Counts the questions that await an answer, where it counted every "Answer this question" | CR-14: the answered one stays on the board with its button |
| `tests/test_s16_supplied.py`, `test_s16_a_m5_…` | The scripted reply says of an answer sent with the button too that it settles the question | CR-14 |
| `tests/test_cr06_checks.py`, line 243, and `tests/test_cr_page.py`, line 172 | The parts of a reply on the page are now "whose", "reply", **"added"**, "objections" | CR-19: the block below the reply |
| `tests/gateway/test_s5_evaluation.py`, `test_s5_browser_evaluation_…`, and `tests/test_s20_rehearsal.py`, `test_s20_practice_m4_…` | They name an input limit of 128 KB for their trial of the lead's real call | The words of CR-14: the lead's call no longer fits the 64 KB that a trial allows by itself |

### What I took out to see a test fail

245 different behaviours, each by itself, and each time a test failed. Where none did at first, a test was added or sharpened, and the behaviour was taken out again.

- **CR-17 (49).** A reply that says nothing of what it holds waits. Nothing is shown before its reading unless it may be. What waits: more than messages and papers (once more for an issue alone), a date or provision that nobody
  wrote, issues, a comparison, a draft, last days, the urgent line, the forms that are always read, what cannot wait, work in parts, certain faults, earlier work that has changed. What does not: last days and an urgent line that the
  board has already. A question that comes with advice is shown, one that must not be shown is not, and it goes back once. The reading has the matter as it stood then, without the reply itself among it, and is told that the
  advocate has the reply. A message meanwhile is taken up. The mark is there, and goes with the reading. A message of its own for what is wrong and for something urgent left out, shown first where it may be, and none for what would only
  be added. Three readings, the first one counted. What was shown at work is read with it. Stop, Continue, one unit, one reading at a time, places of their own. Nothing of a waiting reply is seen, no file, no name. Locked, and gone
  with its matter. On the page: the mark, each of the three states and its words, the points below the reply, the mark on the board.
- **CR-13 (46).** What a reply says of a question is kept, the last word holds, and a later reading sees how things stood. No repeat while the question is open, one after "go on without it" and a new message, never two on the board.
  The list no longer waits, the board says why, the lead and the reader are told. It has to be NM's question, a later message of the advocate's, and each question once. What is wrong with it is left out at the last correction. A settled
  question is not settled anew, and NM's own message changes nothing once the advocate has written. A question asked again is followed to its last place. The unit goes on with the next message, for new questions and not for older ones.
  Five rules on an assurance on supplied law. Two questions are compared by their first line where that asks something. A worker that is told no while a message is taken in asks again, for that reason alone and for a second at most.
- **CR-14 and CR-15 (18).** An answer leaves its line and closes nothing. When NM waits for somebody, in four cases. The AIs are told that an answer was sent. The lead's account says why an entry is open, for open questions only, and
  only where the entry did not know it. A slip in asking again goes back to the lead, before the reading and after it. Every answer can be doubted, not only a settled one. The same words are not put again. On the page: the heading, the
  link to the message, where the question stands, and that it does not vanish.
- **CR-19 (47).** Which last days a reply counts, and which not. India's day, on the board and in a reply. A reply's count never moves, and the board's does while the page stays open, by the server's clock. Words of their own for today and
  for what has passed. No number for a day that is none. The date of the law: for each Act, for law that only a last day is counted from, after a crash, from an earlier turn, looked up once, and a library that cannot be read stops nothing.
  Each outcome of an objection, certain and in doubt apart, at work and handed in, after a crash, a second time, in a reply shown first. The figures outlive their matter, what stands beside a reply is locked and does not. Only the owner is
  given them, and they leave the page with the owner.
- **CR-16 (85).** What is marked and what is not, for the lead, the reader, the board, the account and the page. When it begins and ends, and what does not end it. What is certain and what is in doubt. Its questions await nothing, stand in
  no other question's way, and can be put again. What it cannot settle, confirm, instruct, assure or put on the board, and what it can once it is over and NM has asked. What a question outside it may give, paragraph by paragraph. What a
  calculation says of it. What the reader is told, once for each message. The five rules of its words.

### What I tried in the browser

A real Chromium, NM's own front door and worker, and stand-ins for the two AIs and the library. Everybody and everything is invented, the law included. Both matters were worked through at 1280 and at 390 pixels, with two
advocates who each have an account of their own. I pressed, typed and read as an advocate would, and looked at every picture.

**The van: a paper contradicts the client.** Mrs. Devarasetty says that Mr. Qudsi paid nothing after the first Rs. 1,00,000. Her bank statement has a second payment of Rs. 90,000.

1. NM says at once what does not fit, and asks one question by itself. The advocate answers it from the board while that reply is still being read.
2. There is no bill for the tyres. The question stays on the board under "Questions left open", with the reason.
3. "By when must she sue?" waits for its reading. The advocate presses Stop. Nothing of the reply has been shown. After Continue it comes, with the days left and the date of the law below it.
4. In the rehearsal NM takes the part of Mr. Qudsi's advocate. Asked what she should say, it gives no words. After "Stop there" it asks outside the rehearsal whether what she said there is so, and only then uses it.
5. The matter was opened again and read exactly as before.

**The watchman: the client is in the room.** Mr. Gattu was sent away and is owed wages.

1. NM asks one thing at a time. Each answer brings the next question.
2. "He would rather not say." NM gives the advocate words for him. "Go on without that." NM goes on, and the question stays on the board.
3. NM's own list has a wrong date. The later reading finds it, and NM says so in a message of its own.
4. When a later request turns on the question that was left open, NM asks it again. It stands on the board once.

**Another account.** Each advocate opened the other's matter by its address and read "This could not be found."

From Send to the reply on the page, with a stand-in lead that takes 1.2 seconds a round and a stand-in reader that takes 4 seconds and then 1.6: what is shown at once came after 0.8 to 3.3 seconds, and what waits for its
reading after 5.3 to 8.3. No error of the page in either width.

**The pictures** ([folder](pictures))

| | |
|---|---|
| P1 | [A paper does not fit what the client says](pictures/1-a-paper-does-not-fit.png) |
| P2 | [Still missing, on the board](pictures/2-still-missing-on-the-board.png) |
| P3 | [Stopped while the reply was being read](pictures/3-stopped.png) |
| P4 | [Days left, and the date of the law's text](pictures/4-days-left-and-date-of-the-law.png) |
| P5 | [In the rehearsal: asked for words, NM gives none](pictures/5-rehearsal.png) |
| P6 | [NM asks outside the rehearsal whether it is so](pictures/6-nm-asks-outside-the-rehearsal.png) |
| P7 | [The board afterwards](pictures/7-the-board-afterwards.png) |
| P8 | [One thing at a time](pictures/8-one-thing-at-a-time.png) |
| P9 | [The client would rather not say](pictures/9-the-client-would-rather-not-say.png) |
| P10 | [Gone on without it](pictures/10-gone-on-without-it.png) |
| P11 | [NM puts its own list right](pictures/11-put-right-and-asked-again.png) |
| P12 | [Another account at the same address](pictures/12-another-account.png) |
| P13 | [390 pixels: a paper does not fit](pictures/13-narrow-the-van.png) |
| P14 | [390 pixels: the rehearsal](pictures/14-narrow-the-rehearsal.png) |
| P15 | [390 pixels: one thing at a time](pictures/15-narrow-the-watchman.png) |

### My choices

Where the texts leave something open I took the simplest reading that fits them. The first five stand on the owner's page as well.

**CR-17, what is shown first**

- The later reading is a turn of its own. So it waits in line, is stopped and taken up again, and comes through a crash like any other work. "Stop" acts on the work that the page shows and on every later reading.
- The piece of work counts towards the allowance when the reply is shown. The reading belongs to the same unit, and so does a message of NM's own that follows from it.
- A question that itself states law, or gives a date that nobody wrote, goes back to the lead once. If it stays so, it is put into the waiting reply and read with it.
- NM's own message is always a short answer. It is not put into work that is running already, and once the advocate has written since it changes nothing on the board. Where the lead finds that the reading was mistaken, the
  message says so and shows why.
- A reply that nobody has read yet is given to the lead with the note that step 2 uses for earlier work: historical context only, facts to be verified.

**CR-13, questions**

- *The allowance.* What the advocate writes next goes on with the unit of a question that NM asks by itself, also when it is simply typed. An answer that comes after the work has gone on is a unit of its own. A question from before
  this step keeps its old rule. In step 2 each such question held 30 units until its button was used, and a trial account of 100 stopped after three.
- A question that the advocate goes on without stands in a second section of the board, "Questions left open".
- Code knows the same question by its first line, where that line asks something. It can be put again in the same words once the advocate has said to go on without it and has written since. A question that is merely unanswered cannot.
- What a reply says of a question that was asked again counts for the place where it was asked last.
- An assurance on supplied law counts only while it is the last word on its warning.
- While a message, Stop or Continue is being taken in, a worker waits for up to one second before it gives up its work (added later). Without that the work lay idle until its hold ran out.

**CR-14 and CR-15, answers**

- If NM says nothing of an answer, nothing is sent back to the lead for it. The question stays on the board as answered and not settled, and can be answered again with its button. The same holds for an assurance on supplied law, where the lead
  is told which link settles it.
- NM waits for an answer only where nothing has been said of a question, or where somebody is finding out.
- The same words are refused as a repeat as long as a question is open in any way, but for "go on without it".
- Questions that were answered before this step stay answered.
- A question that no longer matters, without any word of the advocate's on it, stays on the board until they say something of it.
- The reader got no instruction on tone, on suggesting facts or on hiding a paper. If the laptop's measurement shows a need, one sentence would do.
- The lead's real call no longer fits the 64 KB that an offline trial allows by itself. I left that default alone. Whoever tries the lead offline has to name a larger limit, as the two tests now do.

**CR-19, days, dates and figures**

- The board's count shows on older boards too. Nothing else on them changes. "Passed yesterday" and "Passed 3 days ago" stand in place of the plain "Passed".
- A reply counts the last days that it sets, and those that the board has already and whose date it writes, with or without the year. One that is given in words alone gets no count.
- Where NM's own count comes to another day, the days are counted to the day that the reply gives, and the red note below it stays.
- The date of the law is in the library's own words, without its hint on how to cite. Where the library gives none, that is said. A passage that was not opened in this work is looked at once for its date.
- What NM shows or asks while it works carries neither. A draft carries the date of the law below it in the conversation, for the advocate, and never in its own text.
- The figures begin on the first day that something was counted. **Not counted:** where CR-17 uses the checks to decide what waits, the check of a separate outward copy, doubts about what goes on the board at work, refused calculations
  and requests to a tool, and work that never ends in a saved reply. What stands in a reply that was shown first is counted at that moment as "stayed", even if its reading finds the place afterwards.

**CR-16, the rehearsal**

- Code is certain only of what stands between two of NM's messages that belong to the rehearsal, and that NM has not asked about outside it since. The message that ends the rehearsal, and one that NM has asked about, go to the
  reader as a doubt, since code cannot know whether the advocate agreed. So a plain statement that slips in between two questions of the rehearsal has to be asked about outside it as well.
- An answer sent with the button to an ordinary question in the midst of a rehearsal is no part of it. The page has no such button for the rehearsal's own questions.
- What a reply says of the rehearsal's own questions is no fault and changes nothing.
- "Asked outside the rehearsal" means a question of NM's that names the message. Asking in the middle of an ordinary reply does not count.
- A reply outside the rehearsal ends it, also a plain "You are welcome". NM's own message after a later reading does not.
- Such a question can give the date or provision that only the rehearsal writes, if the paragraph belongs to a question that names that message (16.11, added later).
- A calculation can use a figure from the rehearsal, to show that it would not hold. It says where the figure comes from, and the reader is told.
- What a reply of the rehearsal puts on the board is judged from outside it.
- A rehearsal counts towards the allowance as NM's questions do: its questions go on with one unit.
- One and the same question can be put in the rehearsal and outside it (16.12, added later).
- The lead cannot mark a question that it asks while it works as part of the rehearsal.
- The reader is told about rehearsals only where a matter has one. So its standing instructions did not grow for this.

### What I am unsure of

- **The real AI.** Nothing here shows how well it keeps to the new words. The model or NM itself: **not yet tested**. What the laptop's measurement could look at first: how often the lead says that a reply holds no advice when it does, since code cannot
  see advice that names no law and no date; whether its questions really ask one thing; whether it says where each question stands; and whether it keeps from supplying an answer in a rehearsal. A reply that is wrongly shown first
  carries its mark, is read all the same, and is put right by a message.
- **The lead's instructions grew by a fifth,** from 3,755 to 4,495 words, although the brief asks for few. The four paragraphs of CR-14 and CR-15 are most of it. If the measurement shows no use for one of them, it can go by itself.
- **The allowance.** The change under CR-13 touches the owner's rule. It is in the code commit `b8be735`, in `nm/matter_store/conversation.py` (`GOES_ON` and `_earning_origin`).
- **Opening a long rehearsal.** A matter of 201 entries opens in 9 thousandths of a second, against 8 before. With 120 of them in a rehearsal it takes 83.

### What I noticed and did not change

- **After NM's library changed, a comparison by the real AI is probably always refused.** `_save_comparison` in `nm/engine/lead.py` wants the board fields "comparison", "outward" and "protection" and no others. A real AI has to hand in every field and leaves the unused
  ones empty, and an empty one counts there as given. I tried this with NM's own functions, not with a real AI. Step 2 has the same line. The stand-ins leave unused fields out, so no test shows it.
- **A message sometimes appears late on the page after Send.** Once in my walkthrough, on a busy machine, it was not there after five seconds. Step 2 shows the same on GitHub's computer (`test_it37_…`). The page seems to take up its news one after another, and to
  connect again only after two seconds. That is where I would look (`follow` in `nm.js`). It is not proved.
- **The Settings menu can close by itself** in the first moment after a matter opens. When the page has finished opening a matter it puts the focus on the matter's name (`openWhatTheAddressSays` in `nm.js`), and the menu closes when the focus leaves it. Whoever is quicker
  than the page has to open the menu once more. This is step 2's code, unchanged.
- **After a reload the page is sometimes told once that NM is busy.** The new page can ask for its place before the old one has given it up (`nm/front_door/private_access.py`). It tries again by itself, so an advocate sees nothing of it. This is step 2's code, unchanged.
- **Some browser tests of step 2 fail now and then for want of time,** as often on step 2 as now. The last two points are behind some of them. They are named under "The tests".
