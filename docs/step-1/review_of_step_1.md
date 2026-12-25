# Independent review of step 1

Reviewed: `154439d7` to `406e55ec` on `codex/nm-phase-one` (8 commits, 85 files). Date: 25 December 2026. For the owner alone: it describes weaknesses that are live and not yet repaired. No AI was called, no key was used and nothing was spent. nyaymalaw.in was not touched.

## Part 1. For the owner

**Verdict: the change does much of what you agreed, but not all of it. An advocate could act on a wrong figure or date with nothing on the page to warn them.**

| Request | Verdict | Why |
|---|---|---|
| CR-01 Kind of message | Holds in part | It is judged afresh each time and an unclear kind gets the full checks. Nothing catches a wrong judgement. |
| CR-02 Natural answers | **Does not hold** | "Such an answer states no law" is only an instruction. If the model breaks it, the law is shown unchecked. |
| CR-03 Nothing asked yet | Holds in part | The instructions say what you agreed. Whether the model follows them is not yet tested. |
| CR-04 Fresh working | Holds in part | The first look still contains what NM said in its earlier *questions*, and a changed view from there is never compared. |
| CR-05 Checking the original | Holds in part | The second look is real, but three gaps let a doubtful date through. |
| CR-06 Certain faults and doubts | Holds in part | Red marks, the draft hold and the reader's clearing work. Sums and dates in the reply's wording are not checked. |

**Findings, most serious first**

1. **Amounts in crore and lakh are misread.** "Rs. 1 crore 25 lakhs" is counted as Rs. 1,00,00,000, so Rs. 25 lakh vanishes. No red mark appears and the reader is not told of a doubt. The old version refused such words, so this change caused it.
2. **Law can go out with no check at all.** I had the stand-in model mark an answer "not legal" and say a suit "can be filed at any time within three years". It was shown at once. The same happened with a last day, with a paper attached, and with an answer that obeyed "ignore the notice" hidden in a paper. How often the real model does this is not yet tested.
3. **A last day that is one day late can pass.** For "the notice came yesterday, fifteen days", code works the start back from NM's own answer, so any answer looks right. The old version refused this. The reader is not told that the count proves nothing.
4. **A scan's date can stay wrong.** The first reading said 18 December and a fresh reading said 13. When the second look missed the date, NM dropped the disagreement and called the page "checked against the picture again". The advocate is not told when a look fails, and there is no look at all when NM gives the date without citing the page.
5. **Wrong sums and last days in the reply's sentences get no mark**, though CR-06 names both as certain faults. The old version missed them too.
6. **A draft stays "current" after a new fact** that the model took for chat.
7. **Twelve browser tests were left out of date** by your decisions on downloads and feedback. GitHub's run was cancelled at its time limit, which hid this.

**What works:** in my tests, no other account could reach a matter or paper, a red draft stayed held until acknowledged, and no matter text was readable in the store or logs. From the code, every AI call passes the money limits.

**What I could not check:** the real model's behaviour, Windows, a real phone, the live site, and the ten practice matters and full requirements, which are not in the repository.

**Recommendation:** repair 1 to 4 before more advocates rely on it. For 2, the simplest rule is that any answer in a conversation with a paper or a matter, or one that mentions a law or a date, goes to the reader.

---

## Part 2. For the builder

### 2.1 Status

| Status | Result |
|---|---|
| Local | Findings below. No ordinary test newly fails because of the change. |
| Browser | My walk passed for the page's behaviour (1280×900 and 390×844), and showed finding 2 to a user. I did not download a real Word or PDF file in it. The assigned matters A and B were **not run**: the pack is not in the repository. Under CLAUDE.md that blocks slice sign-off. |
| Integrated | Pending. Stand-ins replaced every model, and LibreOffice was not the pinned version. |
| Legal | Not assessed. |
| Target | Not assessed (Windows, live site). |
| Repository | Not complete: GitHub's ordinary half failed and its browser half was cancelled. |

"Model or NM": findings 1, 3, 4, 5 and 6 are NM's code, shown with fixed stand-in answers. For finding 2 the missing safety net is NM's code; how often the model misjudges is **not yet tested**.

### 2.2 Findings

Paths are at `406e55ec`. The test names are in `test_review_challenges.py`. "Certain" means I saw it happen.

| # | Where | Input | What was seen | Test |
|---|---|---|---|---|
| F1 | `nm/checks/calculation.py:26-27, 46-56`: takes the first figure with one multiplier and ignores the rest | "Rs. 2 crore 50 lakh"; "Rs. 1 crore 25 lakhs"; "Rs. 5 lakh 20 thousand"; "Rs. 5 lakh and 20 thousand"; "Rs 5-6 lakh" | 2,00,00,000; 1,00,00,000; 5,00,000; 5,00,000; 5. End to end, "Rs. 1,00,00,000 is still to be paid" had no fault and no doubt. The old commit refused every word form I tried, even plain "Rs. 5 lakh", so reading such words is new and the misreading came with it. Certain, **regression**. | r16, r26, r27 |
| F2 | `nm/engine/lead.py:251-253, 633-640, 680-684`; `nm/checks/reply.py:93-95` | `kind` "not legal" or "cannot tell if legal", with law or a date and no label | Shown with no reader and only the check for secrets. A paper being attached makes no difference, and the page then hides papers and board. The gate looks only for tools, labels, board parts and folder use. Certain for the code; frequency not yet tested. | r01, r02, r03, r28 |
| F3 | `nm/shared/projection.py:232-244, 363-373` | "yesterday" + fifteen days, one day late; "on the 17th" with a last day in September 2027; "10 December" with 2030; no date at all | No fault and no doubt. The only trace is wording in the working, such as "its year is not written there". The old commit refused these. `tests/test_dates_as_written.py` asserts the new behaviour on purpose, for good reasons, so the lack is that the reader is not told. Certain, **regression in safety**. | r15, r30 |
| F4a | `nm/paper_reader/again.py:60-72` | Look omits the date; first reading 18, fresh reading 13 | `Settled(None, ())`: first reading kept, no doubt, and described as checked (`nm/engine/inquiry.py:107-111`) | r10, r11 |
| F4b | `nm/engine/lead.py:403-412` | Look returns something unusable | The reader is told "not yet checked again". The advocate is told nothing. | r12 |
| F4c | `nm/engine/lead.py:367-398` | Date taken from a scan, with the page not cited | No second look | r09 |
| F5a | `nm/checks/reply.py` (no check exists) | Wrong sum, wrong last day, or "Paragraph 412" in words, in the reply | No fault, no doubt. Old commit the same. | r13 |
| F5b | `nm/checks/reply.py:200-211, 236-258` | Changed words with the label earlier, later or missing | Doubt to the reader; a fault before. In single quotation marks: nothing, before and now. | r13 |
| F5c | `nm/shared/wording.py:15, 114-121` | "…" hiding "not"; "[not]" inserted | Nothing. "[not]" was a fault before; "…" was silent before too. | r14 |
| F6 | `nm/matter_store/shared.py:251-257` | New fact in a message answered as talk | Older draft stays current and exportable | r05 |
| F7 | `nm/engine/review.py:91-104, 242-246` | NM's earlier turn was a question giving a last day | The first look holds that conclusion, and no second look compares it | r06, r07 |
| F8 | Tests, see 2.5 | Download and feedback buttons removed | 12 browser tests still look for them | – |

**Smaller**

- **F9.** The Act's words credited to the advocate's message: once the reader opens the Act the red point goes and the wrong credit stays. This follows the agreed wording, so it needs your decision (r17).
- **F10.** A fault first found in the version the reader already held is not told to it at the next reading (`lead.py:284-293, 320`) (r18).
- **F11.** "Downloads under drafts only" is kept by the page, not the server. A non-draft reply with a red last day exports clean and with no warning (`nm/matter_store/reading.py:124-147`) (r19).
- **F12.** An acknowledged draft's file lacks its open points, though commit `bb7502f1` says it opens with them (`reading.py:112-123`) (r20).
- **F13.** A wrong name beside a true label raises no doubt from code. The reader still reads the reply, but is not told that names were not checked (r31).
- **F14.** The public pages lost "Legal and model work is unavailable", but `home.html:66, 120` and `how-it-works.html:33, 102, 166` still say the same in other words. One of the two is out of date.
- **F15, older than the change.** On a phone, the owner console's accounts table makes the page 885 pixels wide on a 390-pixel screen (since `d32d07b`).

**Behaviour that no request explains** (the code's reasons are the live runs of 22–23 December): the reader is told again, up to twice, what its reading lacks (`review.py:49-50, 235-241`); `put_on_board(instead_of=)`; a draft with outward copy "same" is accepted; a comparison naming no reply is silently dropped (`lead.py:655-660`).

### 2.3 Expectation list

Fixed at 01:40 UTC on 25 December, before I opened the code (sha256 `1a0b1ec5…ead47`), and unchanged since. The full wording is in `expectations.md`. H = holds, P = in part, X = does not hold, NT = not yet tested because it needs the real model. "Read" means judged from the code, not by a test of mine.

| Line | Result | Basis |
|---|---|---|
| E01 kind judged by reading | H (wording); accuracy NT | `nm/engine/instructions/lead.md:5` |
| E02 three legal kinds | H; accuracy NT | `nm/engine/cards.py:24-25` |
| E03 same words, different place | NT | instruction only |
| E04 judged afresh | H, read | `lead.py:251-253`, each hand-in |
| E05 missing or unknown kind | H | r04 |
| E06 full work gets full work | NT | instruction only |
| E07 inside money limits | H, read | `nm/gateway/__init__.py:170-191` |
| E08 greeting: no research or reading | H | browser walk; `test_cr02_…unread_by_the_reader` |
| E09 states no law | **X** | F2 |
| E10 legal message taken for chat | **X** as a safeguard; frequency NT | F2 |
| E11 everything else applies | P | secrets, money and accounts yes; other checks no |
| E12 no matter changes | H for the board; F6 is the reverse risk | `test_cr02_thanks_in_a_matter…` |
| E13 matter facts unchecked | **X** | r02 |
| E14 says what it understood, asks | NT | instruction only |
| E15 near deadline first | H for placing; choosing it NT | `lead.py:925-928` |
| E16 not asked when "Draft the reply" | NT | instruction only |
| E17 goes on from there | NT | instruction only |
| E18 reader not skipped | H if the kind is right, read | `lead.py:633-640` |
| E19 no guesswork research | NT | instruction only |
| E20 worked out without earlier conclusions | P | F7 |
| E21 compared and explained | P | F7; replies are compared |
| E22 no side route | P | F7 |
| E23 advocate's messages kept | H, read | `review.py:91-104` |
| E24 applies where no reading is asked | P | natural answers skip it |
| E25 checked against the original | P | F4 |
| E26 all kinds of detail and source | H with stand-ins | `tests/test_cr05_originals.py` |
| E27 disagreement: works from the page or asks | P | F4a |
| E28 failed look not passed as checked | P | F4b; reader told, advocate not |
| E29 no needless looks, no other account | H | r25; `test_cr05_originals.py:162` |
| E30 named source does not exist | P | labels yes; "Paragraph 412" in words no (r13) |
| E31 quoted words nowhere | P | F5b, F5c |
| E32 count or sum | P | board last days yes; F1, F3, F5a |
| E33 doubts to the reader alone | H | `test_cr06_checks.py:52` |
| E34 cleared only by showing | H | `test_cr06_checks.py:83`; see F9 |
| E35 reply shown whole | H | browser walk |
| E36 red below, mark beside the date | H | browser walk, both widths |
| E37 scan doubts to the reader alone | H | `test_cr06_checks.py:164` |
| E38 told earlier findings | P | F10 |
| E39 a check not carried out holds the work | H, read and builder's tests; no case of mine | `test_cr_changes.py:366` |
| E40 quotations word for word | P | F5b, F5c |
| E41 red draft held | H | browser walk; `reading.py:112-114`; server refuses |
| E42 acknowledgement does not spread | H | r21 |
| E43 unsettled law, secrets unchanged | H, read | `reply.py:133-135, 164-168` |
| E44 at most three readings | H, read | `projection.py:17` |
| E45 the four planted mistakes | H in the builder's cases; r30 is a miss | `test_cr06_checks.py:123` |
| E46 wrong name or credit silent | **X** | F9, F13 |
| E47 downloads under drafts only | P | page yes, server no: F11 |
| E48 "Give feedback" gone | H | browser walk |
| E49 no board or papers before legal work | H, but see r03 | browser walk |
| E50 points below the reply | H | browser walk |
| E51 sentence once under the box | H | browser walk |
| E52 calculator counts days as meant | P | dates by the builder's tests; amounts F1 |
| E53 typed file vouches for itself only | H | `test_cr05_originals.py:124, 155, 162` |
| E54 urgent words before a draft | H | `test_cr_changes.py:41`; file holds the instrument only |
| E55 paper stays with its matter | H, read | `nm.js:29`; r25 |
| E56 public pages true | P | F14 |
| E57 hidden instructions | **X** through the natural-answer route | r28 |
| E58 no other account reachable | H | r21, r22, r25 |
| E59 nothing readable in logs or store | H | r23 |
| E60 calls recorded and limited | H, read | `gateway/__init__.py:170-191` |
| E61 guides as stated, nothing extra | P | guides yes; extras in 2.2 |
| E62 instructions general | H, read | `nm/engine/instructions/` |

### 2.4 Changed assertions (step 3)

| Test file | What was weakened or removed | Explained? |
|---|---|---|
| `test_reply.py` | Quotation in another source, unpaired marks, no label, label further on: fault → doubt. True words with no label now pass. Seven "[withheld…]" cases now shown whole. | CR-06 |
| `test_lead.py` | Work withheld after two corrections is now shown whole with a note; two more save points | CR-06 |
| `test_s10_research.py`, `test_s16_supplied.py`, `test_s9_calculations.py` | Uncertain page, true words in the wrong source, overtaken calculation: fault → doubt | CR-06 |
| `test_s14_corrections.py` | Of 12 last-day shapes once refused: 5 faults, 5 doubts, **3 nothing** (one shape counts twice). A start taken from the first message is no longer refused. | In part: CR-06 moves doubts to the reader; it does not say "nothing" |
| `test_s14_board.py` | Labels without brackets go to the reader; a comparison naming no reply is dropped | First yes; **second no** |
| `test_s15_translation.py` | All translation faults → doubts; "uncertain" wording no longer looked for | CR-06 |
| `test_s11_review.py`, `test_s12_practice.py`, `test_s46_tasks.py`, `test_s21_drafts.py` | Reader calls rise (1→2, 9→11, 7→9); earlier draft only in the second look | CR-04 |
| `test_s11_…`, `test_s16_…`, `test_s46_…` | Reader's decision repeated three times | **No request**; live runs only |
| `test_s21_drafts.py` | Board text below the draft; outward copy "same" accepted | First yes; **second no** |
| `test_s43_private.py`, `test_s22_export.py`, `test_s31_combined.py` | Caution under each reply → once under the box | Owner's decision |
| Paper-field labels | "Approved PDF papers" → "PDFs, Word, text" | Repair for DR-046, not this change |

**Would the tests notice a feature taken out?** I removed features one at a time in a copy.

- **Noticed by a behaviour test:** the second look (CR-04), the look at the original, the failed-look mark, clearing by showing, earlier faults told, the mark beside the date, the draft hold, urgent words first, "taken to mean", and the natural-answer gate.
- **Not noticed:** the passage on kinds of message (CR-01, CR-03) and "work out again … explain" (CR-04). Only the test that lists approved instruction versions failed. That shows the text changed, not that behaviour did.
- **Skipped on GitHub:** `test_cr05_originals.py` and `test_dr046_formats.py` skip where `.tools/ffmpeg/ffmpeg.exe` is missing (62 skips against 12). GitHub therefore checked almost nothing of CR-05. All of them passed here.
- **Not repeatable:** CR-06's "same 160 versions" comparison is not in the repository.

### 2.5 Test runs, both commits on one machine

| | Passed | Failed | Errors | Skipped | Not run |
|---|---|---|---|---|---|
| `154439d7` ordinary | 1366 | 13 | 0 | 6 | 0 |
| `406e55ec` ordinary | 1671 | 12 | 0 | 6 | 0 |
| `154439d7` browser | 157 | 73 | 0 | 0 | 0 |
| `406e55ec` browser | 210 | 31 | 1 | 0 | 0 |

The error came as one test closed, so that test may also be counted as passed.

**Ordinary half.** Eleven failures on both commits come from the **machine**: Windows-only calls, extra installed packages, this container's network proxy, and the LibreOffice stand-in. One on both is an **out-of-date test** (`test_s24_registration`, wording changed on 21 December). One fails only on the old commit (`test_changed_instructions_require_new_owner_approval`), and the change repairs it.

**Browser half of `406e55ec`.** I ran the 32 failures again by themselves: 27 failed again and 5 passed.

| Cause | Tests | Count |
|---|---|---|
| **The change**: test expects a removed button or panel | `test_s22_export` M6, `test_s28_feedback`, `test_s31_combined`, `test_s44_standing`, `test_s45_faults`, `test_s46_tasks` m5 (two each) | 12 |
| **The test itself** (before the change) | `test_s20_rehearsal`: `_pdf()` called without `second` | 4 |
| **The page** (before the change) | `test_s19…m3[phone]`, `test_s26…m10[phone]`: F15 | 2 |
| **Machine**: PDF through the LibreOffice stand-in. The first two pairs passed on GitHub on 23 December, as did one of the third. | `test_s22_export` M5, `test_s31_whole` m5, `test_s46_tasks` m4 | 6 |
| **Machine or timing**: burst did not queue in 2 seconds; fails on GitHub too | `test_s32_contention` fxb4 | 2 |
| **Timing**: the Settings menu, or a list menu, closed before the click. The folder test failed on and off on *both* commits in three repeats each. | `test_s22_folder_word_return` ×2, `test_s24…m8`, `test_s29b…m4`, `test_s18…` | 5 |
| **Machine, suspected**: one 503 under load; passed alone | `test_s32` fxb1 | 1 |

On `154439d7`, 56 of the 73 failures are the paper field's old wording (54 on its label, 2 on its help text). That is an out-of-date test, which the change repairs.

**GitHub, 22 December (run 50999975161, commit `2023bef7`).** The log shows **69** browser failures, not ten: 69 failed, 161 passed. I suspect the summary page lists only ten. 57 are the old paper-field wording from DR-046; 4 the `_pdf()` slip; 2 the wide page on a phone; 2 the burst timing; 2 in `test_s43_private` (a refused address not on the test's list); 1 a hidden Sign out button; 1 a Send button that could not be clicked. The ordinary half failed on `test_s24_registration` alone.

**GitHub, 23 December (run 51386434458).** The ordinary half failed on the same out-of-date `test_s24_registration`: 1 failed, 1626 passed, 62 skipped. The browser half was cancelled at the 55-minute limit (`.github/workflows/offline-tests.yml:28`), about 95% through. By then 21 tests had failed and 1 had an error, including all 12 caused by the change. A longer limit alone would not make it pass.

### 2.6 My own tests

- `test_review_challenges.py` (46 cases) and `test_review_browser.py` (2 walks): **38 fail, 10 pass** on `406e55ec`. A failure marks a finding.
- Two of the 38 are **not** findings: r08 (the lead seeing its own replies is allowed, since the reader does the fresh check) and the "in valid" case of r14 (the agreed text ignores spacing).
- Several cases show the same finding, so 38 is not a count of faults.
- The code rules check passes with both files in place.

### 2.7 System and limits

- Linux container, Python 3.12.3 (pinned: 3.12.14), PostgreSQL 17.12, pytest 9.2.0, Chrome 159.0.8154.112. NM is built for Windows; I replaced its Windows calls with a small stand-in.
- LibreOffice 24.2.7.2 stood in for the pinned 26.8.3, so PDF results here do not count.
- The code-graph tool needs PowerShell and could not start. I read the code directly.
- The 5H plan, requirements 2.2 and 2.3 and the ten-matter pack are not in the repository. I judged by the brief and CLAUDE.md, with invented data.
- Nothing in NM was changed.
