# DR-002. The owner's answers to the architecture questions AQ-1 to AQ-9

| | |
|---|---|
| Status | Accepted by the owner, 15 December 2026. The owner left AQ-8 and AQ-9 to Claude ("think about this and decide"; "think and do what is best"). Claude's choices are recorded below with the reasons, and the owner can overturn either. |
| Changes | 01 Requirements, version 1.1 to 1.2: FR-64 and FR-65 added; FR-34 and section 3 changed. 02 Architecture, draft 0.3. |
| Raised by | 02 Architecture, draft 0.2, section 13 |

## The answers

| # | Question | Answer | Where it goes |
|---|---|---|---|
| AQ-1 | Must conversations saved by the archived engine open in the new NM? | They stay in the archive. | 01 section 3 |
| AQ-2 | Where does NM run for version 1? | On the owner's computer, reached through a tunnel, as the pilot did. | 02 section 9, AD-19 |
| AQ-3 | How do users sign in? | First answer: by a link sent by email, or by Google sign-in. FR-23 says NM never sends a link, so the owner was asked how the two fit, and chose sign-in with a Google (Gmail) or Microsoft (Outlook) account instead. | 01 FR-34; 02 AD-15 |
| AQ-4 | Gaps in 01 | Yes to all, with daily backups, as already recorded in DR-001. | DR-001 |
| AQ-5 | Should the lead write its analysis once, or twice with the reviewer checking that they agree? | Write once. | 02 AD-16 |
| AQ-6 | Which models? | Luna for everything. Terra for review, sparingly: only when needed, not every reply. | 02 AD-17. Which replies are reviewed at all is still open: AQ-11 |
| AQ-7 | How many users? | Scalable, with no hard limit on users at once; 50 is enough to begin with. | 01 FR-65; 02 AD-20 |
| AQ-8 | Is feedback the only way the owner sees matter content? | Left to Claude: yes, the only way. | 01 FR-64 |
| AQ-9 | Who reads scans and voice notes, and translates? | Left to Claude: the approved model provider, measured early script by script. | 02 AD-18 |
| — | Where do the daily backups go, since NM runs on the owner's computer? | Cloud storage, each backup locked before it leaves the computer. | 02 AD-19 |
| — | Which mail service? | A Gmail account, as the pilot used. Signing in now needs no mail, so this applies only if NM ever needs to send mail. | 02 section 2 |

## Decision

Added to 01:

| ID | Requirement | Priority | Journeys |
|---|---|---|---|
| FR-64 | The owner sees the content of a matter only when the advocate sends it as feedback (FR-54). NM gives the owner no other way to open a matter. | Must | All |
| FR-65 | NM serves at least 50 users from the start, and sets no fixed limit on how many can use it. When more turns are asked for than NM can work at once, a turn waits, and the advocate sees that it is waiting. | Must | All |

## What it replaces

| | Was (version 1.1) | Is (version 1.2) |
|---|---|---|
| FR-34 | Users sign in, and each sees only their own matters. | Users sign in with their Google or Microsoft account, and each sees only their own matters. NM keeps no passwords. |
| Section 3, out of scope | — | Added: conversations saved by the earlier, archived engine. They stay with the archive, and NM does not open them. |

## Why Claude chose as it did

**AQ-8: feedback is the only way.**
- Confidentiality ranks second of the nine qualities (Q-2), above being dependable or diagnosable.
- Every failure can be explained without matter content (FR-37). A way for the owner to open matters is therefore not needed to
  run NM.
- When an advocate wants the owner to look at something, they send it as feedback, and they choose exactly what is sent.
- One way in is easy to test and easy to explain to users. A "support access" switch could be added later if real need shows,
  through a decision record.

**AQ-9: the approved model provider reads and translates.**
- It is already an approved processor, so no new company receives matter material (FR-35). Every call goes through the one
  gateway, where it is logged and metered.
- Luna reads scanned and photographed pages as images and translates. The provider's own speech model hears voice notes, because
  Luna does not take sound. The earlier engine used the same provider for both.
- Text PDFs are read on NM's own computer, with no model at all.
- D-5 says reading Devanagari, Telugu and Urdu scans must be measured early, script by script. This is done on a small set of
  real pages, checked by someone who reads the script. Where one script reads poorly, a separate reading service is chosen for
  that script then, and approved as a processor.

## Consequences

- **Signing in.**
  - A person with neither a Google nor a Microsoft account cannot use NM.
  - NM stores no passwords and needs no mail service to sign people in.
  - The owner registers NM once with Google and with Microsoft.
  - FR-23 stands unchanged: NM never sends a link.
- **The pilot's conversations.** Advocates who used the pilot will not find their earlier conversations in the new NM. The
  conversations themselves are kept, unchanged, with the archive.
- **Running on the owner's computer.**
  - NM can be reached only while the computer is on and awake.
  - The tunnel carries every page between the advocate and NM, and the tunnel's provider can see what passes through it. That
    makes it a processor under FR-35, which the owner must approve or avoid: AQ-10 in 02.
  - The backup storage service holds only locked copies, but it is listed as a processor too.
- **FR-64 is kept by NM's software.** While NM runs on the owner's computer, the owner holds the store and the key that unlocks
  it. The protection against the operator is therefore NM's design and the owner's word, not a lock the owner cannot open.
- **FR-65.** On one computer, how many turns run at once is limited by the computer and by the model provider's limits. NM
  grows first by raising that number, then by a larger machine, then by more workers (02 AD-20).
