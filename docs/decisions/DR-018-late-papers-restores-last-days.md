# DR-018. A paper read late, deletions after a restore, and the last days on the board

| | |
|---|---|
| Status | Accepted by the owner, 15 December 2026 (DQ-21, DQ-22 and DQ-23). The details under "Settled while writing them in" are Claude's, and the owner can overturn them. |
| Changes | 01 Requirements, version 1.12 to 1.13: "How to read this document" names ten journeys. 02 Architecture, version 1.9 to 1.10: sections 2, 7, 8, 9, 10 and 15, AD-12 and AD-19. 03 Design: [journeys.md](../03_design/journeys.md); [data.md](../03_design/data.md), sections 5.1, 7, 8, 11 and 12; [part-01-web-page.md](../03_design/part-01-web-page.md); [part-02-front-door.md](../03_design/part-02-front-door.md), H41 and H61; [part-05-matter-store.md](../03_design/part-05-matter-store.md), H7, H26, H38 and H42; [part-06-turn-runner.md](../03_design/part-06-turn-runner.md), section 4; [part-07-engine.md](../03_design/part-07-engine.md), H15; [part-08-checks.md](../03_design/part-08-checks.md), section 3.1; [part-11-gateway.md](../03_design/part-11-gateway.md), H31; [shared.md](../03_design/shared.md), section 5; [handovers.md](../03_design/handovers.md). [DR-014](DR-014-archive-carry-overs.md), decision 3, is changed. |
| Raised by | 03 Design draft 0.31, when the ten journeys were followed through the twelve parts |

## Context

Following the journeys found 44 places where the parts did not fit. Most had one right answer. Three had two, and were the owner's to choose.

## The owner's decisions

1. **A paper read after NM has replied** (DQ-21). NM says in the conversation that the paper has now been read, and offers a button, *Take it
   in*. Nothing is spent until the advocate asks.
2. **What was deleted stays deleted when NM is restored from a backup** (DQ-22). Each time something is deleted, NM also sends the backup
   storage a short locked list of what was deleted in the last 30 days: numbers only, no names. Restoring applies the list before anyone
   can sign in.
3. **The board shows only the last days that still hold** (DQ-23). With each dispute it discusses, the lead names the worked-out last days
   that now hold for it. Earlier ones stay in the replies that gave them.

## What was not taken

| For | The other way | Why not |
|---|---|---|
| 1 | NM starts a new turn by itself | It spends the advocate's allowance on something they did not press for |
| 2 | Nothing more is sent, and after a restore users are asked to delete again | NM told them that the matter was gone (FR-51). It should not ask them to make that true twice |
| 3 | Every last day worked out, as DR-014 said | A last day worked out from a date that was later corrected would stand beside the right one, and someone could act on it |

## Settled while writing them in

**For 1:**
- *Take it in* writes a message that names the paper, as *Answer* and *Agree* do. It needs no card of its own.
- Any other message does the same work, because the lead sees every paper of the matter. The offer then goes.

**For 2:**
- The list also names items the advocate removed from their own folder, and accounts that were closed. They would come back in the same way.
- It goes out within minutes of each deletion, and again with each daily backup, even when it is empty. So a list that is not there is never
  read as "nothing was deleted".
- Restoring puts the list back into the store as well as acting on it. Otherwise the next list would be short, and an older backup could still
  bring a matter back.
- The owner runs the restore steps before NM starts. A list that is missing, or older than the backup, stops them, and the owner decides.
- **What it cannot cover:** something deleted in the last minutes before the computer was lost, or while the storage could not be reached. The
  notice every user sees after a restore asks them to check that.

**For 3:**
- For each dispute it discusses, the lead must say which last days hold, or that none does. It cannot leave the question out.
- Some last days belong to the whole matter and not to one dispute, such as the one for filing a written statement. The lead names those too, with
  every reply.
- Code checks that each is a date it worked out itself in this matter. It cannot check that the lead chose rightly. The board therefore shows,
  with each, what it is for and its working.

## What it replaces

| Where | It said | It says |
|---|---|---|
| 01, "How to read this document" | traces to a user journey (UJ1 to UJ9, section 4) | traces to a user journey (UJ1 to UJ10, section 4) |
| 02 section 15 | each journey (UJ1 to UJ9) is traced through the parts | each journey (UJ1 to UJ10) is traced through the parts |
| 02 section 10, what the backup storage receives | Locked daily backups only, never their key | Locked daily backups, and the locked list of recent deletions; never their key |
| DR-014, decision 3 | each last day code worked out (H50), with its working, nearest first | each last day that still holds, with its working, nearest first |

UJ10 was added by [DR-012](DR-012-joining-plans-and-payment.md), and the two sentences were not changed then.

## Consequences

- **The backup storage receives one more thing.** The list is locked as a backup is, so the storage's provider can see only that it changed, and
  when. The owner approves that provider before launch, knowing that it will receive both (AD-19).
- **The restore drill checks one more thing:** a matter deleted after the backup was made does not come back (02 section 15).
- **A wrong last day leaves the board** as soon as a reply says which one holds. The wrong one is still in the conversation, because a reply is never
  changed (FR-31).
- **An advocate who never presses *Take it in* has advice given without that paper.** The reply said so, and the list of matters goes on showing it.
