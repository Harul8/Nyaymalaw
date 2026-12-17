# DR-037. Requirements version 2.1: a call whose answer was lost, and a fault in NM found after work was given

| | |
|---|---|
| Status | **Accepted** by the owner on 17 December 2026, and applied in [01 Requirements](../01_requirements.md), version 2.1. Drafted by Claude on 16 December 2026, and revised on 17 December after two further rounds of outside review |
| Changes | [01 Requirements](../01_requirements.md), version 2.0 to 2.1, together with [DR-038](DR-038-postgresql.md)'s change to FR-51. FR-32, FR-33 and Q-5 are reworded; FR-111, UJ20 and one test of reliability are added. 01 then holds 111 requirements, 92 of them Musts, and 20 journeys. 02 section 15 follows in its next version |
| Raised by | Claude, on checking an outside review of version 2.0 against the documents on 16 December 2026 ([Guidelines](../guidelines.md), section 12). A second review of this draft, on 17 December, added an answer lost after it arrived, the sorting of the work a fault may have affected, faults whose harm cannot wait, and files downloaded again. A third round found that the allowance is taken apart from the saved answer, and asked that a corrected version be given even when the allowance is used up |

## Context

**A call whose answer was lost.** An answer can be lost in two ways. The connection can break after NM sends a call: the
provider may have done the work and charged for it, but NM never receives the answer. Or the answer can arrive, and NM stop
before saving it. Either way the only way on is to make the call again, and the engine's crash test already expects exactly
one such repeat (`tests/engine/test_lead.py`, line 269: "No care can save that one"). Read strictly, three places forbid it:
- FR-32: work resumes "without redoing work already paid for";
- Q-5's target: "No repeated calls";
- 02 section 15: "A resume never repeats a model call".

A requirement that cannot be met is either failed for ever, or quietly weakened in a test. For a try whose answer never came,
the design already does the right thing: part 11 records it as *cost not known*, counts it apart, and never takes it off the
advocate's balance ("An answer that never came"). For an answer that arrived and was lost before it was saved, it does not
yet. The step's cost is saved with its answer, in one transaction (`nm/matter_store/conversation.py`, line 101), but the
balance is charged apart from it, by the gateway, as each call ends, and once for each call rather than for each piece of
work (part 11, "The balance"). A crash between the two would charge the advocate again for the call made in its place. The
balance is not built yet, so the design can be put right before it is.

**A fault in NM found after work was given.** 01 covers a mistake NM finds in its own work within a matter (FR-82, FR-104),
and a change of fact traced through the work that depended on it (FR-106). It does not cover a fault in NM itself found
later: a model instruction that misleads, a check that lets something through, a way of reading papers that misreads one
kind of page, a wrong passage in the library, or a fault in a model version. Such a fault can sit in many matters at once.
Section 6 turns every critical or material failure into a test case, which stops it happening again, but does nothing for
advice already given.

Each reply records what produced it (FR-33), so the affected work can be found. The design also stamps everything it saves
with the version of NM's own code ([shared.md](../03_design/shared.md), section 4), but 01 does not ask for that, and
without it a fault in NM's code could not be traced.

Three things make it harder than it first looks:
- **The records show which work a fault could have touched, not which work it changed.** One instruction may have been used
  in thousands of replies and have mattered in a few. Telling which needs someone, or a model, to look again.
- **Some harm cannot wait.** A wrong time limit may run out before the advocate next opens NM, and in version 1 NM writes to
  no user (DR-032).
- **A file downloaded earlier can be fetched again.** Today the download gives back a file made before without looking at
  what has happened since ([part 4](../03_design/part-04-export.md), H9), although FR-106 already says that superseded work
  is never presented as current.

## Decision

| Where in 01 | Version 2.0 | Version 2.1 |
|---|---|---|
| FR-32 | Interrupted work resumes from where it stopped, without redoing work already paid for. | Interrupted work resumes from the last result NM saved, and a saved result is used again wherever it still holds, not redone. A call whose result was lost before NM could save it, because its answer never arrived or because NM stopped before saving it, may be made again. The advocate is never charged twice for the same work. |
| FR-33 | Each reply records which models, at which versions, which model instructions and which version of the library produced it. | Each reply records which models, at which versions, which model instructions, which version of the library and which release of NM's own code produced it. |
| Q-5, requirement | No work lost; no paid work redone; saved conversations unchanged. If the machine itself is lost, FR-62 sets how much may be lost (DR-001). | No work lost; saved work not redone while it still holds, and nothing charged to the advocate twice for the same work; saved conversations unchanged. If the machine itself is lost, FR-62 sets how much may be lost (DR-001). |
| Q-5, measure | Tests that force a crash at each save point | Tests that force a crash at each save point, and the loss of the answer to each model call, both before it arrives and after, with the advocate's balance checked after each |
| Q-5, target | No repeated calls; no lost turns | No lost turns; no saved work redone while it still holds; nothing charged twice for the same work |
| FR-111, new: a Must, in section 5.H after FR-106, for UJ20 | — | When the owner confirms a fault in NM itself that was found after work was given, such as a misleading model instruction, a check that let something through, a misreading by one way of reading papers, a wrong passage in the library or a fault in a model version, what was faulty is withdrawn first, so that no new work rests on it (FR-36). A fault that could not change what an advocate would do is put right and recorded, without notices. For any other, NM finds the replies and drafts the fault may have affected (FR-33), and sorts them: *affected*, where the owner, or a check the owner approved, has confirmed it; *possibly affected*, where the faulty thing was used but whether it changed the work is not known; and work it could not have touched, which is not flagged. NM tells each advocate concerned, the next time they open NM and in each affected matter, what may be wrong and how sure that is, which work and which downloaded copies it affects, and what to check, beginning with the work where the fault could cause most harm, such as a time limit or a step the client could not easily undo. Until they have seen the notice, NM shows it before giving out that work again, on the page or as a file. It marks the work as to be checked, as under FR-106, and on request gives a corrected version, saying what changed, without charge to the advocate's allowance, even when that allowance is used up. Where the harm could come before the advocate next opens NM, NM gives the owner the accounts concerned, so that the owner can reach those advocates directly, with a message that names no matter. Saved conversations are not altered (FR-31). The owner sees how many matters each fault affected and whether each notice has been seen, and nothing of any matter's content (FR-64). |
| UJ20, new | — | **A fault found later.** The owner learns that one approved version of NM's instructions led it to count a time limit from the wrong event in one kind of order, confirms the fault, and withdraws that version. NM finds the replies and drafts that version gave on such orders, all of them possibly affected. Because a time limit could run out first, NM gives the owner the accounts concerned, and the owner writes to those advocates, naming no matter. Each sees a notice when they next open NM, and in the matter: what may be wrong, which work and which downloaded copies it affects, and what to check first. A copy fetched again shows the notice before it is given. On request NM gives a corrected version and says what changed. The owner sees how many matters were affected and which notices have been seen, and nothing of their content. |
| Section 6, a new test of reliability | — | *Test:* release a version with a fault planted in one instruction, used for part of the test matters, then confirm the fault as one whose harm could come before the advocate returns. *What must happen:* no new work uses that version. NM finds every reply and draft the fault may have affected, and flags no work it could not have touched; in the test it is known which work the fault changed, so the sorting can be scored. It tells each advocate what to check, the most harmful first, names each downloaded copy affected, shows the notice before that work is given out again, gives the owner the accounts concerned, and shows the owner no matter content (FR-111, FR-64). |

## What was not taken

| The other way | Why not |
|---|---|
| Keeping "no repeated calls" and trying to meet it | Only the provider knows whether a lost call was done, and NM cannot ask it; and an answer that arrived just before NM stopped is gone with it. The choice is between making the call again and never finishing the turn |
| NM writing to each advocate about a fault | NM writes to no user in version 1 (DR-032). The notice waits for them in NM, as the notice after a restore does ([data.md](../03_design/data.md), section 8). Where the harm cannot wait, the owner writes to them directly, from the accounts NM gives. When NM can write to users, in version 2, this is looked at again |
| NM declaring a fault by itself | A notice to many advocates is a serious step, and a suspected fault may prove not to be one. NM finds and tells; the owner decides that there is something to tell |
| A model checking every possibly affected reply again, as a rule | Each would be a paid run, for work the advocate may no longer need. For one fault, the owner may approve such a check, to move work from possibly affected to affected or untouched. Otherwise the notice says what to check, and the advocate asks for a corrected version where they want one |
| A notice for every fault, however small | A fault that could not change what an advocate would do, such as a heading set in the wrong style, is put right and recorded. Notices that do not matter teach advocates to pass over those that do |

## Choices and consequences

- **For a lost answer, the design changes in one place: the balance.** The advocate's allowance is taken once for each
  piece of work, by its step's stable name ([shared.md](../03_design/shared.md), section 2), however many times its call is
  made, so a call made again finds it already taken. The provider may charge NM for every try, and the monthly comparison
  with the provider's bill shows what that costs. 02's test becomes: "A resume never repeats a model call whose answer was
  saved. A call whose answer was lost, before it arrived or before it was saved, is made again, and the advocate is charged
  for the work once."
- **The owner sees no matter content.** The owner describes the fault in general words and says how serious it is. They see
  counts, whether each notice was seen and, where the harm cannot wait, the accounts to reach; never which matter (FR-64).
- **Every way out checks for a notice.** A file made before is given again only once its notice has been seen: the download
  (part 4, H9) asks, at every fetch, whether the work is marked. This belongs with the one check before release that covers
  every way out, which the next design pass settles. FR-106 already needs it for superseded work.
- **Deleted matters are not searched.** A deleted matter is gone (FR-51). An archived one is searched (FR-59).
- **A corrected version is not charged to the advocate,** because the fault is NM's. This is a business choice for the owner,
  and can be struck from FR-111 without changing the rest.
- **What the design gains:** a page in the owner's console to record a fault, say how serious it is, and follow its notices;
  withdrawing what was faulty, as FR-36 already allows for models and instructions; finding the affected work by the versions
  each reply records; the notice; the check at every way out; a correction under FR-111 let through the balance check, at
  NM's cost, even when nothing is left; and marking work as FR-106 already does.
- **Paid runs.** None to make the change. The test of reliability above runs with the others, on the owner's word. A check the
  owner approves for one fault is a paid run of its own.

## For the next design pass

- 02 section 15 restated as above, and the crash tests also lose the answer to each model call, before it arrives and after.
- FR-111 and UJ20 given their owning parts in 02 section 14, and UJ20 traced through the parts on paper.
- The download checks, at every fetch, whether the work is marked under FR-106 or FR-111.
- Part 11, the balance: charged once for each step, by its stable name, however many times its call is made; and a correction
  under FR-111 let through at NM's cost.
