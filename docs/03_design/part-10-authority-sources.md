# 03 Design: part 10, authority sources

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026, as version 1.0 ([DR-024](../decisions/DR-024-design-accepted.md)); its words are draft 0.5's. Version 1.1 applies [DR-027](../decisions/DR-027-graphics-card-and-models.md): section 2. DQ-6 accepted ([DR-011](../decisions/DR-011-engine-decisions.md)). DQ-25 to DQ-27 accepted ([DR-019](../decisions/DR-019-reuse-connections-and-agreeing.md)) |
| Date | 16 December 2026 |
| Part of | [03 Design](README.md) |
| Built on | 02 sections 3, 5 and 10, AD-5, AD-6; DR-007, DR-011, DR-019 |

*Why this part exists: law in NM comes only from the held library and from documents the advocate supplies and NM relies on
(FR-10). Putting all of them behind one door means every passage gets a label the same way, every check works the same way,
and the agents never touch a store directly.*

## 1. Purpose

- **It owns:**
  - searching and reading the held library, read-only;
  - admitting documents the advocate supplies under FR-56, and reading them;
  - searching the web, only when the advocate asks (FR-68, AD-6);
  - giving every passage, page and result its label, with the version of its source (H23);
  - what NM can say about the library itself: its version, and up to what date its law is current (FR-33, FR-41).
- **It never:**
  - chooses what is relevant. The agents do (02 section 3);
  - writes to the library, in any way;
  - opens a web page that a search did not return, unless it is on the approved list of official sites (AD-6).
- **It runs in the worker program,** as shared code the engine's tools call.

## 2. The held library

**What is there.** The folder `legal_database` (about 15 GB) holds the original texts, the stores that are searched, and a map from the old criminal laws'
sections to the new ones. NM opens three things in it, by name, and nothing else: the stores `acts_v5` and `judgments_v4`, and `succession_map.csv`.
- What they hold was measured on 14 December 2026, and its home is 01, Appendix A.
- How that meets each need below was looked at on 15 December 2026, and is in [reuse.md](reuse.md), section 6. In short: the Acts, the judgments and the old sections'
  successors are held; the earlier wording of an amended section is not. A judgment's full date and its later treatment are not in the stores: they come from the
  case index.

**Beside the folder are three more things,** which belong to the library as much as the stores do (DR-019; reuse.md, section 6):
- **The small model that turns words into meaning,** `bge-large-en-v1.5`. Both indexes were made with it, and can be searched by meaning only with it. It runs on the
  computer. No second model puts results in order: the agents read the passages and judge for themselves.
  - The model, and the search by meaning, use the computer's graphics card where it has one, and its processor where it has none. The results are the same (DR-027).
- **The two records of how the indexes were made,** by which NM knows that a store's files belong together.
- **The case index:** for each judgment its full date, and for most its judges and citations; and pointers to later treatment.

Everything is opened read-only, and nothing in this design writes to it.

**What this part needs from it, and what it does where it is missing:**

| Need | Serves | Where the library does not hold it |
|---|---|---|
| Each Act's sections, with their text | FR-10, FR-11 | Held |
| The version of a section in force on a given date | FR-41 | Read exactly says it holds only the text as of a date, and the lead tells the advocate |
| Up to what date each store is current | FR-41 | NM says it does not know, rather than guess |
| The old criminal laws' sections and their successors | FR-41 | Read exactly says the map has no entry |
| Each judgment's parties, court, date and the citations held | FR-42, FR-44 | Parties and court from the store; the full date, the judges and more citations from the case index. Read exactly gives what is held, and names what is not |
| A judgment's paragraphs, numbered as the judgment numbers them | J labels | Paragraphs as the store cut them, said so |
| Whether a paragraph is the court's own reasoning, counsel's argument, a quotation or a dissent | FR-43 | Read exactly gives the paragraphs around it, so the agent can tell from the judgment itself |
| A later court's treatment of a judgment | FR-13 | The case index gives pointers only (section 4). Where there is none, Read exactly says that the library records none, so the reply does not imply that there is none |

**The library's version** (FR-33). Worked out when NM starts, from the files of the stores, the map, the model and the case index: their names, sizes and the times
they last changed. Any change to the library changes the version. Every passage keeps the version it was read from
([shared.md](shared.md), section 3).

## 3. Cards

Every card here is at version 1. The first three are given to the agents as tools: their Purpose and Input are what the
model reads ([shared.md](shared.md), section 7).

**H19. Search the library**

| | |
|---|---|
| Used by | Search agents |
| Purpose | Find passages in the held library and in the documents admitted in this matter. Ask in plain words, as you would ask a librarian; narrow by kind, court, Act or dates where it helps. |
| Input | **What to look for** *(free)*. Optional *(strict)*: the kind (Acts, judgments, admitted documents), the court, the Act, a range of dates, and the date on which the law must be in force. Example: *notice to quit served by email, under a lease requiring notice in writing; judgments; High Courts; from 2010.* |
| Task | Searches the library's stores, by meaning and by words, as they are held. Gives each passage its label (H23). |
| Output | Acts, judgments and admitted documents each in a list of their own, best first: scores from different stores cannot be compared, so one list would let one push out the other. Each passage has its label, a short piece of its text, where it is from, and for a judgment its court and date, and whether the library has a pointer to its later treatment. If nothing is held: none, which is a true answer, not a failure. |
| Failures | `library.unavailable`, also when only one of the stores asked for answers, or only one of the two ways of searching: what was found is given, and what could not be searched is named. `handover.refused` (a filter it cannot read). |
| Side effects | Labels given out are recorded (H23). |
| Bound | 5 seconds a search, as an assumption. |

**H20. Read exactly**

| | |
|---|---|
| Used by | The lead and search agents |
| Purpose | Read a source exactly: a label already given, a provision you can name, a judgment's paragraphs, or a page of an admitted document. |
| Input | **A label** *(strict)*, or **a named source** *(strict: an Act and section, or a judgment and paragraph)*, with optional **paragraphs around it** and **the date on which the law must be in force**. Example: *Transfer of Property Act, section 106, as in force on 3 March 2025.* |
| Task | Matches a named Act or judgment exactly. A checked list of short names, such as *IPC*, says which Act each stands for. If it cannot, it offers the near matches as candidates, and chooses none (FR-12). Gives the text, its version, and what the library holds about it (section 2). |
| Output | **The text and its label.** **The version** read, or a plain statement that the library lacks the version asked for (FR-41). **For a judgment:** its parties, court, date, judges and citations held; each pointer to later treatment, with the later judgment's passage under its own J label (section 4); and what the library says of the paragraph's role (FR-13, FR-43, FR-44). **For an Act held under both States' names:** that it is, with both titles. **For an old criminal law section:** its successor, where the map holds one. **Or candidates,** each with what it is. |
| Failures | `library.unavailable`. `library.index_unusable`: the text is given, and what could not be looked up is named. `handover.refused` (a label never given in this matter). |
| Side effects | Labels given out are recorded (H23). |
| Bound | 2 seconds. |

**H21. Search the web**

| | |
|---|---|
| Used by | The lead |
| Purpose | Search the web, or open a result, only because the advocate asked in a message in this turn. What is found is shown to the advocate as found on the web, and is never held law. |
| Input | **The advocate's message that asked**, by its M label *(strict)*. **What to search for** *(free)*, or **the result to open**, by its W label *(strict)*. |
| Task | Code checks that the M label is a message from the advocate, received in this turn. It refuses a paper, a message from an earlier turn, or none (AD-6). Then searches, or opens the page, through the gateway (H30). Gives each result a W label. Reads a page's text for the lead, inside the block marked as evidence (FR-04). A result that is a file and not a page is kept, and read as a paper is (section 4). |
| Output | Results, each with its W label, title, address and summary; or the page's text; or, for a file, that it is being read. |
| Failures | `web.not_asked`. `gateway.page_not_allowed`, `gateway.provider_temporary`, `gateway.not_allowed`. |
| Side effects | The search and its results are saved with the matter (H46), and the advocate sees the search as it happens (FR-29). The outgoing-data log records it by number (DD-3). |
| Bound | 30 seconds a call (the gateway's). |

**H22. Admit a document**

| | |
|---|---|
| Used by | The lead |
| Purpose | Let NM rely on a document the advocate supplies, as it would on held law (FR-56): a judgment, Act, rules, a notification or a government order, among the papers or found on the web. |
| Input | **The document:** a paper, by its D number, or a web result, by its W label *(strict)*. **The advocate's message** asking that it be relied on, by its M label *(strict)*. **What it is**: a judgment, an Act, rules, a notification, a government order or another official document *(strict)*. |
| Task | Works out whether it qualifies (FR-56): a web result qualifies if its address is on the approved list of official sites; a paper qualifies if its pages show the issuing body's seal or signature, which Luna looks for on the page images. Where neither is seen, the advocate is warned, and the document is relied on on their word, which is recorded. Gives the document an S number, and its pages or paragraphs S labels. For a judgment, records its court, so the reply can say whether it binds the forum (FR-42). |
| Output | **Its S number** and **how it qualified** *(strict: official site, seal or signature, or the advocate's word)*. |
| Failures | `handover.refused` (the message is not the advocate's, or the document is unknown). Any gateway code (for the look at the pages). |
| Side effects | Saved with the matter (H46). The look at the pages is a paid step, saved as it finishes (H28), so a turn that resumes does not pay for it again. The warning, where there is one, is shown to the advocate (H27). |
| Bound | One model call, if the pages must be looked at. |

**Cards it uses:** H23 (labels), H27 (the warning), H28 (saving the look), H29 (the look at a paper's pages), H30 (the web), H44 (the papers),
H46 (saving).

## 4. Stages and rules

- **One door for law** (AD-5). Admitted documents are searched and read through the same cards as the library, and get the
  same checks.
- **A file found on the web is read as a paper is.** Official judgments and gazettes are mostly PDF files, often scans. One that is opened is kept with
  the matter, under its W label, and joins the papers to be read (H46, H48): checked for malware first, then read page by page by the paper
  reader (part 9). *Why the check matters here too:* FR-60 speaks of files the advocate sends, but a file from a website deserves no more trust.
  The lead is told when it has been read, as for a paper that arrives during a turn (H16).
- **A pointer to later treatment is a reason to read, never a finding** (FR-13, DR-019). The case index has one where a word such as *overruled* stands near a citation
  in a later judgment. Of seven that were read, two were wrong. So H20 gives the later passage itself, together with the judgment, unasked. The agent reads
  it and says what it amounts to ([part-07-engine.md](part-07-engine.md), H17). Nothing tells the advocate that a judgment was overruled on the pointer's word alone.
- **An Act is shown under the title it is held by** (DR-019), never renamed by code. Where the same Act is held under both *Andhra Pradesh* and *Telangana*, NM says
  so, and the lead uses the one that fits the matter's forum (FR-40).
- **Short names come from one checked list,** kept with NM's installed code. It was corrected in two places when it was taken from the archive. A name with a year that is
  not held reads nothing, rather than another year's Act.
- **The case index must match the judgments.** When NM starts, it checks that the index names the same judgments as the store. If it is missing or does not
  match, NM works without it: it gives the year only, says that full dates and later treatment could not be looked up, and the owner is emailed. The job that builds the
  library makes the index again whenever the judgments change.
- **A W label is never law** (FR-68). It can be shown and discussed. It becomes an S label only when admitted.
- **The approved list of official sites** (AD-6) holds the official websites of the Supreme Court, the High Courts, India
  Code, and the Gazette of India and the states' gazettes. Their exact addresses are kept in the code, and the owner
  approves the list as a whole, as for instructions.
- **The web search service is a separate service** (DQ-6, DR-011). It is approved as a processor and called through the
  gateway, and NM opens the pages itself, so every rule of AD-6 is NM's own to enforce. The model provider's own web search
  is not used. The service is chosen by comparing a few on their terms for keeping queries, their price, and how well they
  find Indian legal sources, and the owner approves it before web search is switched on. Until then, H21 refuses every
  search, and the lead tells the advocate that web search is not yet available.

## 5. Failures

| Code | When | What happens |
|---|---|---|
| `library.unavailable` | A store cannot be opened or searched | The question says so; the reply cannot say "nothing held" |
| `library.index_unusable` | The case index is missing, damaged, or does not name the same judgments as the store | Work goes on without it. A search still answers. The reply says that full dates and later treatment could not be looked up; the owner is emailed |
| `web.not_asked` | A web search does not name the advocate's own message in this turn | Refused; the lead is told why |
| `handover.refused` | A label never given, a filter it cannot read, an unknown document | Back to the caller with what failed |
| Gateway codes | During a web call | As part 11 says |

## 6. Settings

| Setting | Starting value | Why | Measured by |
|---|---|---|---|
| Passages a search returns, of each kind | 10 | Enough to choose from; more costs the agent reading time | Test questions with known answers |
| Paragraphs around a passage when asked | 2 each side | Enough to tell the court's reasoning from what it quoted | Test questions on FR-43 |
| Results a web search returns | 8 | As for the library | Test searches |
| The approved list of official sites | As in section 4 | AD-6 | — |

## 7. Running it alone

- **What it needs:** a small test library built for the tests, never the real one; a stand-in gateway with a fake search
  service; the matter store's stand-in; the scripted model, for the look at a paper's pages.
- **The stand-in it offers:** set passages for set searches and reads, and can be told to be unavailable. The engine is tested
  against it.

## 8. Tests

- **Exact matching:** a named Act and section, and a named judgment, are found exactly. A near name gives candidates, never a
  silent choice (FR-12).
- **Versions:** the version in force on a date is given, or the plain statement that the library lacks it (FR-41).
- **By meaning as well as by words:** a search for *notice by email* finds a judgment that says *electronic communication*. With the model taken away, the search says
  that it could not search by meaning.
- **Later treatment:** a judgment with a pointer is never given without the later passage. A wrong pointer, made for the test, does not become a finding. With
  the index taken away, or made for other judgments, NM says what it could not look up.
- **Names:** every Act the short-name list says is held is in the store. An Act held under both States' names is given with both titles.
- **The same passage keeps its label** for the life of the matter, even if the test library changes.
- **The library is never written to:** it is opened read-only, and a test shows that a write fails.
- **Web search:** refused without the advocate's message in this turn, with a paper, and with an earlier turn's message. A
  page not returned by a search is refused (with the gateway).
- **A file from the web** is checked and read before a word of it reaches the lead. One with the harmless test file inside is never read.
- **Admitting:** a result from an official site qualifies; a paper with a seal qualifies; otherwise the warning, and the
  advocate's word recorded.
- **Measures:** how often a search finds the passage an answer key names, on test questions.

## 9. Reuse

Inspected in [reuse.md](reuse.md), sections 3.10 and 6. Taken (DR-019): from `core_engine/retrieval.py`, opening a store safely, the two searches and the exact
reads; from `shared/citation_contracts.py`, matching an Act's name and a provision, and telling that two spellings are one citation; and the checked list of Acts' short
names, corrected. `engine/library.py` is a guide. The second model that put results in order is not used.

## 10. Done

The part counts as built when:
- its cards work as written, checked on both sides;
- the tests above pass;
- the library has been inspected for each need in section 2, and its gaps reported to the owner;
- the web search service is approved, or web search stays off (FR-68 is a Should).

## 11. Traces

| Requirement or decision | Where |
|---|---|
| FR-10, FR-11, AD-5 | Sections 1 and 4; H19, H20 |
| FR-12 | H20 |
| FR-13, FR-42, FR-43, FR-44 | Section 2; H20 |
| FR-14 | H19 (nothing held is an answer); `library.unavailable` |
| FR-33 | Section 2, the library's version |
| DR-019 | Sections 2, 4 and 5; H19, H20 |
| FR-39, FR-56 | H22 |
| FR-41 | Section 2; H20 |
| FR-68, AD-6, DR-007 | H21; section 4 |
