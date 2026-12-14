# 01. Requirements

| | |
|---|---|
| Status | Draft 0.2. The owner's answers of 14 December 2026 are applied. The requirements marked *new in 0.2* await the owner's yes. |
| Date | 14 December 2026 |
| Next | Once accepted, 02 Architecture designs the parts that meet these requirements. |

| Version | Date | Change |
|---|---|---|
| 0.1 | 14 Dec 2026 | First draft. |
| 0.2 | 14 Dec 2026 | The owner's answers to OQ-1 to OQ-8 applied: translation of Hindi, Telugu and Urdu papers; drafting made a Must; users with legal education; each user works alone. 18 requirements added after a second look for gaps (marked *new in 0.2*), and FR-15, FR-27 and FR-34 changed. Open questions renamed OQ, so they no longer share IDs with the quality requirements. The library on record added as Appendix A. |

## How to read this document

A requirement says **what** NM must do or how well, never **how** it is built. Each requirement:
- **has an ID** (FR-07, Q-3), so that the architecture, the design and the tests can point to it. An ID is never reused or
  renumbered; a new requirement takes the next free number.
- **can be tested**: you could write a check that shows it is met or not;
- **has a priority for version 1:**
  - **Must:** version 1 is not acceptable without it.
  - **Should:** important, but version 1 could go without it.
  - **Could:** desirable if it is cheap.
  - **Won't:** deliberately not in version 1.
- **traces to a user journey** (UJ1 to UJ9, section 4), which shows why it exists.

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
library of held law, and gives advice and drafts the advocate can act on. Every point of law and every fact can be traced to its
exact source, and every gap is stated plainly.

## 2. Users and stakeholders

Throughout this document, **the advocate** means NM's user: an enrolled advocate, or another person with legal education and
knowledge (for example a law graduate working in chambers, or an in-house lawyer). NM is not offered to people without legal
training.

| Who | Relationship | What they need from NM |
|---|---|---|
| The advocate | Primary user | Sound, sourced advice and drafts; plain questions when NM needs something; no lost work |
| The advocate's client | Affected, never a user | Their confidential papers protected; advice and drafts that hold up |
| The owner and operator | Runs and governs NM | Control of model instructions and spending; evidence of quality; a record that explains every failure |
| The other side and the court | Affected, never users | Nothing from NM directly, but NM's citations and drafts will be tested before them, so they must hold |

## 3. Scope

**In scope for version 1.**
- Taking in a matter, including papers in Hindi, Telugu and Urdu, translated into English.
- Understanding it.
- Finding the law in the held library.
- Advice on each dispute.
- Time limits.
- Drafting.
- Questions to the advocate.
- Keeping and resuming the work.
- What the owner needs to govern and diagnose NM.

**Out of scope (Won't).**
- Replacing the advocate's judgment, or acting for the client.
- Law from a model's memory, or from anything outside the held library and the advocate's papers.
- Filing, sending or contacting anyone.
- Case management, billing or a diary.
- Serving people without legal education or knowledge.
- Sharing a matter with others, such as colleagues in chambers. Planned for a later version (FR-52).
- Building the held-law library. That is a separate job; NM depends on its result (section 8, Appendix A).

## 4. User journeys

Each journey is a story of NM in use. Every functional requirement in section 5 traces to at least one.

| # | Journey |
|---|---|
| UJ1 | **A new matter.** An advocate sends a plaint and a legal notice as PDFs and asks where their client stands. NM reads everything. It may set out its understanding or ask questions first. It finds the law for each dispute and replies with advice they can act on, each point sourced. |
| UJ2 | **Coming back.** Days later the advocate opens the matter from their list and sends the other side's reply. NM reads it within the whole matter, says what it changes, and brings the disputes up to date. |
| UJ3 | **NM needs something.** NM needs the date the notice was received. It asks, carries on with the work that doesn't depend on the answer, and finishes once it is answered. |
| UJ4 | **A correction mid-work.** While NM is researching, the advocate writes that a date in the papers is wrong. NM takes the correction in before it replies, and says where it differs from the paper. |
| UJ5 | **Interrupted.** The AI service fails, or the advocate presses Stop. Later the advocate presses Continue. NM resumes where it stopped; nothing is lost and nothing is paid for twice. |
| UJ6 | **A draft.** The advocate asks for a reply to a legal notice. NM drafts it in the form the law requires, from the facts in the papers and the held law, leaves marked blanks for facts it does not have, and the advocate downloads it as a Word file. |
| UJ7 | **Something went wrong.** The owner opens the record of a turn that stopped, and sees which step failed and why, without having to run it again. |
| UJ8 | **A paper in another language.** *New in 0.2.* The advocate sends an FIR written in Hindi. NM translates it into English, labels the translation as its own, and cites the original page. |
| UJ9 | **Finishing with a matter.** *New in 0.2.* Once a matter is over, the advocate deletes it, and its papers and work are removed. |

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
| FR-38 | Papers and voice notes in Hindi, Telugu or Urdu are translated into English for NM to read. The translation is labelled as NM's own; the original is kept; a citation points to the original page; a quotation gives the original words with the translation beside them. *New in 0.2.* | Must | UJ8 |
| FR-39 | A judgment or Act the advocate supplies among their papers is treated as one of their papers. NM can read and discuss it, and says it is not from the held library (OQ-11). *New in 0.2.* | Must | UJ1 |

### B. Understanding the matter

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-07 | Every fact NM states cites its page or message. | Must | UJ1 |
| FR-08 | Each party's account is kept as theirs. A disputed fact is never stated as settled. | Must | UJ1 |
| FR-09 | NM identifies the disputes and what the advocate wants, and can set out its understanding for the advocate to correct. | Must | UJ1, UJ2 |
| FR-40 | NM identifies the forum of the matter (which court, in which state), because it decides which judgments bind and which procedure applies. It asks where the forum is unclear. *New in 0.2.* | Must | UJ1 |

### C. Finding the law

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-10 | Law comes only from the held library. | Must | UJ1 |
| FR-11 | Every citation is to a passage NM retrieved from the library. Every quotation is word for word. | Must | UJ1 |
| FR-12 | An Act or judgment the advocate names is matched exactly. Near matches are offered as candidates for the advocate to confirm, never chosen silently. | Must | UJ1 |
| FR-13 | Where the library records a later court's treatment of a judgment NM relies on, NM addresses it. | Must | UJ1 |
| FR-14 | NM tells apart "the library holds nothing on this" and "this could not be searched, or was not fully searched", and says which applies. | Must | UJ1, UJ5 |
| FR-41 | Where the law has changed over time, NM applies the version in force on the date that matters for the facts, and says which version it used. Where the library lacks that version, it says so. NM can say up to what date the held law is current. (For example, the criminal laws in force from 1 July 2024 replaced the Indian Penal Code, the Code of Criminal Procedure and the Indian Evidence Act.) *New in 0.2.* | Must | UJ1 |
| FR-42 | For each judgment relied on, NM says which court gave it and whether it binds the forum of the matter or only persuades. *New in 0.2.* | Must | UJ1 |
| FR-43 | NM tells apart the court's own reasoning from what counsel argued, what the court quoted and any dissent. It states as the court's holding only the reasoning of the court, or of the majority. *New in 0.2.* | Must | UJ1 |
| FR-44 | Each judgment cited is named with its parties, court, date and the citations the library holds, so that the advocate can cite it in court. *New in 0.2.* | Must | UJ1, UJ6 |

### D. Analysis and advice

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-15 | For each dispute, NM says where the advocate stands and why, what the other side's best case is, what can still go wrong, and the next steps open to the advocate. *Next steps added in 0.2.* | Must | UJ1, UJ2 |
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
| FR-25 | Before any reply or draft is shown, its citations, quotations, names, figures and dates are checked, and it is independently read for misstatements and omissions. Faults are corrected; where one cannot be, the faulty point is withheld with a plain note. | Must | All |
| FR-26 | A reply takes the form that fits what was asked: a read-back, a short answer, full advice or a chronology. | Must | UJ1, UJ2 |
| FR-28 | A reply can be downloaded as a Word file or a PDF. | Should | UJ1 |
| FR-29 | While NM works, the advocate sees what it is doing. | Should | UJ1 |
| FR-30 | A board shows each dispute and where it stands. | Should | UJ1, UJ2 |
| FR-55 | NM works in a phone's browser as well as on a computer. *New in 0.2.* | Should | UJ1 |

### G. Drafting

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-27 | NM drafts the documents the advocate asks for, such as a legal notice, a reply to a notice, a plaint, a written statement, a petition, an application or an affidavit. *Made a Must in 0.2 (OQ-4).* | Must | UJ6 |
| FR-45 | A draft follows the form the held law prescribes for that document, where it prescribes one, and the advocate's own template where they give one. *New in 0.2.* | Must | UJ6 |
| FR-46 | Every fact in a draft comes from the papers or the advocate's messages, and every authority from the held library. A fact NM does not have is left as a clearly marked blank, never invented. *New in 0.2.* | Must | UJ6 |
| FR-47 | A draft can be downloaded as an editable Word file. *New in 0.2.* | Must | UJ6 |
| FR-48 | The advocate can ask for changes to a draft; NM revises it and says what changed. *New in 0.2.* | Should | UJ6 |
| FR-49 | A draft can be translated into Hindi, Telugu or Urdu (OQ-12). *New in 0.2.* | Could | UJ6 |

### H. Keeping the work

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-31 | Every conversation is saved, and a saved conversation is never altered. | Must | UJ2 |
| FR-32 | Interrupted work resumes from where it stopped, without redoing work already paid for. | Must | UJ5 |
| FR-33 | Each reply records which model instructions and which version of the library produced it. | Must | UJ7 |
| FR-50 | The advocate can see a list of their matters and reopen any of them. *New in 0.2.* | Must | UJ2 |
| FR-51 | The advocate can delete a matter, and its papers and work are then removed within a stated time. Otherwise a matter is kept for a stated period (OQ-10). *New in 0.2.* | Must | UJ9 |

### I. Access and governance

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-34 | Users sign in, and each sees only their own matters. | Must | All |
| FR-35 | Only processors the owner has approved receive matter material, and what is sent where is logged. | Must | All |
| FR-36 | The owner approves the exact instructions given to models, and any change to them can be detected. | Must | UJ7 |
| FR-37 | For every turn, the owner can see the calls made, their cost and time, and every failure with its reason. The diagnostic record carries no matter content. | Must | UJ7 |
| FR-52 | A matter can be shared with others, such as colleagues in chambers. Planned for a later version (OQ-5). *New in 0.2.* | Won't | — |
| FR-53 | At sign-up the user states their legal qualification; NM is offered only to people with legal education (OQ-9). *New in 0.2.* | Should | All |
| FR-54 | The advocate can mark a reply or draft as wrong or helpful, with a note, and the owner sees it. *New in 0.2.* | Should | UJ7 |

## 6. Quality requirements, ranked

The owner accepted this ranking on 14 December 2026 (OQ-1). Qualities conflict, and the ranking decides each conflict before it
arises: when two conflict, the higher rank wins. A target that needs a number is set from the first measured run, because a number
chosen before anything has been measured is a guess (OQ-7).

| Rank | ID | Quality | Requirement | Measure | Target |
|---|---|---|---|---|---|
| 1 | Q-1 | Grounded | Every point of law rests on a held passage; every fact on a page or a message. | Citations and quotations that check out; unsupported statements found by review and by people reading test matters | Set from the first measured run |
| 2 | Q-2 | Confidential | Matter material reaches only approved processors; diagnostic records carry none. | Matter text sent to an unapproved processor, according to the outgoing-data log | None |
| 3 | Q-3 | Honest about limits | What was not found, read or checked is said. "Not assessed" is never shown as "no authority". | Test matters with the governing law deliberately absent | Set from the first measured run |
| 4 | Q-4 | Useful | Advice and drafts cover each dispute, the other side, the risks and the dates. | Points a good advocate must catch that NM catches, on test matters with answer keys written first, graded A to F | Set from the first measured run |
| 5 | Q-5 | Dependable | No work lost; no paid work redone; saved conversations unchanged. | Tests that force a crash at each save point | No repeated calls; no lost turns |
| 6 | Q-6 | Diagnosable | Every failure is explained by the record alone. | Pauses and refusals that carry a reason | All |
| 7 | Q-7 | Affordable | The cost of each turn and each matter is known, and bounded against runaway. | Cost per turn and per matter, at small, medium and large sizes | Set from the first measured run |
| 8 | Q-8 | Responsive | Useful words arrive soon, and progress shows while NM works. | Time to first useful words; time to full advice | Set from the first measured run |
| 9 | Q-9 | Changeable | A small team can change one part without breaking another. | Changes that needed edits in unrelated parts | Set from the first measured run |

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
- **Only approved models and processors** receive matter material. This includes any translation service.
- **A saved conversation is never changed.**
- **Spending.** Development spending stays within limits the owner sets. The product has bounds only against runaway.

## 8. Assumptions and dependencies

| # | Assumption or dependency | If it is wrong |
|---|---|---|
| D-1 | A held-law library of Acts and judgments exists. It is built and updated by a separate job, and records its own version. Version 1 uses the library as it is held now (OQ-3; Appendix A). | NM cannot meet FR-10 to FR-14 or FR-41 to FR-44 |
| D-2 | At least one approved AI model provider is available. | NM cannot work. It must pause and say so (FR-22, FR-32) |
| D-3 | NM is built and run by a very small team: the owner with AI coding assistants. | Q-9 matters less, and the design could afford more parts |
| D-4 | Users practise in India. Most papers are in English; some are in Hindi, Telugu or Urdu. NM's replies and drafts are in English (OQ-12). | Replies and drafts would also need translation |
| D-5 | Scanned and photographed pages in Devanagari, Telugu and Urdu script can be read reliably by an approved service. | FR-38 cannot be met for scans in that script. To be measured early, script by script |

## 9. Open questions

### Decided, 14 December 2026

| # | Question | The owner's answer | Effect |
|---|---|---|---|
| OQ-1 | Is the ranking of qualities right? | Yes. | Section 6 stands |
| OQ-2 | Which languages are the papers in? | Mostly English, but also Hindi, Telugu and Urdu, translated. | FR-38, UJ8, D-4, D-5 |
| OQ-3 | What must the library hold for version 1? | Whatever is already held in the local legal database. | D-1, Appendix A; still to be confirmed against the folder (OQ-15) |
| OQ-4 | Is drafting a Must for version 1? | Must. | FR-27 made a Must; FR-45 to FR-49; UJ6 |
| OQ-5 | One advocate or many; can matters be shared? | Each works alone; sharing is good to have and can be built later. | FR-34; FR-52 (Won't) |
| OQ-6 | Does NM never serve a person without an advocate? | Yes, but it should serve users with legal education and knowledge. | Section 2; FR-53 |
| OQ-7 | The targets left open. | Looks right. | Measures stand; numeric targets set from the first measured run |
| OQ-8 | Are any priorities wrong? | They look right; look again for anything missing. | 18 requirements added, marked *new in 0.2* |

### Still open

| # | Question |
|---|---|
| OQ-9 | Is a user's own statement of their legal qualification enough, or must it be checked, for example by Bar Council enrolment number? |
| OQ-10 | How long is a matter kept, and how soon after deletion must it be gone? |
| OQ-11 | Can a judgment or Act the advocate supplies, which the library does not hold, be relied on as authority (marked as supplied by the advocate), or only discussed? |
| OQ-12 | Are replies and drafts always in English, or should NM also write them in Hindi, Telugu or Urdu? FR-49 is a Could until this is answered. |
| OQ-13 | Does version 1 serve one user only, or several users who each work alone? |
| OQ-14 | Do the requirements marked *new in 0.2*, and their priorities, stand? |
| OQ-15 | Is the library on record (Appendix A) what the local legal database holds today? |

## 10. Glossary

| Term | Meaning |
|---|---|
| The advocate | NM's user: an enrolled advocate, or another person with legal education and knowledge |
| Held law | The Acts and judgments in NM's library, in their exact stored words |
| Matter | One case or problem the advocate brings, with its messages and papers |
| Turn | One message from the advocate and all of NM's work until it replies and waits |
| Dispute | One question between the parties that the matter turns on |
| Forum | The court, in its state, where the matter is or will be heard |
| Processor | Any outside service that receives matter material, such as an AI model provider or a translation service |
| Read-back | NM setting out its understanding of the matter, for the advocate to correct |

---

## Appendix A. The library on record

**Source.** `Archived/docs/BASELINE.md`, section 0, measured on 8 November 2026 from the judgment store `judgments_v4` and the Acts
store `acts_v5`. It has **not yet been checked against the local legal database** (OQ-15). Until it is, treat these figures as
the last measurement, not as what the library holds today.

**Judgments: 34,037.**

| Court | Judgments | Years held | After 2018 |
|---|---:|---|---:|
| Supreme Court of India | 29,748 | 1950–2026 | 7,477 |
| High Court of Telangana (filed as the Andhra Pradesh High Court) | 4,289 | 1954–2018 | 0 |

**Acts: 1,621** (Union of India 1,259; Telangana 362). The Acts store includes both the earlier and the current criminal laws:
the Indian Penal Code, the Code of Criminal Procedure and the Indian Evidence Act (recorded as not in force), and the Bharatiya
Nyaya Sanhita, the Bharatiya Nagarik Suraksha Sanhita and the Bharatiya Sakshya Adhiniyam (in force).

**What this means for the requirements.**
- No High Court judgment after 2018 is held. Nor is any judgment of the Andhra Pradesh High Court sitting since 2019, of the
  Delhi High Court, or of any other High Court. NM must say when a forum's own High Court authority is not held (FR-14, FR-42),
  and must not present that gap as an absence of law.
- Earlier and current versions of the criminal laws are both held, so FR-41 (the version in force on the relevant date) can be
  met for them.
