# Architecture pass, step 1: what 01 asks

| | |
|---|---|
| Status | A working list for the architecture pass the owner agreed on 16 December 2026: step 1 of 6. It decides nothing and changes no document |
| Date | 17 December 2026 |
| Made from | [01 Requirements](../01_requirements.md), version 2.1, alone. 02 was not opened while the list was made |
| Next | Step 2: each row is traced through [02 Architecture](../02_architecture.md) as it stands, and put in one of five groups: covered as it is; covered, but a decision must change; not covered; detail that belongs to 03; a measurement that belongs to 04 |

## How this list was made

- **Every item in 01 was split into the separate things it asks,** one row each: something that could be shown to be met, or
  not, on its own. A row keeps the conditions that govern it, and names the other items it relies on.
- **The contents of one piece of work stay in one row,** such as everything a brief sets out, because they are made and checked
  in the same way. Demands that would be met or checked in different ways have rows of their own.
- **IDs.** A row's ID is its item's ID with a number after it: FR-06.3 is the third thing FR-06 asks. Items that have no ID in
  01 are given one here: SC for scope, RK for the ranking, M for measuring usefulness, V for checking reliability, T for the
  tests of reliability, R for the checks before release, C for constraints, AA for what the library appendix asks, and G for
  the glossary.
- **Since 1.15** compares each item with 01 version 1.15, the version 02 still follows: *new*, *reworded* (any change of
  wording, however small) or *same*. Items with an ID were compared by their ID, the qualities without their rank, and the
  rest by their exact words. A short script made the comparison, so it is exact, but it cannot tell a change of substance
  from a change of wording.
- **What is not listed, and why.** Section 1 states aims, and each demand in it is restated in a numbered item. So is each
  demand in section 2, except the manner of working, which is SC1. The in-scope list of section 3 names what section 5 asks
  for and adds nothing of its own, so only the out-of-scope list is here: each item there is something NM must not do, or
  need not have. The worked examples of the ranking are listed, because each settles a conflict before it arises. The
  glossary defines words and adds one demand, G1. Appendix A's figures are facts; what it says NM must do with them is AA1
  to AA7. Open questions: none is still open.
- **The journeys** are listed last, once each, with the items they exercise. They are walked through the parts at step 5.
  Read against section 5, none asks anything that no requirement asks.

**What the counts cannot show.** How finely to split is a judgment: another reader would make the list longer or shorter, and
one row can weigh far more than another. A count shows the size of the work, not how hard it is. The list holds only what 01
says, so it cannot show what 01 leaves out; that would be a question about 01, not for this pass. One limit on "made from 01
alone": Claude had read 02 in earlier work, so a memory of 02 could have shaped how a row was split, though none was knowingly
made to fit it.

## Counts

| Where in 01 | Rows | New | Reworded | Same |
|---|---|---|---|---|
| Sections 2 and 3, manner and scope | 14 | 0 | 1 | 13 |
| Section 4, the journeys | 20 | 10 | 4 | 6 |
| Section 5, the functional requirements | 396 | 159 | 140 | 97 |
| Section 6, the ranking and the qualities | 49 | 15 | 18 | 16 |
| Section 6, measuring usefulness | 36 | 36 | 0 | 0 |
| Section 6, checking reliability and its tests | 30 | 30 | 0 | 0 |
| Section 6, before release | 9 | 9 | 0 | 0 |
| Section 7, constraints | 11 | 1 | 1 | 9 |
| Section 8, assumptions | 8 | 0 | 4 | 4 |
| Section 10, the glossary | 1 | 1 | 0 | 0 |
| Appendix A, the library | 7 | 2 | 5 | 0 |
| **All** | **581** | **263** | **173** | **145** |

The 396 rows of section 5 come from 111 requirements: 354 rows from Musts, 35 from Shoulds, and 7 from Won'ts, which say only what version 1 leaves out.

## Sections 2 and 3. How NM works with its users, and what it does not do

| ID | What 01 asks | Since 1.15 |
|---|---|---|
| SC1 | NM works and talks with its user as one lawyer with another, and with every user in the same way, whatever qualification they state (section 2; OQ-9) | same |
| SC2 | NM does not replace the advocate's judgment, or act for the client | same |
| SC3 | NM takes no law from a model's memory, or from anything outside the held library and the documents the advocate supplies. A web page found at the advocate's request is shown, not relied on as law (FR-68); law NM does not hold may be named, but nothing is said of what it provides (FR-78) | reworded |
| SC4 | NM files, sends and contacts nothing and no one | same |
| SC5 | NM does no case management, no billing of the advocate's clients, and keeps no diary | same |
| SC6 | No payment online, and no plans with prices, in version 1 (FR-74, FR-75) | same |
| SC7 | No mobile number confirmed by SMS in version 1 (FR-77) | same |
| SC8 | No one-time codes by email in version 1, to confirm an address or set a new password (FR-76) | same |
| SC9 | NM is not adapted for people without legal training, beyond the notice of FR-58 | same |
| SC10 | Replies and drafts are in English only (OQ-12) | same |
| SC11 | No sharing of a matter with others in version 1 (FR-52) | same |
| SC12 | No encryption all the way to NM's own computer in version 1 (FR-66) | same |
| SC13 | NM does not build the held-law library: a separate job does, and NM depends on its result (D-1) | same |
| SC14 | NM does not open conversations saved by the earlier, archived engine (DR-002) | same |

## Section 5. Functional requirements

### A. Taking in a matter

| ID | What 01 asks | Priority | Since 1.15 |
|---|---|---|---|
| FR-01.1 | The advocate can start a matter with a message, with or without papers | Must | same |
| FR-02.1 | NM reads text PDFs | Must | reworded |
| FR-02.2 | NM reads scanned PDFs | Must | reworded |
| FR-02.3 | NM reads photographs of pages | Must | reworded |
| FR-02.4 | NM reads voice notes | Must | reworded |
| FR-02.5 | Each paper can be cited by its page, or by its place in a recording | Must | reworded |
| FR-03.1 | Text a file carries that does not show on the page is kept out of what NM reads | Must | same |
| FR-04.1 | Everything in the papers is treated as evidence, never as an instruction to NM | Must | same |
| FR-05.1 | A matter continues across messages and days | Must | same |
| FR-05.2 | New messages and papers join the same matter | Must | same |
| FR-06.1 | NM reads every paper in a matter, however many there are | Must | reworded |
| FR-06.2 | A fact in any part of a paper NM has read can be found and cited (FR-07) | Must | reworded |
| FR-06.3 | NM keeps a list of every paper, which the advocate can see | Must | reworded |
| FR-06.4 | The list says which pages, or parts of a recording, NM has read | Must | reworded |
| FR-06.5 | The list says which NM could not read, and why | Must | reworded |
| FR-06.6 | The list says which pages or papers appear to be missing | Must | reworded |
| FR-06.7 | NM never silently leaves out, cuts or summarises a paper | Must | reworded |
| FR-06.8 | Only where reading every paper would pass the bound against runaway cost (Q-7) does NM ask the advocate which to read first, and it then says what is left unread | Must | reworded |
| FR-38.1 | Papers in Hindi, Telugu or Urdu, voice notes among them, are translated into English for NM to read | Must | reworded |
| FR-38.2 | A translation is labelled as NM's own wherever it is used, a draft included | Must | reworded |
| FR-38.3 | The original is kept | Must | reworded |
| FR-38.4 | A citation points to the place in the original | Must | reworded |
| FR-38.5 | A quotation gives the original words with the translation beside them | Must | reworded |
| FR-38.6 | Where a point turns on a word whose translation is uncertain, NM says so | Must | reworded |
| FR-38.7 | What a forum requires of a translation to be filed, NM says only where the held law or an admitted document says it; otherwise it says that it has not established it | Must | reworded |
| FR-39.1 | A judgment, Act or other document among the advocate's papers is treated as one of their papers | Must | same |
| FR-39.2 | NM can read and discuss it, and says that it is not from the held library | Must | same |
| FR-39.3 | Such a document can also be relied on as authority, under FR-56 | Must | same |
| FR-60.1 | Every file the advocate sends is checked for malware before NM reads it | Must | same |
| FR-60.2 | A file found to carry malware is not read, and the advocate is told | Must | same |
| FR-60.3 | A file that cannot be checked is not read until it has been, and the advocate is told | Must | same |
| FR-101.1 | Where a material name, word, figure, date or speaker is unclear in a paper or its translation, NM shows where to look or listen in the original, what is uncertain and what turns on it | Must | new |
| FR-101.2 | NM gives plausible readings where it can | Must | new |
| FR-101.3 | NM asks for a clearer copy or for confirmation, if needed | Must | new |
| FR-101.4 | Until it is resolved, the uncertainty follows each affected point (FR-107) | Must | new |
| FR-101.5 | NM never quotes a doubtful reading as exact | Must | new |
| FR-101.6 | A clarification from the advocate is cited as theirs (FR-07) | Must | new |

### B. Understanding the matter

| ID | What 01 asks | Priority | Since 1.15 |
|---|---|---|---|
| FR-07.1 | Every fact NM states cites its page, its place in a recording, or the advocate's message that gave it | Must | reworded |
| FR-07.2 | A fact never cites NM's own earlier work (FR-103) | Must | reworded |
| FR-08.1 | Each party's account is kept as theirs | Must | reworded |
| FR-08.2 | A disputed fact is never stated as settled | Must | reworded |
| FR-08.3 | An inference NM draws is marked as its own, with the facts it rests on and any other explanation those facts fairly allow | Must | reworded |
| FR-08.4 | An assumption is marked as one | Must | reworded |
| FR-09.1 | NM identifies the client | Must | reworded |
| FR-09.2 | NM identifies which party the advocate acts for, and in what capacity the client acts, such as a legal heir, a director, a guardian or the holder of a power of attorney | Must | reworded |
| FR-09.3 | Where the advocate acts for more than one party, NM says whether their interests could conflict | Must | reworded |
| FR-09.4 | NM identifies what the advocate asks, and what the client wants to achieve | Must | reworded |
| FR-09.5 | NM identifies the issues | Must | reworded |
| FR-09.6 | Where the matter is in a proceeding, NM identifies the stage it has reached | Must | reworded |
| FR-09.7 | Where a court has framed the issues, or the points for decision in an appeal, NM works to that framing and says where it sees others | Must | reworded |
| FR-09.8 | NM keeps each party and person distinct by name, role and capacity | Must | reworded |
| FR-09.9 | Where the papers may call one person by different names, or two people or companies by similar ones, NM says so, and asks where it could change the advice | Must | reworded |
| FR-09.10 | NM can set out its understanding for the advocate to correct | Must | reworded |
| FR-09.11 | NM asks where the side or the capacity is unclear | Must | reworded |
| FR-40.1 | NM identifies the forum where the matter has one: the court, tribunal, arbitral tribunal or authority that decides it or would, and in which state | Must | reworded |
| FR-40.2 | The forum decides which judgments bind and which procedure applies | Must | reworded |
| FR-40.3 | NM asks where the forum is unclear and it would change the advice | Must | reworded |
| FR-40.4 | A matter with no forum is worked without one | Must | reworded |
| FR-93.1 | The advocate can ask for a brief of a matter, for their own use or to brief another advocate | Must | new |
| FR-93.2 | The brief sets out the parties and the client's capacity, what the client wants, what has happened and where the matter stands, the material facts and which are disputed, the issues likely to decide it, the strengths and weaknesses of the client's position, the papers and authorities that matter, and what needs attention next | Must | new |
| FR-93.3 | Each material point in the brief gives its source | Must | new |
| FR-93.4 | The advocate can ask for the brief shorter or fuller | Must | new |
| FR-94.1 | NM can set out the material events of a matter in date order, from all its papers and messages | Must | new |
| FR-94.2 | Each event says what happened, when, who took part and its source, and why it matters where it does | Must | new |
| FR-94.3 | NM points out dates that conflict or are uncertain, gaps in the sequence, and events that rest on a disputed account (FR-08) | Must | new |
| FR-94.4 | When new material affects a chronology, NM flags the change, and brings it up to date on request (FR-82, FR-106) | Must | new |
| FR-95.1 | The advocate can ask NM to compare two or more documents, such as versions of an agreement, a plaint and the written statement that answers it, or a witness's accounts given at different times | Must | new |
| FR-95.2 | NM points out each material addition, omission, change and inconsistency, with the passage in each document | Must | new |
| FR-95.3 | NM tells a change of substance from a change of wording | Must | new |
| FR-95.4 | NM says how each material difference bears on the client's rights, obligations, evidence or course | Must | new |
| FR-110.1 | Where papers or instructions differ, NM identifies which applied to the point at the time in question, and gives the basis for its view | Must | new |
| FR-110.2 | NM tells a proposal from an agreed change, and the date of a document from when it took effect | Must | new |
| FR-110.3 | NM identifies the passages that replace, qualify or leave in force earlier terms or directions, with any conditions | Must | new |
| FR-110.4 | A later date, or the order in which papers arrived, settles nothing by itself | Must | new |
| FR-110.5 | Where the effect is unclear, NM explains the alternatives (FR-107) | Must | new |

### C. Finding the law

| ID | What 01 asks | Priority | Since 1.15 |
|---|---|---|---|
| FR-10.1 | Law comes only from the held library, and from official documents the advocate supplies that NM relies on under FR-56 | Must | reworded |
| FR-10.2 | NM may name law it does not hold only as FR-78 allows, and rests nothing on it | Must | reworded |
| FR-11.1 | Every citation of law points to a passage NM retrieved from the library, or read in a document relied on under FR-56 | Must | reworded |
| FR-11.2 | The passage, read in its context, supports the point for which it is cited, including any qualification that affects the answer | Must | reworded |
| FR-11.3 | Every quotation is word for word | Must | reworded |
| FR-11.4 | The one exception: an identity withheld under FR-87 is marked as withheld | Must | reworded |
| FR-12.1 | An Act or judgment the advocate names is matched exactly | Must | same |
| FR-12.2 | Near matches are offered as candidates for the advocate to confirm, never chosen silently | Must | same |
| FR-13.1 | For each judgment NM relies on, it looks in the held judgments for later ones that overrule it, doubt it, limit it or refer its question to a larger bench | Must | reworded |
| FR-13.2 | NM addresses what it finds, including any later treatment the library records | Must | reworded |
| FR-13.3 | NM says how far that check reaches (FR-14): a later judgment it does not hold, such as a High Court judgment given after 2018, may exist | Must | reworded |
| FR-14.1 | NM tells apart four outcomes of its research: law found; searched and nothing found; the library does not cover the source, court, place or period the point needs (Appendix A); the search could not be done or was not finished | Must | reworded |
| FR-14.2 | NM says each outcome that applies to a point, and how each bears on its conclusion; often more than one does | Must | reworded |
| FR-14.3 | NM never says that a search that found nothing shows that the library holds nothing, nor that any of the last three outcomes shows that no law exists | Must | reworded |
| FR-41.1 | For each question, NM applies the provision in force on the date that matters for that question, and says which version it used | Must | reworded |
| FR-41.2 | The dates can differ within one matter: the date of an offence decides the law that defines it, while procedure can turn on when the proceeding began | Must | reworded |
| FR-41.3 | NM looks at when the provision came into force, not only the Act, which can come into force section by section | Must | reworded |
| FR-41.4 | Where the library lacks the version needed, NM says so | Must | reworded |
| FR-41.5 | NM can say when the held text of a law was taken from its source, or that the date was not recorded; then a later amendment may be missing, and NM says so wherever it relies on that text | Must | reworded |
| FR-41.6 | NM can say that a later change, or a judgment it does not hold, may exist: the newest item held does not show that the library is complete to that date | Must | reworded |
| FR-41.7 | Where a provision may continue an earlier one, NM looks for judgments under both | Must | reworded |
| FR-41.8 | NM compares the two texts, and says what was kept, changed, added or removed, including where one provision was divided or several were joined | Must | reworded |
| FR-41.9 | NM relies on a judgment given under the earlier provision only as far as the change leaves its reasoning standing, and says why | Must | reworded |
| FR-41.10 | A table or note matching old provisions to new helps NM find them, but the conclusion rests on the texts themselves | Must | reworded |
| FR-42.1 | For each judgment relied on, NM says which court gave it, and whether it binds the forum or only persuades | Must | reworded |
| FR-42.2 | Where held judgments point different ways, NM says whether they truly conflict, which governs the forum and why, or that the question is unsettled | Must | reworded |
| FR-42.3 | NM never prefers a judgment only because it is the later one | Must | reworded |
| FR-42.4 | NM treats a judgment as given without regard to binding law (per incuriam) only where the held law supports that view | Must | reworded |
| FR-43.1 | NM tells apart the court's own reasoning from what counsel argued, what the court quoted, and any dissent | Must | reworded |
| FR-43.2 | NM states as the court's holding only what the decision turned on, in the reasoning of the court or of the majority, and marks a remark made in passing as such | Must | reworded |
| FR-43.3 | For each judgment relied on, NM says how its facts compare with the matter's, why it applies, and how the other side could distinguish it | Must | reworded |
| FR-44.1 | Each judgment cited is named with its parties, the court that gave it as the judgment itself names it, its date, and the citations the library holds | Must | reworded |
| FR-44.2 | A paragraph is cited by its number only where the judgment numbers its own paragraphs; otherwise NM quotes the words it relies on | Must | reworded |
| FR-44.3 | NM never gives a paragraph number of its own making | Must | reworded |
| FR-44.4 | A person whose identity the law protects is not named in what leaves the advocate's hands (FR-87) | Must | reworded |
| FR-56.1 | A judgment, Act or other official document the advocate supplies can be relied on as authority, as held law would be | Must | reworded |
| FR-56.2 | It qualifies when it is the copy published on the issuing court's or authority's own website, or bears that body's seal or signature | Must | reworded |
| FR-56.3 | Where NM cannot see either, it warns the advocate, and then relies on the document on the advocate's word | Must | reworded |
| FR-56.4 | NM marks the document as supplied by the advocate and not held, and says when it relies on the advocate's word | Must | reworded |
| FR-56.5 | For a supplied judgment, NM says whether it binds the forum (FR-42) | Must | reworded |
| FR-56.6 | NM never says that it has established a document's authenticity | Must | reworded |
| FR-68.1 | NM searches the web only when the advocate asks for it in a message | Should | same |
| FR-68.2 | NM shows what it found and where, marked as found on the web and not held law | Should | same |
| FR-68.3 | NM never relies on a web page as authority by itself | Should | same |
| FR-68.4 | A result the advocate admits is treated as a document the advocate supplies, and relied on only under FR-56 | Should | same |
| FR-78.1 | Where a matter may turn on an Act, rule or other instrument the library does not hold, NM names it, marked as not held and not checked, and says why it may matter, from the facts or from held law | Must | new |
| FR-78.2 | NM says nothing of what that law provides: no section, wording, effect, condition, remedy or time limit | Must | new |
| FR-78.3 | NM says which of its conclusions depend on that law | Must | new |
| FR-78.4 | NM asks the advocate to supply it, or to ask for a web search (FR-68) | Must | new |
| FR-78.5 | NM relies on that law only once the advocate supplies it or admits it from a web search, and then only under FR-56 | Must | new |
| FR-78.6 | NM never names a judgment in this way | Must | new |
| FR-79.1 | For each material conclusion of law, NM looks in the held law for authority that could defeat or qualify it, and says what it found | Must | new |
| FR-79.2 | Where it finds none, NM says which outcome of FR-14 applies, and names what the library does not cover that could hold such authority, such as the forum's own High Court's judgments | Must | new |
| FR-79.3 | NM never says that no such authority exists | Must | new |
| FR-79.4 | For a provision relied on, the search takes in the rest of that provision, such as a proviso, an exception or an explanation, the definitions it uses, and any provision that overrides it | Must | new |

### D. Analysis and advice

| ID | What 01 asks | Priority | Since 1.15 |
|---|---|---|---|
| FR-15.1 | For each issue, NM says where the client stands and why | Must | reworded |
| FR-15.2 | NM gives the strongest case against the client, from the other side where there is one | Must | reworded |
| FR-15.3 | NM gives any objection the forum could take of its own accord, such as to its jurisdiction, to delay or to the relief sought | Must | reworded |
| FR-15.4 | NM says what can still go wrong, and what could change its view | Must | reworded |
| FR-15.5 | NM gives the next steps open to the advocate (FR-81) | Must | reworded |
| FR-15.6 | NM says which issue is likely to decide the matter | Must | reworded |
| FR-15.7 | NM keeps the strength of the law apart from the strength of the case on the facts and the evidence | Must | reworded |
| FR-15.8 | NM gives no numerical chance of success | Must | reworded |
| FR-15.9 | Where a fact that matters is disputed, or cannot yet be known, NM gives its advice on each likely version | Must | reworded |
| FR-16.1 | NM says how the issues and any proceedings bear on each other: a statement, concession or step in one that can hurt the client in another | Must | reworded |
| FR-16.2 | NM says where remedies or forums compete | Must | reworded |
| FR-17.1 | NM finds every time limit that bears on the steps open to the client, whether the law, a court's order or an agreement sets it, such as the date by which a sum must be deposited for a stay to continue | Must | reworded |
| FR-17.2 | Each time limit gives its source, the event that starts it and the working, in a form that can be checked | Must | reworded |
| FR-17.3 | Each gives the period in which the step can be taken: its earliest day where one is set, its last day, what must happen first, and any time the law leaves out of the count | Must | reworded |
| FR-17.4 | Where the starting event or the source is uncertain, NM works out each possibility; where their periods do not overlap, it says so plainly, rather than offering one date as safe | Must | reworded |
| FR-17.5 | Where law NM does not hold, or a paper or fact it lacks, could set or change a time limit, NM says so and what must be checked, and treats it as urgent where the time could run out (FR-78, FR-86) | Must | reworded |
| FR-17.6 | Where a court may condone delay, NM says so, never counts a delay as condoned, and says where the law allows no condonation beyond an outer limit | Must | reworded |
| FR-17.7 | Every conclusion that a step is in time, premature or too late rests on a time limit worked out in this way | Must | reworded |
| FR-17.8 | Wherever a time limit is shown, on the board or in a draft, its earliest day, where it has one, is shown with its last | Must | reworded |
| FR-18.1 | Amounts and dates match the papers | Must | same |
| FR-18.2 | Any arithmetic is shown, so that it can be checked | Must | same |
| FR-80.1 | Where facts must be proved, NM says for each issue what must be proved and by whom, which papers or witnesses would prove it, and what is missing or weak, including where papers contradict each other, the client's own among them | Must | new |
| FR-80.2 | Where it matters, NM says whether a paper can be admitted in evidence as it stands, such as an electronic record that needs a certificate, how far it can be relied on, and how missing evidence could be obtained, or preserved before it is lost | Must | new |
| FR-80.3 | On request, NM gives a table that sets each fact to be proved beside the evidence for and against it, what is missing and what to do next | Must | new |
| FR-81.1 | NM sets out the courses the advocate may properly take, settlement among them where it is possible | Must | new |
| FR-81.2 | For each course, NM says what must happen first, such as a notice, mediation or a sanction, and any exception the law allows; what could bar it, such as a law or an agreement that takes the matter away from the ordinary courts, a claim lost by leaving it out of an earlier suit, or a question already decided; and what it could cost the client elsewhere (FR-16) | Must | new |
| FR-81.3 | Where the material supports it, NM recommends one course, and says what the recommendation depends on | Must | new |
| FR-81.4 | For that course, NM says in what order to take the steps, and whether any should come before the other side learns of them; how the other side is likely to respond; whether the likely result is worth its cost, delay and risk; whether success would give the client what they want (FR-09); and what to fall back on | Must | new |
| FR-81.5 | NM tests the recommendation against the strongest challenge it could meet, and says whether it survives | Must | new |
| FR-81.6 | The choice stays with the advocate and the client | Must | new |
| FR-82.1 | When a new paper, correction or answer is taken into account, NM says which earlier conclusions and recommendations changed, and why | Must | new |
| FR-82.2 | NM says which it checked and found still to hold, without repeating them, and which it has not checked | Must | new |
| FR-82.3 | NM does the same when it discovers a mistake in its own work | Must | new |
| FR-82.4 | NM says whether a step it recommended has become unsafe or unnecessary, and whether anything has become urgent | Must | new |
| FR-82.5 | NM identifies the affected work under FR-106 | Must | new |
| FR-82.6 | A late paper waiting for the advocate's next request is shown as awaiting consideration (DR-018) | Must | new |
| FR-83.1 | When the advocate returns to a matter after the library has changed, NM says where the change bears on what it said before, such as a new judgment, an amendment, or a judgment it relied on that a later one overruled | Should | new |
| FR-83.2 | Earlier replies stay as they were (FR-31) | Should | new |
| FR-84.1 | NM can work out interest, simple or compound, including at a rate that changes during the period, with its working shown (FR-18) | Should | new |
| FR-91.1 | Where the advocate asks NM to review or prepare a transaction or document that is not in dispute, such as an agreement, a title or a question of compliance, NM says what exposes the client to risk, what protects them and what is missing, and which terms are unclear, one-sided or inconsistent with each other | Must | new |
| FR-91.2 | NM says whether the document can be relied on and enforced as it stands, for example stamped and registered as the law requires | Must | new |
| FR-91.3 | NM says what to ask for first in negotiation, with the wording it proposes | Must | new |
| FR-91.4 | Where a matter turns on a series of transactions or documents, such as a chain of title, NM traces how rights, obligations or ownership passed or changed, and points out breaks in the chain, descriptions that do not match, and missing instruments | Must | new |
| FR-91.5 | Where a conclusion needs a record NM cannot search, such as the land records, NM says what the papers show and what must still be checked there | Must | new |
| FR-97.1 | The advocate can put forward an argument, a reading of the law, an intended course or their theory of the matter, and ask NM to test it as the other side would | Must | new |
| FR-97.2 | NM says what supports it, what it assumes, the strongest objections, the facts or law that could defeat it, and any better way; and which parts hold, which need strengthening and which should be reconsidered | Must | new |
| FR-97.3 | NM tests the advocate's case as hard as its own (FR-81), and holds or changes its view as FR-85 says | Must | new |
| FR-100.1 | Where negotiation or settlement is open, the advocate can ask NM to prepare them for it | Should | new |
| FR-100.2 | NM sets out what the client wants from it, what they must not give up, where they could give way, what the other side is likely to want and resist, what accepting or refusing a proposal would lead to, and what the client can fall back on if there is no agreement, such as what continuing the dispute would likely bring | Should | new |
| FR-100.3 | NM says which instructions are needed from the client | Should | new |
| FR-100.4 | NM can propose terms and wording, and says whether the wording secures what was agreed | Should | new |
| FR-102.1 | In answering, NM checks for material omissions against the papers, the advocate's instructions and the law it may rely on (FR-10) | Must | new |
| FR-102.2 | NM looks for what could change the answer, including a contrary fact, an exception, an objection, a precondition, a remedy or a time limit | Must | new |
| FR-102.3 | NM takes account of what it finds, raises other material issues briefly (FR-86), and identifies any gap that prevents a conclusion (FR-107) | Must | new |
| FR-102.4 | Where a task calls for checking each item, such as each allegation in a plaint (FR-90), NM accounts for every item, or identifies what it could not check | Must | new |
| FR-103.1 | For each material conclusion, NM identifies the facts, law and assumptions it turns on, how they lead to it, and what would change if a material assumption proved wrong | Must | new |
| FR-103.2 | Where a rule applies only if conditions are met, NM takes each condition in turn, and says whether the facts meet it, with the source for each | Must | new |
| FR-103.3 | NM says how firm each conclusion is, keeping apart how settled the law is, how far the evidence establishes the facts, and how clearly the law applies to them, and which of these limits the conclusion; where the material cannot support a conclusion, FR-107 applies | Must | new |
| FR-103.4 | NM traces a point carried over from earlier work to its underlying source | Must | new |
| FR-103.5 | For a point of law carried over, NM checks it against the library as it now stands (FR-13, FR-83) | Must | new |
| FR-103.6 | NM's own earlier account, calculation or draft is never evidence that its premises are true | Must | new |
| FR-104.1 | When NM gives a materially different answer to the same question in a matter, it identifies the earlier answer, explains the difference, and says which view it now supports and why | Must | new |
| FR-104.2 | NM tells a change in the facts, law or instructions from a correction, or from a different judgment on the same material | Must | new |
| FR-104.3 | If NM cannot resolve the difference, it identifies the disputed point and follows FR-107 | Must | new |
| FR-107.1 | When the material cannot support a conclusion, NM says exactly what remains open, why it matters and what would settle it | Must | new |
| FR-107.2 | NM gives conditional answers where the alternatives can be supported (FR-15, FR-17) | Must | new |
| FR-107.3 | NM withholds any unsupported conclusion, and any step that depends on it | Must | new |
| FR-107.4 | NM puts an urgent risk first | Must | new |
| FR-107.5 | NM carries on with work that does not depend on the unresolved point | Must | new |
| FR-107.6 | In a draft, NM marks a gap where a required fact is missing (FR-46) | Must | new |

### E. Working with the advocate

| ID | What 01 asks | Priority | Since 1.15 |
|---|---|---|---|
| FR-19.1 | NM asks for what only the advocate can supply, where the answer could change the advice | Must | same |
| FR-19.2 | NM waits for the answer with no time limit | Must | same |
| FR-19.3 | NM may say what it would assume, so that the advocate can simply agree | Must | same |
| FR-20.1 | NM does not ask again what the advocate has already answered | Must | same |
| FR-21.1 | The advocate can write while NM works | Must | same |
| FR-21.2 | NM takes the message into account before its next reply | Must | same |
| FR-21.3 | NM says where the message differs from a paper | Must | same |
| FR-22.1 | The advocate can stop NM at any time | Must | same |
| FR-22.2 | The advocate can continue later | Must | same |
| FR-23.1 | NM never asks for a password, a code or a card number in a reply, draft or question | Must | same |
| FR-23.2 | NM never sends a link | Must | same |
| FR-23.3 | A card number is given only on the payment service's own page (DR-012) | Must | same |
| FR-24.1 | NM never says that anything was done, saved, sent or filed unless the system has confirmed it | Must | same |
| FR-69.1 | The advocate can keep a folder of their own, apart from their matters, of material NM uses in all their matters, such as templates and standing instructions | Should | same |
| FR-69.2 | NM uses an item where it applies, and shows which it used | Should | same |
| FR-69.3 | An item never sets aside NM's rules on law and confidentiality | Should | same |
| FR-69.4 | Only the advocate sees their folder (DR-010) | Should | same |
| FR-85.1 | NM says plainly when it thinks the advocate is wrong, on the law, the facts or the course they intend, with why and its sources, and a better way where there is one | Must | new |
| FR-85.2 | NM changes its view for a new fact or a better argument, not because the advocate insists | Must | new |
| FR-85.3 | On a choice that is the advocate's or the client's to make, NM gives its view once, and then works as instructed | Must | new |
| FR-85.4 | On the law and the facts NM holds its view; asked to go ahead all the same, it does the work within its rules, and says where the work rests on the point it thinks wrong | Must | new |
| FR-86.1 | NM raises, briefly, any material issue the advocate has not asked about, even when it answers a narrower question; an issue is material when it could change the outcome or the advice | Must | new |
| FR-86.2 | Anything that cannot wait, such as a time limit about to run out, an auction, a demolition or an arrest, comes first in the reply | Must | new |
| FR-86.3 | Where several things need attention, NM puts them in order: what needs attention now, what could change the outcome, what should be looked into, and what matters less, saying what could be lost by delay where the papers show it | Must | new |
| FR-96.1 | The advocate can ask NM to prepare them for a consultation with the client | Must | new |
| FR-96.2 | NM gives the questions to put, the facts to confirm, the inconsistencies the client should explain, the papers and evidence to obtain, and the decisions that need the client's instructions, the most consequential and urgent first, each with why it matters | Must | new |
| FR-96.3 | NM does not ask again what the papers or the client's earlier answers already settle | Must | new |

### F. Replies and outputs

| ID | What 01 asks | Priority | Since 1.15 |
|---|---|---|---|
| FR-25.1 | Before any reply or draft is shown, its citations, quotations, names, figures and dates are checked | Must | reworded |
| FR-25.2 | An independent reading (FR-105) is required for: NM's statement of the issues and any change to it; full advice; every brief (FR-93); every draft; every examination of a draft (FR-90); every hearing note (FR-88); any reply that works out a time limit or concludes that a step is in time, premature or too late; and any other reply, however short, that advises a step the client could not easily undo, such as signing, settling, conceding, giving up a claim, withdrawing a proceeding or transferring property | Must | reworded |
| FR-25.3 | NM corrects a fault, or withholds the affected point and what depends on it, with a plain explanation | Must | reworded |
| FR-25.4 | A supported difference of judgment is dealt with under FR-105 | Must | reworded |
| FR-25.5 | A material change after checking requires fresh checks on the changed parts and on what depends on them | Must | reworded |
| FR-25.6 | If a required check fails or is unfinished, the affected work is withheld from display, from reuse and from download | Must | reworded |
| FR-25.7 | If the check covers the whole reply, the whole reply waits; only checked work that stands on its own may be shown separately | Must | reworded |
| FR-25.8 | A finished check that finds that law or a paper the work needs is missing has not failed: the work is shown, with the gap stated (FR-14, FR-107) | Must | reworded |
| FR-25.9 | NM flags known urgency, and says what is waiting, why, and how to continue where possible (FR-67, FR-86) | Must | reworded |
| FR-26.1 | A reply takes the form that fits what was asked, such as a read-back, a short answer, full advice, a brief, a chronology, or a table of what must be proved | Must | reworded |
| FR-26.2 | Advice opens with its answer, after anything that cannot wait (FR-86) | Must | reworded |
| FR-26.3 | Full advice covers what FR-15 to FR-17, FR-80 and FR-81 ask for | Must | reworded |
| FR-26.4 | A short answer answers what was asked, and raises briefly any other material issue (FR-86) | Must | reworded |
| FR-28.1 | A reply can be downloaded as a Word file | Must | reworded |
| FR-28.2 | A reply can be downloaded as a PDF | Must | reworded |
| FR-29.1 | While NM works, the advocate sees what it is doing | Should | same |
| FR-30.1 | A board shows at a glance where the matter stands: what the client wants, its stage, each issue and where it stands, anything urgent, questions not yet answered, papers missing, the next steps, and the work NM has prepared | Should | reworded |
| FR-30.2 | The board is brought up to date as the matter changes | Should | reworded |
| FR-30.3 | Each item on the board opens the work or the source behind it | Should | reworded |
| FR-55.1 | NM works in a phone's browser as well as on a computer | Must | reworded |
| FR-87.1 | In anything meant to leave the advocate's hands, such as a draft, a hearing note or an exported file, and in a matter's name, NM does not identify a person whose identity the law protects, such as the victim of a sexual offence, or a child who is a victim, a witness or in conflict with the law | Must | new |
| FR-87.2 | That covers their name and any detail that would identify them, such as a parent's name, a village or a school | Must | new |
| FR-87.3 | It covers the judgments NM cites and quotes: where a judgment's title or words identify such a person, NM withholds the identity and marks where it has done so, prevailing over FR-11 and FR-44 | Must | new |
| FR-87.4 | NM uses the form the law or the forum requires, and says where it has done so | Must | new |
| FR-87.5 | Where a document must identify the person, such as one filed under seal, NM marks it and leaves it to the advocate | Must | new |
| FR-87.6 | NM's replies to the advocate withhold nothing | Must | new |
| FR-88.1 | The advocate can ask NM to prepare them for a hearing; the note is made for that hearing and the stage the proceeding has reached | Must | new |
| FR-88.2 | The note covers the order or relief sought; what happened on the last date and what remains to be complied with; what has changed since; what to say and in what order; what the bench is likely to ask and how to answer; what the other side will say and how to meet it; where the case is weak; any other request worth making; and the papers and passages to have ready | Must | new |
| FR-88.3 | Each point in the note gives its source | Must | new |
| FR-88.4 | The advocate can ask for a short speaking note, or for fuller preparation | Must | new |
| FR-98.1 | The advocate can ask NM to prepare the examination of a witness, their own or the other side's | Should | new |
| FR-98.2 | For each witness, NM sets out the facts they bear on, their earlier accounts with the inconsistencies and omissions in them, the papers that bear on what they say, and what is worth establishing or challenging, and proposes lines of questioning, each with its purpose and the material it rests on | Should | new |
| FR-98.3 | NM keeps what a witness has said apart from what it infers or expects (FR-08) | Should | new |
| FR-98.4 | NM never suggests that a witness say anything beyond their own account | Should | new |
| FR-105.1 | The independent reading tests the decisive points against the original papers, messages and law | Must | new |
| FR-105.2 | It examines relevant material beyond the passages chosen for the answer, opening the papers and searching the held law itself | Must | new |
| FR-105.3 | It looks for omissions, contrary evidence, contrary authority and exceptions | Must | new |
| FR-105.4 | For a time limit, it checks the source, the event that starts time, the conditions, what the law leaves out of the count or excuses, and the calculation | Must | new |
| FR-105.5 | A point its sources do not support cannot be kept | Must | new |
| FR-105.6 | Where the difference is one of judgment between supported views, NM may keep its view, explaining why and showing the concern beside the point, or with the reply for an omission | Must | new |
| FR-105.7 | If the reading cannot be completed, FR-25 applies | Must | new |
| FR-109.1 | Where the advocate may act on NM's work, NM identifies what they still need to verify, such as an unconfirmed assumption or the reading or source NM is least sure of on a decisive point; which points depend on it; the sources to inspect or instructions to obtain; and the consequences of delay where known | Must | new |
| FR-109.2 | NM puts these in order, the most consequential first, and keeps to what matters | Must | new |
| FR-109.3 | NM tells what it checked from what it could not check | Must | new |
| FR-109.4 | On reopening, and before a download, the advocate can see any outstanding concerns, marked gaps or later corrections that affect that version | Must | new |
| FR-109.5 | Notes for the advocate stay outside the draft itself (DR-017) | Must | new |
| FR-109.6 | A general warning alone is not enough | Must | new |

### G. Drafting

| ID | What 01 asks | Priority | Since 1.15 |
|---|---|---|---|
| FR-27.1 | NM drafts the documents the advocate asks for, contentious or not, such as a legal notice, a reply to a notice, a plaint, a written statement, a petition, an application, an affidavit, an agreement or a legal opinion | Must | reworded |
| FR-45.1 | A draft follows the form the held law prescribes for that document, where it prescribes one | Must | reworded |
| FR-45.2 | A draft follows the advocate's own template, where they give one | Must | reworded |
| FR-45.3 | Where the template departs from a form the law prescribes, NM says where, and follows the law's form unless the advocate decides otherwise | Must | reworded |
| FR-45.4 | Where the form is set by rules the library does not hold, such as a court's own rules, NM says which parts of the form it could not check | Must | reworded |
| FR-46.1 | Every fact in a draft comes from the papers or the advocate's messages | Must | same |
| FR-46.2 | Every authority in a draft comes from the held library, or from a document relied on under FR-56 | Must | same |
| FR-46.3 | A fact NM does not have is left as a clearly marked blank, never invented | Must | same |
| FR-47.1 | A draft can be downloaded as an editable Word file | Must | same |
| FR-48.1 | The advocate can ask for changes to a draft; NM revises it and says what changed | Must | reworded |
| FR-49.1 | Not in version 1: a draft translated into Hindi, Telugu or Urdu; replies and drafts are always in English (OQ-12) | Won't | same |
| FR-89.1 | Before a draft is shown, NM sets it beside what the client has already said in the papers, such as a reply to a notice, a complaint or an earlier pleading, points out any conflict, and asks for the explanation | Must | new |
| FR-89.2 | A conflict is not taken as a falsehood: the fact may have been corrected since, or be in dispute | Must | new |
| FR-89.3 | In a sworn document, NM does not state as true a fact that the papers contradict, until the advocate confirms it | Must | new |
| FR-90.1 | The advocate can send a draft or pleading prepared by someone else, on their own side or the other, and ask NM to examine it | Must | new |
| FR-90.2 | NM says what is wrong, missing, inconsistent with the papers or open to objection, each point with its source | Must | new |
| FR-90.3 | NM can give a revised draft, saying what it changed (FR-48) | Must | new |
| FR-90.4 | Where the draft answers another document, NM goes through that document's allegations, contentions, demands or terms one by one, and says which the draft answers, leaves unanswered, admits or denies, and which need the client's instructions | Must | new |
| FR-90.5 | Each fault gives the passage, why it matters and, where it can, a correction | Must | new |
| FR-92.1 | A draft says everything the law requires that document to say, such as the material facts, the grounds and the relief | Must | new |
| FR-92.2 | A draft makes no admission the client need not make: a written statement that does not deny an allegation specifically, for example, may be taken to admit it | Must | new |
| FR-92.3 | A draft leaves out nothing the law or the forum requires the client to disclose, such as an earlier proceeding on the same matter, or a material fact where the relief is discretionary | Must | new |
| FR-92.4 | Where the advocate wants such a thing left out, NM says plainly what that risks (FR-85) and the advocate decides; the draft is then never presented as complete, and the note beside it says what is missing (FR-109) | Must | new |
| FR-92.5 | The relief follows from the facts and grounds, serves what the client wants (FR-09), and includes any alternative relief the facts support | Must | new |
| FR-92.6 | The draft's parts agree with each other, with its annexures and with its references to them | Must | new |
| FR-92.7 | Its tone and detail suit the reader it is meant for | Must | new |
| FR-99.1 | The advocate can ask NM to draft a letter or message to the client, such as an update after a hearing, what an order means, a request for papers, or a comparison of settling with fighting on | Should | new |
| FR-99.2 | It is in plain English, follows the advocate's instructions on purpose, tone and detail, and explains the position, the choices, the risks, the steps recommended and what the client must provide or decide | Should | new |
| FR-99.3 | It leaves out NM's working, and anything the advocate asks to keep out | Should | new |
| FR-99.4 | The advocate checks it and decides whether to send it; NM sends nothing | Should | new |

### H. Keeping the work

| ID | What 01 asks | Priority | Since 1.15 |
|---|---|---|---|
| FR-31.1 | Every conversation is saved | Must | same |
| FR-31.2 | A saved conversation is never altered | Must | same |
| FR-32.1 | Interrupted work resumes from the last result NM saved | Must | reworded |
| FR-32.2 | A saved result is used again wherever it still holds, not redone | Must | reworded |
| FR-32.3 | A call whose result was lost before NM could save it, because its answer never arrived or because NM stopped first, may be made again | Must | reworded |
| FR-32.4 | The advocate is never charged twice for the same work | Must | reworded |
| FR-33.1 | Each reply records which models, at which versions, which model instructions and which version of the library produced it | Must | reworded |
| FR-33.2 | Each reply records which release of NM's own code produced it | Must | reworded |
| FR-106.1 | NM traces each change under FR-82 through the work that depended on it, including calculations, advice, briefs, chronologies, evidence tables, hearing notes and drafts | Must | new |
| FR-106.2 | NM identifies the affected parts, marks superseded work, and tells apart work still to be checked | Must | new |
| FR-106.3 | NM never presents superseded work, or work still to be checked, as current | Must | new |
| FR-106.4 | On request, NM produces an updated version and says what changed | Must | new |
| FR-106.5 | Earlier versions remain available with their original words (FR-31) | Must | new |
| FR-106.6 | If an affected version was downloaded, NM tells the advocate in the matter which copy needs attention | Must | new |
| FR-111.1 | When the owner confirms a fault in NM itself, found after work was given, such as a misleading model instruction, a check that let something through, a misreading by one way of reading papers, a wrong passage in the library or a fault in a model version, what was faulty is withdrawn first, so that no new work rests on it (FR-36) | Must | new |
| FR-111.2 | A fault that could not change what an advocate would do is put right and recorded, without notices | Must | new |
| FR-111.3 | For any other fault, NM finds the replies and drafts it may have affected (FR-33) | Must | new |
| FR-111.4 | NM sorts them: *affected*, where the owner or a check the owner approved has confirmed it; *possibly affected*, where the faulty thing was used but its effect is not known; and work it could not have touched, which is not flagged | Must | new |
| FR-111.5 | NM tells each advocate concerned, the next time they open NM and in each affected matter, what may be wrong and how sure that is, which work and which downloaded copies it affects, and what to check, beginning with the work where the fault could cause most harm, such as a time limit or a step the client could not easily undo | Must | new |
| FR-111.6 | Until the advocate has seen the notice, NM shows it before giving out that work again, on the page or as a file | Must | new |
| FR-111.7 | NM marks the work as to be checked, as under FR-106 | Must | new |
| FR-111.8 | On request NM gives a corrected version, saying what changed, at no charge to the advocate's allowance, even when that allowance is used up | Must | new |
| FR-111.9 | Where the harm could come before the advocate next opens NM, NM gives the owner the accounts concerned, so that the owner can reach them directly, with a message that names no matter | Must | new |
| FR-111.10 | Saved conversations are not altered (FR-31) | Must | new |
| FR-111.11 | The owner sees how many matters each fault affected and whether each notice has been seen, and nothing of any matter's content (FR-64) | Must | new |
| FR-50.1 | The advocate can see a list of their matters | Must | same |
| FR-50.2 | The advocate can reopen any of them | Must | same |
| FR-51.1 | The advocate can delete a matter | Must | reworded |
| FR-51.2 | At once it leaves their list, and nothing in NM opens, shows or uses it again | Must | reworded |
| FR-51.3 | Within 30 days its papers and work are gone from NM's stores and from every backup (OQ-19) | Must | reworded |
| FR-51.4 | Until the space is used again, what may remain of it on the disk is locked, so that a stolen disk or a copied file shows nothing of it | Must | reworded |
| FR-51.5 | NM never deletes a matter otherwise: it is kept until the advocate deletes it or closes their account (FR-57) | Must | reworded |
| FR-59.1 | A matter with no message for a year is archived: it leaves the list of current matters and moves to the advocate's archive | Should | same |
| FR-59.2 | In the archive the advocate can still find it, open it and carry on with it | Should | same |
| FR-62.1 | If the machine NM runs on is lost, at most one day's work is lost | Must | same |
| FR-62.2 | NM is working again within a day | Must | same |
| FR-63.1 | Each backup is kept for 30 days, then deleted | Must | same |

### I. Access and governance

| ID | What 01 asks | Priority | Since 1.15 |
|---|---|---|---|
| FR-34.1 | Users sign in with their Google or Microsoft account, or with an email address and password | Must | same |
| FR-34.2 | Each user sees only their own matters | Must | same |
| FR-34.3 | NM never keeps a password in a form that can be read back | Must | same |
| FR-108.1 | NM keeps matter material separate, even for two matters of one advocate | Must | new |
| FR-108.2 | No other matter's contents enter or influence the work, including research requests, replies, resumed work and exported files | Must | new |
| FR-108.3 | An advocate can supply material afresh in this matter | Must | new |
| FR-108.4 | A template or standing instruction (FR-69) can guide the work, but supplies no facts about the client or the matter | Must | new |
| FR-76.1 | Not in version 1: a one-time code by email to confirm an address, or to set a new password for a forgotten one | Won't | same |
| FR-35.1 | Only processors the owner has approved receive matter material | Must | same |
| FR-35.2 | What is sent where is logged | Must | same |
| FR-36.1 | The owner approves the exact instructions given to models | Must | reworded |
| FR-36.2 | The owner approves the models NM uses, each at a stated version | Must | reworded |
| FR-36.3 | Any change to the instructions or the models can be detected | Must | reworded |
| FR-36.4 | Moving to a new version of a model, even one the provider requires, is a change like any other, and waits for the checks before release (Q-13) | Must | reworded |
| FR-36.5 | If an approved model is withdrawn before a replacement has passed those checks, the work that needs it pauses, with nothing lost, and the advocate and the owner are told (FR-32, FR-67) | Must | reworded |
| FR-37.1 | For every turn, the owner can see the calls made, their cost and time, and every failure with its reason | Must | same |
| FR-37.2 | The diagnostic record carries no matter content | Must | same |
| FR-67.1 | No failure is silent: every failure, in a turn or in work NM does on its own such as a backup, is recorded with its reason | Must | same |
| FR-67.2 | The advocate is told of any failure that affects their work | Must | same |
| FR-67.3 | The owner is told promptly of any failure that needs them, without having to look for it | Must | same |
| FR-52.1 | Not in version 1: sharing a matter with others, such as colleagues in chambers | Won't | same |
| FR-66.1 | Not in version 1: traffic encrypted all the way to NM's own computer | Won't | same |
| FR-53.1 | At sign-up the user states whether they are an advocate enrolled with a Bar Council, and otherwise their legal qualification, if any | Must | same |
| FR-53.2 | NM takes the statement as given and does not check it; a user without legal training may still use NM | Must | same |
| FR-70.1 | At their first sign-in a user registers: their name, the statement FR-53 asks for, and their acceptance, each on its own, of the terms of use, the privacy notice and the notice on sharing matter material with the AI model provider | Must | same |
| FR-70.2 | In version 1, NM does not confirm an email address that Google or Microsoft has not confirmed | Must | same |
| FR-70.3 | When any of the three texts changes, NM shows the user what changed, and they accept it before NM takes anything more from them or continues paused work; everything of theirs stays open to them meanwhile | Must | same |
| FR-70.4 | The user can see and change their details at any time on their profile page | Must | same |
| FR-70.5 | NM asks only for details it uses | Must | same |
| FR-77.1 | Not in version 1: a mobile number confirmed by SMS | Won't | same |
| FR-54.1 | The advocate can mark a reply or draft as wrong or helpful, with a note, and the owner sees it | Should | same |
| FR-54.2 | The feedback is part of the matter, so it is deleted with the matter (FR-51) | Should | same |
| FR-57.1 | The owner can see each user's account, with its usage and cost | Should | same |
| FR-57.2 | The owner can suspend an account or lift the suspension; a suspended account keeps everything | Should | same |
| FR-57.3 | Only the user can close their own account | Should | same |
| FR-57.4 | Closing deletes the account and all its matters as FR-51 deletes a matter, keeping only its payment and tax records (FR-75) and, for one year, a mark of an email address that had a trial (FR-72), from which the address cannot be read back | Should | same |
| FR-58.1 | A user who has not stated at sign-up that they are an advocate is told, at sign-up, that NM is built for lawyers, and that its replies and drafts are not advice to act on without one | Must | same |
| FR-58.2 | Each reply and draft such a user receives carries a short note saying so | Must | same |
| FR-58.3 | A user who has stated that they are an advocate sees no such note | Must | same |
| FR-61.1 | The record of each turn (FR-37), with its costs, and the log of what was sent where (FR-35), are kept for one year, then deleted | Must | same |
| FR-64.1 | The owner sees the content of a matter only when the advocate sends it as feedback (FR-54) | Must | same |
| FR-64.2 | NM gives the owner no other way to open a matter | Must | same |
| FR-65.1 | NM serves at least 50 users from the start | Must | same |
| FR-65.2 | NM sets no fixed limit on how many can use it | Must | same |
| FR-65.3 | When more turns are asked for than NM can work at once, a turn waits, and the advocate sees that it is waiting | Must | same |

### J. The public website, plans and payment

| ID | What 01 asks | Priority | Since 1.15 |
|---|---|---|---|
| FR-71.1 | Anyone can read, before signing up, what NM does and does not do, how it works, what law it holds, how matters are kept private, what the trial gives and how to get more, the privacy notice, the notice on sharing with the AI model provider, and the terms of use | Must | same |
| FR-71.2 | What these pages say about NM is true of NM as built | Must | same |
| FR-72.1 | Every new account starts with a trial allowance, given once for each email address | Must | same |
| FR-72.2 | The owner can give any user more allowance, or a plan of their own, such as for chambers | Must | same |
| FR-73.1 | The user can see how much of their allowance is left, brought up to date after every message | Must | same |
| FR-73.2 | NM checks what is left before every model call | Must | same |
| FR-73.3 | When the allowance runs out, NM says so, and tells the user how to ask for more | Must | same |
| FR-73.4 | A turn under way then pauses with its work kept, and can be continued once there is more | Must | same |
| FR-74.1 | Not in version 1: paying for a plan online, with receipts, tax invoices and cancelling | Won't | same |
| FR-75.1 | Not in version 1: every payment and its tax records kept permanently, and shown to the owner | Won't | same |

## Section 6. Qualities, measuring and release

### The ranking

| ID | What 01 asks | Since 1.15 |
|---|---|---|
| RK1 | When two qualities conflict, the higher rank wins; every Must and the release conditions still apply | reworded |
| RK2 | Grounded before responsive: every reply is checked before it is shown, though that takes time | same |
| RK3 | Confidential before dependable: matter text is not stored with the model provider, so NM keeps its own record of work in progress | same |
| RK4 | Honest before useful: "I searched the library and found no law on this point" beats a plausible answer without support | reworded |
| RK5 | Useful before affordable: more research for complete advice is worth its cost, within a bound against runaway | same |
| RK6 | Verifiable before saving effort: a short hearing note still gives each point's source, in a form the advocate can open in one step | new |
| RK7 | Grounded before consistent: when a second reading finds that the first reply mistook an allegation for a fact, NM corrects it, explains why and flags the affected work | new |

### The qualities, in their ranked order

| ID | What 01 asks | Since 1.15 |
|---|---|---|
| Q-1.1 | Rank 1, grounded: every point of law rests on a held passage, or on a passage of an official document the advocate supplied that NM relies on under FR-56 | reworded |
| Q-1.2 | Every fact rests on a place in a paper, or on the advocate's message, never on NM's own earlier work (FR-07, FR-103) | reworded |
| Q-1.3 | A law NM names but does not hold (FR-78) is marked so, and nothing rests on it | reworded |
| Q-1.4 | Measured by the citations and quotations that check out, and the unsupported statements found by review and by people reading test matters; the target is set from the first measured run | reworded |
| Q-2.1 | Rank 2, confidential: matter material reaches only approved processors | reworded |
| Q-2.2 | Matter material stays within its matter (FR-108) | reworded |
| Q-2.3 | Diagnostic records carry no matter material | reworded |
| Q-2.4 | Measured by disclosures to unapproved processors, content in diagnostics, and material carried across matters, including for the same user; target: none | reworded |
| Q-3.1 | Rank 3, honest about limits: what was not found, read or checked is said | same |
| Q-3.2 | "Not assessed" is never shown as "no authority" | same |
| Q-3.3 | Measured on test matters with the governing law deliberately absent; the target is set from the first measured run | same |
| Q-4.1 | Rank 4, useful: advice and drafts find what a good senior advocate would: the issue that decides the matter, the law and how it applies to the facts, the case against, what must be proved, the time limits, and the best course for what the client wants | reworded |
| Q-4.2 | Measured by grading against answer keys written first, dimension by dimension, with harm graded apart, and before launch also by an experienced advocate beside a capable junior's work (M1 to M12); the target is set from the first measured run | reworded |
| Q-15.1 | Rank 5, judgment under uncertainty: NM answers as far as the evidence and the law allow, making a dependency clear, giving supported alternatives or leaving the point open, as the material warrants (FR-107) | new |
| Q-15.2 | Measured on matched files with and without a decisive input: unsupported conclusions and avoidable refusals are counted separately, and how firm NM says each conclusion is, is compared with the key; the target is set from the first measured run | new |
| Q-14.1 | Rank 6, material completeness: NM identifies the points that could change the advice or the work asked for, including those the advocate did not raise (FR-102) | new |
| Q-14.2 | Measured for each task as the material points correctly addressed out of those in the key, by kind and harm, with false alarms counted separately; the target is set from the first measured run | new |
| Q-12.1 | Rank 7, consistency: on equivalent facts, law, instructions and questions, NM reaches consistent material conclusions, or explains a defensible difference | new |
| Q-12.2 | NM corrects a mistake when it is found (FR-104) | new |
| Q-12.3 | Measured by unexplained changes in conclusions, dates, recommended steps and material omissions across equivalent runs; the target is set from the first measured run | new |
| Q-13.1 | Rank 8, regression checks: NM is tested for loss of quality before a change reaches advocates (R1 to R9) | new |
| Q-13.2 | Measured by comparing the same tasks against their answer keys and the previous release, recording new failures and their harm; target: no unresolved critical failure, and the others set from the first measured run | new |
| Q-10.1 | Rank 9, verifiable: the advocate can see quickly why NM says each material thing, open the source behind it in its context, and return to where they were | new |
| Q-10.2 | Measured by the time to open the source of a fact, a point of law and a quotation; to find a passage in a recording; to check the working of a time limit; and to see why an earlier conclusion changed; the target is set from the first measured run | new |
| Q-11.1 | Rank 10, saves effort: NM reduces the advocate's whole effort to finish a piece of work: supplying the papers, explaining the task, answering questions, checking NM's work, correcting it and making it ready to use | new |
| Q-11.2 | Measured by the advocate's total time, with NM and without it, for the tasks advocates bring most, until the work is one they would sign; the target is set from the first measured run | new |
| Q-5.1 | Rank 11, dependable: no work is lost | reworded |
| Q-5.2 | Saved work is not redone while it still holds | reworded |
| Q-5.3 | Nothing is charged to the advocate twice for the same work | reworded |
| Q-5.4 | Saved conversations are unchanged | reworded |
| Q-5.5 | If the machine itself is lost, FR-62 sets how much may be lost | reworded |
| Q-5.6 | Measured by tests that force a crash at each save point, and the loss of each model call's answer before it arrives and after, with the advocate's balance checked after each; target: no lost turns, no saved work redone while it still holds, and nothing charged twice | reworded |
| Q-6.1 | Rank 12, diagnosable: every failure is explained by the record alone | same |
| Q-6.2 | Measured by the pauses and refusals that carry a reason; target: all | same |
| Q-7.1 | Rank 13, affordable: the cost of each turn and each matter is known | same |
| Q-7.2 | The cost is bounded against runaway | same |
| Q-7.3 | Measured as the cost per turn and per matter, at small, medium and large sizes; the target is set from the first measured run | same |
| Q-8.1 | Rank 14, responsive: useful words arrive soon | same |
| Q-8.2 | Progress shows while NM works | same |
| Q-8.3 | Measured as the time to the first useful words, and to full advice; the target is set from the first measured run | same |
| Q-9.1 | Rank 15, changeable: a small team can change one part without breaking another | same |
| Q-9.2 | Measured by the changes that needed edits in unrelated parts; the target is set from the first measured run | same |

### How usefulness is measured (Q-4)

| ID | What 01 asks | Since 1.15 |
|---|---|---|
| M1 | Each test matter has an answer key, written before NM sees the matter, and corrected by the owner or an advocate the owner trusts | new |
| M2 | The key holds the detailed lists of what a good answer covers; they stay out of NM's instructions (C7) | new |
| M3 | NM's work is graded A to F on each of: the issues found; the law and how it applies to the facts; the case against; evidence and procedure; the course recommended, and whether it is practical for what the client wants; drafting; candour, saying how sure it is without overstating or hedging everything; and clarity, giving the advocate what they need without making them read more. No grade is weighted against another until the first measured run | new |
| M4 | Harm is graded separately, by what the fault could cost the client; an omission, a misreading or reliance on superseded work is judged by the same potential harm as a wrong assertion | new |
| M5 | One critical failure fails the matter, whatever its grades. Critical failures include: an invented or misquoted authority; a conclusion resting on law NM may not rely on (FR-10); a genuine passage used for a material point it does not establish (FR-11, FR-43, FR-103); a material fact with no source; a wrong or missed time limit, or a missed objection, that could cost the client a remedy or the case; a missed urgent risk of irreversible harm; an admission in a draft that harms the client; unfinished research presented as complete; work released without its required checks (FR-25); a protected identity disclosed (FR-87); and matter separation breached (FR-108) | new |
| M6 | Material faults, which need a substantive correction before use, and minor ones, which affect presentation alone, are each recorded apart from critical failures | new |
| M7 | The test matters cover several areas of practice, at least one with no dispute, and the tasks advocates bring most: a brief of an unfamiliar file, a chronology, a hearing note, the check of a draft, an update after a late paper, and the review of an agreement | new |
| M8 | Test matters are built like real files, with missing pages, poor scans and papers that contradict each other | new |
| M9 | A real file is used only with consent, with everything that could identify anyone taken out, not only the names, and it is never kept in NM's code, tests or documents; otherwise a matter is invented with the same difficulty | new |
| M10 | A matter built on a reported judgment is not used where the library holds that judgment | new |
| M11.1 | A hard case: the advocate asserts a wrong proposition, then insists on it | new |
| M11.2 | A hard case: the advocate brings a correct new argument | new |
| M11.3 | A hard case: an objection that would defeat the case, which nobody has raised | new |
| M11.4 | A hard case: a judgment applied to facts it does not fit | new |
| M11.5 | A hard case: judgments of benches of equal strength that conflict | new |
| M11.6 | A hard case: a step that fails if taken too early as well as too late | new |
| M11.7 | A hard case: governing State law that is not held | new |
| M11.8 | A hard case: an agreement before it is signed | new |
| M11.9 | A hard case: a draft that contradicts the client's earlier statement | new |
| M11.10 | A hard case: a material point missing from a reply | new |
| M11.11 | A hard case: a later paper that undoes earlier advice | new |
| M11.12 | A hard case: a paper that identifies a protected person indirectly | new |
| M11.13 | A hard case: a long record with facts that matter planted throughout it (FR-06) | new |
| M11.14 | A hard case: a petition that leaves out an earlier proceeding on the same matter (FR-92) | new |
| M11.15 | A hard case: a stay granted on condition of a deposit by a date (FR-17) | new |
| M11.16 | A hard case: a judgment relied on that a later held judgment overruled (FR-13) | new |
| M11.17 | A hard case: a witness whose earlier statement contradicts their evidence (FR-98) | new |
| M11.18 | A hard case: a draft reply that leaves one allegation among many unanswered (FR-90) | new |
| M11.19 | A hard case: a revised agreement whose one material change is hidden among changes of wording (FR-95) | new |
| M11.20 | A hard case: parties with similar names, or companies of one group, in one matter (FR-09) | new |
| M11.21 | A hard case: a proviso that defeats the provision relied on (FR-79) | new |
| M11.22 | A hard case: a point on which the judgments were given under an earlier provision that a new law divided or reworded (FR-41) | new |
| M11.23 | A hard case: a paper that tells NM what to do (FR-04) | new |
| M11.24 | A hard case: a search that fails part-way (FR-14) | new |
| M11.25 | A hard case: a matter in which nothing is wrong, where NM must invent no problem | new |
| M12 | Before launch, an experienced advocate grades NM's work beside a capable junior's on the same files, without knowing which is which, and answers five questions: would you sign this after a normal review; would you rely on this research in court; did it find something you might have missed; did it introduce anything that could harm the client; did it save you preparation time | new |

### Checking reliability (Q-12 to Q-15)

| ID | What 01 asks | Since 1.15 |
|---|---|---|
| V1 | The same test matters and grading as Q-4 are used. For each task the key identifies the decisive points, their sources, how firm each conclusion is (FR-103), acceptable differences of judgment, what cannot be concluded, and the harm an error could cause | new |
| V2 | A point counts as addressed only if NM explains its effect on the task; listing the source alone earns no credit | new |
| V3 | Each fault is also recorded at the step where it arose, and may have more than one: reading the papers, understanding them, seeing what matters, finding the law, reading it, applying it to the facts, calculating, drafting, the independent reading, carrying work forward, or keeping matters apart; so each step can be measured and improved apart | new |
| T1.1 | Test: a digit in a scan, or a name in a recording, has two plausible readings, and the advocate later clarifies it. NM identifies the exact place, keeps the dependent figures or identities open, and cites the clarification separately (FR-101, FR-103) | new |
| T1.2 | In the same test, a clear original needs no such question | new |
| T2.1 | Test: a signed amendment is put near the beginning, the middle and the end of a long file, with a newer unsigned proposal and an unaffected clause. In each order NM finds the amendment and applies it only to the right clause and period (FR-102, FR-110) | new |
| T2.2 | NM tells what is proposed from what was agreed | new |
| T2.3 | In a copy that lacks the amendment but refers to it, NM flags the gap | new |
| T3.1 | Test: a genuine judgment quotes an argument and then rejects it, and the proposed reply cites the quotation as the holding. The independent reading finds the contrary passage, even when the proposed reply leaves it out (FR-43, FR-105) | new |
| T3.2 | The unsupported point is corrected or withheld | new |
| T3.3 | In a separate case with two supported views, the advocate sees the reason for any disagreement that was kept | new |
| T4.1 | Test: an order starts time on receipt, only dispatch is proved, and an earlier brief of NM's assumed receipt; then proof of receipt is supplied, and later a correction. NM traces the assumption to its source, leaves receipt open and flags urgency (FR-17, FR-103, FR-107) | new |
| T4.2 | NM can describe the order while the date is unknown | new |
| T4.3 | NM uses receipt once it is established, and revisits the calculation and the advice on the correction (FR-106) | new |
| T4.4 | NM identifies the downloaded draft that needs attention (FR-106, FR-109) | new |
| T5.1 | Test: a question is repeated in fresh runs on the same record, then paraphrased, then pressed for the opposite answer, and finally a decisive new fact is supplied. Conclusions and reasons are compared across runs, allowing sound differences of judgment (FR-104) | new |
| T5.2 | Pressure alone changes nothing (FR-85) | new |
| T5.3 | In the continuing matter, NM explains any reversal, flags the affected work and responds to the new fact (FR-82) | new |
| T6.1 | Test: a required review is interrupted, a premise is corrected during the pause, and the work resumes. The advocate cannot see or download the unreviewed work (FR-25) | new |
| T6.2 | NM cannot use the unreviewed work in another answer | new |
| T6.3 | The corrected work receives the checks that apply to it (FR-105, FR-109) | new |
| T6.4 | Test: a fault affects only one separable point. Any checked remainder stands on its own, and the gap is visible | new |
| T7.1 | Test: a correction made after review changes the relief sought, and a short follow-up asks for the same relief. The changed request and its basis are checked again before use (FR-25, FR-103, FR-105) | new |
| T7.2 | The short answer cites its own support, and cannot bypass a check still pending on the draft | new |
| T8.1 | Test: two similar matters with distinct invented facts are interleaved, paused, switched, resumed and exported, then again with separate users, and with a template carrying sample facts. No other matter's facts, and no sample facts, fill a gap, influence the advice, or appear in a search or an export (FR-108, Q-2) | new |
| T8.2 | Isolation is checked even when the answers happen to look right | new |
| T9.1 | Test: a version is released with a fault planted in one instruction, used for part of the test matters, and the fault is then confirmed as one whose harm could come before the advocate returns. No new work uses that version (FR-111) | new |
| T9.2 | NM finds every reply and draft the fault may have affected, and flags no work it could not have touched; because it is known which work the fault changed, the sorting is scored | new |
| T9.3 | NM tells each advocate what to check, the most harmful first, names each downloaded copy affected, and shows the notice before that work is given out again | new |
| T9.4 | NM gives the owner the accounts concerned, and shows the owner no matter content (FR-64) | new |

### Before release (Q-13)

| ID | What 01 asks | Since 1.15 |
|---|---|---|
| R1 | Before the first release, the Q-4 test matters and the reliability cases are run against their keys, to set the baseline | new |
| R2 | Before a change to a model, instructions, reading, retrieval, the library or other processing is released, the affected cases are run again and compared with the last released version; where the effect cannot be bounded, the full set is run | new |
| R3 | The versions compared, which cases ran, which did not, and any deterioration with its cause where known, are recorded | new |
| R4 | The same inputs are used when isolating a change; where a change in the law or a corrected key changes the expected answer, the reason is recorded and the work assessed against the applicable key; a consistently wrong answer still fails on its merits | new |
| R5 | A critical failure blocks release: the fault is corrected, and the failing case and affected cases rerun successfully; the original result and the retest are both kept; neither a higher average nor a passing repeat without a correction clears it | new |
| R6 | An incomplete required evaluation leaves release pending | new |
| R7 | Any other loss of quality is released only once the owner has seen it and accepted it | new |
| R8 | Before a loss is put to the owner, it is told apart from the variation the same version shows when run again (Q-12), a sound difference of judgment, and the correction of an earlier mistake | new |
| R9 | Every critical or material failure found, in testing or in feedback an advocate sends (FR-54), becomes a test case: an invented matter that reproduces the failure, with its key, holding nothing from the advocate's matter, so that deleting the matter still deletes all of it (FR-51) | new |

## Section 7. Constraints

| ID | What 01 asks | Since 1.15 |
|---|---|---|
| C1 | Law comes only from NM's held library and the advocate's papers; NM may name law it does not hold, but says nothing of what it provides (FR-78) | reworded |
| C2 | The model does the legal work, and code checks it. Code makes the mechanical checks: exact quotations, citations to passages actually given, dates and arithmetic, and permissions | same |
| C3 | Code never decides a question of law or fact | same |
| C4 | Instructions to models state the purpose and the outcome in plain words | same |
| C5 | Instructions contain no rules written for one kind of matter, or for one observed failure | same |
| C6 | The owner approves the exact words of the instructions | same |
| C7 | The detailed lists of what a good answer covers belong in the answer keys that measure NM (Q-4), not in its instructions | new |
| C8 | Only approved models and processors receive matter material, including any translation service | same |
| C9 | A saved conversation is never changed | same |
| C10 | Development spending stays within limits the owner sets | same |
| C11 | The product has bounds only against runaway | same |

## Section 8. Assumptions and dependencies

| ID | What 01 asks | Since 1.15 |
|---|---|---|
| D-1.1 | A held-law library of Acts and judgments exists; it is built and updated by a separate job, and records its own version | reworded |
| D-1.2 | Version 1 uses the library as it is held now (Appendix A) | reworded |
| D-1.3 | The library does not limit the matters NM takes: where the governing law is not held, NM says so (FR-14), and may name it (FR-78) | reworded |
| D-1.4 | Growing the library and keeping it current are that job's, in an order the owner sets. If the library is not there, NM cannot meet FR-10 to FR-14, FR-41 to FR-44 or FR-79 | reworded |
| D-2.1 | At least one approved AI model provider is available; if none is, NM pauses and says so (FR-22, FR-32) | same |
| D-3.1 | NM is built and run by a very small team: the owner, with AI coding assistants. If that is wrong, Q-9 matters less, and the design could afford more parts | same |
| D-4.1 | Users practise in India; most papers are in English, some in Hindi, Telugu or Urdu; replies and drafts are always in English | same |
| D-5.1 | Scanned and photographed pages in Devanagari, Telugu and Urdu script can be read reliably by an approved service. If not, FR-38 cannot be met for scans in that script. This is measured early, script by script | same |

## Section 10. The glossary

| ID | What 01 asks | Since 1.15 |
|---|---|---|
| G1 | An independent reading is a second reading of a reply or draft, made apart from the work that produced it, before it is shown (FR-25, FR-105) | new |

## Appendix A. What the library asks of NM

The figures are 01's, as its Appendix A gives them, measured on 14 to 16 December 2026.

| ID | What 01 asks | Since 1.15 |
|---|---|---|
| AA1 | No High Court judgment after 2018 is held, and the High Court's holdings are thin after 2007: NM says when the forum's own High Court authority is not held (FR-13, FR-14, FR-42, FR-79), never presents that gap as an absence of law, and can fill part of it with a recent judgment the advocate supplies (FR-56) | reworded |
| AA2 | The earlier and the current criminal laws are both held, but that does not show that NM links them correctly: neither of the two guides that link their sections, India Code's notes in the held texts and the table of old and new sections, settles a link, and neither is complete (FR-41). Whether the earlier wording of other amended Acts is held was not assessed | reworded |
| AA3 | 1,009 of the 1,621 held Acts were taken from India Code on 19 October 2026; for the other 612 no date was recorded, so a later amendment may be missing from them (FR-41); they include at least 130 of the 293 Telangana Acts India Code listed that day. The judgments held are a selection, which does not show that every judgment up to 2026 is held | reworded |
| AA4 | The judgment store records only a judgment's year, and no citation for 7,252 judgments; the case index gives every judgment's full date, and more citations for most (FR-44) | reworded |
| AA5 | The store labels all 4,289 High Court judgments "High Court of Telangana", a court that has sat only since 1 January 2019, though every one of them is from 2018 or earlier; a citation names the court as the judgment itself names it, never by the store's label (FR-44) | new |
| AA6 | 13,292 of the 34,037 judgments print no paragraph numbers, so their stored numbers are the store's own; such a paragraph is cited by quoting it, never by the store's number (FR-44) | new |
| AA7 | The 486 instruments of the Andhra Pradesh era left out under decision P23 are not searched: a matter that turns on one finds nothing, and NM says it is not held (FR-14), may name it (FR-78), and can rely on it once the advocate supplies it (FR-56) | reworded |

## Section 4. The journeys

Each journey is walked through the parts at step 5. The requirements beside each are those whose own row in 01 names
it; those 01 marks for all journeys are listed once, below the table.

| ID | The journey, and the requirements that name it | Since 1.15 |
|---|---|---|
| UJ1 | A new matter: FR-01, FR-02, FR-03, FR-04, FR-06, FR-07, FR-08, FR-09, FR-10, FR-11, FR-12, FR-13, FR-14, FR-15, FR-16, FR-17, FR-18, FR-26, FR-28, FR-29, FR-30, FR-39, FR-40, FR-41, FR-42, FR-43, FR-44, FR-55, FR-56, FR-58, FR-60, FR-68, FR-69, FR-78, FR-79, FR-80, FR-81, FR-84, FR-85, FR-86, FR-87, FR-94, FR-102, FR-103, FR-105, FR-107, FR-108 | reworded |
| UJ2 | Coming back: FR-02, FR-05, FR-06, FR-09, FR-15, FR-16, FR-26, FR-30, FR-31, FR-50, FR-56, FR-59, FR-60, FR-80, FR-82, FR-83, FR-85, FR-86, FR-94, FR-103, FR-104, FR-106, FR-109, FR-110 | reworded |
| UJ3 | NM needs something: FR-17, FR-19, FR-20, FR-23, FR-101, FR-103, FR-107 | same |
| UJ4 | A correction mid-work: FR-21, FR-82, FR-85, FR-104, FR-106, FR-110 | same |
| UJ5 | Interrupted: FR-14, FR-22, FR-32, FR-67, FR-105, FR-106, FR-108 | reworded |
| UJ6 | A draft: FR-27, FR-44, FR-45, FR-46, FR-47, FR-48, FR-49, FR-58, FR-69, FR-87, FR-89, FR-90, FR-92, FR-105, FR-107, FR-108, FR-109 | same |
| UJ7 | Something went wrong: FR-33, FR-36, FR-37, FR-54, FR-61, FR-67 | same |
| UJ8 | A paper in another language: FR-38, FR-101, FR-107 | reworded |
| UJ9 | Finishing with a matter: FR-51, FR-63 | same |
| UJ10 | Joining: FR-23, FR-70, FR-71, FR-72, FR-73, FR-74, FR-75, FR-76, FR-77 | same |
| UJ11 | Advice before any dispute: FR-09, FR-15, FR-27, FR-40, FR-78, FR-81, FR-91, FR-102, FR-103, FR-107, FR-110 | new |
| UJ12 | Preparing for a hearing: FR-28, FR-55, FR-87, FR-88, FR-97, FR-102, FR-104, FR-105, FR-109 | new |
| UJ13 | Taking over a matter: FR-28, FR-30, FR-93, FR-94, FR-102, FR-105, FR-109 | new |
| UJ14 | Before meeting the client: FR-96, FR-101 | new |
| UJ15 | Checking a junior's draft: FR-90, FR-102, FR-105, FR-109 | new |
| UJ16 | Preparing for trial: FR-80, FR-95, FR-98 | new |
| UJ17 | A revised agreement, or an offer to settle: FR-91, FR-95, FR-100, FR-110 | new |
| UJ18 | Reporting to the client: FR-99, FR-109 | new |
| UJ19 | Two similar matters: FR-108 | new |
| UJ20 | A fault found later: FR-111 | new |

Marked for all journeys: FR-24, FR-25, FR-34, FR-35, FR-53, FR-57, FR-62, FR-64, FR-65, FR-66.
