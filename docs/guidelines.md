# Guidelines for the architecture, design and build

| | |
|---|---|
| Status | Draft, written on 16 December 2026 at the owner's request. It is input to the next pass over 02, 03 and 04, not a decision, and it changes no accepted document. Where it and an accepted document differ, the accepted document holds until a decision record says otherwise. Section 12 lists the records it proposed; the owner accepted DR-036, DR-037 and DR-038 on 17 December 2026 |
| Date | 16 December 2026; revised 17 December |
| From | An outside review in four parts, discussed with the owner after [01 Requirements](01_requirements.md) version 2.0: what follows from the requirements; leaving the models free to think; parts and models that can be replaced; and growing from one computer to many. Claude checked the review's claims against the documents and the code the same day. Where they did not hold, this page says so |
| Next | 02, 03 and 04 are brought into line with 01 version 2.1 and with the records accepted in section 12. The record on passwords there is still the owner's to decide |

## How to read this page

Section 1 states the aim, and section 2 the eight principles that follow from it. Sections 3 to 9 apply them: to the engine,
the parts, the models, growth, storage, testing and building. Section 10 lists what the current design must change, section 11
the risks to watch, and section 12 the decisions it led to, and the one still to take.

Each guideline says what it asks and why, and where NM already does it. One fact has one home ([the method](README.md#the-method)):
where a guideline restates a requirement or a decision, the requirement or the decision holds.

## 1. The aim

**The models supply the intelligence; NM supplies everything around it.** The models understand, plan, research, reason, judge,
draft, review and reconsider. NM gives them reliable material, tools and limits, checks what they produce, decides what reaches
the advocate, and keeps account of all of it. As the models get better, NM should get better with them, without being redesigned.

**Every material conclusion can be traced to its sources, challenged independently, corrected, and stopped from being used once
its sources no longer hold.** Most of the guidelines below serve this one sentence.

**Four things last, whichever model is best:**
- the library, and the ways of finding and reading it;
- the understanding of an advocate's work, in [01](01_requirements.md);
- the reliability around the models: checks, confidentiality, review, continuity and governance;
- the test matters and their answer keys, which show what good legal work is.

The models are replaceable sources of intelligence that draw on all four.

**The test of the product:** after several real matters with NM, would an experienced advocate feel uneasy preparing an
important matter without it?

## 2. Eight principles

| # | Principle | What it rules out | Where NM already does it |
|---|---|---|---|
| 1 | **The model does the thinking.** Code gives it tools and information, and checks what can be checked mechanically | Legal judgment written into code: which issue matters, which authority applies, which exception defeats a provision. A fixed order of steps for every matter | 01 [section 7](01_requirements.md#7-constraints); 02 [section 1](02_architecture.md#1-what-shapes-the-design) |
| 2 | **Code holds the limits:** who sees what, money, saving, and what is released. Nothing in a paper, a source or a model's answer can widen them. NM thinks beyond the question it was asked, but acts only within its powers | Confidentiality, spending or release left to a model's instructions | 02 section 1, "Papers are evidence, never instructions" (AD-6); FR-85 and FR-86 for thinking beyond the question |
| 3 | **The originals stay within reach.** Anything made from them, such as a summary, a list or a record, points back to them and never replaces them. Doubt about a reading travels with everything made from it | A summary or a database record becoming the only understanding of a matter | FR-07, FR-101 and FR-103 |
| 4 | **Anything built around the model earns its place,** by measurement of quality, time and cost together. Whatever only makes up for today's models is marked removable, and tried again without it when a stronger model arrives | An agent, a step, a summary or an instruction added on a hunch | Part 7, "Instructions": no word lists, caps or rules that a measured fault has not shown to be needed |
| 5 | **Each part has one job, and owns its own information,** which other parts reach only through its written card. It can be built, tested, measured, diagnosed and replaced on its own, with stand-ins for the parts it uses. Journeys through the whole test what parts alone cannot. A part runs on a machine of its own only when measurement shows that it needs to | One part reading another's data; a separate part for each intellectual task; readying every part to move, whether or not it ever will | 02 [section 3](02_architecture.md#3-the-parts); 03 [the method](03_design/README.md#the-method); the call card and stand-ins in [shared.md](03_design/shared.md) |
| 6 | **Roles, not model names.** Code asks for a role, such as the reviewer. One approved setting says what fills it: the provider, the provider's name for the model with its version where one is offered, and the instructions, reasoning and other settings. A change to any of them is a new setting, approved again on its results. Each provider's ways stay in a connecting piece of its own, which may still use that model's special abilities | Model names in the engine; an approval that a change of model can slip past; a connection cut down to what every model has in common | New. The gateway's list of models is a start |
| 7 | **NM keeps its own record.** A paused turn can resume from NM's own saved work, with any model approved for the role the work needs. What a provider keeps for its model only saves time. Work or checks that a change undoes are done again before release | Relying on a provider's stored conversation or hidden working in order to continue | Mostly: part 7, "The lead keeps its train of thought" |
| 8 | **Measured, not assumed.** The same test matters and answer keys judge each part, each choice of model, each pairing of models, and whether NM's own machinery helps the model or holds it back | Choosing a model, or keeping a mechanism, because it seems better | In part: Q-4 and "Checking reliability" in 01 section 6; "Measuring the reviewer" in 02 section 15 |

Over all eight: **when two designs both meet 01 and its measures, the simpler one wins.**

The wording to follow is [DR-036](decisions/DR-036-architecture-principles.md)'s. Principles 5, 6 and 7 were sharpened there
on 17 December 2026, after a second review, and this table follows it.

## 3. The engine: leaving the model free

### 3.1 What to avoid

- **A fixed order of legal steps.** An experienced advocate does not read a new file in a set order. They may see a point of
  jurisdiction at once, or find a time limit halfway through. Give the model the objective, the material, the tools and the
  standard expected, and let it choose the order. Code enforces outcomes and checks, not the route.
- **Legal judgment in code.** Code never decides which issue matters, which authority persuades, which judgment applies, which
  document is important, whether two facts conflict, what evidence is enough, which argument is strongest or what to advise
  (01 section 7).
- **Breaking every paper into fixed fields before the model reads it.** Fixed fields carry the designer's idea of legal work.
  What does not fit them is lost, and an early mistake travels into everything after it. Structure only what a job needs: paper
  and page numbers, the times in a recording, source labels, versions of papers, the inputs and results of a calculation, the
  outcome of each search, what depends on what, whether a reply was reviewed, and account and matter numbers.
- **An agent for each legal skill.** One lead holds the whole matter. Research helpers work side by side where questions can be
  split. An independent reviewer challenges the work that matters. Tools are there on demand: dates and sums, reading, searching,
  comparing and translating. Another agent is added only when a measured comparison shows it helps, because every hand-over
  between agents can lose context, a qualification or a connection.
- **Instructions that grow after each mistake.** Find the cause first (section 3.10). Only a recurring, general weakness in
  reasoning changes the instructions. The detailed expectations belong in the answer keys (01 section 7).

### 3.2 Who does what

| Work | The model decides | Code does | The reviewer |
|---|---|---|---|
| Research | What to research; how to frame and word each question; whether to widen or narrow it; what is relevant and what is adverse; whether an earlier case applies | Runs each search exactly; returns the original passages; checks that each cited source was returned; records a search that failed or ran in part | Challenges whether the research was enough |
| Time limits | Which limits matter; which source governs; which event starts time; the conditions, exclusions and alternatives; what follows while a fact is missing | Works out the dates and sums, with its working | Checks the legal basis and the inputs |
| Drafting | Structure, language, arguments and tone; the facts needed; grounds and relief; admissions to avoid; how to meet weaknesses | Checks references, quotations, figures, sums and format; checks still pending; protected identities; the finished file | Asks whether the draft serves the client |
| Understanding a matter | Whether it needs a chronology, a table of evidence, a comparison, a list of issues, a closer reading, or a question to the advocate | Keeps the papers, the conversation and earlier work within reach | — |

No question needs a fixed number of searches or judgments. The safety stops (AD-8) bound the cost, and the measures show whether
the research was enough.

### 3.3 Six checks around the model

1. **Limit what it can reach and do.** Its own matter only; approved sources and processors; the web only when the advocate asks.
   It cannot send, file, change history, or approve its own instructions.
2. **Check mechanically whatever can be checked.**

   | The model gives | Code checks |
   |---|---|
   | A judgment | It exists in an allowed source |
   | A quotation | The words match the original |
   | A paragraph number | The judgment has that paragraph |
   | A fact's source | The page or message exists and belongs to this matter |
   | A figure | It matches its source |
   | A calculation | The working gives the result |
   | "I searched" | The search ran |
   | "It was reviewed" | The review finished, on this version |
   | "I did it" | It was done |

   These prove what they check and no more. They cannot show that a genuine passage was read rightly.
3. **Have the work examined independently** (section 3.4).
4. **Ask for the basis of what matters:** the facts and their sources, the law, the assumptions, what is uncertain, the contrary
   material, and what could change the conclusion. Only where an error could change the advocate's decision, not for every
   sentence.
5. **Control what is released** (section 3.6).
6. **Measure** (section 8).

### 3.4 The independent reviewer

- **It examines; it does not proofread.** It opens the original papers and does its own research. It can say that the reply
  misunderstood what the client wants, missed the decisive question, relied on the wrong authority, overlooked a qualification,
  drew an unreasonable inference, recommended something impractical, or could harm the client. It can report something left out,
  not only a sentence that is wrong (FR-102, FR-105).
- **Try having it form its own view of the decisive issues from the papers before it reads the proposed reply,** and measure
  whether that finds more, and what it costs.
- **What each kind of finding leads to:**

  | Finding | What follows |
  |---|---|
  | A statement without support | Corrected or removed |
  | A material omission | Dealt with, and the advice that depends on it reconsidered |
  | Law applied wrongly | Corrected and checked again |
  | A real difference of legal judgment | Both supported views shown, with the reason for the one kept |
  | Not enough evidence | The conclusion qualified or withheld |
  | The review was interrupted | The affected work withheld |

- **A review can bring in errors of its own;** measure those too. **Two models agreeing proves nothing:** they can share a blind
  spot, miss the same paper, or rest on the same thin research.

### 3.5 Checking a source is eight questions

| | Question | Answered by |
|---|---|---|
| 1 | Does the document exist? | Code |
| 2 | Is it the right document? | Code |
| 3 | Are the quoted words right? | Code |
| 4 | Does the passage mean what NM says, in its context? | Legal judgment: the lead, then the reviewer |
| 5 | Does it carry the weight claimed? | Legal judgment |
| 6 | Does it still hold? | Legal judgment, with the library's record of later treatment |
| 7 | Does it apply to this client's facts? | Legal judgment |
| 8 | Does anything defeat or qualify it? | Legal judgment |

A high share of correct citations, alone, says little about whether NM can be relied on. A genuine source used for a point it
does not support is a failure of its own kind (FR-11).

### 3.6 Release is a controlled step

Work moves through states, and code decides what each state allows.

| State | What the advocate sees |
|---|---|
| Being prepared | Nothing yet; it stays in the matter |
| Waiting for its required checks | Progress |
| A check was interrupted | Why, and how to continue |
| Checked, with known limits | The supported work, with its limits beside it |
| Not supported | The affected conclusion withheld, and the gap shown |
| Checked and complete | The work |
| Affected by something later | The work, marked to be reconsidered |
| Superseded | Kept as it was, marked as earlier work |

The same rules hold for every way work can leave NM: a reply, a question that carries advice, a draft, a download, a hearing
note, the board, and reuse in a later answer. **No work escapes a required check because it is reached through another screen.**

### 3.7 Completeness is a problem of its own

An answer can be right in everything it says and still be dangerously incomplete. Keep these apart: what was received; what was
read; what was examined for this task; what was found relevant; what was used in the answer; and what remains unexamined or
unresolved. Giving a model 500 pages does not show that it understood the decisive sentence on page 247, and models can do worse
with what sits in the middle of a long input. Test it, as 01's long record with facts planted throughout it does.

### 3.8 Doubt travels

An invented example: a scanned page shows a sum that may be ₹5 lakh or ₹8 lakh. The reader flags the doubt; a summary picks
₹5 lakh; the reasoning reads the summary; the draft states ₹5 lakh as fact. Each step seemed to work, and together they made a
certainty that was never there. Every hand-over carries the doubt until it is resolved (FR-101, FR-103, FR-107).

### 3.9 Time

A matter holds many dates, and they often differ: when something happened; when a paper was made, signed, took effect and was
received; when a provision came into force and was amended; when a judgment was given; when NM took a source; and when NM last
checked a conclusion. A time limit keeps its whole period, its conditions, the other events that might start it, the periods
excluded, and any doubt, not only its last day. The same working serves the advice, the drafts, the hearing notes and the board.

### 3.10 Design for failure first

For each part, before it is built: What can go wrong? How does NM notice? What can safely go on, and what must stop? What do the
advocate and the owner see? What is saved, and how does the work resume? Can the recovery cause a second error? Keep apart: a
search that failed and one that found nothing; a call whose outcome is unknown and one that failed before it started; a paper
that could not be read and one that was read and found irrelevant.

**When something goes wrong, look first where it most likely arose:**

| What went wrong | Look first at |
|---|---|
| A wrong quotation | The mechanical checks |
| A wrong date or sum | The date tool |
| A missing page | Paper reading |
| A relevant judgment never returned | Library search |
| A judgment misunderstood | Reasoning and review |
| An unsupported point survived review | Review and release |
| An earlier correction ignored | The matter's record of what depends on what |
| Poor advice on strategy | Reasoning, and how it is measured |

## 4. Parts that can be replaced

### 4.1 Each part's card

A part is truly modular when it can be designed, built, run, tested, measured, diagnosed, improved and replaced on its own, and
its effect on the rest is known. Its card says what it is for and what it is not; what it takes and what it returns; what it
needs; what a caller can rely on; how it fails and recovers; what it keeps; what it may see and disclose; how its speed and cost
are measured; how it is tested; and what its stand-in does. NM's call cards ([shared.md](03_design/shared.md), sections 7 and 8)
already hold most of this.

**Versions where they matter** ([DR-036](decisions/DR-036-architecture-principles.md)). Every card keeps its version, and both
sides of a hand-over must hold the same one, as the code already checks. Parts released together keep no older version of a
card working. What outlives a release is read correctly by the next one: saved data, the saved steps a paused turn resumes
from, turns waiting in line, backups and approved settings; and so is a card between parts on different machines, once there
are any.

**Ask for whole operations,** such as "find the passages for this research question" or "save the checked reply", not hundreds of
small exchanges. Small exchanges on one computer become slow if a part later moves to another machine.

### 4.2 An example: the library search

It should run without the web page, sign-in, the lead, the reviewer, drafting or the board. Given a set of research questions,
it can be measured on its own: does it find the provision, the judgment and the contrary authority; does it tell apart Acts with
similar names; does it return the passage word for word; does it report a search that ran in part; how does it cope with a
missing index; and how long does it take. A better search method later keeps the same card, and the rest of NM does not notice.

### 4.3 Two kinds of test for parts that use a model

- **With a scripted model,** free and run often: the model asks for a tool, gives a field in the wrong shape, stops short,
  refuses, is given more than it can take, stops without warning, or cites something it was not given. These test the code
  around the model.
- **With a real model on test matters,** paid, and run on the owner's word: these test the quality of the legal work.

### 4.4 Parts that pass alone are not enough

Two summaries can each be accurate and together leave out the link between two papers. The method's statement that a fault in
the whole can only sit at a hand-over ([03, the method](03_design/README.md#the-method)) holds only if each part's tests are
complete and its stand-ins behave like the real parts. Neither can be proved, so the journeys through the whole stay essential.

## 5. Models and providers

### 5.1 Roles

| Role | Its work | Today |
|---|---|---|
| Lead | Understands the matter, directs the work, reasons and writes the answer | Luna |
| Research | Investigates legal questions | Luna |
| Independent reviewer | Examines proposed work independently | Terra |
| The other side | Challenges a proposed position | Luna |
| Document reader | Reads scans and photographs | Luna |
| Translator | Translates papers and recordings | Luna |
| Speech | Turns voice notes into text | The provider's speech model |
| Meaning search | Turns text into a form that can be searched by meaning | `bge-large-en-v1.5`, on NM's computer |

Several roles may share one model, and some run inside the lead's own work. Today's column is taken from 02 (AD-17, AD-18) and
part 10.

### 5.2 The list of approved models

For each model NM may use: its provider; its exact name and version; the roles it is approved for; how much it can take in and
give back; whether it reads text, images and sound; whether it can use tools and give answers of a fixed shape; its reasoning
settings; its price; the provider's terms on keeping and using matter material; its measured results on NM's test matters;
whether it is approved; and whether it can be used now. **Approval is for a role, at a stated version:** a model can be good at
reading scans and not reliable enough for legal reasoning (FR-33, FR-35, FR-36).

### 5.3 One connecting piece per provider

Each provider's own ways stay inside its connecting piece: how NM signs in to it, the shape of requests and answers, how it
offers tools, its settings, how it reports usage, its errors, how it streams, what it hands back for continuing, and its privacy
options. **What NM requires stays in the gateway, for every provider:** approvals, spending limits, confidentiality, logging,
retrying and the release controls. A new provider then reuses all of NM's governance.

### 5.4 How much work a change should be

| Change | Work |
|---|---|
| Switch between two approved models already connected | A setting |
| Change the lead and keep the reviewer, or the other way round | A setting |
| Change a reasoning setting | A setting, and its approval |
| Add a model from a provider already connected | Add it to the list, set it, measure it |
| Use a model with a new ability | Extend that ability, and the connecting piece |
| Add a provider | One new connecting piece |
| Run a model on NM's own computer | One local connecting piece |
| Change the meaning-search model | Rebuild the library's indexes, and measure the search again |

Every change still passes the quality, confidentiality and release checks (Q-13). Little engineering and strict checking can go
together.

### 5.5 A common way in, with optional abilities

Every model is used in the same way for the basics: sending material and instructions, receiving the answer, offering tools,
naming sources, recording usage, handling errors, and recording the model and version. **Abilities that only some models have are
offered where approved, not removed:** finer control of reasoning, reading images, hearing sound, taking in very long material,
several tool calls at once, the provider's own caching, and continuing a model's work. A connection cut down to what every model
shares would throw away what makes each one strong. A role that needs an ability checks that the chosen model has it before the
work starts.

### 5.6 Being able to change is not switching by itself

| Ability | When |
|---|---|
| Change a model by a setting | From the start |
| Use different approved models for different roles | From the start |
| Switch provider automatically when one fails | Later, and only by a decision of its own |

Before any automatic switch, that decision must answer: has the other model passed for this role; may its provider receive this
material; do the terms the advocate accepted cover it; does the interrupted work need fresh checks; and what does it do to the
cost. Until then, work that needs a withdrawn model pauses, with nothing lost (FR-36).

### 5.7 A second provider

A pretend second provider, with deliberately different ways, belongs in the free tests: it catches a provider's details leaking
into other parts. A real one waits until there is a model worth trying. It adds an approved processor (FR-35), it changes what
advocates are told about who sees their papers, and every comparison is a paid run.

## 6. Growing from one computer to many

### 6.1 Now: one program, in parts

NM runs as two processes on one computer, a web server and a worker, sharing one store (AD-7, AD-19). That should stay. Several
programs talking over a network would cost a very small team more than they give today. **Building and testing parts separately
does not need running them separately.**

Not to be built before a measured need: tools that manage many containers; many separately deployed services; a database for each
part; complex systems for passing events; a network service for each model role; layers of gateways; transactions spread across
machines; or several clouds at once.

### 6.2 The stages, each taken when the measures call for it

1. **One computer,** now: show that NM's legal work is excellent, test each part, and measure quality, cost and speed.
2. **Several workers:** a database server, storage for files that every machine can reach, several workers taking turns from
   one queue, and more web servers where needed.
3. **Some parts on machines of their own:** those whose needs differ, such as reading papers, searching the library, or the
   engine's workers.
4. **A large service:** servers and workers that grow on their own, search on machines of its own, several approved providers, a
   database that survives the loss of a machine, and recovery elsewhere.

Not every part need ever move. The legal reasoning stays together, so that one model can reason across the whole matter.

### 6.3 What to do today so that growing is easy

- **Boundaries.** A part asks another through its card and never reaches inside it. An automatic check enforces this.
- **Each kind of record has one owning part** (02 section 3; [data.md](03_design/data.md), section 2). Other parts use that part's
  operations. This, more than anything else, decides how hard a later move is.
- **Long work runs as background jobs that can resume,** each with its own number, its state, a record of what is done, one
  worker holding it, a way to recover, an answer to a repeated request, and its time and cost. The turn runner already works this
  way (part 6, section 2).
- **No assumption that one machine does everything:** that a file is on the same disk, the database is local, a graphics card is
  present, another part shares memory, only one worker runs, everything finishes at once, or the machine stays up for a whole
  matter.
- **Repeats and interruptions are expected.** The same message never makes two turns. A finished review is never charged twice.
  A repeated download gives the version intended. A worker that has lost its turn cannot publish old advice: a reply is saved only
  while its worker still holds the turn (part 5, H26). A deleted matter stays deleted when late work finishes (journey test 4).
- **Measure each part:** its time, memory, the jobs it handles, how long they wait, how often it fails, what it costs, and who
  waits on it. This shows which part to move first.

### 6.4 What a second machine needs

AD-20 says that running more workers needs only a database server, because the store is reached only through its own part. That
is necessary but not enough. A second machine also needs:
- the papers and exported files on storage that both machines can reach;
- the library on each machine (it is only ever read, so a copy on each is simplest);
- one shared count of calls against the provider's limits;
- every machine agreeing on the approved versions;
- a paused turn that the next release can still read;
- monitoring across machines, protected connections between them, and recovery when one fails part-way.

The design should say how each will be met, and each is built when it is needed.

### 6.5 When to move a part out

| What the measures show | What to do |
|---|---|
| Uploads hold up ordinary legal work | Give paper reading workers of its own |
| Search takes most of the memory or the graphics card | Give the library search a machine of its own |
| Calls wait for a free worker | Add workers, within the provider's limits |
| More than one machine must work on matters | A database server and shared file storage |
| Export failures affect other work | Run export apart |
| Parts need different hardware | Run them on different machines |
| One part changes often and unsettles releases | Release it on its own |
| Several teams work on NM | Give each part an owning team |
| One failure must not stop everything | Separate what must fail apart |

The work done, not the number of users registered, decides. A thousand advocates who use NM now and then may ask less of it than
fifty uploading large court records at once.

## 7. Storage: PostgreSQL

**Agreed in principle by the owner on 16 December 2026, and accepted in [DR-038](decisions/DR-038-postgresql.md) on 17 December,
after two further rounds of review. Where this section and DR-038 differ, DR-038 holds.**

- **What changes.** PostgreSQL, a database server, is to replace SQLite ([data.md](03_design/data.md), section 2, DD-1; DR-009).
  The switch is made now, rather than before a second machine, because little is built on SQLite yet: slice S2, the store and
  the records, and the accounts behind sign-in. The law library's own stores are not part of it: NM only reads them.
- **Ownership becomes enforced.** One database holds three areas, matters, accounts and records, each with a login of its own,
  and the database itself refuses any other. Today a code rule checks that only the matter store opens the matters file; the
  database would then enforce it.
- **Writers working at once.** SQLite lets one writer at a time, and NM's code leans on it: four steps take the largest number
  so far and add one, and others read and then write on what they read. PostgreSQL lets writers work at once. Every write
  runs at its strictest level, and is run again, whole, when another got there first; every read sees one moment. The four
  numbers come from the database instead, so a duplicate number is always a real fault, and never run again. Tests set two
  writers against each other at each such step.
- **Locking does not change.** NM locks matter content itself with the store key (data.md section 4), in PostgreSQL as in SQLite.
- **Deletion is stated again.** SQLite writes over what is deleted. PostgreSQL leaves a deleted matter's rows on the disk until
  the space is used again. They stay locked, and the backups still expire within 30 days (AD-12). FR-51 is to say what "gone"
  means, and S2's test that a file opened without the key shows nothing readable is run again.
- **A backup holds one moment:** the one database, then the files, then the list of deletions. It is checked before it is
  kept: every file the copy names is there, or was deleted since. The restore drill (02 section 15) is done again, and checks
  that the restored NM is whole.
- **The tests** that use a store, the stand-ins included, run against a test server, on NM's computer and on GitHub's test
  computer, which holds PostgreSQL 17 with its service stopped; NM's computer runs the same version.
- **The owner's steps:** install PostgreSQL on NM's computer as a Windows service, and set its passwords. Claude never sees them.
- **The switch-over** is rehearsed first, made while NM is closed to users, and checked by the owner before NM opens again. Until
  then, going back to SQLite loses nothing; after it, a fault is put right in PostgreSQL. Every copy made for the move counts
  as a backup, and is deleted within 30 days of it, so that FR-51 holds for those copies too.
- **The code to change:** the shared database code and the nine files that use it. A first search found 16 uses of features
  that only SQLite has, and about 106 query lines written with SQLite's form of placeholder. These are a floor, not a full count.

## 8. Testing and measuring

### 8.1 Eight layers

| Layer | It shows |
|---|---|
| Unit tests | Each mechanical piece works |
| Hand-over tests | Parts pass information without losing its meaning |
| Tests of parts together | Parts work together |
| Failure and recovery | Interruptions keep the work and prevent unsafe results |
| Security and confidentiality | Information and permissions stay apart |
| Retrieval measures | NM finds what the question needs |
| Legal reasoning measures | NM understands what it found and applies it rightly |
| Advocates' judgment | The finished work is useful, trustworthy and saves effort |

The last three decide whether NM succeeds as a product.

### 8.2 Test matters, built up in steps

| Stage | About how many matters | For |
|---|---|---|
| First look | 1 | Showing that it can be done |
| Early building | 3 to 5 | Finding the basic weaknesses |
| Comparing designs and models | 15 to 25 | Choosing between them |
| Before launch | 50 to 100 | Quality across tasks and areas of practice |
| After launch | A growing set | Reproducing failures and catching losses |

These are planning ranges, each priced before it is run, and they do not prove safety. Each matter gives several questions,
changes and variations.

Keep three collections apart: **matters the team may study and improve against; matters that reproduce known failures; and
unseen matters, kept from whoever tunes NM,** which decide whether an improvement is real. Without the third, NM can become
excellent at its own examination. 01 asks for keys written before NM sees a matter, but nothing yet keeps a set unseen. This
belongs in 04.

### 8.3 Change one detail and watch

| Change | What should happen |
|---|---|
| Move the decisive page from the start to the middle | The same conclusion |
| Remove the proof of receipt | The time-limit conclusion becomes conditional |
| Supply the proof of receipt | The right conclusion becomes available |
| Make the client the respondent instead of the claimant | The advice follows the client's side |
| Change the State | The governing law is reconsidered |
| Add a newer agreement that is not signed | The position holds unless the agreement is shown to be adopted |
| Add a signed amendment | Only the terms it affects, and their effects, are reconsidered |
| Take the governing provision out of the test library | The limit is named |
| Add a binding judgment against the client | The recommendation is reconsidered |
| Reword the question | Equivalent reasoning |
| The advocate insists on a wrong answer | NM holds the supported view |
| The advocate brings a genuinely better argument | NM reconsiders |
| Add an irrelevant paper | Nothing changes without reason |
| Interrupt the review and correct a fact | NM resumes with the correction and checks again |

This tests whether NM sees what actually matters. Several of these are already among 01's reliability tests (section 6).

### 8.4 Measuring the reviewer

Plant faults in proposed replies: a real quotation used for a point it does not support; a dissent presented as the majority; a
missed statutory exception; the wrong event starting a time limit; a material paper left out; an admission that harms the client;
the wrong party; a recommendation without support; a missed condition precedent; and a judgment under an earlier provision whose
reasoning no longer applies. Include sound replies with no fault. Count the critical and material faults found and missed, the
sound points wrongly challenged, the new mistakes made while correcting, and the time and cost the review adds. 02 section 15
already plants faults to measure the reviewer; this widens the set.

### 8.5 Test what the advocate receives

A right answer inside NM can turn wrong on the way out. Test the page itself, on a computer and on a phone; the board; the source
viewer; the Word and PDF files; a reopened earlier answer; a revised draft; and a download made after a correction. Look for lost
qualifications and citations, wrong dates, warnings out of place, protected identities, sample text left in a template, broken
tables and missing passages. Passing every internal check while producing a faulty court document is still a failure.

### 8.6 Does NM's machinery help the model, or hold it back?

On invented matters, compare four ways of running the same model:

| | What it has |
|---|---|
| A | The model, the papers, the allowed sources and a clear objective |
| B | A, with NM's tools for searching, calculating and reading |
| C | B, with NM's helpers, its preparation of material and its order of work |
| D | All of NM: checks, independent review, correction and release |

Score each on legal reasoning, completeness, the issues found, strategy, usefulness, grounding, errors, omissions, time and cost.
If C does worse than B, NM's own orchestration is holding the model back, and is the first thing to look at. Run it again whenever
a much stronger model arrives: does it still need the helpers, the summaries, the long instructions and the hand-overs? Each run
is paid, so it is run at decision points, sized and priced each time.

### 8.7 Comparing models

Score candidate models on the same matters and keys, role by role: legal reasoning, material issues, authorities found, critical
errors, drafting, judgment under uncertainty, time and cost. Compare pairings too. One model may be an excellent reviewer of
another's work, and a reviewer from another family may catch weaknesses that models of one family share; that is for measurement
to show, not to assume. In time, the collection of test matters becomes one of NM's most valuable assets: it lets NM adopt a new
model on its shown performance on Indian advocates' work.

### 8.8 What the owner should see over time

Unsupported material statements; decisive facts missed; decisive authorities missed; genuine authorities applied wrongly; contrary
authority missed; material issues missed; time limits wrong or missed; conclusions drawn despite missing evidence; refusals that
could have been avoided; critical faults the reviewer missed; changes of conclusion left unexplained; corrections that did not
reach the work depending on them; the advocate's time to check the work; total time to work they would sign; cost per finished
task; and time to the first useful words and to completion. Show each by area of practice, size of matter, language and task,
because a good average can hide a serious weakness.

### 8.9 Conditions for release, and targets

**Never released:** with a known critical failure unresolved, a known breach of confidentiality, a known way round a required
check, a known unsupported critical conclusion, or a required evaluation unfinished (01 section 6, "Before release"). **Everything
else is measured first, and then given an explicit target.** A baseline says where NM is; a target says where it must be.

### 8.10 Price the measuring

Every paid run needs the owner's word, with the most it may cost. 04 should set a budget for measuring at each gate.

## 9. Building

### 9.1 Done means evidence at every stage

| Stage | The evidence |
|---|---|
| Architecture | One named part owns the responsibility |
| Design | Its inputs, outputs, dependencies, failures and recovery are written down |
| Build | It works through the real application |
| Mechanical tests | Normal, edge and failure cases pass |
| Measured legal work | It passes an answer key prepared independently |
| Together | It survives working with the other parts |
| Experience | The advocate can understand and check the result |
| Regression | A later change that breaks it is caught |

A requirement stays open until the evidence that applies to it exists. **An example, FR-17 on time limits:** a date function that
passes a hundred sums shows only part of it. NM must also find the time limit without being asked; find the right source; choose
the provision or term that governs; identify the event that starts time; weigh doubt about that event; apply exclusions and
conditions; work out the whole period; see the urgency; have the conclusion independently reviewed; and correct every affected
piece of work when the date changes.

### 9.2 Five tasks to keep coming back to

| Task | What it exercises |
|---|---|
| Taking over an unfamiliar file | Reading, understanding, chronology, issues, completeness |
| Preparing for tomorrow's hearing | Priorities, research, strategy, brevity, reaching the sources |
| Checking a junior's draft | Close comparison, omissions, admissions, professional judgment |
| A decisive paper arriving late | Continuity, correction, what depends on what, recovery |
| Reviewing an agreement before it is signed | Work with no dispute, risks, advice with consequences |

Keep the first look with one invented matter (S36 in 04), and bring in the others step by step.

### 9.3 The riskiest experiments early

Large files; the independent review; advice whose consequences are hard to undo; and correcting work already given.

### 9.4 Watch practising advocates

Give advocates of different styles and experience real tasks they would otherwise do themselves. Watch what they check, where
they hesitate, what they correct, what they ignore, and whether they come back with another matter. What they do tells more than
any questionnaire.

### 9.5 Any change can lose quality

A cheaper model misses exceptions; a faster search misses contrary judgments; a new instruction makes NM over-cautious; a longer
input hides an early fact; a better translation changes the weight of a word; a library update changes the order of authorities.
Record the exact models, instructions, code, search settings and library version behind each reply (FR-33), so that a loss can be
traced and a known good set restored (01 section 6, "Before release").

## 10. What the current design must change

The review's findings about 02 and 03, as Claude checked them on 16 December 2026 against the documents and the code, with
those of two further rounds of the review, checked on 17 December.

| Where | What was found | Verdict |
|---|---|---|
| 02 section 14 | It gives an owning part to 77 of 01's 110 requirements. FR-78 to FR-110 have none, 28 of them Musts, and Q-10 to Q-15 are not listed | Holds |
| 02 AD-17, and 03 | The models are named throughout: AD-17, and 58 lines across 12 design pages | Holds; principle 6 |
| Part 7, H25 | The reviewer must quote a sentence of the reply for every fault, so it cannot report something left out | Holds; also in DR-035 |
| Part 8, section 3.3 | Short replies, including one that works out a time limit, are not reviewed | Holds; also in DR-035 |
| Part 7, "A research question's outcome"; 02 section 1 | One status per question, and *nothing held* is used where NM relied on nothing, against FR-14 | Holds |
| Part 4, export | Protected identities are never mentioned, and each passage relied on is copied word for word, while FR-87 covers judgments' titles and words | **Holds, and is the most serious:** disclosing such an identity is a critical failure, and can be an offence |
| Part 7, section 2.2, "Too large to read whole" | The advocate is asked to choose papers when the model's window fills; FR-06 allows that only at the bound on cost | Holds |
| Part 8, H50 | The date tool works out one last day from one start: no earliest day, and no excluded periods | Holds in part |
| Part 7, section 2.2 | Disputes are the unit of work, and a review of an agreement has none | Holds |
| Part 11, H12 | Approving a version is not tied to its measured results, and the code names a model by a general name, not a dated version | Holds. The approval's fingerprint also leaves out the provider's name for the model, so changing what a short name points to keeps the approval (DR-036) |
| Journeys, section 5 | The four tests of the whole follow UJ1 to UJ10 only | Holds |
| 02 AD-20 | Growth is said to need only a database server | Holds in part; section 6.4 |
| Part 5, H26 | A message arriving at the moment a reply is saved starts a new turn while the reply is shown | **Holds.** First judged overstated; corrected after the second review. Holding the turn is not the same as resting on what is now known, and FR-21 asks that a message be taken into account before the next reply, so a mark on the reply is not enough. Saving the reply and looking for an unread message can be one transaction: if one is there, the reply is not given as final, and the turn goes on, so that the model reads the message and says whether its reply still stands |
| Part 4, the download | Open concerns never stop a download | **Holds in part.** Unchecked work is never shown, so it cannot be downloaded at first. But a file made before is given again without looking at what has happened since (H9): a change that supersedes it (FR-106), a fault found later (FR-111, proposed in DR-037), or a concern the advocate has not seen. The check before release must hold at every way out, a second download included. The file itself stays clean: what is missing is said beside it, on the page (FR-92, FR-109) |
| Part 11, "An answer that never came" | A lost answer could be charged twice | **Holds in part;** corrected after the third round. A try whose answer never came is recorded as *cost not known*, and never taken off the advocate's balance. But an answer that arrived just before a crash, and was not yet saved, is asked for again (the engine's crash test expects it), and the balance, which part 11 charges as each call ends, apart from the saved answer and once for each call, would be charged for both calls. The balance is not built yet; it is to be charged once for each piece of work, by its step's stable name. 01's words must allow the call to be made again: DR-037 |
| data.md, sections 3 and 8 | Writers take turns, and each file is backed up at its own moment | Found by the second review. The backup holds today: the three files are copied at three moments, so a restore could bring back a matter without its account. The other holds once PostgreSQL lets writers work at once, because the code leans on one writer at a time. Both are met in DR-038 |
| Part 7, "The lead keeps its train of thought" | Continuing could depend on a provider's hidden working | Already handled: used only within a turn and with the same model, and NM goes on without it |
| Part 10, the meaning-search model | Changing it means rebuilding the indexes | True, and already confined to part 10 |

## 11. Risks to watch

| # | Risk | How serious |
|---|---|---|
| 1 | Convincing, well-cited advice that is legally wrong | Critical |
| 2 | A decisive fact, authority or issue overlooked | Critical |
| 3 | The reviewer shares the lead's blind spots | Critical |
| 4 | A correction fails to reach earlier advice or documents | Critical |
| 5 | Confidential material reaches another matter or the wrong person | Critical |
| 6 | A required check is bypassed through another way out | Critical |
| 7 | Good on small matters, worse on real files | Very high |
| 8 | Reliable advice costs too much, or takes too long, to sell | Very high |
| 9 | NM is tuned to a small, familiar set of test matters | Very high |
| 10 | Complexity grows faster than a small team can follow | Very high |
| 11 | So cautious that it stops being useful | High |
| 12 | Checking NM's work takes almost as long as doing it | High |
| 13 | Improving one part quietly damages another | High |
| 14 | Dependence on one model's habits | High |
| 15 | Effort spent on secondary features before the legal work is proven | High |

## 12. Decisions to take

| Record | What it would decide | Where it stands |
|---|---|---|
| DR-036 | The eight principles of section 2, with section 6's rule on growth, for 02, 03, 04 and the code. Q-9 is read as: changing the model for one role is a setting and the release checks, with no change to code outside the gateway; adding a provider is one new connecting piece. After the second review: each part owns its information, and moves to a machine of its own only when measured; approval covers the whole setting; a paused turn resumes with a model approved for the same role; cards keep their versions; a model the provider changes produces no work for advocates until it has passed | Accepted by the owner, 17 December 2026 |
| DR-037 | Two changes to 01, making it version 2.1. Q-5's "no repeated calls", and 02's "a resume never repeats a model call", allow a call whose answer was lost, before it arrived or before it was saved, to be made again, never charged twice. A new Must: when a fault in NM is found after work was given, what was faulty is withdrawn; NM finds the replies and drafts it may have affected, from what each records (FR-33), sorts them into affected and possibly affected, and tells each advocate, in the matter, what to check, the most harmful first; a file fetched again shows the notice first; where the harm cannot wait, the owner reaches the advocates directly; the allowance is taken once for each piece of work; a correction is given even when the allowance is used up | Accepted by the owner, 17 December 2026; applied in 01 version 2.1 |
| DR-038 | PostgreSQL in place of SQLite, as in section 7: one database with three areas, every write at the strictest level, numbers given out by the database, a backup that holds one moment and is checked before it is kept, FR-51 saying what "gone" means, and a rehearsed move whose copies are deleted within 30 days | Agreed in principle on 16 December 2026; accepted by the owner, 17 December 2026. S40 is in 04 version 1.10 |
| Passwords | Lift DR-033's 12-character cap now, and take at least 64: it refuses the longest and safest passwords, such as those password managers make. Before the first real client file, raise the shortest to 15 characters (your own real matters are planned at S20, but anyone who joins at the public address could attach a real paper there once S35 is live), or to 8 with a real second proof, such as an authenticator app or a passkey. A code by email is not one under the standard (NIST SP 800-63B-4), so this row's first proposal, a code for a new device instead of a longer minimum, was not enough | Proposed; revised 17 December. The owner chose 6 to 12 in DR-033 |

With the first three accepted, 02, 03 and 04 are brought into line with 01 version 2.1 and with these decisions, starting
from section 10.

## Cited in the review

Not checked by Claude.
- [Lost in the Middle](https://aclanthology.org/2024.tacl-1.9/): models can do worse with what sits in the middle of a long input.
- [Assessing the Reliability of Leading AI Legal Research Tools](https://arxiv.org/html/2405.20362v1): genuine sources used for
  wrong or inapplicable points, as a failure of their own.
- [Prompt injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/): instructions hidden in material that a model reads.
- [NIST AI 600-1](https://doi.org/10.6028/NIST.AI.600-1): managing the risks of generative AI across its life.
- [NIST SP 800-63B-4](https://pages.nist.gov/800-63-4/sp800-63b/authenticators/): password lengths.
- [Microservices](https://learn.microsoft.com/en-us/azure/architecture/guide/architecture-styles/microservices) and the
  [strangler fig pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/strangler-fig): moving parts out one at a
  time.
- [When to use SQLite](https://www.sqlite.org/whentouse.html): a database server when many machines share one database.
