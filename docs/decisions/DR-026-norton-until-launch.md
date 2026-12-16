# DR-026. Norton stays until the public launch

| | |
|---|---|
| Status | Accepted by the owner, 16 December 2026. The details under "Settled while writing it in" are Claude's, and the owner can overturn them |
| Changes | 02 Architecture, sections 7 and 10 (version 1.15). 03 Design (version 1.2): [part 9](../03_design/part-09-paper-reader.md), sections 3.1 and 9, and [part 11](../03_design/part-11-gateway.md), sections 4, 5, 8 and 10 (both version 1.1); [part 12](../03_design/part-12-records.md), section 3 (version 1.2); [journeys.md](../03_design/journeys.md), F32. 04 Build plan, sections 4, 5, 7, 9 and 11 (version 1.4). It puts off [DR-020](DR-020-defender-on-nms-computer.md), and changes the date that [DR-022](DR-022-build-plan-accepted.md) set for it |
| Raised by | The owner, when S34 began |

## The question

Norton opens NM's encrypted connections on this computer, looks at what passes, and locks them again. NM refuses a connection that something has opened (DR-019), so its first real
call would have been refused. The plan was to put Windows' own Defender in Norton's place first (DR-020, DR-022).

## The owner's decision

**For now NM goes on working with Norton, and what Norton's own policy lets it send may be sent. This is looked at again at the public launch.**

## What this means

- **Norton can read what NM sends and receives,** in every matter, until then. That includes the owner's own real matters, which come in at S20.
- **What Norton sends on to its maker is Norton's own to say.** Its page for Windows says that some "critical data" is sent whatever the settings
  ([Norton](https://support.norton.com/sp/en/us/home/current/solutions/v5312602), read 16 December 2026), and does not say what that is. NM cannot see it, so NM's log of what left (H35)
  does not show it.
- **Norton joins the list of approved processors, for now** (02 section 10), as the tunnel's provider did (DR-003).

## Settled while writing it in

- **NM makes one exception, and not a general one.** It goes on refusing any certificate that its own public list does not vouch for. Beside that list it accepts one certificate more: the one Norton
  made for itself on this computer. Anything else that opens the connection is refused, as before.
- **The exception is a file in NM's data folder, not a line in NM's code.** Taking the file away brings the whole rule back, with nothing to rebuild. An installed copy of NM on another
  computer has no such file, so it begins with the whole rule.
- **"The public launch" is taken to mean before the first invited advocates (S33).** From then on the papers are other people's clients', and the three texts they accept name every service that receives
  something. The owner can move this.
- **The setting for what Windows sends (DR-021) goes back to its own date:** before the first real matter, at S20. DR-022 brought it forward only because it was to be made in the same visit as Norton's.
  Until then every matter is an invented one.

## What it replaces

| Where | It said | It says |
|---|---|---|
| DR-020 | Before any real matter, Defender takes Norton's place | Before the first invited advocates |
| DR-022 | The change is made before NM's first real call, at S34 | NM's first real call is made with Norton in place |
| 02 section 10; part 11, section 4 | Only a certificate the public list vouches for | That, or Norton's own on this computer, until the change |
| Part 9, section 9 | The part is finished at S20, with Defender's settings seen | The same, at S33 |

## Consequences

- **The owner has nothing to do to the computer before S34.**
- **The slow moments seen in S3 stay.** When several browsers asked for pages at once, they stalled for 10 to 30 seconds. Norton is suspected, and it was not proved. It is measured again once Norton is gone. The load test (S32)
  comes before S33, so the change is best made before that test.
- **The notices must be true on the day they are first shown.** If Norton were still here when others join, the privacy notice and the Trust page would have to name it.
