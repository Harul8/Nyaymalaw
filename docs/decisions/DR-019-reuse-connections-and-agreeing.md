# DR-019. Reusing the archive, connections nobody opens, and what a user agrees to

| | |
|---|---|
| Status | Accepted by the owner, 16 December 2026 (DQ-24 to DQ-29, and the ten boards drawn last). The details under "Settled while writing them in" are Claude's, and the owner can overturn them. One new question came out of them: DQ-30. |
| Changes | 01 Requirements, version 1.13 to 1.14: FR-70, FR-71 and Appendix A. 02 Architecture, version 1.10 to 1.11: sections 2, 7, 8, 9, 10 and 12, AD-14 and AD-15. 03 Design: [reuse.md](../03_design/reuse.md); [part-01-web-page.md](../03_design/part-01-web-page.md); [part-02-front-door.md](../03_design/part-02-front-door.md), H2, H37, H51 and H53; [part-05-matter-store.md](../03_design/part-05-matter-store.md), H42; [part-06-turn-runner.md](../03_design/part-06-turn-runner.md), H6 and section 4; [part-07-engine.md](../03_design/part-07-engine.md), H17; [part-09-paper-reader.md](../03_design/part-09-paper-reader.md); [part-10-authority-sources.md](../03_design/part-10-authority-sources.md); [part-11-gateway.md](../03_design/part-11-gateway.md); [part-12-records.md](../03_design/part-12-records.md); [data.md](../03_design/data.md), sections 2, 4 and 5.2; [shared.md](../03_design/shared.md), section 5; [journeys.md](../03_design/journeys.md), sections 2 and 4. |
| Raised by | 03 Design drafts 0.33 and 0.34: the archive inspected for reuse, and the last screens |

## Context

AD-14 lets a piece of the archive be used only after it has been inspected and the owner agrees. The inspection is done
([reuse.md](../03_design/reuse.md)), and it raised five questions. Drawing the registration page and the legal page raised a sixth.

## The owner's decisions

1. **What may be taken from the archive** (DQ-24). Every piece marked *take* in reuse.md, section 3, with the changes named beside it. A piece
   marked *guide* is read, not copied.
2. **Search by meaning, on NM's own computer** (DQ-25). One model, `bge-large-en-v1.5`, with the free software it needs. Nothing leaves the
   computer. The second model that put results in order is not used.
3. **The case index is part of the library** (DQ-26), read-only. Its dates, judges and citations are given as the library's own. Its records of
   later treatment are only pointers: the later passage is read before the reply says anything.
4. **Acts' names** (DQ-27). The checked list of short names is taken, corrected in two places. An Act is always shown under the title it is held
   by. Where one Act is held under both States' names, NM says so.
5. **Nobody opens NM's connections on the way** (DQ-28). Before any real matter is worked on, the owner sets the antivirus program on NM's
   computer not to open NM's encrypted connections, and not to send files or information to its maker. NM sends only when the
   certificate it is shown is the service's own.
6. **Three things to agree to, and asked again when they change** (DQ-29). At registration the notice on sharing with the AI model provider has
   a box of its own, beside the terms of use and the privacy notice. When any of the three changes, the user sees what changed and
   accepts it before NM takes anything more from them. Their matters stay open to them meanwhile.

**The ten boards drawn last are accepted** with these, and so are the two changes to boards accepted earlier: the marks on the strip of recent
work, and the corrected example on the board of pauses and failures.

**Agreeing to take a piece is not a go-ahead to build.** Building waits for 04 and the owner's word.

## What was not taken

| For | The other way | Why not |
|---|---|---|
| 1 | Build everything new | Slower, and the mistakes the old code had already corrected could be made again |
| 2 | Search by words only | A search for *notice by email* would miss a judgment that says *electronic communication* |
| 3 | Do without the index | NM could give only a judgment's year, and would know nothing of later treatment |
| 4 | Show every *Andhra Pradesh* Act as a *Telangana* Act | Wrong for a matter in Andhra Pradesh |
| 5 | Approve the antivirus program's maker as a processor | One more company able to read privileged papers, for no gain to the advocate |
| 6 | Two boxes, and going on using NM counts as a yes | Silence would be taken for a yes, on the point where a plain yes matters most |

## Settled while writing them in

**For 2:** if the model or its index cannot be opened, the search says so (`library.unavailable`). It never goes on quietly by words alone, because
the results would look complete and not be.

**For 3:**
- When NM starts, it checks that the index names the same judgments as the store. If it is missing or does not match, NM works without
  it, says in the reply that full dates and later treatment could not be looked up, and the owner is emailed (`library.index_unusable`).
- A judgment is never handed to an agent without its pointers. The later passage comes with it, under its own label, so no agent can say that it did
  not know.
- The job that builds the library makes the index again whenever the judgments change. NM never writes to it.

**For 4:** the list is kept with NM's installed code. A test sets it against the store, so that it cannot go out of date unseen again.

**For 5:**
- The rule covers every service NM calls: the AI model provider, mail, signing in, backups and web search.
- NM trusts only the public list of certificate authorities kept with its own code, not the computer's own list, to which an antivirus program adds
  itself.
- **An alert must reach the owner even then.** Measured on 16 December 2026, Norton opens both the connection to the AI model provider and the one to
  the mail service. With this rule NM would refuse both, so the email that should warn the owner could not go. The outside check now helps:
  when an alert has waited an hour unsent, NM tells that check that it is not working, and the check emails the owner from
  outside (H37).
- **Unlocked copies on the disk are few and brief.** An antivirus program looks at files as they are written, and may send one on. NM passes papers from
  program to program in memory. Two programs need a file of their own while they work: the malware checker and the converter. Both work in one folder of
  NM's, which is emptied after each use and each time NM starts.

**For 6:**
- What waits for the yes: sending a message, Continue, dictating, and adding a file to the advocate's own folder. Each of them sends something
  to the AI model provider.
- What does not wait: reading, downloading, deleting, and closing the account.
- A turn already under way, or in line, goes on. It was asked for under words the user had accepted. But an update that sends matter material to a
  service the accepted words do not name is installed only once no turn is under way or in line.
- The three texts are kept with NM's installed code, each version with its date and one or two sentences on what changed. The owner
  approves them before they are installed. Every earlier version can still be read from the public page.
- A correction that changes no meaning, such as a spelling, is not a new version. The owner says which it is.

## Found while writing it in

**Norton says that it goes on sending some things.** Its page for Windows says that some "critical data" is still sent when its Community Watch is
switched off ([Norton](https://support.norton.com/sp/en/us/home/current/solutions/v5312602), read 16 December 2026). So with Norton, half of decision 5 cannot be promised
by a setting. What to do is a new question, **DQ-30** ([part-09-paper-reader.md](../03_design/part-09-paper-reader.md), section 11). It must be answered before any real matter is
worked on. It does not hold up 04.

**A correction.** Draft 0.33 gave two Norton pages as its sources, and neither supported what was said beside it: one is about the Mac, and the other now
shows a different article. They are replaced in reuse.md, section 8, by Norton's pages for Windows. The measurement on this computer stands, and was made again
on 16 December 2026.

## What it replaces

| Where | It said | It says |
|---|---|---|
| 01 FR-70 | ...their acceptance of the terms of use and the privacy notice | ...their acceptance, each on its own, of the terms of use, the privacy notice and the notice on sharing matter material with the AI model provider. When any of the three changes, NM shows what changed, and the user accepts it before NM takes anything more from them or continues paused work; everything of theirs stays open to them meanwhile |
| 01 FR-71 | ...the privacy notice and the terms of use | ...the privacy notice, the notice on sharing with the AI model provider, and the terms of use |
| 02 section 9 | the search models | the small model that searches by meaning, the records of how the indexes were made, and the case index |
| 02 AD-15 | their acceptance of the terms of use and the privacy notice | their acceptance of the terms of use, the privacy notice and the notice on sharing |

## Consequences

- **The library is more than one folder.** The model, the two records and the case index sit in `.nm/`, which Git does not keep. NM's copy of the
  library, its version and the copy kept off the computer must include them. Nothing named here may be deleted from `.nm/`.
- **NM needs about 8 GB of the computer's 24 GB of memory** to search (reuse.md, section 5).
- **If anything opens the connections again,** for example after an update of the antivirus program, NM stops sending, and work waits. That is the choice made
  here: a pause, not a leak.
- **One more box for everyone,** and one press when the words change.
- **Whether the three boxes meet the law** is for the lawyer, before launch (part 1, section 5).
