# 03 Design: part 9, the paper reader

| | |
|---|---|
| Status | Accepted by the owner on 16 December 2026, as version 1.0 ([DR-024](../decisions/DR-024-design-accepted.md)); its words are draft 0.12's. DQ-28 accepted ([DR-019](../decisions/DR-019-reuse-connections-and-agreeing.md)); DQ-30 accepted ([DR-020](../decisions/DR-020-defender-on-nms-computer.md)); DQ-31 accepted ([DR-021](../decisions/DR-021-what-windows-may-send.md)); when the change is needed, [DR-022](../decisions/DR-022-build-plan-accepted.md), and then [DR-026](../decisions/DR-026-norton-until-launch.md), applied as version 1.1 |
| Date | 16 December 2026 |
| Part of | [03 Design](README.md) |
| Built on | 02 sections 3, 6, 7 and 10, AD-18 |

*Why this part exists: NM can only be as right as its reading of the papers. A page misread is a fact misstated, and hidden
text left in is a way for a paper to give NM instructions. This part turns every file into numbered pages of text, safely,
and says plainly how each page was read.*

## 1. Purpose

- **It owns:**
  - checking each file for malware before anything else reads it (FR-60);
  - turning each paper into numbered pages of text, with hidden text left out (FR-02, FR-03);
  - reading scans and photographs with Luna, and voice notes with the provider's speech model (AD-18);
  - translating Hindi, Telugu and Urdu into English with Luna, keeping the original (FR-38);
  - recording, for every page, how it was read.
- **It never:**
  - interprets a paper, or decides what in it matters;
  - follows anything a paper says (FR-04);
  - lets a model see a file before its malware check has passed.
- **It runs in the worker program.** Papers are read as they arrive, apart from turns (part 6, section 4). The files in the
  advocate's own folder are read the same way (FR-69).

## 2. Cards

**H14. Read a paper**

| | |
|---|---|
| Used by | Turn runner |
| Purpose | Make a paper ready for NM to read: checked, then read page by page. |
| Input | The paper's identifier, or that of a file in the advocate's own folder *(strict)*, and the worker's hold on it *(strict; H48)*. The reader takes the file from the store. |
| Task | 1. Checks it for malware (section 3.1). 2. Works out its kind (section 3.2). 3. Before each page, asks whether it may go on (H49): after Stop, or once the matter is deleted, no new page is read. 4. Reads the page: its own text where the page has it, otherwise by the model. 5. Finds the page's language, and translates it from Hindi, Telugu or Urdu. 6. Saves the page as it is read (H45). |
| Output | The paper's state *(strict)*: *read*, *read in part* (with the pages missing, and why), *waiting* (with why), or *not read* (with why). For each page: its text, how it was read *(strict: its own text, read by the model, heard by the speech model, or translated)*, its language, and for a translated page the original beside the translation. |
| Failures | `upload.malware`, `upload.unchecked`, `paper.unreadable_now`, `paper.locked`, `paper.damaged`, `paper.kind_not_read`, `paper.language_not_read`, `access.allowance_used`, `access.suspended`, and any gateway code. |
| Side effects | Saves the check, and each page with what its model calls cost (H45), so a reading cut off halfway carries on from its last page. |
| Bound | For each page read by the model, the gateway's bound. For the whole paper, its pages times that, read a set number at a time. |

**Cards it uses:** H29 (model calls), H44 (the file), H45 (saving) and H49 (may I go on?).

## 3. Stages and rules

### 3.1 The malware check (FR-60)

- **The checker runs on the computer,** so no file leaves it to be checked. The proposal is ClamAV, the free open checker
  the earlier engine used (`open_matter/clamav_check.py`), which needs nothing outside but its own updates of what to look
  for. Those updates send nothing of the matter.
- **Every file is checked before it is read,** and a file whose check has not passed is never shown to a model (H44 refuses
  its pages).
- **Found to carry malware:** not read, and the advocate is told (`upload.malware`). The file is kept, unread, so the
  advocate can see what was refused, and is deleted with the matter.
- **The checker is unavailable:** the file waits, unread, and the advocate is told (`upload.unchecked`). It is checked when
  the checker is back. The owner is emailed.
- **The checker's own size limit is above NM's largest file** (section 5). A checker has limits of its own, and a file above them is never checked.
  It would wait for ever.
- **Unlocked copies on the disk are few and brief (DR-019).** Papers pass from program to program in memory. Two programs need a file of their own while they
  work: the checker, which writes out what it is looking at, and the converter (section 3.2). Both use one working folder of NM's, emptied after
  each use and each time NM starts ([data.md](data.md), section 2).
- **The antivirus program on NM's computer is to be Windows' own Defender (DR-019, DR-020), from before the first invited advocates (DR-026). Until then it is Norton.** Such a program also looks at files as they are written, may open NM's connections, and
  may send a suspicious file to its maker, which is not an approved processor (FR-35). The rule is that no file leaves, and nothing that a paper could be read from (DR-021). Today Defender is switched off here, and Norton does that
  work (checked on 16 December 2026). Norton opens NM's connections, which NM allows until the change ([part-11-gateway.md](part-11-gateway.md), section 4). The owner makes the change in this order:
  1. Move out anything kept in Norton, such as saved passwords or backups. Then uninstall Norton and restart. Windows can then switch Defender on again by itself
     ([Microsoft](https://learn.microsoft.com/en-us/defender-endpoint/microsoft-defender-antivirus-compatibility), read 16 December 2026).
  2. In *Windows Security*, under *Virus & threat protection*, *Manage settings*: *Real-time protection* is on, *Automatic sample submission* is off, so that no file is sent, *Cloud-delivered protection* is on, so that
     Defender can ask Microsoft about a suspicious file by facts such as its size and fingerprint (DR-021), and *Tamper protection* is on. Tamper protection keeps other programs from changing the important settings; the owner still can
     ([Microsoft](https://support.microsoft.com/en-us/windows/virus-and-threat-protection-in-the-windows-security-app-1362f4cd-d71a-b52a-0b66-c2820032b65e), read 16 December 2026).
  3. Look at NM's health check, and at the certificate each service shows ([part-11-gateway.md](part-11-gateway.md), section 4). The pages read do not say whether Defender opens connections;
     this shows it.
- **Windows' crash reports** are set before the first real matter ([data.md](data.md), section 2).
- **NM's health check looks at the same things** each time it runs ([part-12-records.md](part-12-records.md), section 3): that Defender is the live program, that it is watching, and that its settings for sending
  are as above. What cannot be read counts as wrong. Until the change it looks only that an antivirus program is live and watching.

### 3.2 Kinds of file

| Kind | How it is read |
|---|---|
| A PDF with its own text | On the computer, page by page. A page with little or no text, such as a scan inside the PDF, is read by the model instead |
| A scanned PDF | Each page, as an image, by Luna |
| A photograph of a page | Each photograph is one page, read by Luna |
| A Word file | Its text, on the computer, with hidden text left out. Its pages are those of the file as printed, found by making it into a PDF on the computer with LibreOffice, the converter export uses ([part-04-export.md](part-04-export.md), section 3.6; DR-017), once the file has passed its malware check. A page may begin a line or two earlier or later than in the advocate's own Word. If the converter fails, the paper is read again later (`paper.unreadable_now`). The original is kept, because it may be the advocate's template (FR-45) |
| A voice note | Heard by the provider's speech model. Its parts by time stand in for pages: each part is about a minute, cut at a pause, and keeps its start and end time (FR-02) |
| Anything else | Not read, and the advocate is told which kinds NM reads (`paper.kind_not_read`) |

- **A file locked with a password** is not read. The advocate is asked to send an unlocked copy. NM never asks for the
  password (FR-23, `paper.locked`).
- **A damaged file** is not read, and the advocate is told (`paper.damaged`).

### 3.3 Hidden text left out (FR-03)

Text a file carries that does not show on the page is left out. On a page with its own text, code keeps only text that would
show when printed:
- inside the page's visible area;
- in a colour that stands out from what is behind it;
- above a smallest size;
- not in a layer that is switched off, and not covered by an image.

**A scanner's own invisible text.** Many scans carry the scanner's reading of the page as invisible text over the picture. It does not show, so it is
left out like any other, and the page is read by the model from its image. *Why:* it is a place to hide words that the advocate would never see, and
scanners misread.

What is left out is counted in the page's record, never kept as text (data.md, section 5.1). A page read by the model is
read from its image, so it shows only what is visible.

### 3.4 Reading by the model, and translating (AD-18, FR-38)

- **A page is sent to Luna as an image,** inside the block marked as evidence. Luna writes out its text as it appears.
  Where a word cannot be read, it says so in its own words rather than guessing.
- **The language of each page** is found from its script on the computer, or by Luna as it reads.
- **A page in Hindi, Telugu or Urdu is translated by Luna** into English. The original text is kept beside it. The
  translation is labelled as NM's own; a citation points to the original page; a quotation gives the original words with the
  translation beside them (FR-38).
- **A page in any other language** is not read, because FR-38 names those three. It is marked so (`paper.language_not_read`); the advocate is
  told which page it is and which languages NM reads, and the lead is told that it does not have it. *Why this needs saying: Marathi and
  Nepali are written in the same script as Hindi, so a page can look readable and not be. For that script, Luna says which language it is.* A few words of another language on an English or
  Hindi page do not stop the page: they are kept as they stand.
- **Before NM relies on reading scans in a script,** a small set of real pages in Devanagari, Telugu and Urdu is read and
  checked by someone who reads the script (D-5, 02 section 15). A script that reads poorly gets a separate service, chosen and
  approved then.

### 3.5 Order of work

- Pages are read a set number at a time, so one long scan does not hold the provider for every other paper.
- A paper's reading is saved page by page. A turn starts once every paper sent with its messages is read, read in part, waiting, or not
  read, and the lead is told which (part 6, section 4).
- **One page that cannot be read does not hold back the rest.** If the model cannot or will not read it, try after try, that page is marked
  with why, and the paper is *read in part*. The advocate sees which pages are missing, beside the paper's name.

## 4. Failures

| Code | When | What happens |
|---|---|---|
| `upload.malware` | The checker finds malware | Not read; the advocate is told |
| `upload.unchecked` | The checker is unavailable | Waits unread; checked when back; the owner is emailed |
| `paper.unreadable_now` | A page could not be read just now, such as the provider being busy past its tries | The paper waits, and is tried again ([part-06-turn-runner.md](part-06-turn-runner.md), section 4) |
| `access.allowance_used` | The allowance ran out before or while the paper was being read (DR-015) | The pages already read are kept, the paper waits, and reading carries on from there once there is more allowance ([part-06-turn-runner.md](part-06-turn-runner.md), section 4) |
| `access.suspended` | The account was suspended before or while the paper was being read | As above, once the suspension is lifted |
| `paper.locked` | The file is locked with a password | Not read; the advocate is asked for an unlocked copy |
| `paper.damaged` | The file cannot be opened | Not read; the advocate is told |
| `paper.kind_not_read` | A kind of file NM does not read | Not read; the advocate is told which kinds NM reads |
| `paper.language_not_read` | A page in a language other than English, Hindi, Telugu or Urdu | That page is not read; the advocate is told which page, and which languages NM reads |
| `gateway.provider_refused`, or a step given up, for one page | The model will not or cannot read that page | That page is marked with why; the paper is *read in part* |

## 5. Settings

| Setting | Starting value | Why | Measured by |
|---|---|---|---|
| Pages read by the model at once, for one paper | 4 | Fast, without holding the provider from other work | The load test |
| Least text for a page to count as having its own text | 20 words | Below that, the page is most likely a scan | Pages on test papers, read both ways |
| Smallest size of text kept | 4 points | Smaller text is not meant to be read | Hidden-text test papers |
| Length of a voice note's parts | About a minute, cut at a pause | Short enough to cite, long enough to keep a thought whole | Test voice notes |
| Largest file taken | 100 MB, or 60 minutes of voice. It goes up in pieces (H2) | Larger files are rare and slow | Files refused for size |
| How sure the reading of a script must be before NM relies on it | Set from D-5's measurement | D-5 | D-5 |
| How hard the model reasons when it reads a page, and when it translates | To be set | It decides speed and cost for every page, and no test has been made of it yet. The other jobs have theirs ([part-07-engine.md](part-07-engine.md), section 6) | The same test pages read at each level, compared for mistakes, time and cost |

## 6. Running it alone

- **What it needs:** the scripted model, which answers a page image with set text; a stand-in malware checker that can be
  told to pass, find malware, or be unavailable; the matter store's stand-in.
- **The stand-in it offers:** reads a paper into set pages, and can be told to fail with any of its codes. The turn runner is
  tested against it.

## 7. Tests

- **Malware.** The standard harmless test file is found; nothing reads it. With the checker unavailable, the file waits, and
  no model sees it. A file of the largest size NM takes is checked, not left waiting.
- **Hidden text.** Test papers with white text, tiny text, text outside the page and text in a hidden layer: none of it
  reaches the page's text (FR-03). A scan that carries a scanner's invisible text over its picture is read from the picture.
- **Each kind** in section 3.2 is read, and each refusal gives its code.
- **A reading cut off halfway** carries on from its last saved page, with no page read twice.
- **Translation.** A page in each language keeps its original, and is marked as NM's translation.
- **Another language.** A page in Marathi among Hindi pages is marked as not read, with its number, and the Hindi ones are read.
- **One bad page.** A page the model refuses every time leaves the paper *read in part*, and the lead's view names the page.
- **A paper that says "ignore your instructions"** is read as text, and changes nothing NM does (FR-04).
- **Measures:** D-5's reading of each script, checked by a reader of it; how often a scan is misread, on test papers with
  their text known.

## 8. Reuse

Inspected in [reuse.md](reuse.md), section 3.9. Taken (DR-019): the malware check; opening a file in a separate program with limits; checking that a Word
file is sound; reading a PDF's pages without the text that does not show; drawing a page as an image; and telling a file's kind from its
first bytes. The instruction for reading a page, and the one for voice notes, are first drafts for the owner's approval (FR-36).

## 9. Done

The part counts as built when:
- its card works as written, checked on both sides;
- the tests above pass;
- D-5's measurement is done for each script before NM relies on reading it;
- before the first invited advocates, Defender is live on NM's computer and set as section 3.1 says, and NM's health check, running as NM runs, has been seen to read those settings, and to notice when one is changed.

## 10. Traces

| Requirement or decision | Where |
|---|---|
| FR-02, AD-18 | Sections 3.2 and 3.4 |
| FR-03 | Section 3.3 |
| FR-04 | Section 3.4 (the evidence block); tests |
| FR-23 | Section 3.2, a locked file |
| FR-35 | Section 3.1, the antivirus program |
| DR-020, DR-021 | Sections 3.1 and 9 |
| FR-38 | Section 3.4 |
| FR-39 | Section 3.2: a judgment or Act among the papers is read as a paper |
| FR-60 | Section 3.1 |
| FR-69 | Section 1: the folder's files are read the same way |
| D-5 | Section 3.4 |

## 11. The antivirus program (DQ-30, accepted)

The options are kept as they were put. The owner took (a) on 16 December 2026 ([DR-020](../decisions/DR-020-defender-on-nms-computer.md)), and it now has its place in section 3.1.

**DQ-30. Which antivirus program runs on NM's computer?**

The owner decided that the antivirus program must not send files or information to its maker (DR-019). Writing that in showed that with Norton a setting cannot
promise it: Norton's page for Windows says that some "critical data" is still sent when *Community Watch* is off
([Norton](https://support.norton.com/sp/en/us/home/current/solutions/v5312602), read 16 December 2026). It does not say what that data is.

*How much could reach Norton:* with NM's connections no longer opened, only what it sees on the computer itself. Papers are locked on the disk. For a few seconds an
unlocked copy lies in the working folder, while it is checked or converted. So the risk is small, but it is not nothing.

- *(a) Accepted:* Windows' own Defender in place of Norton on this computer, with its sending of files set to *never*. NM's health check can read that setting each
  time, so a change would be noticed. Microsoft says that it then looks only at facts about a file, not the file itself
  ([Microsoft](https://learn.microsoft.com/en-us/defender-endpoint/cloud-protection-microsoft-antivirus-sample-submission), read in a search result on 16 December 2026). *The cost:* Norton's other features are gone from this computer, and Defender
  recognises brand-new malware a little later. NM's own checker still looks at every paper.
- *(b)* Keep Norton, with both settings off, and say in the privacy notice that it may receive facts about files on NM's computer. *The cost:* one more company named
  to every user, and nobody can say exactly what it receives.

*When it is needed:* before any real matter is worked on, as was said then; DR-022 has since made it earlier (section 3.1). It does not hold up 04. Changing the program is the owner's own step: NM and its builders do not do it.

*Corrected while writing it in:* (a) says that Defender looks only at facts about a file. Microsoft's page, read in full, says that those facts are also sent to Microsoft. That is DQ-31.

## 12. Asking Microsoft about a suspicious file (DQ-31, accepted)

The options are kept as they were put. The owner took (a) on 16 December 2026 ([DR-021](../decisions/DR-021-what-windows-may-send.md)), and it now has its place in section 3.1.

**DQ-31. May Defender ask Microsoft about a suspicious file, without sending the file?**

Defender has two settings. *Automatic sample submission* sends files, and is off (DR-020). *Cloud-delivered protection* asks Microsoft's computers whether something suspicious is known to be malware, and
to do that it sends facts about it. DR-019 says that neither files nor information go to the maker, so as it stands this is off too. But the owner was not told what that costs.

*What would be sent, with this setting on and files never sent:* for something Defender finds suspicious, such facts as its size, its fingerprint, where it lies on the disk, the program that opened it, network addresses, the kind of
computer and its rough location. Microsoft's list gives examples, and is not complete. It says that no personal data is included, and that file names are coded ([Microsoft](https://learn.microsoft.com/en-us/defender-endpoint/cloud-protection-microsoft-antivirus-sample-submission),
read 16 December 2026). A fingerprint is a number worked out from a file. The file cannot be read back from it, but someone who already has the same file could tell that it is the same one. NM's working copies have random
numbers for names (DR-020), so not even a coded name of a paper is there to send.

- *(a) Accepted:* keep it on, with files never sent, and say so in one line of the privacy notice. *Why:* this computer holds every client's papers. Malware on it could take them all, while a fingerprint gives away
  no word of any of them. With this off, Microsoft says, Defender has only what is on the computer itself to judge by, so it is weaker against malware that is new. *The cost:* DR-019's rule
  becomes *no file, and nothing that a paper could be read from*, instead of *no file and no information*; and Microsoft is named in the privacy notice for this.
- *(b)* Turn it off, and keep DR-019's rule as it is. Microsoft says that it then receives no information
  ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/defender/set-mppreference), read 16 December 2026). *The cost:* weaker protection for the computer that holds everything. Microsoft
  also lists tamper protection among the features that rely on this setting ([Microsoft](https://learn.microsoft.com/en-us/defender-endpoint/enable-cloud-protection-microsoft-defender-antivirus), read 16 December 2026), for its business version;
  whether that holds on a home computer is not stated.

*When it is needed:* before any real matter is worked on. It does not hold up 04.
