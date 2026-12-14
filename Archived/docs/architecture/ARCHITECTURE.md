# Nyaymalaw (NM) architecture

| | |
|---|---|
| Status | Draft 0.1, Phase 0 (the frame). For the owner's review. |
| Date | 14 December 2026 |
| Approach | Designed from first principles. Existing code is reused only where it fits the design, and each reuse is named in Part B. |
| Decides | Nothing yet. Every statement here is a proposal until the owner accepts it (Part D). |

## How this document is built

An architecture is built from the outside in. First we agree what the system is for and which qualities matter most (the frame).
Then we design the parts and how they work together. Then we test the design on paper against concrete scenarios. Only then is a
version accepted and built in slices.

| Phase | What it produces | Where |
|---|---|---|
| 0. Frame | The problem, users, capabilities, non-goals, ranked qualities, constraints, success measures | Part A (drafted) |
| 1. Current state | What the running engine actually does, so its lessons are kept | Part B, as input |
| 2. Target design | Building blocks, the agent team, contracts, state, failures, observability | Part B (outline) |
| 3. Evaluation | Scenarios, failure table, permanent tests, evidence from runs | Part C (outline) |
| 4. Acceptance | Each decision accepted by the owner; version 1.0 of this document | Part D |
| 5. Build and measure | Thin slices, each checked; this document kept matching what was built | Outside this document |

Every design choice in Part B must trace back to something in Part A. A choice that serves no quality or capability in Part A
should not be made.

---

# Part A. The frame (Phase 0)

## A1. The problem

*Why this section exists: if the problem is stated wrongly, every later choice solves the wrong thing.*

An Indian advocate's work on a matter turns on three things. They read the papers closely, find the law that governs each dispute
(Acts, rules and judgments), and turn both into advice, drafts and dates that must not be missed. Doing this by hand is slow.

General-purpose AI assistants are fast but unsafe for this work:
- They state law from memory.
- They invent or misquote citations.
- They blur whose account a fact is.
- They say little about what they did not check.

One wrong citation or one missed limitation date can harm a client and damage the advocate's standing before the court.

**NM's purpose.** NM works a matter with the advocate as a careful senior colleague would:
- It reads everything.
- It finds the governing law in a library of held law.
- It gives advice the advocate can act on.

Every point of law and every fact can be traced to its exact source, and every gap is stated plainly.

## A2. Who it serves

*Why this section exists: different people need different things from the system, and some are affected without ever using it.*

| Who | Relationship | What they need from NM |
|---|---|---|
| The advocate | Primary user | Sound, sourced advice and drafts; plain questions when NM needs something; no lost work |
| The advocate's client | Affected, never a user | Their confidential papers protected; advice that holds up |
| The owner and operator | Runs and governs NM | Control of model instructions and spending; evidence of quality; a diagnosable record when something fails |
| The other side and the court | Affected, never users | Nothing from NM directly, but NM's citations will be tested before them, so they must hold |

## A3. What NM must do (capabilities)

*Why this section exists: these are the system's jobs. The design must give each job an owner.*

| # | Capability |
|---|---|
| C1 | **Take in a matter.** The advocate's messages and papers (PDFs, scans, photographs, voice notes), across a conversation that may run for days. |
| C2 | **Understand it.** The facts, each with its source and whose account it is; what is in dispute; what the advocate wants. |
| C3 | **Find the governing law** in the held library: provisions and judgments, in their exact words, with any later court's treatment of a judgment. |
| C4 | **Analyse.** Where the advocate stands on each dispute and why, the other side's best case, how the disputes affect each other, and what can still go wrong. |
| C5 | **Work out time limits** from the provision and the dates in the papers, in a form that can be checked. |
| C6 | **Ask the advocate** for what only they can supply, and wait for the answer rather than assume it. |
| C7 | **Reply in the form that helps:** a read-back, a short answer, full advice, a chronology or a draft. |
| C8 | **Keep the work.** Conversations are saved and never altered; interrupted work resumes without being redone. |
| C9 | **Show its state:** progress while it works, a board of the disputes, and what it could not find or check. |

## A4. What NM will not do (non-goals)

*Why this section exists: saying no in writing stops scope creep and settles arguments before they start.*

- It does not replace the advocate's judgment or act for the client. It advises the advocate.
- It does not state law from a model's memory, or from anything outside the held library and the advocate's papers.
- It does not file, send or contact anyone. It never claims something was done unless the system has confirmed it.
- It does not decide which Act or judgment is meant by approximate matching. Near matches are offered as candidates, never
  silently resolved.
- It is not a case-management, billing or diary system.
- It does not serve members of the public who have no advocate. (Assumption: see A9.)

## A5. The qualities that matter, ranked

*Why this section exists: qualities conflict, and the ranking decides each conflict before it arises. Most of the architecture
follows from this list.*

| Rank | Quality | What it means in practice |
|---|---|---|
| 1 | **Grounded** | Every point of law rests on a held passage, cited and quoted word for word. Every fact rests on a page or a message, and one person's account is never stated as settled. |
| 2 | **Confidential** | Matter material goes only to processors the owner has approved. Diagnostic records carry labels and codes, never matter content. |
| 3 | **Honest about limits** | What was not found, not read or not checked is said. "Not assessed" is never presented as "no authority". |
| 4 | **Useful** | Advice covers each dispute, the other side's case, the risks and the dates. NM asks rather than assumes where an answer could change the advice. |
| 5 | **Dependable** | No work is lost. An interrupted turn resumes without redoing paid work. A saved conversation is never changed. |
| 6 | **Diagnosable** | When something goes wrong, the record says what failed, where and why, without anyone re-running it. |
| 7 | **Affordable** | The cost of each turn and each matter is known, and bounded against runaway. |
| 8 | **Responsive** | Useful words arrive soon, and progress is visible while NM works. |
| 9 | **Changeable** | A small team can change one part without breaking another. |

**When they conflict, the higher rank wins.**

| Conflict | Example | Which wins |
|---|---|---|
| Grounded vs Responsive | Every reply is checked and reviewed before the advocate sees it, even though that takes time. | Grounded |
| Confidential vs Dependable | Matter text is not stored with the model provider. NM must therefore keep its own checkpoints, because it cannot ask the provider to replay a lost answer. | Confidential |
| Honest vs Useful | "The library does not hold law on this point" beats a plausible answer without support. | Honest |
| Useful vs Affordable | Research is split across agents working side by side, which costs more tokens. Complete advice matters more than cost, within a bound against runaway. | Useful |

## A6. Constraints (given, not chosen)

*Why this section exists: constraints are fixed boundaries. Designing as if they were open wastes work.*

- **Law comes only from NM's held library** and the advocate's papers.
- **The model does the legal work, and code checks it.** Code makes the mechanical checks: exact quotations, citations to
  passages actually given, dates and arithmetic, permissions. Code never decides a question of law or fact.
- **Instructions to models** state the purpose and the outcome in plain words. They contain no rules written for one kind of
  matter or one observed failure, and the owner approves the exact words.
- **Only approved models and processors** receive matter material. Today the owner has approved GPT-6 Luna and GPT-6.1 Sol.
- **A saved conversation is never changed.** It is picked up again exactly as saved.
- **Spending.** Development spending stays within limits the owner sets. The product has bounds only against runaway, not a cap
  on useful work.
- **Team size.** NM is built and run by a very small team (the owner with AI coding assistants). The design must stay simple
  enough for that team to understand, change and diagnose. (Assumption: see A9.)

## A7. System context

*Why this section exists: it draws the boundary. Everything inside the NM box is ours to design; everything outside is a
neighbour we depend on.*

```mermaid
flowchart LR
    advocate["Advocate<br/>(primary user)"]
    owner["Owner and operator"]
    nm["NM<br/>works the matter with the advocate"]
    model["AI model provider<br/>(approved processors only)"]
    library["Held-law library<br/>Acts and judgments"]
    sources["Official sources of<br/>Acts and judgments"]

    advocate -- "messages, papers, answers" --> nm
    nm -- "replies, questions, progress, board" --> advocate
    owner -- "settings, approvals, quality review" --> nm
    nm -- "matter text and instructions" --> model
    model -- "proposed work and words" --> nm
    nm -- "searches and reads" --> library
    library -- "held passages, exact words" --> nm
    sources -. "ingestion, a separate job" .-> library
```

The held-law library is drawn outside NM's box on purpose. It is built by its own offline job and has its own life cycle, so NM
treats it as a dependency that can be missing, stale or partly unavailable.

## A8. How we will know it works (success measures)

*Why this section exists: a quality with no measure is only a wish. The targets are the owner's to set.*

| Quality | Measure | How it is measured | Target |
|---|---|---|---|
| Grounded | Citations and quotations that check out | Code checks every reply; anything that fails is not shown | Owner to set |
| Grounded | Unsupported statements of law or fact | Independent review, plus human reading of test matters | Owner to set |
| Honest about limits | Correctly saying law is not held | Test matters with the governing law deliberately absent | Owner to set |
| Useful | Points a good advocate must catch that NM catches | Test matters with answer keys written first, graded A to F | Owner to set |
| Dependable | Model calls repeated after a resume; turns lost | Tests that force a crash at each save point | None of either |
| Diagnosable | Failures explained by the record alone | Every pause and refusal carries a reason | All |
| Confidential | Matter text sent to an unapproved processor | The outgoing-data log | None |
| Affordable | Cost per turn and per matter, at small, medium and large sizes | The per-call accounts | Owner to set |
| Responsive | Time to first useful words; time to full advice | The per-call accounts | Owner to set |

## A9. Assumptions and open questions for the owner

1. **Ranking.** Is the order in A5 right? It decides most of Part B.
2. **Languages.** Are the papers in English only, or also in Hindi and regional languages?
3. **Library coverage.** Which Acts and which courts' judgments must the library hold first?
4. **Drafting.** Is drafting (pleadings, notices, applications) in version 1, or later?
5. **Who uses NM.** One advocate, or many advocates on a hosted service? Can a matter be shared within chambers?
6. **Public users.** Is it right that NM never serves a person without an advocate?
7. **Team.** Is a very small team the right constraint to design for?
8. **Targets.** The targets left open in A8.

---

# Part B. The design (Phases 1 and 2), outline

Each section will set out the choice, the options considered, the quality in Part A it serves, and any existing code reused.

- **B1. Building blocks.** The web page, application server, step worker, engine, held-law library, conversation store,
  document reader and model adapter. What each owns.
- **B2. The engine's agent team.**
  - The lead (orchestrator).
  - Search agents.
  - The independent reviewer.
  - Opposing counsel, on trial.
  - Code's checks.
  
  For each role: its job, what it reads, what it hands back, its tools, its bound and its model. Why each role exists, and which
  candidate roles were rejected and why.
- **B3. Contracts and the handshake.** For every hand-off between parts:
  1. the order;
  2. code's receipt (accepted, or refused with the reason);
  3. the work;
  4. the hand-back;
  5. code's validation;
  6. the outcome with a status code sets.
- **B4. One turn, step by step.** A sequence diagram from the advocate's message to the saved reply.
- **B5. State, checkpoints and resume.** What is saved, when and where. How work resumes after a pause or a crash. Which limits
  reset on Continue.
- **B6. The failure model.** Reported failures and silent failures; the recovery steps; who decides at each step (code, lead,
  reviewer, advocate); the reasons a turn can pause.
- **B7. Observability.**
  - One event log per turn.
  - The research ledger shown to the lead and the reviewer.
  - Cost accounts.
  - What the owner sees.
- **B8. Security and privacy.** Approved processors, the outgoing-data log, papers treated as evidence and never as
  instructions, hidden text kept out.
- **B9. Cost and speed model.** Calls, tokens and time for a small, medium and large matter.

# Part C. Evaluation (Phase 3), outline

- **C1. Scenarios.** Each written as "when X happens, the system does Z, measured by W", and traced through Part B.
- **C2. Failure table.** Each failure: how it is detected, its effect, the recovery, and who is told.
- **C3. Permanent tests (fitness functions).** Tests that guard an architectural property for good. Example: "a resume never
  repeats a model call".
- **C4. Evidence from runs.** Test matters with answer keys, and bounded live runs. Paper evaluation finds gaps in the design;
  only runs show how the model behaves.

# Part D. Decisions

One record per decision, accepted by the owner before the work that depends on it.

```
### AD-n  Title
Status:      proposed | accepted | replaced by AD-m
Context:     the problem and the qualities (Part A) at stake
Options:     each option considered, with its cost and benefit
Decision:    the option chosen
Consequences: what becomes easier, what becomes harder, what must now be built or measured
Related:     plan sheet D-numbers; sections of Part B
```

No decisions are recorded yet.

---

# Appendix. Inputs from the design discussion of 14 December 2026

These are not decisions. They are findings and proposals to work into Part B and Part C. They are recorded here because
recording them on the plan sheet was interrupted.

## X1. What the published guidance agrees on

Sources: Anthropic's engineering posts on its multi-agent research system, on building effective agents, on context engineering
and on writing tools for agents; the OpenAI Agents SDK documentation; the MAST study of multi-agent failures; Cognition on
multi-agent design.

- **Start simple** and add an agent only when it measurably helps.
- **Use the "manager" pattern** when one agent must own the final answer: specialists are called as tools and never take over the
  conversation.
- **Read-only helpers can safely work side by side.** Agents that write in parallel make choices that conflict.
- **Every delegation needs four things:** an objective, an output format, guidance on tools, and clear boundaries. Vague orders
  cause duplicated work and gaps.
- **Pass references, not paraphrases**, so the meaning doesn't degrade from hand to hand.
- **Errors compound.** Resume from the point of failure rather than restarting, using checkpoints and bounded retries.
- **Tell an agent plainly when something it did failed, and why.** Never fail silently.
- **Trace every agent, model call, tool call and check.**
- **Faulty verification is a major failure class.** A checker must be given enough to check.
- **Evaluate early with a small set of real matters**, then keep measuring.

## X2. Proposed agent team

- **Lead.** Holds the whole matter, splits disputes into questions, sends agents, reads the held words they bring back, keeps
  the case file, and writes everything the advocate sees.
- **Search agents.** One per question, side by side, read-only.
- **Reviewer.** Independent; reads every reply before the advocate does.
- **Opposing counsel.** On trial until measured.
- **Reader.** Transcribes scans, photographs and voice notes. A service, not an agent.

Considered and not proposed as separate roles:
- **Drafter, judgment reader, chronology agent, time-limit agent, planner.** Each would split the matter or add a hand-off
  without a gain the lead doesn't already give.
- **Checking how later courts treated a judgment.** This is a question the lead can send a search agent; it needs no role of its
  own.
- **A papers agent for very large records.** To reconsider only if a real matter exceeds the context window.

## X3. Proposed handshake

1. **Order.** The lead's move states the question, what must be established, the facts it turns on, and known leads.
2. **Receipt.** Code validates the order before anything runs, then answers either "accepted, sent for X2" or a specific
   refusal that names what failed and what is valid. Never silence.
3. **Work.** The agent works within its bound. An option to measure: tell each agent its siblings' questions, to avoid
   duplicated searching.
4. **Hand-back.** Labels, why each passage matters, what was not found, what was not read.
5. **Validation.** Labels and paragraphs the agent was never shown get one correction round, then are dropped and recorded.
6. **Outcome.** The hand-back goes to the lead with a status code sets: complete, nothing held, cut short, passages dropped,
   or failed. Each status is said in plain words.

**Research ledger.** Code, not the model, keeps a record per dispute: the questions sent, each one's outcome status, and what was
not found, not read or dropped. The lead and the reviewer are both shown it.

## X4. Silent failures found in the current engine

Each is a case where code knows something went wrong but the lead or the reviewer is not told.

| # | Finding |
|---|---|
| S1 | A move naming an unknown dispute is discarded whole, search questions included. The lead is shown only the case file, with no reason. This is the mechanism behind the D523 and D524 live-run stops. |
| S2 | A search agent that reaches its bound is recorded as such, but its hand-back has no field to say so. The lead knows only if the agent says it. |
| S3 | Passages an agent relied on but was never shown are dropped and recorded, but the lead is not told. |
| S4 | The reviewer does not see whether the research was complete, so it cannot fault "no authority" when the search was cut short. |
| S5 | One pause reason covers three different causes: malformed model output, the step bound, and the reviewer not reporting. |
| S6 | Continue after the step bound pauses again at once, because the step count is never reset. |
| S7 | Kept work from an older code version silently loses fields the newer code doesn't know. |

## X5. Checkpoints and resume

**What works today.**
- The lead's work is saved after every step.
- An agent that pauses for a reported reason (model error, rate limit, allowance, law unreachable, Stop) hands its work up.
  Every other agent in the batch finishes, and each finished agent's hand-back is kept.
- Continue restores the labels, reuses finished hand-backs, resumes paused agents from their last move, and runs only the
  requests that never got a result.
- No model call is repeated.

**What restarts from scratch.**

| # | Gap |
|---|---|
| C1 | A server restart, crash or deploy during a batch of agents loses that step. The lead's proposal and every agent's work are only in memory until the batch ends. The agents' save hooks exist in the code but are not connected. |
| C2 | A code error in one agent discards its siblings' finished, paid work. |
| C3 | A sign-in that expires mid-turn loses the current step. |
| C4 | A failure that repeats every time is replayed by every Continue, with no count of resumes. |
| C5 | Kept work carries no version stamp. |

**Design rules for checkpointing.**
1. Record the intent before the action: save the lead's proposal and the dispatch record before any agent starts.
2. Checkpoint at each model call. Model calls are the expensive steps and give different answers each time; library reads are
   cheap and can be repeated.
3. Give each step a stable ID: the provider's call ID plus the agent's position in the batch.
4. Use one writer: agents report to the lead's record under a lock, and one writer saves it.
5. Classify each failure and count resumes per step. A temporary failure is resumed. A failure that repeats is reported, not
   replayed.
6. Stamp every checkpoint with the work's format version, the code version and the fingerprint of the instructions in force.
   On a mismatch, convert it explicitly or say so plainly.
7. Decide which limits reset when the advocate presses Continue (the safety stop) and which carry over (cost totals).

Provider-side resumption is not available, because matter text is deliberately not stored with the model provider (A5,
Confidential). The checkpoints must be NM's own.

## X6. Observability and evaluation ideas

- **One event log per turn.** Labels and reason codes only. The cost accounts, the research ledger and the owner's view are
  all read from it.
- **Measure the reviewer.** Plant known faults in test replies and measure how many it catches. A review that finds no faults
  could otherwise mean it didn't look.
- **Crash tests.** Use the scripted model and force a crash at each save point. Then check that no model call is repeated,
  that every label is unchanged, and that the reopened conversation matches an uninterrupted run.

---

# Glossary

| Term | Meaning |
|---|---|
| Held law | The Acts and judgments in NM's library, in their exact stored words |
| Matter | One case or problem the advocate brings, with its messages and papers |
| Turn | One message from the advocate and all of NM's work until it replies and waits |
| Lead | The agent that holds the whole matter, decides what to do, and alone speaks to the advocate |
| Search agent | An agent sent to find the held law for one question |
| Reviewer | The independent agent that reads every reply before the advocate sees it |
| Hand-back | What an agent returns to the lead |
| Label | A short code for a source: P a provision, J a judgment, D a page of the papers, M a message, X a dispute |
| Checkpoint | Saved work from which an interrupted turn can resume |
| Quality attribute | How well the system must do its job (for example, grounded or dependable) rather than what it does |
| Decision record | A short record of one architecture decision: its context, options, choice and consequences |
