# Nimble NM: what was removed, and how the engine stands against your principles

14 December 2026, branch `nimble_NM` (decision D521, plan row R0.80). Written for the owner.

## Your principles, as this review reads them

- The models do the thinking: they understand the matter, the disputes, the facts and the law, check their own work against
  the sources and correct it before moving on (your standing rule of 13 October 2026).
- Nothing is written that fights the models' natural abilities: no rigid micro-rules, artificial caps, keyword lists,
  bookkeeping duties, extra calls or repeat passes (13 October; D486).
- Code does only what is mechanical, afterwards: exact quotations, labels that exist, arithmetic, permissions, saving.
- Anything more is built on top, as it is needed.

## What was removed

Measured, not guessed: every import was followed forward - at the top of each file, inside functions, and modules named in
strings - from the server, the step worker, the corpus jobs, the operations scripts and the developer tools. Of 183 modules
under `nm/`, 38 were reached by none of them.

| Removed | Why |
|---|---|
| The old engine's archive, `nm/Archives/old_engine` (32 modules) | Nothing reaches it |
| The old engine's tests, `tests/Archives` (219 files) | They test only the archive |
| `nm/engine/loop.py`, `nm/engine/held_law.py` and their test | The 8 December loop, replaced by the lead |
| Nine words to the model that only that loop used | Unused; no word a live agent is given changed |
| `nm/core_engine/estimates.py`, `tentative.py` | Only the old engine called them |
| `nm/shared/gates_contracts.py` and its five tests | The old engine's registry of 45 "gates"; the new engine consults none |
| `docs/proposed` (685 files) and the tool that wrote them | Drafts of 17 Nov exported from the old plan, never adopted |

In all, 952 files deleted. One module nothing reaches is kept on purpose: `nm/shared/model_replay.py`, which the model-adapter
tests use to record and replay calls.

Moved, not deleted: the law-store helpers in `nm/Archives/legal_brain` are live (four corpus jobs and 15 test files use them), so
they now live in [pipeline/law_store](../pipeline/law_store), beside the jobs that use them. There is no archive folder left
under `nm/`.

## Where the engine follows your principles

- **The models think, work and check.** Every agent's words open with the shared instruction to think the work through, do
  it, check it against the papers and passages and correct it ([instructions.py:29](../nm/engine/instructions.py#L29)).
- **Purpose, not procedure.** The lead, search agent, opposing counsel and reviewer are each told what they are for and what
  good work looks like, in plain words ([instructions.py:32](../nm/engine/instructions.py#L32) onwards). The search agent
  chooses how to search - by meaning, by exact words, by provision, by citation - and when it has enough.
- **No keyword lists, no matter types.** No word or code branches on a kind of matter, a topic or a keyword. Which law
  applies, what the disputes are and what matters is left to the models.
- **Code checks only what is mechanical.** A cited passage was given; a quotation is word for word; a time limit's working
  adds up; a figure or date is on the page cited or its working is shown; a question carries no link and asks for no
  password; NM never claims to have filed or sent anything; none of NM's internal field names reach the advocate
  ([checks.py](../nm/engine/checks.py)). Each fault goes back to the model to correct, at most twice, and what still fails is
  shown held back with the reason - nothing is silently dropped.
- **Legal identity is exact.** An Act is found by its exact name or a checked short name; a judgment by its exact citation or
  recorded name; never a near match ([library.py](../nm/engine/library.py)).
- **One independent review.** A second call reads each message against the whole conversation, the papers and the law, as
  the other side would ([instructions.py:70](../nm/engine/instructions.py#L70)).

## Fixed in this pass

- **The engine took today's date from the machine, not from India.** Five modules used the machine's own date; on a server
  keeping UTC, every time limit worked out after 18:30 would have been a day off. All five now use the project's one forum
  clock ([turn.py:135](../nm/engine/turn.py#L135), and the same line in lead, search agent, counsel and review). An existing
  check found it once the clean-up let it run over the new engine.

## Where the engine works against your principles, or risks it: proposals for your word

These change words you approved, so none is changed without your yes.

1. **The case file is written twice on every move (the biggest).** Every move the lead makes must also carry a full case-file
   entry for each dispute it touched: thirteen required parts - requirements, strengths, weaknesses, the other side's points,
   what will decide it, what to get, and more ([instructions.py:155](../nm/engine/instructions.py#L155), required in all
   seven moves). The findings message says the same things again in prose. That is a bookkeeping duty: it costs output
   tokens and time on every move, and the two versions can disagree, which the review then has to check.
   *Proposal:* the lead writes its analysis once, in the case file, and the message to the advocate is rendered from it - or
   the case file is asked for only where the lead's view of a dispute has changed. Either needs your word because the board
   (frozen, D60) shows the case file.

2. **Fixed move limits.** The lead must speak to the advocate after 12 moves without doing so
   ([lead.py:47](../nm/engine/lead.py#L47)); a search agent hands back after 20 moves or 150,000 tokens of reading
   ([search_agent.py:32](../nm/engine/search_agent.py#L32)); opposing counsel has the same. These are guards against a
   runaway loop, which is code's job, but they are also fixed counts of the kind you ruled out for research ("no spirals",
   but no fixed counts). They are marked provisional until R10.1 measures real turns.
   *Proposal:* keep them only as safety stops set well above what the paid run shows normal turns use, and tell the model
   nothing about a count until one is actually reached.

3. **"Five to ten plain lines".** The read-back and the full advice ask for what NM understood "in five to ten plain lines"
   ([instructions.py:197](../nm/engine/instructions.py#L197), [:243](../nm/engine/instructions.py#L243)). A small
   micro-rule; a long matter may need more, a simple one fewer.
   *Proposal:* "briefly, in plain lines".

4. **Figures must be on a cited page or show their working.** Mechanical and right in principle
   ([instructions.py:485](../nm/engine/instructions.py#L485)), but it could hold back a figure an advocate would accept
   (for example "three months' rent" without the sum). *Proposal:* watch it in the paid run before changing anything.

Not a breach, kept deliberately: "never supply the law from memory" ([instructions.py:23](../nm/engine/instructions.py#L23)).
It limits a natural ability on purpose - NM's law comes only from the held library - and is the product's grounding rule.

## Old but live: the next clean-ups

These are reached by the server today, so removing them changes what the product does; each belongs to a later piece.

- **Routes and page controls of pieces not yet rebuilt** (go-ahead, guided intake, answers in a window, Steer, Discard,
  queued messages): the server refuses them in plain words; the page still shows some controls. R7 and R8.3.
- **The saved matter record still carries the old engine's fields** (`nm/advise/`, `nm/work_the_file/`): reading conversations
  saved before needs them. Slimming it waits on what is decided for old conversations.
- **Comments that name modules deleted in October** (mostly in `nm/shared/text_contracts.py` and
  `nm/work_the_file/matter_contracts.py`): harmless, but noise.
- **Older tests that guard old-product server features still served**: kept while those features live.
- **The dated documents** (`docs/BASELINE.md`, `DEFECT_SHAPES.md`, `GOLDEN_SET.md`, `LIMITATION_SCENARIOS.md`) describe the
  old engine's measurements; kept as history.

## How this was checked, and what was not

Checked offline on `nimble_NM`: every kept module (157) imports; nothing under `nm/` is unreached except the adapter tests'
replay double; all 4,081 kept tests are collected with no error (none imports deleted code); 1,045 tests of the engine, the
server, the store, the layout and the law store pass (3 skipped), after fixing the date defect and two lists that named things
deleted; the check that every sweep has a working control passes too.

Not run: the corpus jobs themselves (long jobs, yours to run), the browser journeys, and any paid run. This review reads the
words and the code; whether the models behave as intended is measured by the first paid run.
