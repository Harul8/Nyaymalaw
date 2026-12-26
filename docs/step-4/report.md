# Step 4: report

*Being built. Until it is finished, this file holds only the list of what must be true, written before any code of this step.*

## What must be true, and what must not happen

Written on 26 December 2026 on `step-4-start`, before the first line of code. It stays as it is. Whatever is added later is marked **Added later**.

"The lead" is the AI that does the work, "the reader" the one that reads it independently, "code" NM's own program. "The page" is the page of results of one search. "Held" means: is in NM's library.
"In front of it" means: was given to this lead, or to this reading, in full, in the work that it is doing now.

### For all ten requests

- **0.1** A matters file of step 3 opens after one step that only adds. Every older reply, citation, question and board in it reads as it did, and every old citation opens at its place.
- **0.2** Everything new holds alike on SQLite and on PostgreSQL.
- **0.3** No instruction is used that is not on the list of approved ones. Each one that changes has its trial entry there.
- **0.4** Another account, a deleted matter, and a worker that no longer holds the work get nothing and change nothing.
- **0.5** What this step adds to the code compares words, looks things up, counts and calculates. It has no list of words, and no pattern, that looks in running text for a date, an amount, a section, a court, a judge, a heading or a way of saying
  something.
- **0.6** Nothing is written in the library or beside it. Whatever NM makes from it is made in memory.
- **0.7** At the end every test that passed on `step-4-start` passes on the same machine, but for lines that a request changes. Those are named, each with its reason.
- **0.8** After each request NM works, and its tests pass.

### CR-26 · The search has a test of its own

Must be true:

- **26.1** A tool in `tools/` puts a file of questions through the same code that answers the lead's search.
- **26.2** It uses no AI but the library's own model of meanings, needs no matter and no account, and leaves the library's folder byte for byte as it was.
- **26.3** For each set it prints how often the right law stands in the first 1, 3, 5 and 10 places, how often it is on the page at all, how often it was not found, how long a search took, and how many characters it gives the AI to read.
- **26.4** Where a question has several right answers, the best placed one counts. A judgment counts among the judgments, a provision among the provisions.
- **26.5** The judgment in `hide` is on no page of that question, by whatever way it would have come.
- **26.6** Questions that are kept aside are counted by themselves, and only when they are asked for. Otherwise the tool says how many it left out, and nothing more of them.
- **26.7** Each change to the page can be switched on and off by itself, in one place. One setting gives the results of `step-4-start` exactly: the same passages, in the same order, with the same words.
- **26.8** A search that is made worse on purpose comes out worse in the figures.
- **26.9** `states`, `hide` and `kept_aside` can be missing. A line that is no question is refused by its number, with the reason, and nothing is counted.

Must not happen:

- **26.10** An advocate or an AI sees a switch, or can set one.
- **26.11** What the tool prints holds the words of a question.

### CR-27 · The Supreme Court always, and beside it the forum's own High Court

Must be true:

- **27.1** A search for judgments searches those of the Supreme Court and, at the same time, those of every High Court that serves a State that the lead names. Each has a part of the page by itself.
- **27.2** The lead names the State, or the States, in a field with a fixed list. Code reads it out of nothing else.
- **27.3** One small table says which High Courts serve a State, and from when to when. Telangana and Andhra Pradesh had one in common until 31 December 2018, and have each their own from 1 January 2019.
- **27.4** A judgment that is filed under "High Court of Andhra Pradesh" is one of the common court up to 2018, and one of today's court of Andhra Pradesh from 2019.
- **27.5** A search for Telangana has the common court's judgments and those of Telangana's own court, and none of Andhra Pradesh's own court. The same holds the other way round.
- **27.6** Where several States are named, the courts of each are searched. Where none is named, the Supreme Court's judgments are searched at once.
- **27.7** Another State's High Court is searched only when the lead names it, with its reason. Beside each judgment from there stands that it only persuades.
- **27.8** With the results stands which courts were searched, up to which year the judgments of each are held, and which court that serves the State is not held. Code says it.
- **27.9** The advocate sees the same below a reply for which judgments were looked for. Code adds it.
- **27.10** A new court comes with a line in the table and its judgments in the library, and with no change to the search.
- **27.11** For each court there are three lists with each judgment once: by meaning and by words, from the first 100 passages of either, and by what those passages cite. In the last, a passage at rank r gives each held judgment that it cites, but for
  its own, 1/(60 + r), and the sums say the order. A judgment that a passage of another court cites goes to the list of its own court.
- **27.12** The three are taken in turn. Among the first ten places those that stand in the first ten of two of the lists come first, and the others keep their order.
- **27.13** The page has twenty places for the Supreme Court and ten for the forum's own High Courts together. Over both, five come in full, five in a few lines around the match in the court's own words, and the rest in one line each: name, court,
  year and the words that matched. Another State's High Court has a part of its own.
- **27.14** A place that only a cross-reference brought shows the paragraph of that judgment that is nearest to the question.
- **27.15** The Acts keep the order of today. Beside them stand the first five provisions that the judgments found for the same question cite, those that are held.
- **27.16** Turning the page brings the next places of the same search, without searching again. After the last one it says that there are no more.
- **27.17** What this lead, or this reading, has in front of it comes as its label with name, court and year, and gives its place to something new.
- **27.18** A later reading starts with nothing in front of it, and so does work that is taken up again without its earlier rounds.

Must not happen:

- **27.19** What is found of one court keeps what is found of the other out of view.
- **27.20** Scores of two lists are added together, or anything is sorted, hidden or left out by the field that says what kind a paragraph is.
- **27.21** NM says that a search has covered a court whose judgments it does not hold, or could not search.

### CR-22 · Each judgment by its standing, and a later court in its own words

Must be true:

- **22.1** Beside each judgment on the page stand its court, its year, how many held judgments cite it, and the year of the latest of them.
- **22.2** Who cites whom is made once from the library's own field, in memory, when the library opens.
- **22.3** The lead and the reader can ask what later courts said of a judgment. They get the ten paragraphs that come nearest to a fixed question about later treatment, each in that court's own words with its label, court and year, and beside them the
  latest.
- **22.4** The paragraphs come in two ways: from the judgments that the library links to this one, and from later judgments that have the names of its parties. The search by meaning puts both in order.
- **22.5** When NM opens a judgment, the first passage of its opening comes with it.
- **22.6** Where nothing is found, NM says that it found none and in which courts it looked.

Must not happen:

- **22.7** Anything on the page is sorted, hidden or moved by how often it is cited, by its year or by its court's rank.
- **22.8** Code decides what a later court made of a judgment, or looks for words such as "overruled".
- **22.9** NM says of a judgment, for want of later treatment, that it is still good law.
- **22.10** A judgment counts as its own later treatment, or one of an earlier year does.

### CR-23 · A judgment that NM relies on has been read

Must be true:

- **23.1** A whole judgment, or a stretch of it, opens in one request. A long one comes in parts, and each part says which it is and how many there are.
- **23.2** Code knows which paragraphs of which judgment the lead has in front of it.
- **23.3** Where a reply rests on a judgment of which the lead has had only the page, that goes back to it once, with the judgment's name. If it leaves its reply as it is, the reply goes on as it would have.
- **23.4** For law, an entry in the lead's account also takes the exact words that it rests on with their place, and a line on what the judgment decides. Code refuses words that do not stand there.
- **23.5** Wherever that line is shown to an AI, it is marked as NM's own reading, which never stands in for the judgment's words.

Must not happen:

- **23.6** The reader is given that line.
- **23.7** The advocate sees that a judgment was not read further, as a fault of the reply.
- **23.8** A reply waits, or is held back, for this alone.

### CR-20 · What the answer needs, and both sides

Must be true:

- **20.1** One request can carry several things to look for, each with its own Act, courts, States or years. Each gets a page of its own.
- **20.2** What two of them bring up is given in full once.
- **20.3** A request that takes longer than its card allows gives what is ready, and says which of the things it did not get to.
- **20.4** The lead's account of an issue takes what the answer needs. It stands before the lead with every later message.
- **20.5** The lead can say in a field of its own what it looked for and did not find, with the words that it tried. The advocate reads it below the reply, and in no file.

Must not happen:

- **20.6** A number of searches is asked for, or ends the work, besides the bound against runaway that is there today.
- **20.7** Code says that something was not found from what a search brought back.
- **20.8** The lead has to fill in a list.

### CR-24 · The reader checks the research

Must be true:

- **24.1** In a full reading the reader first gets the messages and the papers alone. It writes down what the answer needs, the strongest point against the client and any last day.
- **24.2** Code sends that whole list to the library in one go. What the lead had already comes back as a label, which says whether the reply uses it. Only what is new comes in full.
- **24.3** Then the reader gets the reply, each passage of law that it relies on word for word with the paragraphs around it, and what the lead looked for, what came up and was not used, and what it did not find.
- **24.4** The second look at what NM said earlier comes last, as today.
- **24.5** A reading counts as full only if it had a search of its own for what it wrote down, and the originals that the reply rests on. A passage that code hands over straight from the library counts as opened. Being told of one does not.
- **24.6** A later reading of the same work keeps the list and what an earlier one had opened. It gets the changed reply and its own objections.
- **24.7** What the reader found goes to the lead with the objection, in the law's own words with its label.
- **24.8** A harmless question, or a short answer without law, brings no list and no search.
- **24.9** What was shown first, work in parts, the reading of the whole, drafts and comparisons are read as before.
- **24.10** After a crash or Continue the reading goes on from its saved rounds, and no round is paid for twice.
- **24.11** What is the same in every reading stands first in the call.
- **24.12** One switch gives the reading of `step-4-start`.

Must not happen:

- **24.13** The reader sees the reply, the research behind it or the lead's account before it has written its list.
- **24.14** The reader gets the lead's own line on what a judgment decides.

### CR-28 · The list of the papers

Must be true:

- **28.1** From the start the list has for each file its name, the message that it came with, its number of pages, and whether the same file is there already.
- **28.2** The lead says while it works which papers a file holds: each with its pages, what it is, from whom, to whom, its date, and what is mentioned and not there. No call of its own is made for it.
- **28.3** The list stands in front of the papers for the lead and for the reader. Each time it says that it is a guide and no evidence.
- **28.4** Papers that came with the newest message are marked as new.
- **28.5** A file that is sent again, the same to the last byte, stands there once, and its pages keep the labels that they had.
- **28.6** The advocate sees the list above the buttons for the pages, and can correct what a paper is, from whom, to whom and its date. What they correct stays as they wrote it.
- **28.7** An older matter looks as it does today until the lead has made a list.
- **28.8** The file's name is locked in the matters file like the paper itself, and goes with its matter.

Must not happen:

- **28.9** A reply, the board or a draft can cite the list.
- **28.10** A file's name stands in a record of errors, in a log or in what an outside service gets.
- **28.11** Code finds out by itself what a paper is, or its date.

### CR-30 · A page that can be found in court

Must be true:

- **30.1** A citation names the paper by its name in the list and the page of its file, in the reply, in the pane that opens, and in what is taken out as a file.
- **30.2** The number that is printed on the page, and the annexure mark, are said by the AI in the list. The printed number is shown only where that number stands on that page.
- **30.3** A Word or text file is cut where Word itself marks a heading, and otherwise between paragraphs. A place in it is named by its heading, or by the first words of the paragraph, and never by a page number.
- **30.4** Papers that are in a matter already keep their labels and their cuts, and every old citation opens at its place.
- **30.5** Where the list has no name for a paper, the citation reads as it does today.

Must not happen:

- **30.6** A name that is corrected in the list changes which page a citation opens.
- **30.7** A cut goes through a paragraph that is no longer than what one place can hold.

### CR-29 · Every paper accounted for

Must be true:

- **29.1** On full work, before its last part, the lead is told once which papers no entry of its account, no point on the board and no part of the reply names.
- **29.2** The lead can say of a paper that it gives nothing.
- **29.3** The advocate sees from which papers NM took nothing.
- **29.4** One more round looks for what the papers hold and the work has not used. A switch takes it out.

Must not happen:

- **29.5** Any of this happens on work that is not full work.
- **29.6** A reply is held back because a paper is not named.

### CR-31 · Scanned pages side by side

Must be true:

- **31.1** Scanned pages are read several at a time, and never more than eight.
- **31.2** The money for each page is set aside before its call begins.
- **31.3** What was read is kept when another page fails, or when the advocate presses Stop.
- **31.4** The pages keep their order.

Must not happen:

- **31.5** A page is paid for twice.
- **31.6** A further call begins after Stop.

### Added later: CR-40, the check of the line behind each source

**Added later**, 26 December 2026. The owner pointed to the checker that stands on the branch `piece/source-line`, and asked that it be used here. What it has to do by itself is
said in its own commits and tests. These lines are about joining it with steps 2 to 4. They were written while the two were being joined in a copy that is thrown away, and before the
merge in this branch.

Must be true:

- **40.1** What the checker does on its own branch it does here. Its own tests pass here, but for lines that steps 2 to 4 change. Where a test of steps 2 to 4 expected what the
  checker changes, that line follows the checker. All of them are named, each with its reason.
- **40.2** A line is looked for in whatever NM's own tools brought: a page of results, a judgment that was opened whole, what a later court said, or what an earlier message had brought.
- **40.3** The lines go with a reply to its independent reading, and so does which source has none, also where that reading comes later.
- **40.4** Missing lines are asked for once, together with whatever else was found. A further part of the work, and what is handed in after a new message, is asked for its own.
- **40.5** A reply that rests on an original at which NM could not look a second time is not shown first. It is read independently before the advocate has it, and the note on that stands
  below it.
- **40.6** The counts of NM's own checks (CR-19) have a name of its own for this one.
- **40.7** The reader has what was shown and asked in the work in hand in full, and of an earlier question what it asks. What NM gave as its reason comes with the second look.
- **40.8** What was said in a rehearsal alone goes into a calculation only where the lead names that message, and the working says so.
- **40.9** The account of the law (CR-23) compares its words as the checker compares a line.

Must not happen:

- **40.10** Step 4 has a second check of lines, a second calculator, or a second count of last days.
- **40.11** A reply that the advocate has already is checked anew, or a matter from before cannot be opened.
