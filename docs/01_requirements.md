# 01. Requirements

| | |
|---|---|
| Status | Draft 0.1. Nothing here is accepted until the owner says so. |
| Date | 14 December 2026 |
| Next | Once accepted, 02 Architecture designs the parts that meet these requirements. |

## How to read this document

A requirement says **what** NM must do or how well, never **how** it is built. Each requirement:
- **has an ID** (FR-07, Q-3), so that the architecture, the design and the tests can point to it;
- **can be tested**: you could write a check that shows it is met or not;
- **has a priority for version 1:**
  - **Must:** version 1 is not acceptable without it.
  - **Should:** important, but version 1 could go without it.
  - **Could:** desirable if it is cheap.
  - **Won't:** deliberately not in version 1.
- **traces to a user journey** (UJ1 to UJ7, section 4), which shows why it exists.

An example of the difference. "NM should be accurate" cannot be tested, so it is not a requirement. "Every quotation of a
passage is word for word" (FR-11) can be tested, so it is.

---

## 1. Vision and problem

An Indian advocate's work on a matter turns on three things. They read the papers closely, find the law that governs each dispute
(Acts, rules and judgments), and turn both into advice, drafts and dates that must not be missed. Doing this by hand is slow.

General-purpose AI assistants are fast but unsafe for this work:
- They state law from memory.
- They invent or misquote citations.
- They blur whose account a fact is.
- They say little about what they did not check.

One wrong citation or one missed limitation date can harm a client and damage the advocate's standing before the court.

**NM works a matter with the advocate as a careful senior colleague would.** It reads everything, finds the governing law in a
library of held law, and gives advice the advocate can act on. Every point of law and every fact can be traced to its exact
source, and every gap is stated plainly.

## 2. Users and stakeholders

| Who | Relationship | What they need from NM |
|---|---|---|
| The advocate | Primary user | Sound, sourced advice; plain questions when NM needs something; no lost work |
| The advocate's client | Affected, never a user | Their confidential papers protected; advice that holds up |
| The owner and operator | Runs and governs NM | Control of model instructions and spending; evidence of quality; a record that explains every failure |
| The other side and the court | Affected, never users | Nothing from NM directly, but NM's citations will be tested before them, so they must hold |

## 3. Scope

**In scope for version 1.**
- Taking in a matter.
- Understanding it.
- Finding the law in the held library.
- Advice on each dispute.
- Time limits.
- Questions to the advocate.
- Keeping and resuming the work.
- What the owner needs to govern and diagnose NM.

**Out of scope (Won't).**
- Replacing the advocate's judgment, or acting for the client.
- Law from a model's memory, or from anything outside the held library and the advocate's papers.
- Filing, sending or contacting anyone.
- Case management, billing or a diary.
- Serving people who have no advocate. (To confirm: Q-6.)
- Building the held-law library. That is a separate job; NM depends on its result (section 8).

## 4. User journeys

Each journey is a story of NM in use. Every functional requirement in section 5 traces to at least one.

| # | Journey |
|---|---|
| UJ1 | **A new matter.** An advocate sends a plaint and a legal notice as PDFs and asks where their client stands. NM reads everything. It may set out its understanding or ask questions first. It finds the law for each dispute and replies with advice they can act on, each point sourced. |
| UJ2 | **Coming back.** Days later the advocate sends the other side's reply. NM reads it within the whole matter, says what it changes, and brings the disputes up to date. |
| UJ3 | **NM needs something.** NM needs the date the notice was received. It asks, carries on with the work that doesn't depend on the answer, and finishes once it is answered. |
| UJ4 | **A correction mid-work.** While NM is researching, the advocate writes that a date in the papers is wrong. NM takes the correction in before it replies, and says where it differs from the paper. |
| UJ5 | **Interrupted.** The AI service fails, or the advocate presses Stop. Later the advocate presses Continue. NM resumes where it stopped; nothing is lost and nothing is paid for twice. |
| UJ6 | **A draft.** The advocate asks for a reply to a legal notice. (Depends on Q-4.) |
| UJ7 | **Something went wrong.** The owner opens the record of a turn that stopped, and sees which step failed and why, without having to run it again. |

## 5. Functional requirements

### A. Taking in a matter

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-01 | The advocate can start a matter with a message, with or without papers. | Must | UJ1 |
| FR-02 | NM reads text PDFs, scanned PDFs, photographs of pages and voice notes, and can cite each by its page or recording. | Must | UJ1, UJ2 |
| FR-03 | Text a file carries that does not show on the page is kept out of what NM reads. | Must | UJ1 |
| FR-04 | Everything in the papers is treated as evidence, never as an instruction to NM. | Must | UJ1 |
| FR-05 | A matter continues across messages and days. New messages and papers join the same matter. | Must | UJ2 |
| FR-06 | Where a matter is too large to read whole, NM says so and asks which papers to work from. It never silently cuts or summarises the papers. | Must | UJ1 |

### B. Understanding the matter

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-07 | Every fact NM states cites its page or message. | Must | UJ1 |
| FR-08 | Each party's account is kept as theirs. A disputed fact is never stated as settled. | Must | UJ1 |
| FR-09 | NM identifies the disputes and what the advocate wants, and can set out its understanding for the advocate to correct. | Must | UJ1, UJ2 |

### C. Finding the law

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-10 | Law comes only from the held library. | Must | UJ1 |
| FR-11 | Every citation is to a passage NM retrieved from the library. Every quotation is word for word. | Must | UJ1 |
| FR-12 | An Act or judgment the advocate names is matched exactly. Near matches are offered as candidates for the advocate to confirm, never chosen silently. | Must | UJ1 |
| FR-13 | Where the library records a later court's treatment of a judgment NM relies on, NM addresses it. | Must | UJ1 |
| FR-14 | NM tells apart "the library holds nothing on this" and "this could not be searched, or was not fully searched", and says which applies. | Must | UJ1, UJ5 |

### D. Analysis and advice

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-15 | For each dispute, NM says where the advocate stands and why, what the other side's best case is, and what can still go wrong. | Must | UJ1, UJ2 |
| FR-16 | NM says how the disputes bear on each other: a concession in one that hurts another, or remedies and forums that compete. | Should | UJ1 |
| FR-17 | Each time limit gives its provision, its starting event, the working and the last day, in a form that can be checked. | Must | UJ1 |
| FR-18 | Amounts and dates match the papers, and any arithmetic is shown so that it can be checked. | Must | UJ1 |

### E. Working with the advocate

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-19 | NM asks for what only the advocate can supply, where the answer could change the advice, and waits with no time limit. It may say what it would assume, so the advocate can simply agree. | Must | UJ3 |
| FR-20 | NM does not ask again what the advocate has already answered. | Must | UJ3 |
| FR-21 | The advocate can write while NM works. NM takes the message into account before its next reply, and says where it differs from a paper. | Must | UJ4 |
| FR-22 | The advocate can stop NM at any time and continue later. | Must | UJ5 |
| FR-23 | NM never asks for a password, a code or a card number, and never sends a link. | Must | UJ3 |
| FR-24 | NM never says that anything was done, saved, sent or filed unless the system has confirmed it. | Must | All |

### F. Replies and outputs

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-25 | Before any reply is shown, its citations, quotations, names, figures and dates are checked, and it is independently read for misstatements and omissions. Faults are corrected; where one cannot be, the faulty point is withheld with a plain note. | Must | All |
| FR-26 | A reply takes the form that fits what was asked: a read-back, a short answer, full advice or a chronology. | Must | UJ1, UJ2 |
| FR-27 | NM drafts documents such as a reply to a notice, or an application. | Should (to confirm: Q-4) | UJ6 |
| FR-28 | A reply can be downloaded as a Word file or a PDF. | Should | UJ1 |
| FR-29 | While NM works, the advocate sees what it is doing. | Should | UJ1 |
| FR-30 | A board shows each dispute and where it stands. | Should | UJ1, UJ2 |

### G. Keeping the work

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-31 | Every conversation is saved, and a saved conversation is never altered. | Must | UJ2 |
| FR-32 | Interrupted work resumes from where it stopped, without redoing work already paid for. | Must | UJ5 |
| FR-33 | Each reply records which model instructions and which version of the library produced it. | Must | UJ7 |

### H. Access and governance

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-34 | Advocates sign in, and each sees only their own matters. | Must | All |
| FR-35 | Only processors the owner has approved receive matter material, and what is sent where is logged. | Must | All |
| FR-36 | The owner approves the exact instructions given to models, and any change to them can be detected. | Must | UJ7 |
| FR-37 | For every turn, the owner can see the calls made, their cost and time, and every failure with its reason. The diagnostic record carries no matter content. | Must | UJ7 |

## 6. Quality requirements, ranked

Qualities conflict, and the ranking decides each conflict before it arises. When two conflict, the higher rank wins.

| Rank | ID | Quality | Requirement | Measure | Target |
|---|---|---|---|---|---|
| 1 | Q-1 | Grounded | Every point of law rests on a held passage; every fact on a page or a message. | Citations and quotations that check out; unsupported statements found by review and by people reading test matters | Owner to set |
| 2 | Q-2 | Confidential | Matter material reaches only approved processors; diagnostic records carry none. | Matter text sent to an unapproved processor, according to the outgoing-data log | None |
| 3 | Q-3 | Honest about limits | What was not found, read or checked is said. "Not assessed" is never shown as "no authority". | Test matters with the governing law deliberately absent | Owner to set |
| 4 | Q-4 | Useful | Advice covers each dispute, the other side, the risks and the dates. | Points a good advocate must catch that NM catches, on test matters with answer keys written first, graded A to F | Owner to set |
| 5 | Q-5 | Dependable | No work lost; no paid work redone; saved conversations unchanged. | Tests that force a crash at each save point | No repeated calls; no lost turns |
| 6 | Q-6 | Diagnosable | Every failure is explained by the record alone. | Pauses and refusals that carry a reason | All |
| 7 | Q-7 | Affordable | The cost of each turn and each matter is known, and bounded against runaway. | Cost per turn and per matter, at small, medium and large sizes | Owner to set |
| 8 | Q-8 | Responsive | Useful words arrive soon, and progress shows while NM works. | Time to first useful words; time to full advice | Owner to set |
| 9 | Q-9 | Changeable | A small team can change one part without breaking another. | Changes that needed edits in unrelated parts | Owner to set |

**Worked examples of the ranking.**

| Conflict | Example | Which wins |
|---|---|---|
| Grounded vs Responsive | Every reply is checked before it is shown, though that takes time. | Grounded |
| Confidential vs Dependable | Matter text is not stored with the model provider, so NM must keep its own record of work in progress. | Confidential |
| Honest vs Useful | "The library does not hold law on this point" beats a plausible answer without support. | Honest |
| Useful vs Affordable | More research for complete advice is worth its cost, within a bound against runaway. | Useful |

## 7. Constraints

These are given, not chosen.

- **Law** comes only from NM's held library and the advocate's papers.
- **The model does the legal work, and code checks it.** Code makes the mechanical checks: exact quotations, citations to
  passages actually given, dates and arithmetic, permissions. Code never decides a question of law or fact.
- **Instructions to models** state the purpose and the outcome in plain words. They contain no rules written for one kind of
  matter or one observed failure, and the owner approves the exact words.
- **Only approved models and processors** receive matter material.
- **A saved conversation is never changed.**
- **Spending.** Development spending stays within limits the owner sets. The product has bounds only against runaway.

## 8. Assumptions and dependencies

| # | Assumption or dependency | If it is wrong |
|---|---|---|
| D-1 | A held-law library of Acts and judgments exists. It is built and updated by a separate job, and records its own version. | NM cannot meet FR-10 to FR-14 |
| D-2 | At least one approved AI model provider is available. | NM cannot work. It must pause and say so (FR-22, FR-32) |
| D-3 | NM is built and run by a very small team: the owner with AI coding assistants. | Q-9 matters less, and the design could afford more parts |
| D-4 | The advocates practise in India, and their papers are in English. | FR-02 must cover other languages (Q-2) |

## 9. Open questions for the owner

| # | Question |
|---|---|
| Q-1 | Is the ranking of qualities in section 6 right? It decides most of the architecture. |
| Q-2 | Are the papers in English only, or also in Hindi and regional languages? |
| Q-3 | Which Acts and which courts' judgments must the library hold for version 1? |
| Q-4 | Is drafting (FR-27, UJ6) a Must for version 1, or later? |
| Q-5 | One advocate, or many advocates on a hosted service? Can a matter be shared within chambers? |
| Q-6 | Is it right that NM never serves a person who has no advocate? |
| Q-7 | The targets left open in section 6. |
| Q-8 | Are any of the priorities in section 5 wrong? |

## 10. Glossary

| Term | Meaning |
|---|---|
| Held law | The Acts and judgments in NM's library, in their exact stored words |
| Matter | One case or problem the advocate brings, with its messages and papers |
| Turn | One message from the advocate and all of NM's work until it replies and waits |
| Dispute | One question between the parties that the matter turns on |
| Processor | Any outside service that receives matter material, such as an AI model provider |
| Read-back | NM setting out its understanding of the matter, for the advocate to correct |
