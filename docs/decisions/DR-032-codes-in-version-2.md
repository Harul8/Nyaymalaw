# DR-032. Codes by email, and a new password for a forgotten one, move to version 2

| | |
|---|---|
| Status | The decision is the owner's, 16 December 2026. How the documents put it, under "How the documents put it", is Claude's, and the owner can overturn it |
| Changes | 01 Requirements (version 1.15): FR-70, FR-76, section 3 and the glossary. 02 Architecture (version 1.17): sections 2, 3, 10, 14 and 15, AD-15 and the glossary. 03 Design (version 1.6): [part 1](../03_design/part-01-web-page.md), sections 2, 3.2, 5, 11 and 14; [part 2](../03_design/part-02-front-door.md), sections 1, 2.2 (H51, H56), 3.4, 3.7, 4, 5, 7, 9 and 10; [part 11](../03_design/part-11-gateway.md) (H55); [the data](../03_design/data.md), sections 5.2, 7 and 8; [journeys](../03_design/journeys.md), UJ2, UJ10 and section 4; [the map of hand-overs](../03_design/handovers.md) (H51, H55, H56); [shared conventions](../03_design/shared.md), section 5. 04 Build plan (version 1.9): S25, S39 and section 6. It replaces the last sentence of DR-031's second decision, "Both stay in version 1, at S25", which was Claude's reading of "password reset later", written there by mistake as the owner's words. For version 1, it takes out the codes by email of [DR-015](DR-015-sign-in-codes-and-allowance.md), the second proof on a device NM does not know, and a new password for a forgotten one |
| Raised by | Claude, asking which version the owner meant by "password reset later" ([DR-031](DR-031-email-and-password-first.md)) |

## The owner's decision

**One-time codes by email come in version 2, not version 1.** Everything that rests on them goes with them:
- confirming an email address that Google or Microsoft has not confirmed;
- a code when a password is used on a device NM does not know, and the known devices that spare one;
- setting a new password for a forgotten one (FR-76);
- every mail NM sends to a user. In version 1 NM writes to no user. The owner's alerts still go by mail (S19).

What DR-015 settled otherwise stands in version 1: email and password beside Google and Microsoft (first, since
[DR-031](DR-031-email-and-password-first.md)), long passwords with no rule about kinds of character, limits on wrong tries, one
trial for each email address, and a daily number of new accounts.

## How the documents put it

- **FR-76 becomes a Won't for version 1,** planned for version 2. It now also holds confirming an address by a code, which leaves
  FR-70.
- **The design for codes is kept, marked as version 2's,** so that version 2 builds it as written. Their code, which came with S39,
  stays in NM, switched off (DR-031).
- **In version 1 a user may still change their password, and add or remove a way in, from the profile,** after typing the password
  again, or after signing in again through Google or Microsoft where the account has no password. This keeps "more than one way
  in" (part 2, section 3.7), which in version 1 is the only way back for someone who loses one. It stays with S25.
- **An address that Google or Microsoft has not confirmed,** which can happen with a Microsoft work account, is treated in version 1
  as an address given with a password: it is not confirmed.

## Consequences

- **In version 1 the password is the only proof.** One that is stolen, guessed, or reused from another website opens the account,
  and its privileged matters, from any device. Part 2, section 5, set the shortest password at 12 characters because a second check
  came on a new device. Where there is none, the standard asks for 15
  ([NIST](https://pages.nist.gov/800-63-4/sp800-63b/authenticators), read 15 December 2026). Whether to raise it is for the owner.
- **A forgotten password cannot be replaced in version 1,** by anyone, the owner included, because the owner cannot open anyone's
  account (part 2, section 3.7). Someone who forgets it, and has no other way in, loses the account and its matters. A second way
  in, through Google or Microsoft, is the only protection, and the profile says so.
- **Nothing in version 1 shows that an address belongs to the person who gives it.** Anyone can join with someone else's address.
  Its holder cannot then join with it, and cannot take it back until version 2. And because joining with an address that has an
  account fails where a new one succeeds, the page cannot keep from a stranger that an address is known to NM, as section 3.7
  wanted.
- **The trial is guarded by the daily number of new accounts.** One trial for each address remains, but any address will do. Part
  2, section 3.4, already said that a code proves only that an address works, not that the person is new, so little is lost. At
  most, the day's number of new accounts times the trial can be spent in a day.
- **After a restore, a password replaced since the backup is the old one again, and opens the account at once.** In the design, a
  code to the mailbox stood in between ([data.md](../03_design/data.md), section 8). Users are told up to when their work is
  there, and the page should also tell them to change a password they changed since.
- **A stranger's wrong tries can pause someone's sign-in** for 15 minutes. In the design, tries from a known device were counted
  apart; in version 1 there are none.
- **No mail reaches a user in version 1.** Nothing tells someone that their password was changed, or that someone tried to join
  with their address. Writing to users after a leak of personal data (part 1, section 5) still has no way.
- **Version 2 inherits accounts whose addresses were never confirmed.** What becomes of them is settled when codes are built.
