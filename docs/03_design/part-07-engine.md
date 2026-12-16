# 03 Design: part 7, the engine

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026, as version 1.0 ([DR-024](../decisions/DR-024-design-accepted.md)); its words are draft 0.8's. DQ-4 accepted ([DR-011](../decisions/DR-011-engine-decisions.md)); DQ-23 accepted ([DR-018](../decisions/DR-018-late-papers-restores-last-days.md)). H17 says what a pointer to later treatment amounts to ([DR-019](../decisions/DR-019-reuse-connections-and-agreeing.md)) |
| Date | 16 December 2026 |
| Part of | [03 Design](README.md) |
| Built on | 02 sections 3 to 6, AD-1 to AD-6, AD-9, AD-16, AD-17; DR-011 |

*Why this part exists: this is where the legal work happens. Everything else in NM exists to give the engine what it needs,
keep what it does, and check what it says. Its design follows the owner's rule of 15 December 2026: the models are given
the matter and the tools, and are left to think; code holds only what code must act on.*

## 1. Purpose

- **It owns:**
  - the agent team: the lead, the search agents, the other-side tool and the reviewer (02 section 4);
  - each role's instructions, as files in the code that the owner approves (FR-36);
  - the handshake for every order from the lead, and the research ledger, kept by code (02 section 5, AD-9);
  - the loop that makes a reply safe before it is shown: draft, check, correct, review, correct, check (02 section 4).
- **It never:**
  - does anything beyond reading, asking the advocate and writing the reply (AD-6);
  - shows a reply that code's checks have not passed;
  - sets a research outcome's status from a model's words. Code sets it from what happened (AD-9);
  - reaches the store or the outside except through their cards.
- **It runs in the worker program,** inside a turn the turn runner started (H15).

## 2. How the engine works

This is the heart of the part, so it comes before the cards.

### 2.1 The lead works in rounds

- **A round is one call to the lead** (Luna), with its view and its tools.
- In each round the lead does what it judges the matter needs. It may:
  - read a provision or passage exactly;
  - send questions to search agents;
  - ask for the other side's case;
  - open an item in the advocate's own folder;
  - ask the advocate something;
  - search the web, when the advocate has asked for it;
  - or hand in its reply.
- **The lead decides when it has enough.** There is no fixed number of rounds or searches. Code holds only the safety stops,
  which the lead is never told of (AD-8).
- **Each round is a step,** with a stable name such as *lead, round 3*. It is saved as it finishes (H28), with any orders it
  gave, before any of them runs (02 section 7, rule 1).
- **Before each round, code adds any message that arrived meanwhile** (H16). The lead reads it with everything else, and
  says where it differs from a paper (FR-21, AD-13).
- **The lead thinks, acts, checks itself and revises.** It can read its own draft back, and research again, before it hands
  in. Code's checks then look at what it handed in (section 2.4).

### 2.2 What the lead is given: its view

| What | From |
|---|---|
| Its instructions, the approved version | The installed code, checked by the gateway (FR-36) |
| Today's date in Indian time; the library's version, and up to what date the held law is current (FR-41) | Shared clock; authority sources |
| The matter's papers: each page's text with its D label, saying how it was read (its own text, read by the model, or translated: FR-38), all inside a block marked as evidence (FR-04) | Matter store (H44) |
| The papers that cannot be read, or are waiting, by name, with the reason; and for one read in part, which pages are missing. The lead never goes on as if they did not exist (Q-3) | Matter store (H44) |
| The conversation: every message and earlier reply, with its M label | Matter store (H44) |
| The dispute list: each dispute's X label, name, latest standing sentence (AD-16) and the last days that now hold for it; and those that hold for the matter as a whole (DR-018). One that the lead has named but no reply has added yet is marked *proposed* | Matter store (H44) |
| The research ledger (AD-9), each answer with its date and the version of the library it was found in. "Nothing held" from an earlier library may no longer be true | Matter store (H44) |
| The list of the advocate's own items: each one's name and when to use it (FR-69) | Matter store (H44) |
| Within the turn: its earlier rounds, with its own working from each; the results of its tools; and the new messages | The turn's saved steps |

**Too large to read whole (FR-06).** Code measures the view before the first round. If the papers would fill more of the
model's window than the setting allows (section 6), the papers are given as a list, with each one's pages and size, not
their text. The lead then asks the advocate which to work from. When the advocate has answered, the lead names those papers
in its hand-in, and code records them with the matter (H26). From then on the view holds those papers whole and the others
by name. Nothing is ever cut or summarised without the advocate knowing.

**The lead keeps its train of thought.** NM asks the provider to keep nothing (Q-2), so the provider cannot remember how the lead reasoned in its last
round. Without that, each round would begin its thinking again, slower and at more cost. So the provider hands the model's working back with each
answer, locked so that only its own models can read it. NM saves it with the step and sends it with the next round.
- It is sent only within the turn, to the same model. The same holds for a search agent's rounds.
- If a turn resumes and the provider no longer accepts it, the round goes on without it. The replies, orders and results are all there.
- NM cannot read it, and shows it to no one.

**Order, for cost and speed.** The view is put together in the same order every round, the parts that do not change first:
the instructions, the papers, the conversation; then the dispute list, the ledger, and what is new. The provider can then
reuse the unchanged part from its short-lived cache, which costs a tenth as much and is faster (measured on the earlier
engine, 2 November 2026). Whether that cache fits "the provider keeps nothing" (Q-2) is confirmed from the provider's terms
before launch.

### 2.3 How sources are cited

- The lead and the agents cite a source by its label in square brackets, as *[D3.12]* or *[J4.17]*. A quotation is the words
  in quotation marks, followed by its label ([shared.md](shared.md), section 3).
- That is the only form asked of them. The rest of what they write is theirs, in plain language, with no headings or
  layout imposed.
- Labels are written in every reply and every draft. How they are shown is for the screens and export: as citations in a
  reply, and as sources beside a draft, left out of its Word file (FR-45; [part-04-export.md](part-04-export.md), section 3.3).
  In a draft, the lead therefore names each authority in the draft's own words, as a court document does, with the label
  after it.
- Headings, lists and tables are the lead's choice. How each will look to the reader is in [shared.md](shared.md), section 9.
- In a draft, a fact NM does not have is a blank, written as *[blank: what is missing]*, which export shows plainly
  (FR-46).

### 2.4 Making the reply safe (FR-25; 02 section 4)

1. The lead hands in its reply (H15's output).
2. **Code checks it** (H24). Faults go back to the lead in plain words, each with its place, as the next round. The lead
   reworks the reply, and code checks it again. This repeats up to a set number of times (section 6).
3. **Review, if code says so.** Code's checks decide from the reply's form and the changes to the dispute list, never from
   its wording (AD-3). Terra reads the reply once (H25).
4. **The lead answers each fault Terra found,** in one round: it corrects it; or withholds the point with a plain note; or,
   where it holds that the point is right, keeps it (DQ-4, DR-011). Its hand-in says which, for each fault (H15). Beside a
   point it kept, code shows Terra's concern to the advocate, as a note (part 8, section 3.2). A fault is never dropped
   unseen, and a real disagreement is put to the advocate to judge.
5. **Code checks the corrected reply again.** What still fails is withheld by code, with a plain note in its place (FR-25).
6. **One last look at the inbox** (H16). The checks and Terra's reading can take minutes, and the advocate may have written meanwhile.
   - If nothing came, the reply is saved as it stands.
   - If a message came, the lead reads it before anything is shown (FR-21), and hands in again. If it hands in the same words, they are
     saved. If not, it is a new reply, and goes through these steps from the first, Terra's reading included where FR-25 names it.
     *Why Terra reads again: a corrected date can change the whole advice, and FR-25 asks that full advice be read before it is shown.*
   - If a paper came with it and is still being read, the reply waits until it has been read, or is marked with why not, as a turn does at its
     start ([part-06-turn-runner.md](part-06-turn-runner.md), section 4).
7. **The reply is saved** (H26), and only then shown.

### 2.5 Research (the handshake, 02 section 5)

1. **Order.** In a round, the lead sends one or more questions (H17). Each names its dispute, and says what must be
   established, the facts it turns on, and any leads.
2. **Receipt.** Code checks each order on its own (section 3, H17). A refused order comes back to the lead in the next round
   with what failed; the orders that fit still go ahead (S1).
3. **Work.** The accepted orders run side by side, each as a search agent (Luna) with read-only tools (H19, H20). Each
   agent's rounds are steps, saved as they finish.
4. **Hand-back.** The labels relied on, why each matters, and what was not found or not read.
5. **Validation.** A label the agent was never shown, or a quotation that does not match, goes back to the agent once, with
   what was wrong. What is still wrong is then dropped and recorded.
6. **Outcome.** Code sets the status (section 4) and writes the ledger (H28).

The lead does not wait for every agent before it can work. When the first hand-backs are in, the next round starts; the
others join the round after they finish. *Why:* one slow question should not hold up the matter.

## 3. Cards

Every card here is at version 1. When a card is given to a model as a tool, its Purpose and Input are what the model reads,
written as plain explanations with an example ([shared.md](shared.md), section 7).

**H15. Run the turn**

| | |
|---|---|
| Used by | Turn runner |
| Purpose | Do the matter's work for this turn: understand, research, ask and answer. |
| Input | The turn *(strict)*. The engine reads the matter itself (H44). |
| Task | Runs the lead's rounds (section 2.1) and the reply's safety loop (section 2.4). Asks the turn runner before every step (H49). |
| Output, the lead's hand-in | **The reply** *(free)*, citing labels (section 2.3). **Its form** *(strict)*: read-back, short answer, full advice, chronology or draft (FR-26, FR-27). **Each draft it writes,** apart from the reply's words: its name and its full text *(free)*, and the template used, a paper's D number or a file of a folder item, or none, and the earlier draft it revises, by its M number and its name, or none *(strict)*. **The matter's name,** with the first reply *(free)*: a few words the advocate will know it by. **Changes to the dispute list** *(strict)*: a dispute added, by its X label or, if it has none yet, its name; removed; or redefined with its new name. **For each dispute it discussed:** its X label and the sentence in the reply that says where it now stands, quoted *(strict)* (AD-16); and the C labels of the worked-out last days that now hold for it, or *none* *(strict; DR-018)*. **For the matter as a whole:** the same, for a last day that belongs to no one dispute, such as the one for filing a written statement. The board shows these and no others, so a last day replaced by a correction is simply no longer named. **The folder items it used** *(strict)* (FR-69). **The papers to work from**, once settled (FR-06) *(strict)*. **After a review, for each of Terra's faults:** corrected, withheld or kept *(strict)*, and for one it keeps, why *(free)*, which is saved for the measures on test matters (DR-011). |
| Failures | Any code from the steps it runs. `model.output_did_not_fit` when the hand-in's strict fields do not fit, after one round to correct them. |
| Side effects | Saves its steps (H28), its questions to the advocate (H27) and the reply (H26). |
| Bound | The turn's safety stops (part 6). |

**H17. Research a question**

| | |
|---|---|
| Used by | The lead, as a tool |
| Purpose | Send one question about one dispute to a search agent, who finds the held law for it. Several can be sent at once, and they run side by side. Use it for anything that needs searching; to read a provision you can already name, read it exactly instead (H20). |
| Input | **The dispute** it serves, by X label, or by name if it is a new one *(strict)*. Code gives a new one its label at once (H23), and tells the lead. **The question**, **what must be established**, **the facts it turns on**, and **any leads**, such as an Act or judgment already in mind, and the date that matters for the law in force (FR-41) *(all free, in the lead's own words)*. Example: *X2. Whether the tenant's notice was valid when served by email; must establish whether the lease's notice clause allows email; facts: the lease of 2019 requires notice "in writing"; the notice was emailed on 3 March 2025; leads: the Transfer of Property Act, section 106.* |
| Receipt | Code checks that the dispute exists and that the question is not empty. Labels named in it must be ones the lead was given. Anything else is the lead's to judge. |
| Task | The search agent (Luna) searches the library and the admitted documents with its tools (H19, H20), and decides how to search and when it has enough. It is given its order, and not the papers. |
| Output | **The labels relied on** *(strict)*, each with **why it matters** *(free)*. For a judgment that came with a pointer to later treatment, **what the later passage says of it** *(free)*, with that passage's label *(strict)* (FR-13, DR-019). **What was not found, and what was not read** *(free)*. The order's outcome status is set by code (section 4). |
| Failures | `handover.refused` (the order did not fit, with what failed). `agent.code_error`. `library.unavailable`. |
| Side effects | Its rounds and hand-back are saved (H28), and the ledger is brought up to date. |
| Bound | A safety stop on the agent's rounds, never mentioned to it. When reached, the outcome is *cut short*. |

**H18. The other side's case**

| | |
|---|---|
| Used by | The lead, as a tool |
| Purpose | Ask for the other side's best case on one dispute, argued as their counsel would, from what has been found so far. Use it when the advice must weigh what the other side will say (FR-15). |
| Input | **The dispute**, by X label *(strict)*. **How the lead states the dispute** *(free)*. **The labels to argue from**: pages of the papers and passages found *(strict)*. Code puts each label's text in front of the tool. |
| Task | One call to Luna (AD-4). It does no research of its own. |
| Output | **The arguments** *(free)*, citing only the labels it was given. |
| Failures | `handover.refused` (unknown dispute or label). `model.output_did_not_fit` (a label it was not given). |
| Side effects | Saved as a step (H28). |
| Bound | One call each time the lead asks. |

**H25. Review a reply**

| | |
|---|---|
| Used by | Code's checks, for a reply FR-25 names |
| Purpose | A careful senior's reading of the reply, and the other side's, before it is shown: misstatements, omissions, framing, contradictions (02 section 4). |
| Input | The reply *(free)*. The whole conversation, the papers, the research ledger, and the text of every passage the turn relied on. |
| Task | One call to Terra (AD-3, AD-17), which reads with the same freedom as the lead. |
| Output | **Faults**, each with **the sentence it is about**, quoted *(strict, checked to be in the reply)*, **the label it concerns**, where there is one *(strict)*, and **what is wrong** *(free)*. Or none. |
| Failures | `model.output_did_not_fit` (a quoted sentence not in the reply, after one round to correct it). Any gateway code. |
| Side effects | Saved as a step (H28). |
| Bound | One reading per reply. |

**Cards it uses:** H16 (the inbox), H19 and H20 (the library), H21 (the web), H22 (admitting a document), H24 (code's
checks), H26 to H28 (saving), H29 (every model call), H43 (opening a folder item), H44 (reading the matter), H49 (may I go
on?), and H50 (working out a date or an amount; part 8).

**Asking the advocate (H27).** The lead asks with a question, and may say what it would assume, so the advocate can simply
agree (FR-19). The question is shown at once, and the lead carries on with work that does not depend on it (AD-13). If it
can do nothing more without the answer, it hands in a short reply saying what it is waiting for. The answer then starts the
next turn, or joins this one if it is still running.

**Drafts.** A draft is the document alone. What the lead has to say about it, such as what is still blank, is in the
reply's words, so that only the document goes into the file (part 4). The lead drafts in the form the held law
prescribes, where it prescribes one, and in the advocate's template where they give one: a paper, or an item in their
folder (FR-45, FR-69). When the advocate asks for changes, the lead revises the draft, hands it in whole again, names the
draft it revises, and says in the reply's words what changed (FR-48). The earlier draft stays in the conversation, which is
never altered.

**The web (H21) and admitting a document (H22).** The lead names the advocate's own message, in this turn, that asked for a
search (AD-6). The search is shown to the advocate as it happens (FR-29). A result is cited by its W label, as found on the
web and not held law, and is relied on only once the advocate admits it under FR-56, when it gets an S label.

## 4. Stages and rules

**A research question's outcome.** Code sets one status for each question, from what happened, with its reason in plain
words (AD-9). Where more than one applies, the first in this list is the status, and the reason names the others:

| Status | When |
|---|---|
| *failed* | A code error in the agent, or the step was given up (part 6) |
| *cut short* | The agent reached its safety stop |
| *library unavailable* | A search could not be run. The labels it did find are kept |
| *passages dropped* | Labels or quotations were still wrong after the correction round, and were dropped |
| *nothing held* | Every search ran, and the agent relied on no passage |
| *complete* | Otherwise |

The lead and the reviewer read the statuses in the ledger. A reply cannot say "nothing held" for a question whose status is
not *nothing held* (FR-14): code's checks hold the ledger, and Terra reads it.

**Instructions.** Each role's instructions are a file in the code. They explain the job as a senior would brief a colleague,
say what each tool is for with an example, and hold no word lists, caps or rules a measured fault has not shown to be needed.
A new rule is added only with its measured reason recorded beside it. The owner approves every version (H12).

**How hard each model reasons** is part of the approved version, so it cannot change unseen (FR-36). Starting values are in
section 6.

**Stop during research.** Each agent asks before each of its steps (H49). After Stop, no agent starts another step; steps
under way finish and are saved. Continue carries on from there.

## 5. Failures

| Code | When | What happens |
|---|---|---|
| `handover.refused` | An order or tool call did not fit its card | Back to the lead with what failed; the parts that fit go ahead |
| `model.output_did_not_fit` | A hand-in's strict fields did not fit, after one round to correct | The step pauses with the reason |
| `agent.code_error` | A programming error in one agent | That question is *failed*; its siblings' work is kept (C2) |
| `library.unavailable` | A search could not be run | The question says so; the reply cannot say "nothing held" |
| Any gateway or store code | During a step | As that part's file says; usually the turn pauses |

## 6. Settings

| Setting | Starting value | Why | Measured by |
|---|---|---|---|
| Share of the model's window the papers may fill before FR-06 applies | 60% | Leaves room for the rounds, the tools' results and the reply | Test matters of growing size |
| Search agents at once, in one turn | 5 | The provider's rate limits, shared with other turns | The load test |
| A search agent's safety stop | 15 rounds | Well above a normal question | The first measured runs |
| Correction rounds after code's checks | 2 | Most faults are fixed in one | Test matters |
| How hard each role reasons | Lead: medium. Search agents: low. Other-side tool: medium. Terra: medium | On the earlier engine, high reasoning took twice the time for the same quality (November 2026) | Test matters with answer keys |
| Head start for the first of several calls that share a beginning | 2 seconds | Calls started together miss the provider's cache; a short head start lets the others use it (measured on the earlier engine, November 2026) | Cache reads per turn |

## 7. Running it alone

- **What it needs:** the scripted model (02 section 15), and the stand-ins of the matter store, the turn runner (which
  answers H49 as told), authority sources, code's checks and the gateway.
- **The stand-in it offers:** an engine that runs set steps and hands in a set reply. It can be told to fail with any of its
  codes, to hang, to take long, or to make the turn runner give up a step. The turn runner is tested against it.

## 8. Tests

**Its own logic, with the scripted model:**
- The lead's rounds are saved before their orders run; a crash at any point resumes with no call repeated.
- New messages reach the lead before its next round, and the same ones again on a resume.
- Each order is received on its own; a refused one comes back with what failed, and the rest go ahead.
- Every outcome status in section 4 arises from its cause, set by code.
- A label an agent was never shown is sent back once, then dropped and recorded.
- A reply is never shown before code's checks pass; what still fails is withheld with a note.
- Review happens exactly for the replies FR-25 names, and once.
- **A corrected date.** The lead works the last day out again and names only the new one. A hand-in that discusses a dispute and says nothing of its last
  days, not even *none*, is sent back once, as any hand-in with a strict field missing.
- **In a new matter,** the first round's questions name disputes that have no label yet. Each gets one, and each question goes out.
- A message that comes during code's checks, or during Terra's reading, is read before any reply is shown. A reply it changes is checked
  and read again.
- A paper that comes during a turn is in the reply, or the reply says why it is not.
- Every fault Terra raises is answered: corrected, withheld with a note, or kept with Terra's concern shown beside it.
- The safety stops and the agent's bound are never in anything sent to a model.
- The view is too large: the lead is given the list, asks, and later views hold the chosen papers.
- A paper with hostile words in it cannot make an agent do anything beyond its tools (FR-04, FR-23).

**Measures on test matters with answer keys** (02 section 15; paid runs on the owner's word):
- the advice against each answer key (Q-4);
- the search agents against the lead searching itself (AD-2);
- how often the reviewer catches planted faults;
- how often the lead keeps a point Terra faulted, and which of them was right (DR-011);
- the faults that code's checks alone let through, in replies outside the review list;
- the tokens labels add, and how often a label is wrong (AD-5);
- each turn's cost and time, against the safety stops.

## 9. Reuse

02 section 12 names no candidate for the engine itself. It is new. The earlier engine's lessons come in as measured facts
(the settings above, and [reuse.md](reuse.md), section 5), not as code.

## 10. Done

The part counts as built when:
- its cards work as written, checked on both sides;
- the tests above pass, the crash and resume tests above all;
- the first measures on test matters are recorded, and the owner has seen them.

## 11. Traces

| Requirement or decision | Where |
|---|---|
| FR-04, FR-23, AD-6 | Section 2.2 (the evidence block); the tools are read, ask and write only |
| FR-06 | Section 2.2, too large to read whole |
| FR-07, FR-11, AD-5 | Section 2.3; validation in 2.5 |
| FR-09, FR-15, FR-16, FR-40, AD-1 | Section 2.1; H15; H18 |
| FR-08 | The lead's instructions (section 4), which explain keeping each party's account as theirs; Terra's review; measures on test matters |
| FR-10 to FR-14, FR-41 to FR-44, AD-2, AD-9 | H17; section 2.5; section 4 |
| FR-19, FR-20, FR-21, AD-13 | Section 2.1; asking the advocate |
| FR-25, AD-3, AD-17, DR-011 | Section 2.4; H25; H15's output (the answer to each fault) |
| FR-26, FR-27, FR-45, FR-46, FR-48 | H15's output; section 2.3 |
| FR-30, AD-16, DR-018 | H15's output (the standing sentences, and the last days that hold) |
| FR-36 | Section 4, instructions |
| FR-56, FR-68 | The web and admitting a document |
| FR-69 | Section 2.2; H15's output |
| Q-7, AD-8 | Section 2.2, order; section 6 |
