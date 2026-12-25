# Step 3: report

*Being built. Until it is finished, this file holds only the list of what must be true, written before any code of this step.*

## What must be true, and what must not happen

Written on 25 December 2026 on `step-2-end`, before the first line of code. It stays as it is. Whatever is added later is marked **Added later**.

"Waits" means: is read independently before the advocate sees it. "Shown first" means: is shown as soon as NM's own checks are done, marked "Not yet reviewed", and read
afterwards. "The lead" is the AI that does the work, "the reader" the one that reads it independently, "code" NM's own program.

### For all six requests

- **0.1** A matters file of step 2 opens after one step that only adds. Every older reply, mark and question in it, and its board, reads as it did, but for the days left on the board (19.3).
- **0.2** Everything new holds alike on SQLite and on PostgreSQL.
- **0.3** No instruction is used that is not on the list of approved ones. Each one that changes has its trial entry there.
- **0.4** Another account, a deleted matter, and a worker that no longer holds the work get nothing and change nothing.
- **0.5** At the end every test of step 2 passes that passed on `step-2-end` on the same machine, but for lines that a request changes. Those are named, each with its reason.
- **0.6** After each request NM works, and its tests pass.

### CR-17 · What a reply says decides whether it waits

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

### CR-13 · One thing at a time, in words that can be read out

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

### CR-14 and CR-15 · What NM does with an answer, and with none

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

### CR-19 · Days left, the date of the law's text, and the counts of NM's own checks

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

### CR-16 · The rehearsal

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
