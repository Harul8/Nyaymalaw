# Repairs of the four faults (25 December 2026)

For the owner alone. Commit `73dff20` on `claude/adoring-franklin-ov2917`, on top of `6057485`. Local only, not pushed, not live. No AI, no key, no cost. The lead's and reader's instruction files are unchanged.

| Fault | What NM does now | Where |
|---|---|---|
| Crore and lakh | Adds the parts of one amount. Refuses what it cannot read whole: ranges, "2½ crore", number words, paise. | `nm/checks/calculation.py` `_decimal`, `_carried_on` |
| Unread law | An answer marked "not legal" still goes to the reader if it, or the question, seems to state law; if a paper has come that no checked reply followed; or, once there is work in hand, if the advocate asked something or the answer gives a time or a figure. | `nm/engine/lead.py` `_bears_on_work`; `nm/shared/wording.py` `may_state_law` |
| Last day that proves itself | The reader is told that the start was worked back from the last day, so the count shows nothing. This is a doubt, not a red mark: code cannot know what "yesterday" means. | `nm/shared/projection.py` `assumed`; `nm/checks/reply.py`; `nm/matter_store/reading.py` |
| Scan's date | A place where two readings differ and the look is silent stays in doubt. A page is looked at when the reply gives its date or large figure without naming it. A failed look is told in red under the reply, and a draft is then held until the advocate has read it. | `nm/paper_reader/again.py`; `nm/engine/lead.py` `_resting_on`, `_not_looked` |

## Still weak

- The check for law knows English words only. In another language, outside a matter, it rests on the model's own judgement. It can also miss law put in unusual words.
- A name taken from a scan without naming the page is not looked at again, nor is a page when only the worked-out last day is given.
- More answers now go to the reader, so there is some added cost and time. How much is not yet tested, nor is how well the real reader uses the new doubts.

## Tests (this machine, repaired code)

| | Passed | Failed | Errors | Skipped |
|---|---|---|---|---|
| Ordinary | 1744 | 31 | 0 | 6 |
| Browser | 215 | 28 | 2 | 0 |

- Ordinary: 12 failures are the same as before the repairs. 19 are my own tests (r05–r08, r13, r14, r17–r20, r31); r08 and one case of r14 are not faults, the rest mark findings not repaired here.
- Browser: 26 failures are the same as before the repairs. Two tests failed newly under load with a "503, busy" answer (`test_s32_busy_send` d1 phone-fixed, `test_s35_intake` infection-cancellation-outage). Both passed when run again by themselves, so I judge them to be the machine.
- `test_review_browser.py` passed, 4 of 4, at both widths, after I updated it for the new behaviour.
- Changed tests: r09 has a second scripted answer, since NM now looks at the page and asks again. r27 now checks that the calculator gives 1,50,00,000. r30 now expects a doubt for "yesterday" on the right day too. No test of the builder's was changed.

## Status

Local: done. Browser: my walk passed; the assigned matters A and B were not run, as the pack is not in the repository. Integrated, legal, target and repository: pending. I both found and repaired these, so an independent review of the repairs is still due.

---

# Repairs of the remaining smaller findings (25 December 2026)

For the owner alone. Commit `1ea69a1` on the same branch, on top of `73dff20`. Local only, not pushed, not live. No AI, no key, no cost. The lead's and reader's instruction files are unchanged.

| Finding | What NM does now | Where |
|---|---|---|
| F5a Wrong sum, last day or paragraph written in a sentence | **Red** where the sentence can be read one way only: plain amounts added, a full date plus a period, or a paragraph that no message can have. Anything else that does not come out goes to the reader as a doubt. An amount not found in the calculation cited for it is a doubt too. | `nm/checks/figures.py` (new) |
| F5b Changed quotation not caught | **Red** where the sentence itself says who is quoted ("Your message says …", "[M1] says …", *The notice "gives us …"*), and for single marks straight before a label. Proposed wording stays a doubt. | `nm/checks/reply.py` `_said_by`, `_in_single_marks` |
| F5c Meaning turned round behind "…" or in "[not]" | Doubt to the reader, with the left-out words. | `nm/shared/wording.py` `changed_in` |
| F6 Fact taken for small talk | "The tenant paid last night. Good night!" is now read, and earlier work asks to be looked at again. Thanks and greetings still change nothing. | `nm/shared/wording.py` `tells_of`; `nm/engine/lead.py` |
| F7 Conclusion inside NM's earlier question | The reader's first look sees only what was asked. The conclusion is compared in the second look. | `nm/engine/inquiry.py` `asked_alone` |
| F8 Tests out of date | Updated to your decisions on downloads and feedback, and four older ones too (see below). | tests |
| F10 Fault not passed to the next reading | Passed on. | `nm/engine/lead.py` |
| F11 Clean copy of a reply with a red point | The server refuses it, not only the page. | `nm/matter_store/reading.py` |
| F12 File of a draft with points still open | The page warns beside the download. The points are **not** put in the file, though commit `bb7502f1` says they are: they can quote private notes, and the project's own C8 test forbids that. | `nm/matter_store/reading.py` |
| F13 Wrong name beside a true label | Doubt to the reader, one per reply. | `nm/checks/figures.py` |
| F15 Owner's table too wide on a phone | The page keeps to the screen; the table scrolls by itself. | `nm/web_page/files/look.css` |

## Not repaired: yours to decide

1. **F9, a wrong source named for true words.** NM says "your message says X", X is in the Act and not in the message, and the red point disappears once the reader opens the Act. CR-06 as agreed allows red only where words are in *none* of NM's sources, so this follows your text. I recommend adding: "or where the words are in another source than the one named". My test `r17` stays failing until you decide.
2. **F14, the public pages.** They call NM a demonstration that cannot do legal work. These are public claims, so I changed nothing. Proposed words, to use only when they are true of the live site:
   - Home, lead: "NM reads your papers, researches Indian law and prepares advice and drafts, with its sources shown. A qualified advocate must check the work before using it."
   - Home and How it works, above the six stages: "How NM works on a matter, in six stages."
   - "A check on each reply is planned" becomes "A second, independent reading of each legal answer".
   - Every "Planned checks and features" label and each limit under it needs your yes, one by one.
   - The privacy notice still speaks of "feedback that you choose to send", though the page no longer offers it.

## Tests changed

- **Builder's tests**, only where your later decisions had overtaken them. `s22` M6, `s31_combined`, `s44` and `s45` now follow a draft's copy, since only drafts download. `s46` m5 checks that advice offers no download. `s28` gives feedback to the store directly, since the form is gone; the owner's side, deletion and closure are still followed in the browser. `s20` gets its second page and the reader's second look. `s24` expects today's messages for a wrong sign-in method.
- **My own.** `r08` and one case of `r14` were not faults and now say so. `r05` has a second scripted answer. `r20` checks the warning and that the file stays clean.
- The browser walk caught a fault of mine, two sentences run together in a red point. Repaired, with a test.

## Tests (this machine, final code)

| | Passed | Failed | Skipped |
|---|---|---|---|
| Ordinary | 1798 | 12 | 6 |
| Browser | 228 | 17 | 0 |

- **Ordinary:** 11 failures are as before my work. The twelfth is `r17`, which waits for your decision.
- **Browser, PDF (12):** `s22` ×4, `s31_whole` ×2, `s45` ×2, `s46` ×4. All stop at the PDF step; in the tests that ask for Word first, Word came. This machine has a stand-in for the pinned LibreOffice, so PDF is **not proven here**.
- **Browser, load (2):** `s32_contention`, as before my work.
- **Browser, new in this run (3), none pointing to the repairs:**
  - `s17` failed because I copied a small tidy-up of the code across while it ran. It passed twice by itself.
  - `s31` m9 passed twice by itself.
  - `s23` stops when the Settings menu closes before the click. It failed in two of three later runs of the repaired code and passed the third. It passed twice on the unrepaired code, but failed the same way at the older starting revision. I judge it to be timing, but have not proved it.
- My walk passed at 1280×900 and 390×844, now with a real Word download. I looked at the wrong-sum reply on the wide screen and the download on the phone.

## Still weak

- The sum check covers amounts that are added or taken away in one sentence. Tables, percentages and interest written out in words go unchecked by it.
- "Something has happened" is recognised by English words. In another language it works only where the message shares a word with the matter.
- Section numbers and names that NM has not opened now raise doubts, so the reader has more to look at. The added cost, and how well the real reader uses it, are **not yet tested**.
- Personal news such as "my uncle died" in a matter with work in hand is read as if it could matter.

## Status

Local: done. Browser: passed, except for the PDF step and the `s23` question above. Assigned matters A and B: not run, as the pack is not in the repository. Integrated, legal, target and repository: pending. I both found and repaired these, so an independent review is still due.
