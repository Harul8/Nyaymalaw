# DR-021. What Windows itself may send to Microsoft

| | |
|---|---|
| Status | Accepted by the owner, 16 December 2026 (DQ-31). The details under "Settled while writing it in" are Claude's, and the owner can overturn them. |
| Changes | 02 Architecture, version 1.11 to 1.12: section 10. 03 Design: [part-09-paper-reader.md](../03_design/part-09-paper-reader.md), sections 3.1 and 12; [part-01-web-page.md](../03_design/part-01-web-page.md), section 5, and the boards Legal and Trust; [data.md](../03_design/data.md), section 2; [part-11-gateway.md](../03_design/part-11-gateway.md), section 4; [part-12-records.md](../03_design/part-12-records.md), H36 and section 3. [DR-019](DR-019-reuse-connections-and-agreeing.md), decision 5, is changed. |
| Raised by | Writing in [DR-020](DR-020-defender-on-nms-computer.md) |

## Context

DR-019 said that the antivirus program sends its maker neither files nor information. DR-020 chose Windows' own Defender. With files never sent, Defender can still ask Microsoft about a suspicious
file by sending facts about it. Turning that off as well keeps the rule to the letter, and leaves Defender weaker on the computer that holds every paper.

## The owner's decision

**Defender may ask Microsoft about a suspicious file, and never sends the file.** The rule of DR-019 becomes: *no file leaves, and nothing that a paper could be read from.* The privacy notice says so.

## What was not taken

| The other way | Why not |
|---|---|
| Nothing at all goes | Defender would judge only by what is on the computer, and be weaker against new malware. Malware on this computer could take every client's papers; a fingerprint gives away no word of any |

## Settled while writing it in

- **Microsoft does not join the list of approved processors** for this. That list is for matter material (FR-35), and facts such as a size and a fingerprint are not that: nothing of a paper can be
  read from them. What they are is taken from [Microsoft's own page](https://learn.microsoft.com/en-us/defender-endpoint/cloud-protection-microsoft-antivirus-sample-submission), read 16 December 2026. Its list gives examples, and is
  not complete.
- **The Trust page names Microsoft too.** It lists every service that receives something, and says that there are no others.

## Found while writing it in

**Windows' crash reports could have carried a paper's words.** When a program crashes, Windows can send Microsoft a report. With *optional* diagnostic data on, Microsoft says that the report can include what was in the
computer's memory, which may hold parts of a file that was in use ([Microsoft](https://support.microsoft.com/en-us/windows/diagnostics-feedback-and-privacy-in-windows-28808a2b-a31b-dd73-dcd3-4559a5199319), read 16 December 2026). NM holds papers
unlocked in memory while it works on them. On this computer the optional data was on (read from its settings on 16 December 2026, and not changed). Microsoft is not approved to receive matter material, so FR-35 already forbids this.
Whether any such report was ever sent from the earlier engine was **not assessed**.

Two things now stop it ([data.md](../03_design/data.md), section 2):
- before any real matter is worked on, the owner sets Windows to send only *required* diagnostic data. With that, Microsoft says, the contents of a crash are not collected;
- NM's installation asks Windows to leave NM's own programs out of its crash reports ([Microsoft](https://learn.microsoft.com/en-us/windows/win32/api/werapi/nf-werapi-weraddexcludedapplication), read 16 December 2026). That page does not say that nothing is
  then written or sent, so a test looks.

## What it replaces

| Where | It said | It says |
|---|---|---|
| DR-019, decision 5 | ...and not to send files or information to its maker | ...and to send its maker no file, and nothing that a paper could be read from |
| 02 section 10 | the same words as DR-019 | the same change, and Windows' crash reports are covered by it |
| DR-020, "Found while writing it in" | As it stands, both settings are off | Files are never sent; asking Microsoft (*cloud-delivered protection*) stays on |

## Consequences

- **Every user is told,** in one line of the privacy notice and one row of the Trust page.
- **The owner has one more setting to change** before any real matter. NM's health check looks at it, with Defender's.
- **When one of NM's programs crashes, the owner learns of it from NM's own records,** which hold no matter content, and not from Windows.
