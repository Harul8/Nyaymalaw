# DR-020. Windows' own Defender on NM's computer

| | |
|---|---|
| Status | Accepted by the owner, 16 December 2026 (DQ-30). The details under "Settled while writing it in" are Claude's, and the owner can overturn them. One new question came out of it: DQ-31. |
| Changes | 03 Design: [part-09-paper-reader.md](../03_design/part-09-paper-reader.md), sections 3.1, 9, 11 and 12; [part-12-records.md](../03_design/part-12-records.md), H36 and section 3; [data.md](../03_design/data.md), section 2; [reuse.md](../03_design/reuse.md), sections 7 and 8. 01 and 02 do not change: they name no antivirus program. |
| Raised by | Writing in [DR-019](DR-019-reuse-connections-and-agreeing.md), decision 5 |

## Context

DR-019 says that the antivirus program on NM's computer must not open NM's connections, and must not send files or information to its maker. Norton,
which does that work today, says that it goes on sending some "critical data" when told not to
([Norton](https://support.norton.com/sp/en/us/home/current/solutions/v5312602)). So with Norton no setting could keep the rule.

## The owner's decision

**Before any real matter is worked on, Windows' own Defender takes Norton's place on NM's computer, and is set never to send a file to
Microsoft.**

## What was not taken

| The other way | Why not |
|---|---|
| Keep Norton, with both its settings off, and name it in the privacy notice | One more company named to every user, and nobody could say exactly what it receives |

## Settled while writing it in

- **The change is the owner's own step,** made in Windows. NM and its builders do not change the computer's protection. The steps are in part 9, section 3.1.
- **NM checks the settings itself,** with its other health checks. A setting that cannot be read counts as wrong, and the owner is told. On 16 December 2026 they could not
  be read on this computer, because Defender is switched off while Norton runs. So that NM can read them is still to be seen, and it is one of the
  things that must be seen before the part counts as built.
- **An unlocked working copy is named with a random number,** never with the paper's own name. Then nothing about the file's name can tell anyone whose paper it is.
- **Whether Defender opens encrypted connections is not stated on the pages read.** One says that a feature called *network protection* inspects encrypted traffic
  ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/defender/set-mppreference)), without saying that it opens it. NM's own check of each certificate shows it (DR-019), and is made once Defender is live.

## Found while writing it in

**"Never" stops the files, not everything.** The owner was told that Defender's sending of files can be set to *never*. That is right, but it was not the whole of it. Microsoft's own
page, read in full for this record, says that facts about a suspicious file are still sent with that setting
([Microsoft](https://learn.microsoft.com/en-us/defender-endpoint/cloud-protection-microsoft-antivirus-sample-submission), read 16 December 2026): for example its size, its fingerprint (a number worked
out from its contents, from which the contents cannot be read back), where it lies on the disk, the program that opened it, network addresses, the kind of computer and its rough location. The page says that this includes no personal data, and that file names are sent in a
coded form. A second setting, *cloud-delivered protection*, stops that too: with it off, Defender sends Microsoft no information ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/defender/set-mppreference), read 16 December 2026).

DR-019 says *files or information*. **As it stands, then, both settings are off.** Turning the second one off makes Defender weaker, which the owner was not told when they chose. Whether to keep
it on is a new question, **DQ-31** (part 9, section 12). It must be answered before any real matter is worked on. It does not hold up 04.

## What it replaces

| Where | It said | It says |
|---|---|---|
| Part 9, section 3.1 | Whichever antivirus program is live is set not to send files or information | Defender is the program, with its settings named, and the steps to put it in place |
| Part 12, H36 | Which program is live, with its sending of files off *where that can be read* | Defender is live and set as part 9 says; what cannot be read counts as wrong |

## Consequences

- **Norton's other features are gone from this computer.** Anything kept in it, such as saved passwords or backups, is moved out first.
- **Defender gives up one of its faster ways of stopping brand-new malware,** which needs files to be sent (*Block at first sight*,
  [Microsoft](https://learn.microsoft.com/en-us/defender-endpoint/enable-cloud-protection-microsoft-defender-antivirus), read 16 December 2026). NM's own checker still looks at every paper before anything reads it.
- **If Norton, or another such program, is ever installed again,** Windows switches Defender off by itself. NM's check would notice within minutes.
