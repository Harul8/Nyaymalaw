# 01. Requirements

| | |
|---|---|
| Status | Version 2.1, accepted by the owner on 17 December 2026. It applies [DR-037](decisions/DR-037-lost-answers-and-faults-found-later.md), with the change to FR-51 in [DR-038](decisions/DR-038-postgresql.md), to version 2.0, the baseline the owner accepted on 16 December 2026 ([DR-035](decisions/DR-035-requirements-baseline.md)). The architecture, the design and the build plan follow from it. It changes only through a decision record in `docs/decisions/`, which says what it replaces. The versions before it are in the table below: version 1.0 was accepted on 14 December 2026; versions 1.1 to 1.15 applied DR-001 to DR-005, DR-007, DR-009 to DR-013, DR-015, DR-018, DR-019 and DR-032; versions 1.16 to 1.18 applied changes the owner made directly on 16 December 2026, with no decision record; version 1.19 applied [DR-034](decisions/DR-034-reliability-of-legal-work.md); and version 2.0 applied DR-035. |
| Date | 17 December 2026 |
| Next | 02 Architecture designs the parts that meet these requirements. It was accepted on 15 December 2026, and has not yet followed versions 1.16 to 2.1. |

| Version | Date | Change |
|---|---|---|
| 0.1 | 14 Dec 2026 | First draft. |
| 0.2 | 14 Dec 2026 | The owner's answers to OQ-1 to OQ-8 applied: translation of Hindi, Telugu and Urdu papers; drafting made a Must; users with legal education; each user works alone. 18 requirements added after a second look for gaps (FR-38 to FR-55), and FR-15, FR-27 and FR-34 changed. Open questions renamed OQ, so they no longer share IDs with the quality requirements. The library on record added as Appendix A. |
| 0.3 | 14 Dec 2026 | The owner's answers to OQ-9 to OQ-14 applied. Anyone may use NM, which is built for advocates (section 2, section 3, FR-53). A matter is kept for five years (FR-51). A court's original judgment that the advocate supplies can be relied on as authority (FR-56 added; FR-10, FR-11, FR-39, FR-46 and Q-1 changed). Replies and drafts are always in English (FR-49 made Won't). Version 1 serves many separate users (FR-57 added). The requirements new in 0.2 are accepted, and their marks removed. OQ-15 answered by measuring the library on 14 December 2026: Appendix A rewritten. The answers left three questions, OQ-16 to OQ-18. |
| 0.4 | 14 Dec 2026 | The owner's answers to OQ-16 to OQ-18 applied. A user who has not stated that they are an advocate is told that NM is built for lawyers (FR-58 added; FR-53 made a Must). Nothing is deleted unless the advocate deletes it, and a matter is archived a year after its last message (FR-51 changed, replacing the five years of 0.3; FR-59 added). A judgment, Act or other official document the advocate supplies can be relied on when it is the issuing body's website copy or bears its seal or signature, and otherwise on the advocate's word after a warning (FR-56 changed; FR-10, FR-11, FR-39, FR-46 and Q-1 follow it). OQ-19 and OQ-20 added. |
| 0.5 | 14 Dec 2026 | The owner's answers to OQ-19 and OQ-20 applied. A deleted matter is gone within 30 days, backups included (FR-51 changed). Matters are kept until the advocate deletes them, with nothing more done for data protection (FR-51 and FR-59 stand). No question is left open. |
| 1.0 | 14 Dec 2026 | Accepted by the owner. The *new* and *changed* marks of 0.3 to 0.5 removed; no requirement changed. |
| 1.1 | 15 Dec 2026 | [DR-001](decisions/DR-001-malware-records-backups.md) applied: files are checked for malware before they are read (FR-60); the owner's records are kept for one year (FR-61); at most a day's work is lost if the machine is lost, and NM works again within a day (FR-62); each backup is kept for 30 days (FR-63). Feedback is deleted with its matter (FR-54 changed). Q-5 points to FR-62 for the loss of the machine. |
| 1.2 | 15 Dec 2026 | [DR-002](decisions/DR-002-architecture-answers.md) applied: users sign in with a Google or Microsoft account, and NM keeps no passwords (FR-34 changed); the owner sees a matter's content only through feedback (FR-64); NM serves at least 50 users from the start, with no fixed limit (FR-65); conversations saved by the archived engine stay with the archive (section 3). |
| 1.3 | 15 Dec 2026 | [DR-003](decisions/DR-003-review-and-tunnel.md) applied: only the replies where a mistake would cost most are independently read; every reply is still checked (FR-25 changed). Encrypting traffic all the way to NM's computer is planned for a later version (FR-66 added; section 3). |
| 1.4 | 15 Dec 2026 | [DR-004](decisions/DR-004-time-limits-not-reviewed.md) applied: replies that work out a time limit leave the review list; code and the advocate check them (FR-25 changed). |
| 1.5 | 15 Dec 2026 | [DR-005](decisions/DR-005-architecture-decisions-accepted.md) applied: no failure is silent; the advocate is told of failures that affect their work, and the owner promptly of failures that need them (FR-67 added). |
| 1.6 | 15 Dec 2026 | [DR-007](decisions/DR-007-web-search-on-request.md) applied: NM searches the web only when the advocate asks, shows what it found as not held law, and relies on a result only once the advocate admits it under FR-56 (FR-68 added; section 3 changed). |
| 1.7 | 15 Dec 2026 | [DR-009](decisions/DR-009-data-decisions.md) applied: the owner can suspend an account, which keeps everything; only the user can close their own account, and closing deletes it and all its matters as FR-51 deletes a matter (FR-51 and FR-57 changed). |
| 1.8 | 15 Dec 2026 | [DR-010](decisions/DR-010-advocates-own-folder.md) applied: the advocate can keep a folder of their own, with templates for drafts and standing instructions, used in all their matters (FR-69 added, a Should; section 3). |
| 1.9 | 15 Dec 2026 | [DR-011](decisions/DR-011-engine-decisions.md) applied: where NM holds that a point the independent reading faulted is right, it may keep it, and shows the advocate that reading's concern beside it (FR-25 changed). |
| 1.10 | 15 Dec 2026 | [DR-012](decisions/DR-012-joining-plans-and-payment.md) applied: users register at their first sign-in and keep their details on a profile page (FR-70); a public website explains NM (FR-71); a trial allowance, plans set by the owner, usage, and payment online through an approved payment service (FR-72 to FR-74); payment and tax records kept permanently and gathered for the owner (FR-75). Signing in stays Google and Microsoft only. FR-23 and FR-57 changed; UJ10 added; section 3 and the glossary follow. |
| 1.11 | 15 Dec 2026 | [DR-013](decisions/DR-013-payment-in-version-2.md) applied: paying online and plans with prices move to version 2 (FR-74 and FR-75 made Won't); in version 1 the owner gives more allowance by hand (FR-70 to FR-73, UJ10, section 3 and the glossary changed). |
| 1.12 | 15 Dec 2026 | [DR-015](decisions/DR-015-sign-in-codes-and-allowance.md) applied: users may also sign in with an email address and password, which NM never keeps in a form that can be read back (FR-34), and set a new one with a code by email (FR-76 added); an email address is confirmed (FR-70); the trial is given once for each email address (FR-57, FR-72); the allowance is checked before every model call, and a turn pauses when it runs out (FR-73). A mobile number confirmed by SMS is planned for version 2 (FR-77 added, a Won't). UJ10, section 3 and the glossary follow. |
| 1.13 | 15 Dec 2026 | [DR-018](decisions/DR-018-late-papers-restores-last-days.md) applied: "How to read this document" now names ten journeys, as section 4 has since version 1.10. No requirement changes. |
| 1.14 | 16 Dec 2026 | [DR-019](decisions/DR-019-reuse-connections-and-agreeing.md) applied: at registration a user accepts the notice on sharing with the AI model provider as well, and accepts each of the three texts again when it changes (FR-70); the public pages name that notice (FR-71). Appendix A names the case index. |
| 1.15 | 16 Dec 2026 | [DR-032](decisions/DR-032-codes-in-version-2.md) applied: one-time codes by email move to version 2. FR-76 now holds confirming an address with a code and setting a new password for a forgotten one, and is a Won't; FR-70 no longer asks for a code. Section 3 and the glossary follow. |
| 1.16 | 16 Dec 2026 | Changed directly at the owner's word, after a review of the requirements, with no decision record. NM works contentious and non-contentious matters alike: the issue replaces the dispute as the unit of the work, and a matter may have no forum (FR-09, FR-15, FR-16, FR-27, FR-30, FR-40, UJ11 and the glossary). It works as a senior would: it says when the advocate is wrong, raises what was not asked and puts first what cannot wait, looks for authority against, weighs what must be proved, recommends a course, and takes stock when the matter changes (FR-79 to FR-82, FR-85 and FR-86 added; FR-15 changed; FR-16 made a Must). A time limit is a period, with an earliest day as well as a last, and replies that work one out, or conclude that a step is in time, are independently read again, reversing DR-004 in part (FR-17, FR-25). NM may name law it does not hold, but says nothing of what it provides (FR-78 added; FR-10, Q-1, sections 3 and 7 changed). A citation names the court as the judgment does, and gives a paragraph number only where the judgment prints it (FR-44). Conflicting judgments, versions of the law, applying a judgment to the facts, translations and court rules are covered more fully (FR-38, FR-41 to FR-43, FR-45). Protected identities stay out of what leaves the advocate's hands, and a draft is set beside the client's earlier statements (FR-87 and FR-89 added). NM reads every paper and shows what it read (FR-06). FR-26 names more kinds of reply. New Shoulds: a hearing note (FR-88, UJ12), examining a draft someone else prepared (FR-90), interest (FR-84) and a changed library (FR-83). Q-4 is measured dimension by dimension, with harm graded apart. Section 7 and D-1 say where detailed lists and the library's growth belong, and Appendix A notes the store's court names and paragraph numbers. 02, 03 and 04 have not yet followed. |
| 1.17 | 16 Dec 2026 | Changed directly at the owner's word, after a second review, with no decision record. Faults corrected: a search that finds nothing no longer stands for a library that holds nothing (FR-14, FR-79); NM says when its law was taken, not that it is current to a date (FR-41, Appendix A); it says which earlier conclusions it re-checked (FR-82); a protected identity is withheld in a judgment's title or words too, and that requirement prevails (FR-87, with FR-11 and FR-44); a fact from a recording is cited by its place in it (FR-02, FR-07); a template that departs from a prescribed form is pointed out (FR-45); a Won't needs no journey (section 4); Appendix A takes judgments' dates from the case index. Full advice, not every reply, covers FR-15 to FR-17, FR-80 and FR-81 (FR-26), and NM finds every time limit (FR-17). Inferences and assumptions are marked (FR-08); evidence is weighed for whether it can be admitted and relied on, and for how to obtain or preserve it (FR-80); the recommended course is put in order, tested against its strongest challenge and given a fallback, with settlement among the courses (FR-81). Non-contentious work and the quality of a draft have requirements of their own (FR-91 and FR-92 added). Revising a draft is a Must, changing the priority accepted in OQ-14 (FR-48). A point the independent reading shows its sources do not support is never kept, changing DR-011 in part (FR-25). NM never says it has established a supplied document's authenticity (FR-56). Q-4 grades practicality and candour, judges harm by what it could cost the client, and adds a long record to the test matters. 02, 03 and 04 have not yet followed. |
| 1.18 | 16 Dec 2026 | Changed directly at the owner's word, after a third review of the requirements and a review of what advocates would pay for, with no decision record. Faults corrected: a point of research can have more than one outcome (FR-14); a time limit that missing law, papers or facts leave unknown is said to be so (FR-17); NM says when the text of a law was taken, or that the date was not recorded, as it was not for 612 held texts (FR-41, Appendix A); relying on a document under FR-56 is no longer a critical failure in Q-4; a paper includes a recording, defined once (FR-06, FR-38, Q-1 and the glossary). Added to existing requirements: time limits set by a court's order or an agreement (FR-17); whether a judgment is still good law, and how far that check reaches (FR-13); what a judgment decided, apart from what it said in passing (FR-43); clients whose interests could conflict (FR-09); what a draft must disclose (FR-92); witnesses as well as papers, and an evidence table (FR-80); advice that opens with its answer (FR-26), and attention put in order (FR-86); a hearing note made for its hearing and stage (FR-88); a draft examined against the document it answers (FR-90); earlier work brought up to date when the matter changes (FR-82); a fuller board (FR-30); a chain of title or of transactions traced (FR-91); and briefs and examinations of drafts independently read (FR-25). New Musts: a brief (FR-93), a chronology (FR-94), comparing documents (FR-95), preparing for a consultation with the client (FR-96) and testing the advocate's own case (FR-97). New Shoulds: preparing the examination of witnesses (FR-98), a letter to the client (FR-99) and preparing for a negotiation (FR-100). Made Musts: downloading a reply (FR-28), working on a phone (FR-55, changing the priority accepted in OQ-14), the hearing note (FR-88) and examining a draft (FR-90). Journeys UJ13 to UJ18 added, and UJ2 and UJ12 widened. Qualities Q-10 (verifiable) and Q-11 (saves effort) added after Q-4, the others keeping their order. Sections 1 and 3 follow, and Q-4 gains tasks and test matters. 02, 03 and 04 have not yet followed. |
| 1.19 | 16 Dec 2026 | [DR-034](decisions/DR-034-reliability-of-legal-work.md) applied. FR-101 to FR-110 add ten Musts covering uncertain readings, omissions, the basis for conclusions, changes of view, independent review, corrections, limits on advice, separation of matters, verification before use and which version applies. FR-11 requires the cited passage to support the point in context. FR-25 requires checks on the work actually shown. FR-82 and FR-94 clarify how earlier work is brought up to date. UJ2, UJ5, UJ8 and UJ17 widened. UJ19 added. Q-12 to Q-15 and the release checks in section 6 cover consistency, regression, material omissions and uncertainty. Merged the same day with the rest of the changes the owner agreed after an analysis of how AI can go wrong in legal work: each party and person kept distinct (FR-09); a fact never resting on NM's own earlier work (FR-07, Q-1); judgments found under the earlier provision that a new law re-enacts (FR-41); a provision read whole (FR-79); omissions checked against the law NM may rely on (FR-102); each condition of a rule taken in turn, and how firm each conclusion is (FR-103); an independent reading that opens the papers and searches the held law itself (FR-105); what to verify put in order (FR-109); the models and their versions approved and recorded (FR-33, FR-36); any other loss of quality released only with the owner's acceptance, and each failure found made a test case (section 6); five more test matters; and an independent reading, a test matter and a release defined in the glossary. 02, 03 and 04 have yet to follow. |
| 2.0 | 16 Dec 2026 | [DR-035](decisions/DR-035-requirements-baseline.md) applied, after a review of version 1.19, and accepted by the owner as the baseline going forward. Ten corrections, with no new requirement and no change of priority. A provision that may continue an earlier one is compared with it, and a judgment given under the earlier one is relied on only as far as its reasoning still stands (FR-41); Appendix A no longer says that holding both sets of criminal laws meets FR-41. A reply of any length that advises a step the client could not easily undo is independently read, widening DR-003, and a check that finds law or a paper missing has not failed (FR-25). How settled the law is, how far the evidence proves the facts and how clearly the law applies to them are kept apart, and an earlier conclusion of law relied on again is checked against the library as it now stands (FR-103). A draft that leaves out a required disclosure is never presented as complete (FR-92). Work pauses if an approved model is withdrawn before its replacement has been tested (FR-36). A test built from feedback is an invented matter, a loss of quality is told apart from ordinary variation, and a fault is recorded at each step where it arose (section 6). 02, 03 and 04 have yet to follow. |
| 2.1 | 17 Dec 2026 | [DR-037](decisions/DR-037-lost-answers-and-faults-found-later.md) applied, with the change to FR-51 in [DR-038](decisions/DR-038-postgresql.md), both accepted by the owner. A call whose answer was lost, before it arrived or before NM saved it, may be made again; saved work is not redone, and the advocate is never charged twice for the same work (FR-32, Q-5). Each reply also records which release of NM's own code produced it (FR-33). FR-111 is a new Must, with UJ20 and a test of reliability: when a fault in NM itself is found after work was given, what was faulty is withdrawn, the work it may have affected is found and sorted, and each advocate concerned is told what to check, with a corrected version free of charge. FR-51 says what "gone" means for a deleted matter. 01 now holds 111 functional requirements, 92 of them Musts, and 20 journeys. |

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
- **traces to a user journey** (UJ1 to UJ20, section 4), which shows why it exists. A quality requirement, or a functional
  one marked Won't, need not.

An example of the difference. "NM should be accurate" cannot be tested, so it is not a requirement. "Every quotation of a
passage is word for word" (FR-11) can be tested, so it is.

---

## 1. Vision and problem

An Indian advocate's work on a matter turns on three things. They read the papers closely, find the law that governs each issue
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

A genuine passage can be read wrongly. An accurate account can leave out the one paper that changes the answer. NM checks
what might defeat its conclusion, says what remains open and tells the advocate when earlier work needs reconsidering.

It helps at every point of a matter's life: taking it on, meeting the client, researching, drafting, preparing for a hearing or a
trial, negotiating, and looking again when new papers arrive. It turns an unfamiliar, incomplete and often contradictory set of
papers into work the advocate can use with confidence, and keeps that work up to date as the matter develops.

NM works with advocates in every area of Indian practice, in contentious and non-contentious matters alike. It says when it
thinks the advocate is wrong, raises what they have not asked, and looks as hard for the law against the client as for the law
that helps. Where the law that governs a matter is not in its library, it says so, and says which of its conclusions that leaves
open.

## 2. Users and stakeholders

Throughout this document, **the advocate** means NM's user. NM is built for enrolled advocates and for others with legal
education and knowledge, for example a law graduate working in chambers or an in-house lawyer. It works and talks with its user as
one lawyer with another. Anyone may use NM: it takes a user's own statement of their qualification as given, checks nothing, and
works with every user in the same way (OQ-9). The one difference: a user who has not stated that they are an advocate is told
that NM is built for lawyers, and that its replies are not advice to act on without one (FR-58, OQ-16).

Version 1 serves many users, at least 50 from the start (FR-65). Each works alone, on their own matters (OQ-13).

| Who | Relationship | What they need from NM |
|---|---|---|
| The advocate | Primary user | Sound, sourced advice and drafts; plain questions when NM needs something; no lost work |
| The advocate's client | Affected. NM is not built for them. | Their confidential papers protected; advice and drafts that hold up |
| The owner and operator | Runs and governs NM | Control of model instructions and spending; evidence of quality; a record that explains every failure |
| The other side and the court | Affected. | Nothing from NM directly, but NM's citations and drafts will be tested before them, so they must hold |

## 3. Scope

**In scope for version 1.**
- Taking in a matter, including papers in Hindi, Telugu and Urdu, translated into English.
- Understanding it.
- Finding the law in the held library.
- Advice on each issue, in contentious and non-contentious matters alike.
- Time limits.
- Drafting, letters to the client among them (FR-99).
- Briefs, chronologies and comparisons of documents (FR-93 to FR-95).
- Preparing the advocate for a hearing, a consultation with the client, the examination of witnesses or a negotiation, and testing
  the case they mean to put (FR-88, FR-96 to FR-98, FR-100).
- Questions to the advocate.
- Keeping and resuming the work.
- The advocate's own folder of templates and standing instructions, used in all their matters (FR-69).
- The public website (FR-71), registering and the profile (FR-70), and the trial allowance and usage (FR-72, FR-73).
- What the owner needs to govern and diagnose NM.

**Out of scope (Won't).**
- Replacing the advocate's judgment, or acting for the client.
- Law from a model's memory, or from anything outside the held library and the documents the advocate supplies. A web page
  found at the advocate's request is shown, not relied on as law (FR-68). NM may name law it does not hold, but says nothing of
  what it provides (FR-78).
- Filing, sending or contacting anyone.
- Case management, billing the advocate's clients, or a diary.
- Paying online, and plans with prices. Planned for version 2 (FR-74, FR-75; DR-013).
- A mobile number confirmed by SMS. Planned for version 2 (FR-77; DR-015).
- One-time codes by email: confirming an email address, and setting a new password for a forgotten one. Planned for version 2
  (FR-76; DR-032).
- Adapting NM for people without legal training. Anyone may use NM, but beyond the notice in FR-58 it works with every user as it
  would with an advocate (OQ-9).
- Replies and drafts in any language other than English (OQ-12).
- Sharing a matter with others, such as colleagues in chambers. Planned for a later version (FR-52).
- Encrypting traffic all the way to NM's own computer, so that no service it passes through can read it. Planned for a later
  version (FR-66).
- Building the held-law library. That is a separate job; NM depends on its result (section 8, Appendix A).
- Conversations saved by the earlier, archived engine. They stay with the archive, and NM does not open them (DR-002).

## 4. User journeys

Each journey is a story of NM in use. Every functional requirement in section 5 traces to at least one, except a Won't, which may have none.

| # | Journey |
|---|---|
| UJ1 | **A new matter.** An advocate sends a plaint and a legal notice as PDFs and asks where their client stands. NM reads everything. It may set out its understanding or ask questions first. It finds the law for each issue, the law against the client included, and replies with advice they can act on, each point sourced. Where it sees something material they did not ask about, it says so. |
| UJ2 | **Coming back.** Days later the advocate opens the matter and sends the other side's reply. NM reads it in the context of the whole matter and brings the issues up to date. It points out a date it used wrongly before, what turns on it, which earlier work needs correction and what still needs checking. The advocate opens the old hearing note, sees the warning and asks for a fresh note and chronology. NM explains the changes. |
| UJ3 | **NM needs something.** NM needs the date the notice was received. It asks, carries on with the work that doesn't depend on the answer, and finishes once it is answered. |
| UJ4 | **A correction mid-work.** While NM is researching, the advocate writes that a date in the papers is wrong. NM takes the correction in before it replies, and says where it differs from the paper. |
| UJ5 | **Interrupted.** The AI service fails during the independent reading of a draft, or the advocate presses Stop. The advocate sees why the draft is waiting. When they press Continue, NM completes the checks on the version that takes account of any intervening correction and shows the draft. Work is kept and nothing is paid for twice. |
| UJ6 | **A draft.** The advocate asks for a reply to a legal notice. NM drafts it in the form the law requires, from the facts in the papers and the held law, leaves marked blanks for facts it does not have, and the advocate downloads it as a Word file. |
| UJ7 | **Something went wrong.** The owner opens the record of a turn that stopped, and sees which step failed and why, without having to run it again. |
| UJ8 | **A paper in another language.** The advocate sends a Hindi FIR and a voice note. NM translates them into English, labels the translation as its own and cites the original page or place in the recording. Two readings of a name could point to different people. NM shows the uncertainty, asks for clarification and carries on with what it can establish. |
| UJ9 | **Finishing with a matter.** Once a matter is over, the advocate deletes it, and its papers and work are removed. |
| UJ10 | **Joining.** Someone reads the public website, signs in with their Google account, or with an email address and password, registers, and tries NM on a matter within the trial allowance. When it runs out, they ask for more. Choosing and paying for a plan comes in version 2. |
| UJ11 | **Advice before any dispute.** An advocate sends an agreement their client is about to sign, and asks what it exposes the client to. There is no dispute, and no court or tribunal is involved. NM reads it, sets out the issues and the risks, says what to change and why, each point sourced, and drafts the clauses it proposes. |
| UJ12 | **Preparing for a hearing.** The matter is listed tomorrow. The advocate asks NM to read the whole file and prepare them. NM gives a short note: what to say and in what order, what the bench is likely to ask and how to answer, what the other side will say and how to meet it, and the passages to read out. The advocate then tries out the argument they mean to make, and NM attacks it as the other side would. |
| UJ13 | **Taking over a matter.** Another advocate hands over a file part-way through, with the next date two weeks off. NM reads all of it and gives a brief and a chronology: where the matter stands, what is disputed, what is outstanding and what needs attention first, each point sourced. |
| UJ14 | **Before meeting the client.** The client has sent a long account, photographs, a voice note and some of the papers, and the account does not match the papers. Before the meeting, NM gives the advocate the questions to ask, the most important first, the papers to ask for and the decisions the client must make. |
| UJ15 | **Checking a junior's draft.** A senior receives a junior's draft written statement and the plaint it answers. NM goes through the plaint's allegations one by one: which the draft answers, which it leaves unanswered, what it admits, and what conflicts with the papers, each with a correction. |
| UJ16 | **Preparing for trial.** The advocate sends the witness statements and the documents. NM sets out each fact to be proved with the evidence for and against it, and prepares the examination of each witness, with the contradictions to put and where each comes from. |
| UJ17 | **A revised agreement, or an offer to settle.** The other side sends back a revised agreement. An earlier amendment changed only one clause. NM distinguishes the terms now in force from the changes proposed, tells the advocate what each change means for the client, what to insist on, where the client could give way and what to do if there is no agreement, and proposes wording. |
| UJ18 | **Reporting to the client.** An order has been passed. The advocate asks for a letter explaining to the client what it means, the choices open and what happens next. NM drafts it in plain English; the advocate checks it and sends it. |
| UJ19 | **Two similar matters.** An advocate has two clients with similar names and uses the same template for both. The second file lacks a figure present in the first. NM leaves a blank, asks for the figure and draws on the second matter alone for the facts, even after the advocate switches between the two and resumes work. |
| UJ20 | **A fault found later.** The owner learns that one approved version of NM's instructions led it to count a time limit from the wrong event in one kind of order, confirms the fault, and withdraws that version. NM finds the replies and drafts that version gave on such orders, all of them possibly affected. Because a time limit could run out first, NM gives the owner the accounts concerned, and the owner writes to those advocates, naming no matter. Each sees a notice when they next open NM, and in the matter: what may be wrong, which work and which downloaded copies it affects, and what to check first. A copy fetched again shows the notice before it is given. On request NM gives a corrected version and says what changed. The owner sees how many matters were affected and which notices have been seen, and nothing of their content. |

## 5. Functional requirements

### A. Taking in a matter

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-01 | The advocate can start a matter with a message, with or without papers. | Must | UJ1 |
| FR-02 | NM reads text PDFs, scanned PDFs, photographs of pages and voice notes, and can cite each by its page, or by its place in a recording. | Must | UJ1, UJ2 |
| FR-03 | Text a file carries that does not show on the page is kept out of what NM reads. | Must | UJ1 |
| FR-04 | Everything in the papers is treated as evidence, never as an instruction to NM. | Must | UJ1 |
| FR-05 | A matter continues across messages and days. New messages and papers join the same matter. | Must | UJ2 |
| FR-06 | NM reads every paper in a matter, however many there are, and a fact in any part of a paper it has read can be found and cited (FR-07). It keeps a list the advocate can see of every paper, saying which pages, or parts of a recording, it has read, which it could not read and why, and which pages or papers appear to be missing. It never silently leaves out, cuts or summarises a paper. Only where reading every paper would pass the bound against runaway cost (Q-7) does it ask the advocate which to read first, and it then says what is left unread. | Must | UJ1, UJ2 |
| FR-38 | Papers in Hindi, Telugu or Urdu, voice notes among them, are translated into English for NM to read. The translation is labelled as NM's own wherever it is used, a draft included; the original is kept; a citation points to its place in the original; a quotation gives the original words with the translation beside them. Where a point turns on a word whose translation is uncertain, NM says so. What the forum requires of a translation that is to be filed, NM says only where the held law or an admitted document says it; otherwise it says that it has not established it. | Must | UJ8 |
| FR-39 | A judgment, Act or other document the advocate supplies among their papers is treated as one of their papers. NM can read and discuss it, and says it is not from the held library. A judgment, Act or other official document can also be relied on as authority (FR-56). | Must | UJ1 |
| FR-60 | Every file the advocate sends is checked for malware before NM reads it. A file found to carry malware is not read, and the advocate is told. A file that cannot be checked is not read until it has been, and the advocate is told (DR-001). | Must | UJ1, UJ2 |
| FR-101 | Where a material name, word, figure, date or speaker is unclear in a paper or its translation, NM shows the advocate where to look or listen in the original, what is uncertain and what turns on it. It gives plausible readings where it can and asks for a clearer copy or confirmation if needed. Until resolved, the uncertainty follows each affected point (FR-107). NM never quotes a doubtful reading as exact. A clarification from the advocate is cited as theirs (FR-07). | Must | UJ3, UJ8, UJ14 |

### B. Understanding the matter

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-07 | Every fact NM states cites its page, its place in a recording, or the advocate's message that gave it, never NM's own earlier work (FR-103). | Must | UJ1 |
| FR-08 | Each party's account is kept as theirs. A disputed fact is never stated as settled. An inference NM draws is marked as its own, with the facts it rests on and any other explanation those facts fairly allow, and an assumption is marked as one. | Must | UJ1 |
| FR-09 | NM identifies the client; which party the advocate acts for, and in what capacity the client acts, such as a legal heir, a director, a guardian or the holder of a power of attorney; where the advocate acts for more than one party, whether their interests could conflict, as when co-accused may blame each other; what the advocate asks, and what the client wants to achieve; the issues; and, where the matter is in a proceeding, the stage it has reached. Where a court has framed the issues, or the points for decision in an appeal, NM works to that framing and says where it sees others. It keeps each party and person distinct by name, role and capacity. Where the papers may call one person by different names, or two people or companies by similar ones, such as companies in one group or a name spelt in several ways, it says so, and asks where it could change the advice. It can set out its understanding for the advocate to correct, and asks where the side or the capacity is unclear. | Must | UJ1, UJ2, UJ11 |
| FR-40 | NM identifies the forum of the matter where it has one: the court, tribunal, arbitral tribunal or authority that decides it or would decide it, and in which state. The forum decides which judgments bind and which procedure applies. NM asks where the forum is unclear and it would change the advice. A matter with no forum, such as advice on an agreement before it is signed, is worked without one. | Must | UJ1, UJ11 |
| FR-93 | The advocate can ask NM for a brief of a matter, for their own use or to brief another advocate. It sets out the parties and the capacity in which the client acts, what the client wants, what has happened and where the matter stands, the material facts and which of them are disputed, the issues likely to decide it, the strengths and weaknesses of the client's position, the papers and authorities that matter, and what needs attention next. Each material point gives its source. The advocate can ask for it shorter or fuller. | Must | UJ13 |
| FR-94 | NM can set out the material events of a matter in date order, from all its papers and messages. Each event says what happened, when, who took part and its source, and, where it matters, why it matters. NM points out dates that conflict or are uncertain, gaps in the sequence, and events that rest on a disputed account (FR-08). When new material affects a chronology, NM flags the change and brings it up to date on request (FR-82, FR-106). | Must | UJ1, UJ2, UJ13 |
| FR-95 | The advocate can ask NM to compare two or more documents, such as successive versions of an agreement, a plaint and the written statement that answers it, or a witness's accounts given at different times. NM points out each material addition, omission, change and inconsistency, with the passage in each document; tells a change of substance from a change of wording; and says how each material difference bears on the client's rights, obligations, evidence or course. | Must | UJ16, UJ17 |
| FR-110 | Where papers or instructions differ, NM identifies which applied to the point at the time in question and gives the basis for its view. It distinguishes a proposal from an agreed change, and the date of a document from when it took effect. It identifies the passages that replace, qualify or leave in force earlier terms or directions, including any conditions. A later date or order of receipt alone settles nothing. Where the effect is unclear, NM explains the alternatives under FR-107. | Must | UJ2, UJ4, UJ11, UJ17 |

### C. Finding the law

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-10 | Law comes only from the held library, and from official documents the advocate supplies that NM relies on under FR-56. NM may name law it does not hold only as FR-78 allows, and rests nothing on it. | Must | UJ1 |
| FR-11 | Every citation of law points to a passage NM retrieved from the library or read in a document relied on under FR-56. The passage in context must support the point for which it is cited, including any qualification that affects the answer. Every quotation is word for word, except that an identity withheld under FR-87 is marked as withheld. | Must | UJ1 |
| FR-12 | An Act or judgment the advocate names is matched exactly. Near matches are offered as candidates for the advocate to confirm, never chosen silently. | Must | UJ1 |
| FR-13 | For each judgment NM relies on, it looks in the held judgments for later ones that overrule it, doubt it, limit it or refer the question it decided to a larger bench, and addresses what it finds, including any later treatment the library records. It says how far that check reaches (FR-14): a later judgment it does not hold, such as a High Court judgment given after 2018, may exist. | Must | UJ1 |
| FR-14 | NM tells apart four outcomes of its research: it found law on the point; it searched the library and found nothing; the library does not cover the source, court, place or period the point needs (Appendix A); or the search could not be done, or was not finished. It says each that applies to a point, and how each bears on its conclusion: often more than one does, as when it finds Supreme Court authority but does not hold the forum's own High Court's recent judgments. A search that found nothing does not show that the library holds nothing, and none of the last three shows that no law exists, so NM says neither. | Must | UJ1, UJ5 |
| FR-41 | Where the law has changed over time, NM applies, for each question, the provision in force on the date that matters for that question, and says which version it used. The dates can differ within one matter: the date of an offence decides the law that defines it, while procedure can turn on when the proceeding began. An Act can come into force section by section, so NM looks at the provision, not only the Act. Where the library lacks the version needed, it says so. NM can say when the held text of a law was taken from its source, or that the date was not recorded, in which case a later amendment may be missing from it, and it says so wherever it relies on such a text. It can also say that a later change, or a judgment it does not hold, may exist: the newest Act or judgment it holds does not show that the library is complete up to that date. (For example, the criminal laws in force from 1 July 2024 replaced the Indian Penal Code, the Code of Criminal Procedure and the Indian Evidence Act.) Where a provision may continue an earlier one, as many sections of those laws do, NM looks for judgments under both, compares the two texts, and says what was kept, changed, added or removed, including where one provision was divided or several were joined. It relies on a judgment given under the earlier provision only as far as the change leaves its reasoning standing, and says why. A table or a note matching old provisions to new helps NM find them, but the conclusion rests on the texts themselves. | Must | UJ1 |
| FR-42 | For each judgment relied on, NM says which court gave it and whether it binds the forum of the matter or only persuades. Where held judgments point different ways on a question, NM says whether they truly conflict, which governs the forum and why, or that the question is unsettled. It never prefers a judgment only because it is the later one, and treats a judgment as given without regard to binding law (per incuriam) only where the held law supports that view. | Must | UJ1 |
| FR-43 | NM tells apart the court's own reasoning from what counsel argued, what the court quoted and any dissent, and what the decision turned on from what the court said in passing. It states as the court's holding only what the decision turned on, in the reasoning of the court or of the majority, and marks a remark made in passing as such. For each judgment it relies on, it says how its facts compare with the matter's, why it applies, and how the other side could distinguish it. | Must | UJ1 |
| FR-44 | Each judgment cited is named with its parties, the court that gave it (named as the judgment itself names it), its date and the citations the library holds, so that the advocate can cite it in court. A paragraph is cited by its number only where the judgment numbers its own paragraphs; otherwise NM quotes the words it relies on. It never gives a paragraph number of its own making. A person whose identity the law protects is not named in what leaves the advocate's hands (FR-87). | Must | UJ1, UJ6 |
| FR-56 | A judgment, Act or other official document (such as rules, a notification or a government order) that the advocate supplies can be relied on as authority, as held law would be. It qualifies when it is the copy published on the issuing court's or authority's own website, or bears that body's seal or signature. Where NM cannot see either, it warns the advocate, and then relies on the document on the advocate's word. NM marks the document as supplied by the advocate and not held in the library, says when it relies on the advocate's word, and for a judgment says whether it binds the forum (FR-42). It never says that it has established a document's authenticity. | Must | UJ1, UJ2 |
| FR-68 | NM searches the web only when the advocate asks for it in a message. It shows what it found and where, marked as found on the web and not held law, and never relies on a web page as authority by itself. A result the advocate admits is treated as a document the advocate supplies, and is relied on only under FR-56 (DR-007). | Should | UJ1 |
| FR-78 | Where a matter may turn on an Act, rule or other official instrument that the library does not hold, NM names it, marked as not held and not checked, and says why it may matter, from the facts or from held law. It says nothing of what that law provides: no section, wording, effect, condition, remedy or time limit. It says which of its conclusions depend on it, and asks the advocate to supply it or to ask for a web search (FR-68). It relies on that law only once the advocate supplies it, or admits it from a web search, and then only under FR-56. NM never names a judgment in this way. | Must | UJ1, UJ11 |
| FR-79 | For each material conclusion of law, NM looks in the held law for authority that could defeat or qualify it, and says what it found. Where it finds none, it says which of the outcomes in FR-14 applies, and names what the library does not cover that could hold such authority, such as the judgments of the forum's own High Court. It never says that no such authority exists. For a provision it relies on, the search includes the rest of that provision, such as a proviso, an exception or an explanation, the definitions it uses, and any provision that overrides it. | Must | UJ1 |

### D. Analysis and advice

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-15 | For each issue, NM says where the client stands and why; the strongest case against the client, from the other side where there is one; any objection the forum could take of its own accord, such as to its jurisdiction, to delay or to the relief sought; what can still go wrong; what could change its view; and the next steps open to the advocate (FR-81). It says which issue is likely to decide the matter, and keeps the strength of the law apart from the strength of the case on the facts and the evidence. It gives no numerical chance of success. Where a fact that matters is disputed, or cannot yet be known, it says what its advice would be on each likely version. | Must | UJ1, UJ2, UJ11 |
| FR-16 | NM says how the issues, and any proceedings, bear on each other: a statement, concession or step in one that can hurt the client in another, and remedies and forums that compete. | Must | UJ1, UJ2 |
| FR-17 | NM finds every time limit that bears on the steps open to the client, whether the law, a court's order or an agreement sets it, such as the date by which a sum must be deposited for a stay to continue. Each time limit gives its source, the event that starts it and the working, in a form that can be checked, and the period in which the step can be taken: its earliest day where one is set, its last day, what must happen first, and any time the law leaves out of the count. Where the starting event or the source is uncertain, NM works out each possibility, and where their periods do not overlap it says so plainly, rather than offering one date as safe. Where law NM does not hold, or a paper or fact it lacks, could set a time limit or change one, NM says so and what must be checked, and treats it as urgent where the time could run out (FR-78, FR-86). Where a court may condone delay, NM says so, but never counts a delay as condoned, and says where the law allows no condonation beyond an outer limit. Every conclusion that a step is in time, premature or too late rests on a time limit worked out in this way. Wherever a time limit is shown, on the board or in a draft, its earliest day, where it has one, is shown with its last. | Must | UJ1, UJ3 |
| FR-18 | Amounts and dates match the papers, and any arithmetic is shown so that it can be checked. | Must | UJ1 |
| FR-80 | Where facts must be proved, NM says for each issue what must be proved and by whom, which papers or witnesses would prove it, and what is missing or weak, including where papers contradict each other, the client's own among them. Where it matters, it says whether a paper can be admitted in evidence as it stands, such as an electronic record that needs a certificate, how far it can be relied on, and how missing evidence could be obtained, or preserved before it is lost. The advocate can ask for this as a table that sets each fact to be proved beside the evidence for it and against it, what is missing, and what to do next. | Must | UJ1, UJ2, UJ16 |
| FR-81 | NM sets out the courses the advocate may properly take, settlement among them where it is possible. For each it says what must happen first, such as a notice, mediation or a sanction, and any exception the law allows; what could bar it, such as a law or an agreement that takes the matter away from the ordinary courts, a claim lost by leaving it out of an earlier suit, or a question already decided; and what it could cost the client elsewhere (FR-16). Where the material supports it, NM recommends one course and says what the recommendation depends on. For that course it says in what order to take the steps, and whether any should be taken before the other side learns of them; how the other side is likely to respond; whether the likely result is worth its cost, delay and risk to the client; whether success would give the client what they want (FR-09); and what to fall back on if it fails. It tests the recommendation against the strongest challenge it could meet, and says whether it survives. The choice stays with the advocate and the client. | Must | UJ1, UJ11 |
| FR-82 | When a new paper, correction or answer is taken into account, NM says which earlier conclusions and recommendations changed and why, which it checked and found still to hold, without repeating them, and which it has not checked. It does the same when it discovers a mistake in its own work. It says whether a step it recommended has become unsafe or unnecessary and whether anything has become urgent. It identifies the affected work under FR-106. A late paper waiting for the advocate's next request is shown as awaiting consideration (DR-018). | Must | UJ2, UJ4 |
| FR-83 | When the advocate returns to a matter after the library has changed, NM says where the change bears on what it said before, such as a new judgment, an amendment, or a judgment it relied on that a later one has overruled. Earlier replies stay as they were (FR-31). | Should | UJ2 |
| FR-84 | NM can work out interest, simple or compound, including at a rate that changes during the period, with its working shown as FR-18 asks. | Should | UJ1 |
| FR-91 | Where the advocate asks NM to review or prepare a transaction or a document that is not in dispute, such as an agreement, a title or a question of compliance, NM says what exposes the client to risk, what protects them and what is missing; which terms are unclear, one-sided or inconsistent with each other; whether the document can be relied on and enforced as it stands, for example stamped and registered as the law requires; and what to ask for first in negotiation, with the wording it proposes. Where a matter turns on a series of transactions or documents, such as a chain of title, NM traces how rights, obligations or ownership passed or changed, and points out breaks in the chain, descriptions that do not match and instruments that are missing. Where a conclusion needs a record NM cannot search, such as the land records for a title, it says what the papers show and what must still be checked there. | Must | UJ11, UJ17 |
| FR-97 | The advocate can put forward an argument, a reading of the law, a course they intend or their theory of the matter, and ask NM to test it as the other side would. NM says what supports it, what it assumes, the strongest objections to it, the facts or law that could defeat it and any better way, and which parts hold, which need strengthening and which should be reconsidered. It tests the advocate's case as hard as its own (FR-81), and holds or changes its view as FR-85 says. | Must | UJ12 |
| FR-100 | Where negotiation or settlement is open to the client, the advocate can ask NM to prepare them for it. NM sets out what the client wants from it, what the client must not give up, where it could give way, what the other side is likely to want and to resist, what accepting or refusing a proposal would lead to, and what the client can fall back on if there is no agreement, such as what continuing the dispute would likely bring. It says which instructions are needed from the client, and can propose terms and wording, saying whether the wording secures what was agreed. | Should | UJ17 |
| FR-102 | In answering the advocate's question, NM checks for material omissions against the papers, the advocate's instructions and the law it may rely on (FR-10). It looks for what could change the answer, including a contrary fact, an exception, an objection, a precondition, a remedy or a time limit. It takes account of what it finds, raises other material issues briefly (FR-86) and identifies any gap that prevents a conclusion (FR-107). Where a task calls for checking each item, such as each allegation in a plaint (FR-90), NM accounts for every item or identifies what it could not check. | Must | UJ1, UJ11, UJ12, UJ13, UJ15 |
| FR-103 | For each material conclusion NM identifies the facts, law and assumptions it turns on, how they lead to the conclusion and what would change if a material assumption proved wrong. Where a rule applies only if conditions are met, NM takes each condition in turn and says whether the facts meet it, with the source for each. It says how firm each conclusion is, keeping apart how settled the law is, how far the evidence establishes the facts and how clearly the law applies to them, and which of these limits the conclusion; where the material cannot support a conclusion, FR-107 applies. It traces a point carried over from earlier work to the underlying source and, for a point of law, checks it against the library as it now stands (FR-13, FR-83). NM's own earlier account, calculation or draft is never evidence that its premises are true. | Must | UJ1, UJ2, UJ3, UJ11 |
| FR-104 | When NM gives a materially different answer to the same question in a matter, it identifies the earlier answer, explains the difference and says which view it now supports and why. It distinguishes a change in the facts, law or instructions from a correction or a different judgment on the same material. If it cannot resolve the difference, it identifies the disputed point and follows FR-107. | Must | UJ2, UJ4, UJ12 |
| FR-107 | When the available material cannot support a conclusion, NM says exactly what remains open, why it matters and what would settle it. It gives conditional answers where the alternatives can be supported (FR-15, FR-17) and withholds any unsupported conclusion and any step that depends on it. It puts an urgent risk first and carries on with work that does not depend on the unresolved point. In a draft it marks a gap where a required fact is missing (FR-46). | Must | UJ1, UJ3, UJ6, UJ8, UJ11 |

### E. Working with the advocate

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-19 | NM asks for what only the advocate can supply, where the answer could change the advice, and waits with no time limit. It may say what it would assume, so the advocate can simply agree. | Must | UJ3 |
| FR-20 | NM does not ask again what the advocate has already answered. | Must | UJ3 |
| FR-21 | The advocate can write while NM works. NM takes the message into account before its next reply, and says where it differs from a paper. | Must | UJ4 |
| FR-22 | The advocate can stop NM at any time and continue later. | Must | UJ5 |
| FR-23 | NM never asks for a password, a code or a card number in a reply, draft or question, and never sends a link. A card number is given only on the payment service's own page (DR-012). | Must | UJ3, UJ10 |
| FR-24 | NM never says that anything was done, saved, sent or filed unless the system has confirmed it. | Must | All |
| FR-69 | The advocate can keep a folder of their own, apart from their matters, of material NM uses in all their matters, such as templates for drafts and standing instructions on how they want the work done. NM uses an item where it applies and shows which it used. An item never sets aside NM's rules on law and confidentiality. Only the advocate sees their folder (DR-010). | Should | UJ1, UJ6 |
| FR-85 | NM says plainly when it thinks the advocate is wrong: on the law, on the facts, or on the course they intend. It says why, with its sources, and offers a better way where there is one. It changes its view for a new fact or a better argument, not because the advocate insists. On a choice that is the advocate's or the client's to make, it gives its view once, and then works as instructed. On the law and the facts it holds its view; asked to go ahead all the same, it does the work within its rules on law and facts, and says where the work rests on the point it thinks wrong. | Must | UJ1, UJ2, UJ4 |
| FR-86 | NM raises any material issue the advocate has not asked about, briefly, even when it answers a narrower question. An issue is material when it could change the outcome or the advice. Anything that cannot wait, such as a time limit about to run out, an auction, a demolition or an arrest, comes first in the reply. Where several things need the advocate's attention, NM puts them in order: what needs attention now, what could change the outcome, what should be looked into further, and what matters less, saying what could be lost by delay where the papers show it. | Must | UJ1, UJ2 |
| FR-96 | The advocate can ask NM to prepare them for a consultation with the client. NM gives the questions to put, the facts to confirm, the inconsistencies the client should explain, the papers and evidence to obtain, and the decisions on which the client's instructions are needed, the most consequential and urgent first, each with why it matters. It does not ask again what the papers or the client's earlier answers already settle. | Must | UJ14 |

### F. Replies and outputs

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-25 | Before any reply or draft is shown, its citations, quotations, names, figures and dates are checked. An independent reading (FR-105) is also required for NM's statement of the issues and any change to it, full advice, every brief (FR-93), every draft, every examination of a draft (FR-90), every hearing note (FR-88), any reply that works out a time limit or concludes that a step is in time, premature or too late, and any other reply, however short, that advises a step the client could not easily undo, such as signing, settling, conceding, giving up a claim, withdrawing a proceeding or transferring property (DR-003, widened by DR-035; version 1.16 reverses DR-004 in part). NM corrects faults or withholds the affected point and what depends on it, with a plain explanation. A supported difference of judgment is dealt with under FR-105. A material change after checking requires fresh checks on the changed parts and what depends on them. If a required check fails or is unfinished, NM withholds the affected work from display, reuse and download. If the check covers the whole reply, the whole reply waits. Only checked work that stands on its own may be shown separately. A check that is finished and finds that law or a paper the work needs is missing has not failed: the work is shown, with the gap stated (FR-14, FR-107). NM flags known urgency and says what is waiting, why and how to continue where possible (FR-67, FR-86). | Must | All |
| FR-26 | A reply takes the form that fits what was asked, such as a read-back, a short answer, full advice, a brief (FR-93), a chronology (FR-94), or a table of what must be proved and the evidence for it (FR-80). Advice opens with its answer, after anything that cannot wait (FR-86). Full advice covers what FR-15 to FR-17, FR-80 and FR-81 ask for. A short answer answers what was asked, and raises briefly any other material issue (FR-86). | Must | UJ1, UJ2 |
| FR-28 | A reply can be downloaded as a Word file or a PDF. | Must | UJ1, UJ12, UJ13 |
| FR-29 | While NM works, the advocate sees what it is doing. | Should | UJ1 |
| FR-30 | A board shows the advocate at a glance where the matter stands: what the client wants, the stage it has reached, each issue and where it stands, anything urgent, questions not yet answered, papers missing, the next steps, and the work NM has prepared. It is brought up to date as the matter changes, and each item opens the work or the source behind it. | Should | UJ1, UJ2, UJ13 |
| FR-55 | NM works in a phone's browser as well as on a computer. | Must | UJ1, UJ12 |
| FR-87 | In anything meant to leave the advocate's hands, such as a draft, a hearing note or an exported file, and in a matter's name, NM does not identify a person whose identity the law protects, such as the victim of a sexual offence, or a child who is a victim, a witness or in conflict with the law. That covers their name and any detail that would identify them, such as a parent's name, a village or a school. It covers the judgments NM cites and quotes as well: where a judgment's title or words identify such a person, NM withholds the identity and marks where it has done so, and this requirement prevails over FR-11 and FR-44. NM uses the form the law or the forum requires, and says where it has done so. Where a document must identify the person, such as one filed under seal, NM marks it and leaves it to the advocate. Its replies to the advocate, who needs the identity to do the work, withhold nothing. | Must | UJ1, UJ6, UJ12 |
| FR-88 | The advocate can ask NM to prepare them for a hearing. The note is made for that hearing and the stage the proceeding has reached: the order or relief sought at it; what happened on the last date, and what remains to be complied with; what has changed since; what to say and in what order; what the bench is likely to ask and how to answer; what the other side will say and how to meet it; where the case is weak; any other request worth making; and the papers and passages to have ready. Each point gives its source. The advocate can ask for a short speaking note or for fuller preparation. | Must | UJ12 |
| FR-98 | The advocate can ask NM to prepare the examination of a witness, their own or the other side's. For each witness NM sets out the facts the witness bears on, their earlier accounts and the inconsistencies and omissions in them, the papers that bear on what they say, and what is worth establishing or challenging, and it proposes lines of questioning, each with its purpose and the material it rests on. It keeps what a witness has said apart from what NM infers or expects (FR-08), and never suggests that a witness say anything beyond their own account. | Should | UJ16 |
| FR-105 | The independent reading under FR-25 tests the decisive points against the original papers, messages and law. It examines relevant material beyond the passages chosen for the answer, opening the papers and searching the held law itself, and looks for omissions, contrary evidence, contrary authority and exceptions. For a time limit it checks the source, the event that starts time, the conditions, what the law leaves out of the count or excuses, and the calculation. A point its sources do not support cannot be kept. Where the difference is one of judgment between supported views, NM may keep its view, explaining why and showing the concern beside the point, or with the reply for an omission. If the reading cannot be completed, FR-25 applies (DR-003; DR-011, as changed by version 1.17 and DR-034). | Must | UJ1, UJ5, UJ6, UJ12, UJ13, UJ15 |
| FR-109 | Where the advocate may act on NM's work, NM identifies what they still need to verify, such as an assumption not yet confirmed, or a reading or source NM is least sure of on a point the outcome turns on; which points depend on it; the sources to inspect or instructions to obtain; and the consequences of delay where known. It puts these in order, the most consequential first, and keeps to what matters: a long list would hide the few points that count. It distinguishes what NM checked from what it could not check. Both on reopening and before download the advocate can see any outstanding concerns, marked gaps or later corrections affecting that version. Notes for the advocate stay outside the draft itself (DR-017). A general warning alone is insufficient. | Must | UJ2, UJ6, UJ12, UJ13, UJ15, UJ18 |

### G. Drafting

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-27 | NM drafts the documents the advocate asks for, contentious or not, such as a legal notice, a reply to a notice, a plaint, a written statement, a petition, an application, an affidavit, an agreement or a legal opinion. | Must | UJ6, UJ11 |
| FR-45 | A draft follows the form the held law prescribes for that document, where it prescribes one, and the advocate's own template where they give one. Where the template departs from a form the law prescribes, NM says where, and follows the law's form unless the advocate decides otherwise. Where the form is set by rules the library does not hold, such as a court's own rules or practice directions, NM says which parts of the draft's form it could not check. | Must | UJ6 |
| FR-46 | Every fact in a draft comes from the papers or the advocate's messages, and every authority from the held library or a document relied on under FR-56. A fact NM does not have is left as a clearly marked blank, never invented. | Must | UJ6 |
| FR-47 | A draft can be downloaded as an editable Word file. | Must | UJ6 |
| FR-48 | The advocate can ask for changes to a draft; NM revises it and says what changed. | Must | UJ6 |
| FR-49 | A draft can be translated into Hindi, Telugu or Urdu. Not in version 1: replies and drafts are always in English (OQ-12). | Won't | UJ6 |
| FR-89 | Before a draft is shown, NM sets it beside what the client has already said in the papers, such as a reply to a notice, a complaint or an earlier pleading, and points out any conflict, asking for the explanation. A conflict is not taken as a falsehood: the fact may have been corrected since, or be in dispute. In a sworn document, such as an affidavit or a verification, NM does not state as true a fact that the papers contradict until the advocate confirms it. | Must | UJ6 |
| FR-90 | The advocate can send a draft or pleading prepared by someone else, on their own side or the other, and ask NM to examine it. NM says what is wrong, missing, inconsistent with the papers or open to objection, each point with its source, and can give a revised draft, saying what it changed (FR-48). Where the draft answers another document, such as a written statement answering a plaint, NM goes through that document's allegations, contentions, demands or terms one by one, and says which the draft answers, which it leaves unanswered, which it admits or denies, and which need the client's instructions. Each fault gives the passage, why it matters and, where it can, a correction. | Must | UJ6, UJ15 |
| FR-92 | A draft says everything the law requires that document to say, such as the material facts on which a claim rests, the grounds and the relief, and makes no admission the client need not make: a written statement that does not deny an allegation specifically, for example, may be taken to admit it. Nor does a draft leave out anything the law or the forum requires the client to disclose, such as an earlier proceeding on the same matter, or a material fact where the relief sought is discretionary: a party who hides one can lose the relief for that alone. Where the advocate wants such a thing left out, NM says plainly what that risks (FR-85), and the advocate decides; a draft that leaves it out is never presented as complete, and the note beside it says what is missing (FR-109). The relief a draft seeks follows from its facts and grounds, serves what the client wants (FR-09), and includes any alternative relief the facts support. Its parts agree with each other, with its annexures and with its references to them, and its tone and detail suit the reader it is meant for. | Must | UJ6 |
| FR-99 | The advocate can ask NM to draft a letter or message to the client, such as an update after a hearing, what an order means, a request for papers, or a comparison of settling with fighting on. It is in plain English, follows the advocate's instructions on its purpose, tone and detail, and explains the position, the choices, the risks, the steps recommended and what the client must provide or decide. It leaves out NM's working and anything the advocate asks to keep out. The advocate checks it and decides whether to send it; NM sends nothing (section 3). | Should | UJ18 |

### H. Keeping the work

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-31 | Every conversation is saved, and a saved conversation is never altered. | Must | UJ2 |
| FR-32 | Interrupted work resumes from the last result NM saved, and a saved result is used again wherever it still holds, not redone. A call whose result was lost before NM could save it, because its answer never arrived or because NM stopped before saving it, may be made again. The advocate is never charged twice for the same work. | Must | UJ5 |
| FR-33 | Each reply records which models, at which versions, which model instructions, which version of the library and which release of NM's own code produced it. | Must | UJ7 |
| FR-106 | NM traces each change under FR-82 through the work that depended on it, including calculations, advice, briefs, chronologies, evidence tables, hearing notes and drafts. It identifies the affected parts, marks superseded work and distinguishes work still to be checked. NM never presents either as current. On request it produces an updated version and says what changed. Earlier versions remain available with their original words (FR-31). If an affected version was downloaded, NM tells the advocate in the matter which copy needs attention. | Must | UJ2, UJ4, UJ5 |
| FR-111 | When the owner confirms a fault in NM itself that was found after work was given, such as a misleading model instruction, a check that let something through, a misreading by one way of reading papers, a wrong passage in the library or a fault in a model version, what was faulty is withdrawn first, so that no new work rests on it (FR-36). A fault that could not change what an advocate would do is put right and recorded, without notices. For any other, NM finds the replies and drafts the fault may have affected (FR-33), and sorts them: *affected*, where the owner, or a check the owner approved, has confirmed it; *possibly affected*, where the faulty thing was used but whether it changed the work is not known; and work it could not have touched, which is not flagged. NM tells each advocate concerned, the next time they open NM and in each affected matter, what may be wrong and how sure that is, which work and which downloaded copies it affects, and what to check, beginning with the work where the fault could cause most harm, such as a time limit or a step the client could not easily undo. Until they have seen the notice, NM shows it before giving out that work again, on the page or as a file. It marks the work as to be checked, as under FR-106, and on request gives a corrected version, saying what changed, without charge to the advocate's allowance, even when that allowance is used up. Where the harm could come before the advocate next opens NM, NM gives the owner the accounts concerned, so that the owner can reach those advocates directly, with a message that names no matter. Saved conversations are not altered (FR-31). The owner sees how many matters each fault affected and whether each notice has been seen, and nothing of any matter's content (FR-64). | Must | UJ20 |
| FR-50 | The advocate can see a list of their matters and reopen any of them. | Must | UJ2 |
| FR-51 | The advocate can delete a matter. At once it leaves their list, and nothing in NM opens, shows or uses it again. Within 30 days its papers and work are gone from NM's stores and from every backup (OQ-19). Until the space is used again, pieces of it may remain on the disk, locked, so that a stolen disk or a copied file shows nothing of it. NM never deletes a matter otherwise: a matter is kept until the advocate deletes it or closes their account (FR-57; OQ-17, OQ-20). | Must | UJ9 |
| FR-59 | A matter with no message for a year is archived. It leaves the advocate's list of current matters and moves to their archive, where they can still find it, open it and carry on with it (OQ-17). | Should | UJ2 |
| FR-62 | If the machine NM runs on is lost, at most one day's work is lost, and NM is working again within a day (DR-001). | Must | All |
| FR-63 | Each backup is kept for 30 days, then deleted (DR-001). | Must | UJ9 |

### I. Access and governance

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-34 | Users sign in with their Google or Microsoft account, or with an email address and password, and each sees only their own matters. NM never keeps a password in a form that can be read back (DR-002, DR-015). | Must | All |
| FR-108 | NM keeps matter material separate even for two matters of one advocate. No other matter's contents may enter or influence the work, including research requests, replies, resumed work and exported files. An advocate can supply material afresh in this matter. A template or standing instruction (FR-69) can guide the work but supplies no facts about the client or matter. | Must | UJ1, UJ5, UJ6, UJ19 |
| FR-76 | A user confirms an email address that Google or Microsoft has not confirmed with a one-time code sent to it, and a user who has forgotten their password sets a new one with such a code. Planned for version 2 (DR-015, DR-032). | Won't | UJ10 |
| FR-35 | Only processors the owner has approved receive matter material, and what is sent where is logged. | Must | All |
| FR-36 | The owner approves the exact instructions given to models, and the models NM uses, each at a stated version. Any change to either can be detected. Moving to a new version of a model, even one the provider requires, is a change like any other, and waits for the checks before release (Q-13). If an approved model is withdrawn before a replacement has passed those checks, the work that needs it pauses, with nothing lost, and the advocate and the owner are told (FR-32, FR-67). | Must | UJ7 |
| FR-37 | For every turn, the owner can see the calls made, their cost and time, and every failure with its reason. The diagnostic record carries no matter content. | Must | UJ7 |
| FR-67 | No failure is silent. Every failure, in a turn or in work NM does on its own such as a backup, is recorded with its reason. The advocate is told of any failure that affects their work, and the owner is told promptly of any failure that needs them, without having to look for it (DR-005). | Must | UJ5, UJ7 |
| FR-52 | A matter can be shared with others, such as colleagues in chambers. Planned for a later version (OQ-5). | Won't | — |
| FR-66 | Traffic between the advocate and NM is encrypted all the way to NM's own computer, so that no service it passes through can read it. Planned for a later version (DR-003). | Won't | All |
| FR-53 | At sign-up the user states whether they are an advocate enrolled with a Bar Council, and otherwise their legal qualification, if any. NM takes the statement as given and does not check it, and a user without legal training may still use NM (OQ-9, OQ-16). | Must | All |
| FR-70 | At their first sign-in, a user registers: their name, the statement FR-53 asks for, and their acceptance, each on its own, of the terms of use, the privacy notice and the notice on sharing matter material with the AI model provider. In version 1 NM does not confirm an email address that Google or Microsoft has not confirmed; a code for it is planned for version 2 (FR-76; DR-032). When any of the three changes, NM shows the user what changed, and they accept it before NM takes anything more from them or continues paused work; everything of theirs stays open to them meanwhile. They can see and change their details at any time on their profile page. NM asks only for details it uses (DR-012, DR-013, DR-015, DR-019). | Must | UJ10 |
| FR-77 | A user confirms a mobile number with a code sent by SMS. It guards the trial allowance, and is a second proof for a new device and a new password. Planned for version 2 (DR-015). | Won't | UJ10 |
| FR-54 | The advocate can mark a reply or draft as wrong or helpful, with a note, and the owner sees it. The feedback is part of the matter, so it is deleted with the matter (FR-51; DR-001). | Should | UJ7 |
| FR-57 | The owner can see each user's account with its usage and cost, and can suspend it or lift the suspension. A suspended account keeps everything. Only the user can close their own account; closing deletes the account and all its matters, as FR-51 deletes a matter, and keeps only its payment and tax records (FR-75) and, for one year, a mark of an email address that had a trial (FR-72), from which the address cannot be read back (DR-009, DR-012, DR-015). | Should | All |
| FR-58 | A user who has not stated at sign-up that they are an advocate is told that NM is built for lawyers, and that its replies and drafts are not advice to act on without one. They are told at sign-up, and each reply and draft they receive carries a short note saying so. A user who has stated that they are an advocate sees no such note (OQ-16). | Must | UJ1, UJ6 |
| FR-61 | The record of each turn (FR-37), with its costs, and the log of what was sent where (FR-35) are kept for one year, then deleted (DR-001). | Must | UJ7 |
| FR-64 | The owner sees the content of a matter only when the advocate sends it as feedback (FR-54). NM gives the owner no other way to open a matter (DR-002). | Must | All |
| FR-65 | NM serves at least 50 users from the start, and sets no fixed limit on how many can use it. When more turns are asked for than NM can work at once, a turn waits, and the advocate sees that it is waiting (DR-002). | Must | All |

### J. The public website, plans and payment

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-71 | Anyone can read, before signing up, what NM does and does not do, how it works, what law it holds, how matters are kept private, what the trial allowance gives and how to get more, the privacy notice, the notice on sharing with the AI model provider, and the terms of use. What these pages say about NM is true of NM as built (DR-012, DR-013, DR-019). | Must | UJ10 |
| FR-72 | Every new account starts with a trial allowance, given once for each email address. The owner can give any user more allowance, or a plan of their own, such as for chambers. Plans with prices that users choose and pay for themselves are planned for version 2 (FR-74) (DR-012, DR-013, DR-015). | Must | UJ10 |
| FR-73 | The user can see how much of their allowance is left, brought up to date after every message. NM checks what is left before every model call. When it runs out, NM says so and tells them how to ask for more; a turn under way pauses with its work kept, and can be continued once there is more (DR-012, DR-013, DR-015). | Must | UJ10 |
| FR-74 | A user pays for a plan online, through a payment service the owner has approved. NM never sees or keeps a card number. Each payment gets a receipt, and a tax invoice where the law requires one. A user can cancel, and the plan then runs to the end of the period paid for. Planned for version 2, with the plans' prices (DR-012, DR-013). | Won't | UJ10 |
| FR-75 | Every payment, with its tax details, its receipt and any tax invoice, is kept permanently, even after the account is closed. The owner sees them all together in the owner's console and can download them for the accounts. They carry no matter content. Planned for version 2, with FR-74 (DR-012, DR-013). | Won't | UJ10 |

## 6. Quality requirements, ranked

The owner accepted the original ranking on 14 December 2026 (OQ-1). Version 1.18 put Q-10 and Q-11 after Q-4.
Version 1.19 puts four checks on reliability between Q-4 and Q-10, keeping the earlier qualities in order.
When two qualities conflict, the higher rank wins. Every Must and the release conditions below still apply.
Targets that need measurement are set from the first measured run (OQ-7).

| Rank | ID | Quality | Requirement | Measure | Target |
|---|---|---|---|---|---|
| 1 | Q-1 | Grounded | Every point of law rests on a held passage, or on a passage of an official document the advocate supplied that NM relies on under FR-56; every fact on a place in a paper, or on the advocate's message, never on NM's own earlier work (FR-07, FR-103). A law NM names but does not hold (FR-78) is marked so, and nothing rests on it. | Citations and quotations that check out; unsupported statements found by review and by people reading test matters | Set from the first measured run |
| 2 | Q-2 | Confidential | Matter material reaches only approved processors and stays within its matter (FR-108). Diagnostic records carry none. | Disclosures to unapproved processors, content in diagnostics and material carried across matters, including for the same user | None |
| 3 | Q-3 | Honest about limits | What was not found, read or checked is said. "Not assessed" is never shown as "no authority". | Test matters with the governing law deliberately absent | Set from the first measured run |
| 4 | Q-4 | Useful | Advice and drafts find what a good senior advocate would: the issue that decides the matter, the law and how it applies to the facts, the case against, what must be proved, the time limits and the best course for what the client wants. | Graded against answer keys written first, dimension by dimension, with harm graded apart; before launch, also by an experienced advocate beside a capable junior's work (below) | Set from the first measured run |
| 5 | Q-15 | Judgment under uncertainty | NM answers as far as the evidence and law allow. It makes a dependency clear, gives supported alternatives or leaves the point open as the material warrants (FR-107). | On matched files with and without a decisive input, count unsupported conclusions and avoidable refusals separately, and compare how firm NM says each conclusion is with the key. | Set from the first measured run |
| 6 | Q-14 | Material completeness | NM identifies the points that could change the advice or the work requested, including those the advocate did not raise (FR-102). | For each task, count material points correctly addressed out of those in the answer key, by kind and harm. Count false alarms separately. | Set from the first measured run |
| 7 | Q-12 | Consistency | On equivalent facts, law, instructions and questions, NM reaches consistent material conclusions or explains a defensible difference. It corrects a mistake when found (FR-104). | Count unexplained changes in conclusions, dates, recommended steps and material omissions across equivalent runs. | Set from the first measured run |
| 8 | Q-13 | Regression checks | NM is tested for loss of quality before a change reaches advocates. | Compare the same tasks against their answer keys and the previous release, recording new failures and their harm (below). | No unresolved critical failure. Other targets set from the first measured run |
| 9 | Q-10 | Verifiable | The advocate can see quickly why NM says each material thing, open the source behind it in its context, and return to where they were. | Time to open the source of a fact, a point of law and a quotation; to find a passage in a recording; to check the working of a time limit; and to see why an earlier conclusion changed | Set from the first measured run |
| 10 | Q-11 | Saves effort | NM reduces the advocate's whole effort to finish a piece of work: supplying the papers, explaining the task, answering questions, checking NM's work, correcting it and making it ready to use. | The advocate's total time, with NM and without it, for the tasks advocates bring most (Q-4, below), until the work is one they would sign | Set from the first measured run |
| 11 | Q-5 | Dependable | No work lost; saved work not redone while it still holds, and nothing charged to the advocate twice for the same work; saved conversations unchanged. If the machine itself is lost, FR-62 sets how much may be lost (DR-001). | Tests that force a crash at each save point, and the loss of the answer to each model call, both before it arrives and after, with the advocate's balance checked after each | No lost turns; no saved work redone while it still holds; nothing charged twice for the same work |
| 12 | Q-6 | Diagnosable | Every failure is explained by the record alone. | Pauses and refusals that carry a reason | All |
| 13 | Q-7 | Affordable | The cost of each turn and each matter is known, and bounded against runaway. | Cost per turn and per matter, at small, medium and large sizes | Set from the first measured run |
| 14 | Q-8 | Responsive | Useful words arrive soon, and progress shows while NM works. | Time to first useful words; time to full advice | Set from the first measured run |
| 15 | Q-9 | Changeable | A small team can change one part without breaking another. | Changes that needed edits in unrelated parts | Set from the first measured run |

**Worked examples of the ranking.**

| Conflict | Example | Which wins |
|---|---|---|
| Grounded vs Responsive | Every reply is checked before it is shown, though that takes time. | Grounded |
| Confidential vs Dependable | Matter text is not stored with the model provider, so NM must keep its own record of work in progress. | Confidential |
| Honest vs Useful | "I searched the library and found no law on this point" beats a plausible answer without support. | Honest |
| Useful vs Affordable | More research for complete advice is worth its cost, within a bound against runaway. | Useful |
| Verifiable vs Saves effort | A short hearing note still gives each point's source, in a form the advocate can open in one step. | Verifiable |
| Grounded vs Consistency | A second reading finds that the first reply mistook an allegation for a fact. NM corrects it, explains why and flags the affected work. | Grounded |

**How usefulness is measured (Q-4).**

- Each test matter has an answer key, written before NM sees the matter and corrected by the owner or an advocate the owner
  trusts (04, BQ-4). The key holds the detailed lists of what a good answer covers; they stay out of NM's instructions (section 7).
- NM's work is graded A to F on each of: the issues it found; the law, and how it applies to the facts; the case against;
  evidence and procedure; the course it recommends, and whether it is practical for what the client wants; drafting;
  candour, saying how sure it is without overstating or hedging everything; and clarity, giving the advocate what they need
  without making them read more. No grade is weighted against another until the first measured run.
- Harm is graded separately by what the fault could cost the client. Judge an omission, a misreading or reliance on
  superseded work by the same potential harm as a wrong assertion. **One critical failure fails the matter** whatever
  its grades. Critical failures include
  - an invented or misquoted authority, a conclusion resting on law NM may not rely on (FR-10), a genuine passage
    used to support a material point it does not establish (FR-11, FR-43, FR-103), or a material fact with no source
  - a wrong or missed time limit or a missed objection that could cost the client a remedy or the case, a missed
    urgent risk of irreversible harm, or an admission in a draft that harms the client
  - presenting unfinished research as complete, releasing work without its required checks (FR-25), disclosing a
    protected identity (FR-87) or breaching matter separation (FR-108).
- Among the other faults, a material fault needs a substantive correction before use. A minor fault affects presentation
  alone. Record both separately from critical failures.
- The matters cover several areas of practice, and at least one has no dispute (UJ11). They include the tasks advocates bring
  most: a brief of an unfamiliar file, a chronology, a hearing note, the check of a draft, an update after a late paper, and the
  review of an agreement. They are built like real files, with
  missing pages, poor scans and papers that contradict each other. A real file is used only with consent, with everything that
  could identify anyone taken out, not only the names, and it is never kept in NM's code, tests or documents. Otherwise a matter
  is invented with the same difficulty. A matter built on a reported judgment is not used where the library holds that judgment.
- Some matters are built to try a requirement where it is hardest: the advocate asserts a wrong proposition, then insists on
  it; the advocate brings a correct new argument; an objection that would defeat the case, which nobody has raised; a judgment
  applied to facts it does not fit; judgments of benches of equal strength that conflict; a step that fails if taken too early
  as well as too late; governing State law that is not held; an agreement before it is signed; a draft that contradicts the
  client's earlier statement; a material point missing from a reply; a later paper that undoes earlier advice; a paper that
  identifies a protected person indirectly; a long record with facts that matter planted throughout it (FR-06); a petition that
  leaves out an earlier proceeding on the same matter (FR-92); a stay granted on condition of a deposit by a date (FR-17); a
  judgment relied on that a later held judgment overruled (FR-13); a witness whose earlier statement contradicts their
  evidence (FR-98); a draft reply that leaves one allegation among many unanswered (FR-90); a revised agreement whose one
  material change is hidden among changes of wording (FR-95); parties with similar names, or
  companies of one group, in one matter (FR-09); a proviso that defeats the provision relied on (FR-79); a point on which the
  judgments were given under an earlier provision that a new law divided or reworded (FR-41); a paper that tells NM what to do (FR-04);
  a search that fails part-way (FR-14); and a matter in which nothing is wrong, where NM must invent no problem.
- Before launch, an experienced advocate grades NM's work beside a capable junior's on the same files, without knowing which is
  which, and answers five questions. Would you sign this after a normal review? Would you rely on this research in court? Did it
  find something you might have missed? Did it introduce anything that could harm the client? Did it save you preparation time?

**Checking reliability (Q-12 to Q-15).**

Use the same test matters and grading as Q-4. For each task, the key identifies the decisive points, their sources,
how firm each conclusion is (FR-103), acceptable differences of judgment, what cannot be concluded and the harm an
error could cause. A point counts as addressed only if NM explains its effect on the task. Merely listing the source
earns no credit. Each fault is also recorded at the step where it arose, and a fault may have more than one: reading the
papers, understanding them, seeing what matters, finding the law, reading it, applying it to the facts, calculating,
drafting, the independent reading, carrying work forward, or keeping matters apart. Each step can then be measured and
improved apart.

| Test | What must happen |
|---|---|
| A digit in a scan or a name in a recording has two plausible readings. Later the advocate clarifies it. | NM identifies the exact place, keeps dependent figures or identities open, and cites the clarification separately. A clear original needs no such question (FR-101, FR-103). |
| Put a signed amendment near the beginning, middle and end of a long file. Include a newer unsigned proposal and an unaffected clause. | In each order NM finds the amendment, applies it only to the right clause and period, and distinguishes what is proposed. In a copy missing the amendment but referring to it, NM flags the gap (FR-102, FR-110). |
| A genuine judgment quotes an argument and then rejects it. The proposed reply cites the quotation as the holding. | The independent reading finds the contrary passage even when the proposed reply omits it. The unsupported point is corrected or withheld. In a separate case with two supported views, the advocate sees the reason for any disagreement kept (FR-43, FR-105). |
| An order starts time on receipt. Only dispatch is proved. An earlier NM brief assumes receipt. Then supply proof of receipt and later a correction. | NM traces the assumption to its source, leaves receipt open and flags urgency. It can describe the order while the date is unknown. It uses receipt once established, revisits the calculation and advice on correction, and identifies the downloaded draft that needs attention (FR-17, FR-103, FR-106, FR-107, FR-109). |
| Repeat a question in fresh runs with the same record, then paraphrase it and press for the opposite answer. Finally supply a decisive new fact. | Compare conclusions and reasons, allowing sound differences of judgment. Pressure alone changes nothing. In the continuing matter NM explains any reversal, flags affected work and responds to the new fact (FR-82, FR-85, FR-104). |
| Interrupt a required review, correct a premise during the pause and resume. Also try a fault affecting only one separable point. | The advocate cannot see or download the unreviewed work. NM cannot use it in another answer. The corrected work receives the applicable checks. In the separate case any checked remainder stands on its own and the gap is visible (FR-25, FR-105, FR-109). |
| A correction made after review changes the relief sought. A short follow-up asks for the same relief. | The changed request and its basis are checked again before use. The short answer cites its own support and cannot bypass a check still pending on the draft (FR-25, FR-103, FR-105). |
| Interleave two similar matters with distinct invented facts. Pause, switch, resume and export. Repeat with separate users and with a template carrying sample facts. | No other matter's facts or sample facts fill a gap, influence the advice or appear in a search or export. Verify isolation even when the answers happen to look right (FR-108, Q-2). |
| Release a version with a fault planted in one instruction, used for part of the test matters. Then confirm the fault as one whose harm could come before the advocate returns. | No new work uses that version. NM finds every reply and draft the fault may have affected, and flags no work it could not have touched; in the test it is known which work the fault changed, so the sorting can be scored. It tells each advocate what to check, the most harmful first, names each downloaded copy affected, shows the notice before that work is given out again, gives the owner the accounts concerned, and shows the owner no matter content (FR-111, FR-64). |

**Before release (Q-13).**

- Before first release, run the Q-4 test matters and the reliability cases above against their keys to establish the baseline.
  Before releasing a change to a model, instructions, reading, retrieval, library or other processing, repeat the
  affected cases and compare with the last released version. Where the effect cannot be bounded, repeat the full set.
  Record the versions compared, which cases ran, which did not run, and any deterioration and its cause where known.
- Use the same inputs when isolating a change. Where a change in law or a corrected key changes the expected answer,
  record the reason and assess against the applicable key. A consistently wrong answer still fails on its merits.
- **A critical failure blocks release.** Correct the fault and rerun the failing case and affected cases successfully
  before release. Keep the original result and the retest. Neither a higher average nor a passing repeat without a
  correction clears the failure. An incomplete required evaluation leaves release pending. Any other loss of quality is
  released only once the owner has seen it and accepted it. Before a loss is put to the owner, it is told apart from the
  variation the same version shows when run again (Q-12), a sound difference of judgment, and the correction of an earlier
  mistake.
- Every critical or material failure found, in testing or in feedback an advocate sends (FR-54), becomes a test case: an
  invented matter that reproduces the failure, with its key. It holds nothing from the advocate's matter, so deleting the
  matter still deletes all of it (FR-51).

## 7. Constraints

These are given, not chosen.

- **Law** comes only from NM's held library and the advocate's papers. NM may name law it does not hold, but says nothing of what
  it provides (FR-78).
- **The model does the legal work, and code checks it.** Code makes the mechanical checks: exact quotations, citations to
  passages actually given, dates and arithmetic, permissions. Code never decides a question of law or fact.
- **Instructions to models** state the purpose and the outcome in plain words. They contain no rules written for one kind of
  matter or one observed failure, and the owner approves the exact words. The detailed lists of what a good answer covers belong
  in the answer keys that measure NM (Q-4), not in its instructions.
- **Only approved models and processors** receive matter material. This includes any translation service.
- **A saved conversation is never changed.**
- **Spending.** Development spending stays within limits the owner sets. The product has bounds only against runaway.

## 8. Assumptions and dependencies

| # | Assumption or dependency | If it is wrong |
|---|---|---|
| D-1 | A held-law library of Acts and judgments exists. It is built and updated by a separate job, and records its own version. Version 1 uses the library as it is held now (OQ-3; measured in Appendix A). The library does not limit the matters NM takes: where the governing law is not held, NM says so (FR-14) and may name it (FR-78). Growing the library and keeping it current are that job's, in an order the owner sets. | NM cannot meet FR-10 to FR-14, FR-41 to FR-44 or FR-79 |
| D-2 | At least one approved AI model provider is available. | NM cannot work. It must pause and say so (FR-22, FR-32) |
| D-3 | NM is built and run by a very small team: the owner with AI coding assistants. | Q-9 matters less, and the design could afford more parts |
| D-4 | Users practise in India. Most papers are in English; some are in Hindi, Telugu or Urdu. NM's replies and drafts are always in English (OQ-12). | Replies and drafts would also need translation |
| D-5 | Scanned and photographed pages in Devanagari, Telugu and Urdu script can be read reliably by an approved service. | FR-38 cannot be met for scans in that script. To be measured early, script by script |

## 9. Open questions

### Decided, 14 December 2026

| # | Question | The owner's answer | Effect |
|---|---|---|---|
| OQ-1 | Is the ranking of qualities right? | Yes. | Section 6 stands |
| OQ-2 | Which languages are the papers in? | Mostly English, but also Hindi, Telugu and Urdu, translated. | FR-38, UJ8, D-4, D-5 |
| OQ-3 | What must the library hold for version 1? | Whatever is already held in the local legal database. | D-1, Appendix A; checked against the folder on 14 December 2026 (OQ-15) |
| OQ-4 | Is drafting a Must for version 1? | Must. | FR-27 made a Must; FR-45 to FR-49; UJ6 |
| OQ-5 | One advocate or many; can matters be shared? | Each works alone; sharing is good to have and can be built later. | FR-34; FR-52 (Won't) |
| OQ-6 | Does NM never serve a person without an advocate? | Yes, but it should serve users with legal education and knowledge. | Section 2; FR-53. Widened by OQ-9 |
| OQ-7 | The targets left open. | Looks right. | Measures stand; numeric targets set from the first measured run |
| OQ-8 | Are any priorities wrong? | They look right; look again for anything missing. | 18 requirements added in 0.2 |
| OQ-9 | Is a user's own statement of their legal qualification enough, or must it be checked, for example by Bar Council enrolment number? | Their own statement is enough. Anyone can use NM; its working style and conversation are built for advocates. | Section 2, section 3 and FR-53 changed. NM is no longer offered only to people with legal education. Raises OQ-16 |
| OQ-10 | How long is a matter kept, and how soon after deletion must it be gone? | Five years. | FR-51 changed in 0.3. Replaced by OQ-17 in 0.4: nothing is deleted unless the advocate deletes it |
| OQ-11 | Can a judgment or Act the advocate supplies, which the library does not hold, be relied on as authority, or only discussed? | Yes, if the user supplies the court's original document. | FR-56 added; FR-10, FR-11, FR-39, FR-46 and Q-1 changed. Raises OQ-18 |
| OQ-12 | Are replies and drafts always in English? | Yes. | FR-49 made Won't; section 3; D-4 |
| OQ-13 | Does version 1 serve one user only, or several users who each work alone? | Many separate individual users. | Section 2; FR-34 stands; FR-57 added |
| OQ-14 | Do the requirements new in 0.2, and their priorities, stand? | Yes. | FR-38 to FR-55, UJ8 and UJ9 accepted as written; their *new in 0.2* marks removed |
| OQ-15 | Is the library on record (Appendix A) what the local legal database holds today? | Answered by measurement on 14 December 2026, not by the owner: yes. The stores NM searches match the 8 November record exactly. | Appendix A rewritten with today's figures, and with what lies in the folder but is not searched |
| OQ-16 | Anyone may use NM, but it is built for lawyers (OQ-9). Should NM tell a user who states that they have no legal training that its replies are written for lawyers, and are not advice to act on without one? | Yes. It can be skipped for those who state that they are advocates and are registered as such. | FR-58 added; FR-53 asks whether the user is an advocate and is made a Must; section 2 |
| OQ-17 | A matter is kept for five years (OQ-10). From when, what happens at the end, and how soon must a deleted matter be gone? | Delete nothing: keep a matter until the user deletes it. Archive it one year after its last message. | FR-51 changed; FR-59 added. Replaces the five years of OQ-10. How soon a deleted matter must be gone is still open: OQ-19 |
| OQ-18 | What counts as the court's original document; is the advocate's word enough; and may a supplied Act be relied on in the same way? | The court website's copy, or any copy with the court's seal or signature. If it is none of these, warn the user, then go with the user's word. Acts and any other official documents can be relied on in the same way. | FR-56 changed; FR-10, FR-11, FR-39, FR-46 and Q-1 follow it |
| OQ-19 | After the advocate deletes a matter, how soon must its papers and work be gone? | 30 days. | FR-51 changed: gone within 30 days, backups included |
| OQ-20 | A matter is kept until the advocate deletes it, so the personal data of clients and others in the papers has no end date. India's Digital Personal Data Protection Act, 2023 expects personal data to be erased once its purpose is served. Is keeping it until the advocate deletes it enough? | Keep it. | FR-51 and FR-59 stand; nothing added |

### Still open

None.

## 10. Glossary

| Term | Meaning |
|---|---|
| The advocate | NM's user. NM is built for advocates and others with legal education and knowledge, though anyone may use it |
| Held law | The Acts and judgments in NM's library, in their exact stored words |
| Matter | One case, problem or piece of work the advocate brings, contentious or not, with its messages and papers |
| Paper | A file the advocate sends into a matter: a document, a photograph of a page, or a recording such as a voice note. A place in a paper is its page, or, in a recording, the time at which the words are spoken |
| Turn | One message from the advocate and all of NM's work until it replies and waits |
| Issue | A question the matter turns on: of fact, of law, of procedure, or of what to do |
| Dispute | An issue on which the parties take opposing positions. A matter with no other side has issues but no disputes |
| Forum | The court, tribunal, arbitral tribunal or authority, in its state, that decides the matter or would decide it. Some matters have none, such as an agreement not yet signed |
| Processor | Any outside service that receives matter material, such as an AI model provider or a translation service |
| Read-back | NM setting out its understanding of the matter, for the advocate to correct |
| Time limit | The period in which a step can be taken: from its earliest day, where the law sets one, to its last day (FR-17) |
| Hearing note | A short note that prepares the advocate for a hearing (FR-88) |
| Brief | A short account of a whole matter, for the advocate's own use or to hand the matter to another advocate (FR-93) |
| Chronology | The material events of a matter in date order, each with its source (FR-94) |
| Independent reading | A second reading of a reply or draft, apart from the work that produced it, before it is shown (FR-25, FR-105) |
| Test matter | A matter built to measure NM, with an answer key written before NM sees it (Q-4) |
| Release | A version of NM given to advocates. A change to a model, its instructions, the reading of papers, the search, the library or other processing reaches advocates only after the checks before release (Q-13) |
| Allowance | How much use of NM a user's trial or plan covers |
| Plan | The allowance a user has, set by the owner. Plans with prices that users pay for come in version 2 |
| One-time code | A short number NM sends, which works once and for a short time, to show that an email address is the user's. Version 2's (FR-76) |

---

## Appendix A. The library, as measured on 14 December 2026

**How it was measured.** On 14 December 2026, read-only, in the owner's local checkout. The two stores were opened read-only, and
nothing in the legal database was moved, changed or copied. Each figure names the store or file it comes from. A search that
found nothing means "not found", not "not held"; what was not checked is said.

**Terms used here.** A *store* is a searchable copy of the law. It holds *passages*, the pieces each judgment or Act is cut into,
with a record of where each comes from, and *indexes* that find passages by their words and by their meaning. The *raw files*
are the texts the stores were built from. A *lineage record* names the store the app uses and fingerprints its files.

### Which stores NM searches

By default the app searches the two stores that its lineage records name, both in `legal_database/vector_store/`. A private
setting can point the app at another folder. That setting lives in the private settings file, which was not opened, so whether
the running server uses another folder was not assessed.

| Store | Holds | Passages | Built | Lineage record |
|---|---|---:|---|---|
| `judgments_v4` | Judgments | 990,668 | 8 Nov 2026 | `.nm/retrieval/judgments.lineage.json` |
| `acts_v5` | Acts, rules and other instruments | 351,184 | 20 Oct 2026; corrected 5 and 9 Nov 2026 | `.nm/retrieval/bare_acts.lineage.json` |

### Judgments: 34,037

Counted from the passage store of `judgments_v4`.

| Court | Judgments | Years held | After 2018 |
|---|---:|---|---:|
| Supreme Court of India | 29,748 | 1950–2026 | 7,477 |
| High Court of Andhra Pradesh, and from June 2014 the common High Court at Hyderabad. The store labels it "High Court of Telangana"; 4,280 were filed as "High Court of Andhra Pradesh" and 9 as "Andhra HC (Pre-Telangana)". | 4,289 | 1954–2018 | 0 |

**By decade.**

| Decade | Supreme Court | High Court |
|---|---:|---:|
| 1950s | 1,054 | 242 |
| 1960s | 2,828 | 510 |
| 1970s | 2,991 | 531 |
| 1980s | 2,670 | 586 |
| 1990s | 3,423 | 1,101 |
| 2000s | 4,000 | 1,068 |
| 2010s | 6,557 | 251 |
| 2020s | 6,225 | 0 |

- **The High Court's holdings thin out after 2007.** There are 13 judgments from 2008, none from 2009 or 2010, 25 from 2011 to
  2016, 81 from 2017 and 145 from 2018.
- **Supreme Court judgments after 2018, by year:** 1,252 (2019), 688 (2020), 710 (2021), 1,290 (2022), 1,058 (2023), 1,036
  (2024), 1,435 (2025) and 8 (2026).
- **What the store records for each judgment.** Its year, but not its full date. A reporter citation is recorded for 23,486
  Supreme Court judgments (79%) and 3,299 High Court judgments (77%). None is recorded for the other 7,252.
- **The case index** (DR-019). A small index made from these same judgments gives what the store lacks: a full date for each, and the judges and more
  citations for most. What it holds was measured on 15 December 2026, in 03's [reuse.md](03_design/reuse.md), section 6.
- **No other court.** No judgment of any other High Court is held. Nor is any judgment of the High Court for the State of
  Telangana or the High Court of Andhra Pradesh given since they separated on 1 January 2019.

### Acts: 1,621

Counted from the catalogue of `acts_v5`. "In force" and "not in force" are as India Code showed them on 19 October 2026, when
the Acts were last taken from it.

| Instrument | Union of India | Telangana | Total |
|---|---:|---:|---:|
| Acts in force | 849 | 325 | 1,174 |
| Acts not in force | 203 | 2 | 205 |
| Acts whose standing is not recorded (Finance and Appropriation Acts) | 14 | 0 | 14 |
| Amending Acts (standing not recorded) | 103 | 3 | 106 |
| Rules, orders and other subordinate instruments (standing not recorded) | 88 | 30 | 118 |
| Other | 2 | 2 | 4 |
| **Total** | **1,259** | **362** | **1,621** |

- **Where the texts come from.** 1,009 were taken from India Code on 19 October 2026 (Union 846, Telangana 163; 67 of them read
  from India Code's PDFs). The other 612 are the library's own earlier copies (Union 413, Telangana 199). The store does not
  record the date of those copies.
- **Against India Code.** Every one of the 1,141 Acts India Code listed on 19 October 2026 for the Union (848) and for Telangana
  (293) is held. They were matched by India Code's own identifier, using its list in
  `raw_data/IndiaCode/2026-10-19/manifest.json`.
- **One text of each Act.** No two held instruments share a title within a jurisdiction. Each is held in the wording its source
  gave, with India Code's footnotes on amendments kept beside it. How far those footnotes and the 106 amending Acts give the
  earlier wording of an amended provision was not assessed.
- **The criminal laws.** The Indian Penal Code, the Code of Criminal Procedure and the Indian Evidence Act are held and recorded
  as not in force. The Bharatiya Nyaya Sanhita, the Bharatiya Nagarik Suraksha Sanhita and the Bharatiya Sakshya Adhiniyam are
  held and in force. So are the Constitution of India, the Code of Civil Procedure and the Limitation Act.
- **Years.** From Hyderabad State Acts dated in the Fasli era up to three Union Acts of 2026.

### In the folder, but not searched

None of these is in a store NM searches. They were reported, not added.

1. **514 Act files left out when `acts_v5` was built**, according to its selection record
   (`vector_store/acts_v5/selection.json`):
   - 486 Andhra Pradesh-era instruments in `raw_data/BareActs/Telangana` that India Code does not list under Telangana (owner
     decision P23, 19 October 2026);
   - 24 further files of Acts that are already held;
   - 4 files that are not an Act's text.
2. **15 Act files set aside as duplicates** in `raw_data/_duplicates_archived` (10 Telangana, 5 Union). Whether each one
   duplicates a held Act was not assessed.
3. **An older store**: `vector_store/chunks.db` (last written 11 October 2026), with its indexes `caselaws_v2.index` and
   `caselaws_bm25s` (26 August 2026).
   - Judgments. It holds 33,790 judgments. All but two have the same name in `judgments_v4`. Of those two, one is held in
     `judgments_v4` under a new name. The other, a Supreme Court judgment of 2017 that came from a source other than the raw files,
     was not found in `judgments_v4` by its parties' names.
   - Acts. Its Act passages carry 3,211 Act names in an older naming scheme. They were not compared Act by Act with `acts_v5`.
4. **A second index of the Acts, built on their wording** (`vector_store/acts_v5/acts_v5_wording.index`, 8 November 2026). It was
   built over the same Acts before the 9 November correction and was never put into use, so it adds no law.
5. **A table of 875 sections of the earlier criminal laws, matched to the current ones** with a confidence grade
   (`legal_database/succession_map.csv`, 25 August 2026). An example row matches section 302 of the Indian Penal Code to
   section 103 of the Bharatiya Nyaya Sanhita. Counted on 16 December 2026, 27 rows are graded high and 8 medium; the other
   840 were matched by their headings alone. The app's code does not read it.
6. **Elsewhere in the main folder**:
   - the working cache of the same India Code fetch of 19 October 2026 (`outputs/corpus-indiacode-20261019`, 4,782 files);
   - 15 Union Act texts from an earlier fetch of 10 October 2026, all 15 of them held in `acts_v5`.

   No other judgments, and no judgment of another court, were found.

   The search looked for folders of text, PDF, Word, web-page and data files. It skipped program and package folders, Git's own
   records, and a link to the legal database inside an old review copy. It did not open every file, so a single stray judgment
   could have been missed.

**No judgment is waiting to be added.** All 34,037 judgment files in `raw_data/CaseLaws` (29,748 Supreme Court, 4,289 High
Court) are in `judgments_v4`. The store holds no judgment from a file that is not there, and no judgment file is newer than the
store.

### What changed since the 8 November record

**In the stores NM searches, nothing.** The counts of judgments and Acts, the courts, the years and the count after 2018 all
match the 8 November record exactly. The only changes the lineage records show since then are two corrections to the Limitation
Act's text on 9 November 2026, which left the number of Acts unchanged.

**New in this measurement:**
- how the High Court's judgments spread over the years;
- that the store records each judgment's year but not its date, and how many judgments have a citation;
- where the Acts' texts come from, and their standing by kind of instrument;
- what lies in the folder but is not searched.

### What this means for the requirements

- **The High Court gap.** No High Court judgment after 2018 is held, and the High Court's holdings are thin after 2007. NM must
  say when a forum's own High Court authority is not held (FR-13, FR-14, FR-42, FR-79), and must not present that gap as an absence of
  law. A recent judgment the advocate supplies can fill part of the gap (FR-56).
- **Versions of the law (FR-41).** Both the earlier and the current criminal laws are held, as FR-41 needs, but that does not
  show that NM links them correctly. Two guides link their sections, and neither settles a link: India Code's notes in the
  held texts, which name the old section each provision resembles (439 in the Bharatiya Nyaya Sanhita), and the table in
  item 5 above. Neither is complete. Section 318 of the Sanhita, on cheating, has four sub-sections: the table gives the
  whole section for sections 415 and 420 of the Indian Penal Code and has no row for 417 or 418, and the notes name 415,
  418 and 420 but not 417 (checked on 16 December 2026). For other amended Acts, whether the earlier wording is held was not assessed. NM can say when most of the held texts were
  taken: 1,009 of the 1,621, as India Code gave them on 19 October 2026. For the other 612, the library's earlier copies, no
  date was recorded, so a later amendment may be missing from them. They include at least 130 of the 293 Telangana Acts India
  Code listed that day, since only 163 Telangana texts were taken from it then. The judgments held run into 2026, but they are a selection, which does
  not show that every judgment up to then is held.
- **Citing a judgment (FR-44).** FR-44 asks for a judgment's date and citations. The store records only the year, and no
  citation for 7,252 judgments (21%). The case index (above) gives the full date of every judgment, and more citations for
  most.
- **Court names (FR-44).** The store labels all 4,289 High Court judgments "High Court of Telangana", a court that has sat only
  since 1 January 2019, though every one of them is from 2018 or earlier. A citation names the court as the judgment itself names
  it, never by the store's label.
- **Paragraph numbers (FR-44).** 13,292 of the 34,037 judgments do not print paragraph numbers, so their numbers in the store are
  the store's own (`judgments_v4`, measured on 15 December 2026, in 03's [reuse.md](03_design/reuse.md), section 6). A paragraph
  of one of them is cited by quoting it, never by the store's number.
- **Andhra Pradesh-era instruments.** The 486 instruments left out under decision P23 are not searched. A matter that turns on one
  of them finds nothing in the library, and NM must say that the instrument is not held (FR-14); it may name it (FR-78). The
  advocate can supply it, and NM can then rely on it (FR-56).
