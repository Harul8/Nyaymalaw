# 01. Requirements

| | |
|---|---|
| Status | Accepted by the owner on 14 December 2026, as version 1.0. It changes only through a decision record in `docs/decisions/`, which says what it replaces. Version 1.1 applies DR-001, version 1.2 applies DR-002, version 1.3 applies DR-003, version 1.4 applies DR-004, version 1.5 applies DR-005, version 1.6 applies DR-007, version 1.7 applies DR-009, version 1.8 applies DR-010, version 1.9 applies DR-011, version 1.10 applies DR-012, version 1.11 applies DR-013, version 1.12 applies DR-015, version 1.13 applies DR-018, version 1.14 applies DR-019, and version 1.15 applies DR-032. |
| Date | 16 December 2026 |
| Next | 02 Architecture designs the parts that meet these requirements. It was accepted on 15 December 2026. |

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
- **traces to a user journey** (UJ1 to UJ10, section 4), which shows why it exists.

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
- Advice on each dispute.
- Time limits.
- Drafting.
- Questions to the advocate.
- Keeping and resuming the work.
- The advocate's own folder of templates and standing instructions, used in all their matters (FR-69).
- The public website (FR-71), registering and the profile (FR-70), and the trial allowance and usage (FR-72, FR-73).
- What the owner needs to govern and diagnose NM.

**Out of scope (Won't).**
- Replacing the advocate's judgment, or acting for the client.
- Law from a model's memory, or from anything outside the held library and the documents the advocate supplies. A web page
  found at the advocate's request is shown, not relied on as law (FR-68).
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
| UJ8 | **A paper in another language.** The advocate sends an FIR written in Hindi. NM translates it into English, labels the translation as its own, and cites the original page. |
| UJ9 | **Finishing with a matter.** Once a matter is over, the advocate deletes it, and its papers and work are removed. |
| UJ10 | **Joining.** Someone reads the public website, signs in with their Google account, or with an email address and password, registers, and tries NM on a matter within the trial allowance. When it runs out, they ask for more. Choosing and paying for a plan comes in version 2. |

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
| FR-38 | Papers and voice notes in Hindi, Telugu or Urdu are translated into English for NM to read. The translation is labelled as NM's own; the original is kept; a citation points to the original page; a quotation gives the original words with the translation beside them. | Must | UJ8 |
| FR-39 | A judgment, Act or other document the advocate supplies among their papers is treated as one of their papers. NM can read and discuss it, and says it is not from the held library. A judgment, Act or other official document can also be relied on as authority (FR-56). | Must | UJ1 |
| FR-60 | Every file the advocate sends is checked for malware before NM reads it. A file found to carry malware is not read, and the advocate is told. A file that cannot be checked is not read until it has been, and the advocate is told (DR-001). | Must | UJ1, UJ2 |

### B. Understanding the matter

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-07 | Every fact NM states cites its page or message. | Must | UJ1 |
| FR-08 | Each party's account is kept as theirs. A disputed fact is never stated as settled. | Must | UJ1 |
| FR-09 | NM identifies the disputes and what the advocate wants, and can set out its understanding for the advocate to correct. | Must | UJ1, UJ2 |
| FR-40 | NM identifies the forum of the matter (which court, in which state), because it decides which judgments bind and which procedure applies. It asks where the forum is unclear. | Must | UJ1 |

### C. Finding the law

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-10 | Law comes only from the held library, and from official documents the advocate supplies that NM relies on under FR-56. | Must | UJ1 |
| FR-11 | Every citation is to a passage NM retrieved from the library, or read in a document relied on under FR-56. Every quotation is word for word. | Must | UJ1 |
| FR-12 | An Act or judgment the advocate names is matched exactly. Near matches are offered as candidates for the advocate to confirm, never chosen silently. | Must | UJ1 |
| FR-13 | Where the library records a later court's treatment of a judgment NM relies on, NM addresses it. | Must | UJ1 |
| FR-14 | NM tells apart "the library holds nothing on this" and "this could not be searched, or was not fully searched", and says which applies. | Must | UJ1, UJ5 |
| FR-41 | Where the law has changed over time, NM applies the version in force on the date that matters for the facts, and says which version it used. Where the library lacks that version, it says so. NM can say up to what date the held law is current. (For example, the criminal laws in force from 1 July 2024 replaced the Indian Penal Code, the Code of Criminal Procedure and the Indian Evidence Act.) | Must | UJ1 |
| FR-42 | For each judgment relied on, NM says which court gave it and whether it binds the forum of the matter or only persuades. | Must | UJ1 |
| FR-43 | NM tells apart the court's own reasoning from what counsel argued, what the court quoted and any dissent. It states as the court's holding only the reasoning of the court, or of the majority. | Must | UJ1 |
| FR-44 | Each judgment cited is named with its parties, court, date and the citations the library holds, so that the advocate can cite it in court. | Must | UJ1, UJ6 |
| FR-56 | A judgment, Act or other official document (such as rules, a notification or a government order) that the advocate supplies can be relied on as authority, as held law would be. It qualifies when it is the copy published on the issuing court's or authority's own website, or bears that body's seal or signature. Where NM cannot see either, it warns the advocate, and then relies on the document on the advocate's word. NM marks the document as supplied by the advocate and not held in the library, says when it relies on the advocate's word, and for a judgment says whether it binds the forum (FR-42). | Must | UJ1, UJ2 |
| FR-68 | NM searches the web only when the advocate asks for it in a message. It shows what it found and where, marked as found on the web and not held law, and never relies on a web page as authority by itself. A result the advocate admits is treated as a document the advocate supplies, and is relied on only under FR-56 (DR-007). | Should | UJ1 |

### D. Analysis and advice

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-15 | For each dispute, NM says where the advocate stands and why, what the other side's best case is, what can still go wrong, and the next steps open to the advocate. | Must | UJ1, UJ2 |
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
| FR-23 | NM never asks for a password, a code or a card number in a reply, draft or question, and never sends a link. A card number is given only on the payment service's own page (DR-012). | Must | UJ3, UJ10 |
| FR-24 | NM never says that anything was done, saved, sent or filed unless the system has confirmed it. | Must | All |
| FR-69 | The advocate can keep a folder of their own, apart from their matters, of material NM uses in all their matters, such as templates for drafts and standing instructions on how they want the work done. NM uses an item where it applies and shows which it used. An item never sets aside NM's rules on law and confidentiality. Only the advocate sees their folder (DR-010). | Should | UJ1, UJ6 |

### F. Replies and outputs

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-25 | Before any reply or draft is shown, its citations, quotations, names, figures and dates are checked. The replies where a mistake would cost most are also independently read for misstatements and omissions before they are shown: NM's statement of the disputes and any change to it, full advice, and every draft. Faults are corrected; where one cannot be, the faulty point is withheld with a plain note. Where NM holds that a point the independent reading faulted is right, it may keep the point, and shows the advocate that reading's concern beside it (DR-003, DR-004, DR-011). | Must | All |
| FR-26 | A reply takes the form that fits what was asked: a read-back, a short answer, full advice or a chronology. | Must | UJ1, UJ2 |
| FR-28 | A reply can be downloaded as a Word file or a PDF. | Should | UJ1 |
| FR-29 | While NM works, the advocate sees what it is doing. | Should | UJ1 |
| FR-30 | A board shows each dispute and where it stands. | Should | UJ1, UJ2 |
| FR-55 | NM works in a phone's browser as well as on a computer. | Should | UJ1 |

### G. Drafting

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-27 | NM drafts the documents the advocate asks for, such as a legal notice, a reply to a notice, a plaint, a written statement, a petition, an application or an affidavit. | Must | UJ6 |
| FR-45 | A draft follows the form the held law prescribes for that document, where it prescribes one, and the advocate's own template where they give one. | Must | UJ6 |
| FR-46 | Every fact in a draft comes from the papers or the advocate's messages, and every authority from the held library or a document relied on under FR-56. A fact NM does not have is left as a clearly marked blank, never invented. | Must | UJ6 |
| FR-47 | A draft can be downloaded as an editable Word file. | Must | UJ6 |
| FR-48 | The advocate can ask for changes to a draft; NM revises it and says what changed. | Should | UJ6 |
| FR-49 | A draft can be translated into Hindi, Telugu or Urdu. Not in version 1: replies and drafts are always in English (OQ-12). | Won't | UJ6 |

### H. Keeping the work

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-31 | Every conversation is saved, and a saved conversation is never altered. | Must | UJ2 |
| FR-32 | Interrupted work resumes from where it stopped, without redoing work already paid for. | Must | UJ5 |
| FR-33 | Each reply records which model instructions and which version of the library produced it. | Must | UJ7 |
| FR-50 | The advocate can see a list of their matters and reopen any of them. | Must | UJ2 |
| FR-51 | The advocate can delete a matter. It leaves their list at once, and its papers and work, backups included, are gone within 30 days (OQ-19). NM never deletes a matter otherwise: a matter is kept until the advocate deletes it or closes their account (FR-57; OQ-17, OQ-20). | Must | UJ9 |
| FR-59 | A matter with no message for a year is archived. It leaves the advocate's list of current matters and moves to their archive, where they can still find it, open it and carry on with it (OQ-17). | Should | UJ2 |
| FR-62 | If the machine NM runs on is lost, at most one day's work is lost, and NM is working again within a day (DR-001). | Must | All |
| FR-63 | Each backup is kept for 30 days, then deleted (DR-001). | Must | UJ9 |

### I. Access and governance

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-34 | Users sign in with their Google or Microsoft account, or with an email address and password, and each sees only their own matters. NM never keeps a password in a form that can be read back (DR-002, DR-015). | Must | All |
| FR-76 | A user confirms an email address that Google or Microsoft has not confirmed with a one-time code sent to it, and a user who has forgotten their password sets a new one with such a code. Planned for version 2 (DR-015, DR-032). | Won't | UJ10 |
| FR-35 | Only processors the owner has approved receive matter material, and what is sent where is logged. | Must | All |
| FR-36 | The owner approves the exact instructions given to models, and any change to them can be detected. | Must | UJ7 |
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

The owner accepted this ranking on 14 December 2026 (OQ-1). Qualities conflict, and the ranking decides each conflict before it
arises: when two conflict, the higher rank wins. A target that needs a number is set from the first measured run, because a number
chosen before anything has been measured is a guess (OQ-7).

| Rank | ID | Quality | Requirement | Measure | Target |
|---|---|---|---|---|---|
| 1 | Q-1 | Grounded | Every point of law rests on a held passage, or on a passage of an official document the advocate supplied that NM relies on under FR-56; every fact on a page or a message. | Citations and quotations that check out; unsupported statements found by review and by people reading test matters | Set from the first measured run |
| 2 | Q-2 | Confidential | Matter material reaches only approved processors; diagnostic records carry none. | Matter text sent to an unapproved processor, according to the outgoing-data log | None |
| 3 | Q-3 | Honest about limits | What was not found, read or checked is said. "Not assessed" is never shown as "no authority". | Test matters with the governing law deliberately absent | Set from the first measured run |
| 4 | Q-4 | Useful | Advice and drafts cover each dispute, the other side, the risks and the dates. | Points a good advocate must catch that NM catches, on test matters with answer keys written first, graded A to F | Set from the first measured run |
| 5 | Q-5 | Dependable | No work lost; no paid work redone; saved conversations unchanged. If the machine itself is lost, FR-62 sets how much may be lost (DR-001). | Tests that force a crash at each save point | No repeated calls; no lost turns |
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
| D-1 | A held-law library of Acts and judgments exists. It is built and updated by a separate job, and records its own version. Version 1 uses the library as it is held now (OQ-3; measured in Appendix A). | NM cannot meet FR-10 to FR-14 or FR-41 to FR-44 |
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
| Matter | One case or problem the advocate brings, with its messages and papers |
| Turn | One message from the advocate and all of NM's work until it replies and waits |
| Dispute | One question between the parties that the matter turns on |
| Forum | The court, in its state, where the matter is or will be heard |
| Processor | Any outside service that receives matter material, such as an AI model provider or a translation service |
| Read-back | NM setting out its understanding of the matter, for the advocate to correct |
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
   section 103 of the Bharatiya Nyaya Sanhita. The app's code does not read it.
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
  say when a forum's own High Court authority is not held (FR-14, FR-42), and must not present that gap as an absence of law. A
  recent judgment the advocate supplies can fill part of the gap (FR-56).
- **Versions of the law (FR-41).** Both the earlier and the current criminal laws are held, so FR-41 can be met for them. For
  other amended Acts, whether the earlier wording is held was not assessed. NM can say how current the held law is: Acts as India
  Code showed them on 19 October 2026, and Supreme Court judgments into 2026.
- **Citing a judgment (FR-44).** FR-44 asks for a judgment's date and citations. The library records only the year, and no
  citation for 7,252 judgments (21%). Where the date is needed, it must come from the judgment's own text. How often that text
  gives the date was not assessed.
- **Andhra Pradesh-era instruments.** The 486 instruments left out under decision P23 are not searched. A matter that turns on one
  of them finds nothing in the library, and NM must say that the instrument is not held (FR-14). The advocate can supply it,
  and NM can then rely on it (FR-56).
