# 03 Design: reuse

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026, as version 1.0 ([DR-024](../decisions/DR-024-design-accepted.md)); its words are draft 0.3's. DQ-24 to DQ-28 accepted ([DR-019](../decisions/DR-019-reuse-connections-and-agreeing.md); section 8) |
| Date | 16 December 2026 |
| Part of | [03 Design](README.md) |
| Built on | 02 section 12 (the candidates), AD-14 (reuse only what is named, inspected and agreed), DR-002 (code only, never data) |

*Why this file exists: the archive holds pieces that were built, tested and corrected in real use. Taking a good one saves time and
keeps its lessons. Taking one that does not fit brings back its old limits and assumptions. So each candidate was opened and read
against the part it would serve, and gets one of three verdicts here. The owner agreed on 16 December 2026 to the pieces marked *take* (DQ-24, DR-019).*

## 1. How this was done

- **Candidates** came from 02 section 12 and from each part's own *Reuse* section. Others found while reading are marked *found*.
- **The code map came first,** to show what each file drags along with it and which tests use it. Then the files themselves were read.
  The map was built on 14 December 2026, and the archive has not changed since.
- **Read in full, or in part:** the pieces proposed below were read line by line. Of the large files that are not proposed, only the
  outline was read: `conversation.py`, the old store modules, `app.js` and the rest of `api.py`.
- **Run:** only the small functions that read dates, amounts and Acts' names, on made-up examples, and the searches timed in section 5. No
  archived test was run, so "has tests" below means that tests exist, not that they pass today.
- **The library was opened read-only,** and nothing in it was changed.

**The verdicts.**

| Verdict | Meaning |
|---|---|
| **Take** | The code comes across with the changes named, and with its tests rewritten to the new names |
| **Guide** | The code is written new. The old piece is open beside it, for its order of work, its measured numbers or its wording |
| **Drop** | Nothing comes across, except a lesson where one is named |

**What every piece leaves behind** (AD-14): old limits, lists of words, extra model calls, second passes and fallbacks; comments about
old decisions; and names that mean nothing here. Each piece is cut to the few functions named, never copied as a whole file.

## 2. In short

- **Worth taking:** the checks on quotations, dates and amounts; the malware check; the way scans and Word files are opened safely; the two
  ways of searching the library; the approved list that guards what leaves NM; the price arithmetic and the waiting rules for the AI
  service; sessions, passwords and the limits on wrong tries; the fonts; and the console's small pieces of screen.
- **Not worth taking:** the old conversation store, the old engine's steps and queue, the front door as a whole, the page's script, and the
  four wrappers around the AI service. One gateway does their work in the new design.
- **Five questions** went to the owner, who answered them on 16 December 2026 (section 8). One is about this computer, not about code: its antivirus program opens NM's
  encrypted connections.
- **Reading the archive also showed eight gaps in the new design.** Section 7 lists them, with what was changed.

## 3. The pieces, part by part

Paths are under `Archived/nm/`. Numbers after a file are its lines.

### 3.1 Web page (part 1)

| Piece | Verdict | What comes across, and what changes |
|---|---|---|
| `app/fonts/`: Source Serif 4 and Source Sans 3, with their open licence | **Take** | As they are. They hold Latin letters only. Hindi, Telugu and Urdu use the device's own fonts |
| `app/app.css`, 15 to 50: the colours, fonts and shadow, each with a name | **Take** | As they are (DD-4) |
| `app/app.css` (the rest of 1,731), `app/index.html` (873), `site/site.css` (250), the seven pages in `site/` | **Guide** | The accepted mock-ups are what is built. The public pages' words are brought up to date first (part 1, sections 4 and 5) |
| `app/person.js` (18): the initials shown for a signed-in person | **Take** | As it is |
| `app/brain-sources.js`, 326 to 358: marks the words relied on, and lays a paper out page by page with the unread pages named | **Guide** | The new pane gets a passage by its label, so it has no need to look for it. Everything is written to the page as plain text, never as page code: keep that |
| `site/site.js` (236): shows who is signed in | **Guide** | It asks the old addresses |
| `app/static_assets.py` (*found*): sends the page's files | **Take** | Three rules: only files on a closed list are sent, and nothing a visitor types becomes a file's path; a page is sent compressed, but an answer that carries a matter never is; a changed file is noticed. Left behind: the old list of pages, and pages filled in as they are sent |
| `app/app.js` (8,756), the rest of `brain-sources.js` | **Drop** | Written for the old addresses and the old record of a turn |

### 3.2 Front door (part 2)

| Piece | Verdict | What comes across, and what changes |
|---|---|---|
| `app/api.py`, 100 to 114: security headers, and what a page may load | **Take** | In the archive the browser only reported a breach of the second. Here it refuses from the first day |
| `app/api.py`, 403 to 413 and 1317 to 1363: which origins are allowed, and the session cookie | **Guide** | Its lesson: the cookie is marked for secure connections whenever the visitor came by one, never by a setting someone can forget |
| `app/api.py`, 1863 to 1899: the progress stream | **Guide** | Ends when the sign-in ends, and says it is alive every two seconds. The new stream follows the matter's own change numbers (H5) |
| `app/api.py`, from 2932: a dictation sent whole | **Guide** | The size is checked as it arrives, not only as announced. The live mode is dropped (DR-014) |
| `arrive/advocate_contracts.py`, 532 to 609: a session | **Take** | Only a fingerprint of the token is kept. One function says why a session no longer holds |
| `arrive/advocate_contracts.py`, 215 to 300 and 465 to 471: passwords made one-way | **Take** | The settings are kept beside each password, so they can be raised without locking anyone out. The same work is done for an address nobody has, so the time taken tells nothing. Left behind: the rule of 8 characters of four kinds |
| `arrive/attempts_contracts.py`, 64 to 112: limits on wrong tries | **Take** | Counts for one address and for one place, and the pause passes by itself. It uses no other file |
| `arrive/store_pending_accounts.py` (230): one-time codes | **Guide** | Keep: the wrong try is saved before the refusal is told, and an address that already has an account gets the same answer. It kept the code itself, locked; NM keeps a fingerprint |
| `app/api.py`, 1193 to 1257: a new password | **Guide** | The order: both passwords are checked before the code is spent. The emailed link is dropped (FR-23) |
| The rest of `app/api.py` and `arrive/` | **Drop** | Old routes, the approval of professionals, accounts kept as files |

### 3.3 Owner's console (part 3) and records (part 12)

| Piece | Verdict | What comes across, and what changes |
|---|---|---|
| `app/admin.js`, 21 to 60 and 125 to 247: dates and money in Indian form, tiles, tables, the allowance meter, a bar chart that can be read as a table | **Take** | Money is kept in millionths of a dollar, so a cheap day is not shown as nothing |
| `app/admin.css` (142) | **Guide** | The accepted mock-ups are what is built |
| `app/admin_views.py`, 45 to 57: refuses an answer with a field where an advocate's words could sit | **Take** | Its list of fields is made from [data.md](data.md) |
| `app/admin_views.py`, 91 to 123; `arrive/admin_usage.py`, 35 to 48: counting by Indian day | **Guide** | Days with nothing are shown, not skipped |
| `arrive/admin_turns.py`, 40 to 45: the middle and the slow end of a list of times | **Take** | Six lines, as they are |
| `app/admin_changes.py`, 51 to 76: a change is recorded as started, made, then recorded as ended | **Guide** | The password check and the levels of admin are dropped |
| `arrive/admin_checks.py`, 100 to 112 and 140 to 152: free disk space, and the age of the malware checker's list | **Take** | One measured detail: the list's age is read from its newest file |
| The other admin files | **Drop** | Part 3, section 10 says why |

### 3.4 Export (part 4)

| Piece | Verdict | What comes across, and what changes |
|---|---|---|
| `core_engine/research_note.py` (429): a saved answer as a Word file | **Guide** | The order of a reply's file, and the rule that the same reply always gives the same file. It wrote Word's inner files by hand; python-docx does that now (DR-017) |

### 3.5 Matter store (part 5) and the data

| Piece | Verdict | What comes across, and what changes |
|---|---|---|
| `shared/store_envelope.py` (345) and `store_sealing.py` (261): locking | **Guide** | Keep: each locked field carries the number of the matter it belongs to, so it cannot be read as part of another; *wrong matter*, *key missing* and *damaged* are told apart; nothing is ever kept unlocked because locking failed. The archive had one key for each matter. Section 6 says why that is not proposed |
| `shared/sqlite_creation.py` (66) (*found*), with two small functions of `names_contracts.py` | **Take** | A new database is made complete beside its place, and put there in one step, so no program ever finds a half-made one. The installation and each restore use it |
| `shared/step_record_store.py` (209) and `turn_attempt_store.py` (268) (*found*): small stores in the database the design also uses | **Guide** | Keep: a store that has gone missing is never quietly made again, empty (section 7, gap 4); a claim is held by a random token; a claim is let go at a restart, not by guessing from the clock alone |
| `core_engine/conversation.py` (762) | **Drop** | It kept a whole conversation as one locked record. NM keeps each entry on its own, only ever added to (AD-12). Its lesson: when a write's answer is lost, read back and count it as saved only if exactly that is there (H7's request number does this) |
| The other store modules | **Drop** | Files on disk, replaced by DD-1 |

### 3.6 Turn runner (part 6)

| Piece | Verdict | What comes across, and what changes |
|---|---|---|
| `app/activity.py` (166): what is at work now, and an orderly stop | **Take** | New work is refused, what is under way gets up to two minutes, and what was left is named. Left behind: the timer that switched a rented server off |
| `app/step_jobs.py` (309): the line of waiting steps | **Guide** | The rule for who is next, lines 229 to 255: first come, first served, passing over someone who is already at their own limit. The archive's line was in memory and was lost at a restart. NM's is in the store (AD-7) |
| `app/step_worker.py` (333): the worker process | **Guide** | Its measured numbers: the worker says it is alive every 2 seconds, and is taken for gone after 30 |
| `app/turn_progress.py` (187) | **Drop** | Progress was kept in memory. NM's is saved (H5). Its lesson: when the page cannot tell, it says *unknown*, never *failed* |

### 3.7 Engine (part 7)

Nothing is taken. The engine is new (02 section 12).

### 3.8 Code's checks (part 8)

This is the best fit in the archive. The pieces are in `engine/checks.py` (833), and nothing else uses them.

| Piece | Verdict | What comes across, and what changes |
|---|---|---|
| 59 to 62, 157, 233 to 292: finds a quotation in its source, with spacing, line breaks and the style of quotation marks set aside; a label after the closing mark belongs to the sentence; a quotation with words left out (…) is found part by part, in order | **Take** | Two changes to fit part 8. A quotation with no label is a fault, where the archive looked for it in every source. A comma or full stop inside the closing mark is a difference, unless the source has it |
| 298 to 305: adds days, months and years to a date, to the month's end | **Take** | For H50 |
| 363 to 403: reads dates | **Take** | Tried on made-up examples: *12/05/2024*, *the 3rd day of March, 2025*, *March 3, 2025* and *१२.०५.२०२४* are all read rightly. *12.05.98* is read as 2098, which is wrong (section 7, gap 5) |
| 559 to 623 and 724 to 776: reads amounts and writes them the Indian way | **Take** | Tried: *Rs. 12,50,000/-*, *₹ 1.25 crore*, *Rupees Twelve Lakhs Fifty Thousand only*, *Rs 1,250,000* and *12.5 lakhs* are all read rightly. *రూ. 5,00,000* is not read, so the rupee in Telugu, Hindi and Urdu is added |
| 69 to 72, 430 to 553, 641 to 754, 804 to 833: words that claim an effect, Acts and cases found by pattern, working read from free text, questions filtered | **Drop** | Lists of words, and work that labels and H50 now do |
| `shared/clock_contracts.py`, the first functions: Indian time, and today's date in it | **Take** | The rest of its 89 lines describes old settings |
| `core_engine/copy_figures.py` (195) (*found*): notices two scans of one page that read a figure differently | **Drop** | The design does not ask for it |

### 3.9 Paper reader (part 9)

| Piece | Verdict | What comes across, and what changes |
|---|---|---|
| `open_matter/clamav_check.py` (335): the malware check | **Take** | The checker stays in memory, hears from this computer only, is sent the file's bytes, and writes its own working copy while it looks, which NM keeps in one folder and empties (DR-019), stops when NM stops, and updates its list every day. One measured setting: without its comparing of pictures, a 20-page scan took 3 seconds and not 38. **Changed:** its largest file was 40 MB, so a larger one would have waited for ever; it must be above NM's 100 MB (section 7, gap 8) |
| `open_matter/document_isolation.py` (75) and `document_local.py`, 555 to 578: opens a file in a separate program with a limit on memory and time, so a harmful or broken file cannot take NM down | **Take** | The limits are made larger: 256 MB and 10 seconds were for files of 16 MB |
| `document_local.py`, 120 to 212: checks that a Word file is sound, then reads its text | **Take** | Refuses a file with a locked part, a program inside, unsafe inner names or a trick that swells when opened. **Changed:** its limits, which photographs in a file would pass; and it reads text marked as hidden, which FR-03 leaves out. Export uses the same check on a template |
| `document_local.py`, 215 to 426: reads each page of a PDF, and leaves out text that would not show | **Take** | It draws the page and compares each word with what is under it, so white on white, tiny, outside the page and covered text are all caught. **Changed:** it read the invisible text that scanners put over a picture as if it showed. That is a place to hide an instruction, so NM sends such a page to be read from its image (part 9, section 3.3). Its smallest size was 2 points; the design says 4 |
| `document_local.py`, 463 to 512: draws a page as an image, without the photograph's hidden details such as its place | **Take** | |
| `core_engine/page_reading.py` (255), 44 to 52: what the model is told when it reads a page | **Guide** | A first draft for the instructions the owner will approve (FR-36). Left behind: a second reading set off by thresholds, and the corrections that followed it. They were extra model calls |
| `core_engine/documents.py` (265): tells a file's kind from its own first bytes | **Take** | That function only. The old sizes and counts are dropped |
| `core_engine/voice.py` (73) | **Guide** | Its wording for the speech model. It kept a voice note as one piece; NM needs parts by time (FR-02) |

### 3.10 Authority sources (part 10)

| Piece | Verdict | What comes across, and what changes |
|---|---|---|
| `core_engine/retrieval.py` (2,185), 309 to 323, 442 to 462, 577 to 612 and 753 to 896: opens a store only if its files match the record of how they were made; searches by words and by meaning; searches inside chosen passages only; checks every passage read against its row | **Take** | This is what both searches need and little more. Left behind: a second model that put results in order, the blending of scores by how often a judgment was cited, eleven old versions of a saved search, and the settings that went with them |
| `retrieval.py`, 898 to 966: reads one provision of one Act by its number | **Take** | For H20 |
| `engine/library.py` (1,226): the last version of the library's tools, written in December | **Guide** | Keep: a search that cannot reach one store never answers from the other alone; "nothing held" is said only when the store answered. It had eight tools for the model. NM has two, H19 and H20 |
| `engine/library_tools.py` (227) | **Guide** | Wording for the model |
| `shared/citation_contracts.py` (1,131), 83 to 213 and 306 to 343: an Act's name without the store's own prefix, held Acts of that name, and a list of provisions split into each one | **Take** | A name with a year that is not held reads nothing, rather than another year's Act. State Acts keep the title they are held by (DQ-27) |
| `citation_contracts.py`, `reporter_key` and the reporters' spellings | **Take** | *AIR 1973 SC 1461* and *AIR 1973 SUPREME COURT 1461* are one citation, measured on the case index. Used with the case index (DQ-26) |
| The rest of `citation_contracts.py`, and `core_engine/citations.py` (590) | **Drop** | They read citations written freely. Labels replaced those (AD-5). From `citations.py` the rule stays that a name is matched exactly, and anything near is only offered |
| `engine/citing_index.py` (174), `shared/held_acts.py` (43) | **Drop** | Not asked for |

### 3.11 Gateway (part 11)

| Piece | Verdict | What comes across, and what changes |
|---|---|---|
| `shared/egress_contracts.py` (276): an approved list of who may receive what, and a check before anything leaves | **Take** | What leaves is recorded whether it was allowed or refused, and neither record carries any content. The list becomes part 11, section 2 |
| `shared/model_transport.py` (248): what is tried again, and how long NM waits | **Take** | Told apart: busy, no credit left, the request itself refused, and the connection lost. Waits as long as the provider asks. NM's own numbers of tries stay (part 11, section 6). No more than 16 calls go out at once |
| `shared/model_config.py`, 142 to 218: the price of a call | **Take** | Worked out in exact decimals and rounded up. Text the provider had ready costs a tenth, text it is asked to keep ready costs a quarter more, and a very long call costs double. The prices are entered again, with their date |
| `shared/model_openai_adapter.py` (1,061): the calls themselves | **Guide** | Its measured settings (section 5) and its careful reading of an answer: cut short, refused, and not understood are three different things. About half of it serves an older kind of call |
| `shared/model_metered.py` (254) | **Guide** | The gateway meters every call itself. Its lesson is gap 2 in section 7 |
| `arrive/mail_gmail.py` (105): mail through the owner's Gmail | **Take** | For H32 and H55. The second way of signing in to Gmail is dropped. An error never carries the address or the words |
| `shared/egress_policy.py` (129), `egress_log_store.py` (341), `model_traced.py` (397), `model_policed.py` (176), `policed_port_adapter.py` (107) | **Drop** | The list lives in NM's installed code, and the log in the records file. The traces kept the words of each call, and records hold no matter content (02 section 8). The last two are the gateway's own work |

### 3.12 For testing

| Piece | Verdict | What comes across, and what changes |
|---|---|---|
| `shared/model_replay.py` (331): answers a call with a recorded answer, only if the call is exactly the one recorded | **Guide** | That rule, and the refusal when it differs. Recordings are made from invented matters only |
| `shared/model_scripted.py` (1,432), 1221 to 1422: a stand-in for the model | **Guide** | About 200 lines. The other 1,200 guess an answer from words in the question, and are dropped: here, a test says what the model answers |

## 4. Tests worth bringing

The archive has 358 files in its tests folder. Most test what is dropped. These are rewritten with the pieces they test, because each
was written after something went wrong:

| The archived test | What it protects |
|---|---|
| `test_new_engine_checks.py` | Quotations, dates and amounts, with real forms of each |
| `test_a_sqlite_store_is_published_whole_or_not_at_all.py` | No half-made database |
| `test_the_providers_stated_wait_is_honoured.py`, `test_an_attempt_let_go_that_may_have_been_billed_is_recorded.py` | Waiting, and money spent on an answer that never came |
| `test_ai_requests_have_a_time_limit.py` | A call that hangs |
| `test_an_unfinished_answer_is_never_a_short_one.py` | An answer cut short is not taken for a short answer |
| `test_gpt6_model_pricing.py` | The price of a call |
| `test_clamav_check.py` | The malware check |
| `test_the_door_counts_wrong_answers.py` | The limits on wrong tries |
| `test_gmail_transport.py` | Nothing but the fixed words in a mail |
| `test_a_held_act_is_read_whole_by_its_own_identity.py`, `test_provisions_named.py` | The right Act and the right section |
| `test_an_orderly_stop_lets_the_work_at_hand_end.py` | Stopping NM without losing work |
| `test_journey_asset_serving.py` | No file is sent that is not on the list |

## 5. What was measured

On the owner's computer, 15 December 2026. One question at a time, with nothing else of NM running.

| What | Result | What it means |
|---|---|---|
| Turning a question into meaning, on the ordinary processor | 0.06 seconds; three questions together, 0.13 | No graphics card is needed. With it: 0.01 to 0.02 seconds |
| Searching 990,668 passages of judgments by meaning | 0.13 seconds; three questions together, 0.14 | Far inside H19's 5 seconds |
| Searching 351,184 passages of Acts by meaning | 0.05 seconds | |
| Searching by words | Under 0.05 seconds in either store | |
| Memory in use, with the model loaded and the judgments' index open | 6.6 GB | With the Acts' index as well, about 8 GB, worked out from the files' sizes. This computer has 24 GB. The malware checker took about 1 GB more on the earlier engine |
| Opening the judgments' index | 4 seconds | Once, when the worker starts |

Settings the earlier engine arrived at by measuring, which NM starts from:
- **How long a call to the model may take:** 3 minutes at low or medium reasoning, 7 at high. That is about two and a half times the slowest
  call measured, so a longer one has most likely hung. The gateway's bound stays at 10 minutes until NM's own calls are measured.
- **A dead connection** is noticed in about a minute, because NM's side asks every 10 seconds whether the other end is there.
- **A head start of 2 seconds** for the first of several calls that share a beginning (already in part 7).

## 6. What the library holds, against what part 10 needs

01's Appendix A measured the library on 14 December 2026 and is the home of those figures. This adds what part 10 asked about.

| Part 10's need | Held? | Where |
|---|---|---|
| Each Act's sections, with their text | **Yes.** 1,621 Acts and other instruments | `acts_v5` |
| The version in force on a date | **In part.** For each Act: whether it is in force, as India Code showed it on 19 October 2026. India Code's footnotes say what an amendment changed, and some say from when. The earlier wording itself is not kept apart | `acts_v5` |
| Up to what date the law is current | **Yes,** for Acts: 19 October 2026. Judgments run into 2026, with 8 from that year | Appendix A |
| Old criminal sections and their successors | **Yes.** 875 rows, with a mark for how sure each match is | `succession_map.csv` |
| A judgment's parties, court and year | **Yes** | `judgments_v4` |
| A judgment's date | **Not in the store. Yes in the case index,** for all 34,037 (below) | `.nm/identity.db` |
| Its citations | **In part.** None in the store for 7,252 judgments | `judgments_v4` |
| Paragraphs numbered as printed | **In part.** 20,745 judgments have printed numbers; 13,292 do not, and theirs are the store's own | `judgments_v4` |
| Whose words a paragraph is | **In part.** For 71% of passages a model marked it as facts, arguments, reasoning, the decision and so on. It was not the court that said so, and it was not checked here. 286,433 are marked unknown | `judgments_v4` |
| A later court's treatment | **Not in the store. As pointers in the case index** (below) | `.nm/identity.db` |

**The search needs three things that are not in the library's folder.** They sit in `.nm/`, which Git does not keep:
1. the small model that turns words into meaning (1.3 GB). Both indexes were made with it, and can be searched by meaning only with it;
2. the two records that say how each index was made, which is how NM knows that a store's files belong together;
3. the case index (DQ-26).

NM's copy of the library, its version (FR-33) and the copy kept off the computer (02 section 9) must include them. Otherwise a restored NM
could not search.

**The case index** is a small database made on 30 August 2026 from the library's own texts of the judgments.
- It names the same 34,037 judgments as the store, none more and none fewer.
- **Dates.** Each comes from the judgment's own heading. Its year agrees with the store's for every judgment. Only 169 dates fall on a
  Saturday or Sunday, about one in 200, which is what true dates would look like. They were not compared with the dates inside the
  judgments.
- **Judges** for 33,015 judgments, and **302,909 spellings of citations** for 30,844.
- **Later treatment:** 2,592 records about 1,633 judgments. Each was made when a word such as *overruled* stood within 300 characters of a
  citation. Seven of those were read. Five were right. Two were wrong: one passage spoke of the *doctrine of prospective overruling* and
  overruled nothing; in the other, the case named was the one that had done the overruling. So a record is a reason to read the later
  judgment, never a finding.

**Act names.**
- 79 of Telangana's Acts are held under a title that says *Andhra Pradesh*. 28 Acts are held twice, once under each State's name, and both
  texts are marked as in force.
- The earlier engine kept a list of Acts' short names (*IPC*, *Evidence Act*): 59 entries with 115 spellings, each checked. All 64 Acts that it
  says are held were found in the store. It is out of date in two places: it says that the Representation of the People Act, 1951 and the Foreign
  Awards Act, 1961 are not held, and both are.

**One file there is not law.** `legal_database/chat_history/app.db` (51 MB, last changed on 26 August 2026) is, by its name, an older
program's saved conversations. It was not opened. NM reads only the two stores and the succession map by name, so it never touches this
file. Whether it should stay in that folder is for the owner, because nothing in the folder may be moved without their word.

**One key for each matter: looked at, and not proposed.** The archive locked each matter with a key of its own. That would be stronger only
if those keys were kept apart from the matters and left out of the backups. Then losing the computer would lose every matter. Kept with
them, they add nothing: whoever opens the store opens the keys. A deleted matter already stays deleted after a restore (DR-018).

## 7. What reading the archive changed in the design

Each is a gap in the new design that the older code had already met. The design now covers it.

| # | The gap | What was done |
|---|---|---|
| 1 | **The lead forgot its own thinking between rounds.** The provider is asked to keep nothing, and nothing said that the model's working comes back to it. Each round would have begun its reasoning afresh | The provider hands its model's working back locked, readable only by its models. NM saves it with the step and sends it with the next round (H29; part 7, section 2.2; [data.md](data.md), section 5.1) |
| 2 | **An answer that never came may still be paid for.** If the connection is lost after the provider did the work, NM cannot know the cost, and the totals would look complete | Recorded as *cost not known*, counted apart, and never taken off the advocate's balance (part 11, section 4) |
| 3 | **When the provider is busy, every call would have tried again by itself,** and kept it busy | One refusal holds all NM's calls until the wait is over (part 11, section 4) |
| 4 | **A database file that has gone missing would have been made again, empty.** That is how this kind of database behaves unless told otherwise. Every matter would have seemed to be gone, and the next backup would have been of nothing | NM stops and says so: `store.file_missing`. Only the installation and a restore make a store ([data.md](data.md), section 3) |
| 5 | **A year written with two figures** (*12.05.98*) was not thought of | The check compares the day, the month and the two figures, and does not guess the century. A date to be worked out must have its full year (part 8, sections 3.1 and 5) |
| 6 | **One list of results, best first, across Acts and judgments.** Scores from the two stores cannot be compared, so one would have pushed the other out | Each kind has its own list (H19) |
| 7 | **Windows' own checker was the only one thought of.** On this computer it is switched off, and Norton does the work | Part 9, section 3.1, and the health check now cover it. Defender takes Norton's place before NM's first real call to the AI provider ([DR-022](../decisions/DR-022-build-plan-accepted.md); [DR-020](../decisions/DR-020-defender-on-nms-computer.md)) |
| 8 | **The malware checker has size limits of its own.** A file above them is never checked | They are set above NM's largest file, and a test sends a file of that size (part 9) |

## 8. The five questions, and the owner's answers

The options are kept as they were put. The owner took (a) for each, on 16 December 2026 ([DR-019](../decisions/DR-019-reuse-connections-and-agreeing.md)).

**DQ-24. May these pieces be taken?** AD-14 asks for the owner's yes.
- (a) *Accepted:* yes to every piece marked **Take** in section 3, with the changes named beside it. Pieces marked **Guide** are read, not copied.
- (b) Build everything new. Slower, and the mistakes that the archive's code already corrected may be made again.

**DQ-25. The search by meaning, on NM's own computer.** 02 section 9 says that the computer holds "the search models", without naming them or
what they need.
- (a) *Accepted:* one model, `bge-large-en-v1.5`, because both indexes were made with it, with the free software it needs (PyTorch, sentence-transformers, faiss, bm25s). It runs on the computer, so nothing leaves
  it. It takes about 8 GB of memory with both stores open. The larger second model that the archive used to put results in order is not used: the
  search agents read the passages and judge for themselves.
- (b) Search by words only. Lighter, but a search for *notice by email* would miss a judgment that says *electronic communication*.

**DQ-26. The case index.** It gives what FR-44 and FR-13 ask for and the store does not hold.
- (a) *Accepted:* use it, read-only, as part of the library. Its dates, judges and citations are given as the library's own. Its records
  of later treatment are given only as pointers: *a later judgment says "overruled" near this one; here is the passage*. The agent reads it before
  the reply says anything. Where there is none, NM says that the library records none, not that there is none.
- (b) Do without it. NM then gives a judgment's year only, and says that it has no record of later treatment.

**DQ-27. Acts' names.**
- (a) *Accepted:* three things. The checked list of short names is taken, with its two mistakes corrected. An Act is always shown under the title
  it is held by, never renamed by code. Where the same Act is held under both States' names, NM says so, and the lead uses the name and text that fit the
  matter's forum (FR-40).
- (b) As the earlier engine did: every *Andhra Pradesh* State Act is shown as a *Telangana* Act. That is right for a matter in Telangana and wrong for one
  in Andhra Pradesh.

**DQ-28. Norton can read what NM sends.** On this computer, the certificate shown for the AI provider is signed by *Norton Web/Mail Shield*, not
by the provider's own authority (checked on 15 December 2026).
- *What that means:* Norton opens NM's encrypted connection on the computer, can read what passes, and then locks it again. Norton calls it
  [HTTPS scanning](https://support.norton.com/sp/en/us/home/current/solutions/v23920640), and its purpose is to find malware. Measured again on 16 December 2026, it opens the
  connection to the mail service too. Norton also has a setting, [Community Watch](https://support.norton.com/sp/en/us/home/current/solutions/v5312602), that sends information about possible risks to
  Norton. Whether any matter text has left this way was **not assessed**. Norton is not an approved processor (FR-35).
- *Corrected on 16 December 2026:* draft 0.1 of this file cited two other Norton pages, and neither supported what was said: one is for the Mac, and the other now shows a
  different article. The two above are Norton's pages for Windows. The second says that some "critical data" is still sent when Community Watch is off, so a setting cannot do all that (a) asks. That was DQ-30, and Windows' own Defender takes Norton's place (DR-020)
  ([part-09-paper-reader.md](part-09-paper-reader.md), section 11).
- (a) *Accepted:* before any real matter is worked on, the owner sets Norton not to open NM's connections and not to send files or information
  to its maker. NM then accepts only the provider's true certificate. If anything on the computer opens the connection again, for example after an
  update, NM refuses to send, and the owner is emailed.
- (b) Approve Norton as a processor that can see matter text, and say so in the privacy notice.

## 9. Traces

| Requirement or decision | Where |
|---|---|
| AD-14, DR-005 | Sections 1 to 3; DQ-24 |
| DR-002 (code only, never data) | Section 1. The library, its model, its records and its indexes are the library, not the archive's saved matters |
| FR-03, FR-60 | Section 3.9; gaps 7 and 8 |
| FR-11, FR-17, FR-18 | Section 3.8; gap 5 |
| FR-12, FR-13, FR-40, FR-41, FR-44 | Section 6; DQ-26, DQ-27 |
| FR-35, Q-2 | Section 3.11; DQ-28 |
| FR-57, Q-7 | Section 3.11; gap 2 |
| FR-62 | Section 6 (what the copy of the library must include); gap 4 |
| FR-65 | Section 5 |
