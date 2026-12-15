# DR-015. Email and password, one-time codes by email, and the allowance checked before every model call

| | |
|---|---|
| Status | Accepted by the owner, 15 December 2026 (DQ-11, DQ-12 and DQ-13) |
| Changes | 01 Requirements, version 1.11 to 1.12: FR-34, FR-57, FR-70, FR-72, FR-73, UJ10, section 3 and the glossary; FR-76 and FR-77 added. 02 Architecture, version 1.7 to 1.8: sections 2, 3, 6, 7, 8, 10, 12, 14 and 15, AD-11, AD-15 and figure 1. 03 Design: part 2 and the parts it touches. It replaces "NM keeps no passwords" of [DR-002](DR-002-architecture-answers.md) and [DR-012](DR-012-joining-plans-and-payment.md), and "a running turn always finishes" of DR-012. |
| Raised by | 03 part 2, the front door ([part-02-front-door.md](../03_design/part-02-front-door.md)), and the owner's answers on it |

## Context

Part 2 asked how the allowance is shown and checked, and how to stop one person taking many trials. The owner answered in four
steps on 15 December 2026:
1. Count costs and bring the balance up to date after every message, and check what is left before every model call. Confirm a
   mobile number with a one-time code, and an email address too.
2. Let people register with an email address and password as well as with Google or Microsoft.
3. On learning that a code by email costs nothing to start, and a code by SMS costs money and needs the sender to be registered:
   use email codes only in version 1, and leave SMS for version 2.
4. Accept the three questions as then written.

## The owner's decisions

**1. The allowance (DQ-11).**
- Each account has one balance. It is brought up to date after every model call, so after every message too.
- The gateway checks it before every model call. When nothing is left, the turn pauses with its work kept, and can be continued
  once there is more. A new message is not taken, and stays in the message box.
- The user sees the share left, never an amount of money, and is warned when little is left.

**2. One-time codes (DQ-12).**
- By email in version 1. By SMS, with a mobile number, in version 2. Version 1 does not ask for a mobile number.
- One trial for each email address, remembered for a year after the account is closed.
- A daily number of new accounts, starting at 20, which the owner can raise. It does not touch people who already have an
  account, so FR-65 stands.

**3. Email and password (DQ-13).**
- A third way to sign in, beside Google and Microsoft, which the page offers first.
- A password used on a device NM does not know also needs a code by email. A forgotten password is replaced with a code by email.
- Passwords of at least 12 characters, not commonly used ones, with no rule about kinds of character. This replaces the owner's
  rule of 6 September 2026 in the archive.
- The owner's own account is opened only through Google or Microsoft.
- Someone who has lost every way they have to sign in cannot be let back in, in version 1.

How each works is in part 2, sections 3.4, 3.5 and 3.7, its one home.

## What it replaces

In 01 (version 1.11 to 1.12):

| | Was (01 version 1.11) | Is (01 version 1.12) |
|---|---|---|
| FR-34 | Users sign in with their Google or Microsoft account, and each sees only their own matters. NM keeps no passwords (DR-002). | Users sign in with their Google or Microsoft account, or with an email address and password, and each sees only their own matters. NM never keeps a password in a form that can be read back (DR-002, DR-015). |
| FR-57 | ... and keeps only its payment and tax records (FR-75) (DR-009, DR-012). | ... and keeps only its payment and tax records (FR-75) and, for one year, a mark of an email address that had a trial (FR-72), from which the address cannot be read back (DR-009, DR-012, DR-015). |
| FR-70 | At their first sign-in, a user registers: their name, the statement FR-53 asks for, and their acceptance of the terms of use and the privacy notice. They can see ... | At their first sign-in, a user registers: their name, the statement FR-53 asks for, and their acceptance of the terms of use and the privacy notice. An email address that Google or Microsoft has not confirmed is confirmed by a one-time code first. They can see ... (DR-012, DR-013, DR-015) |
| FR-72 | Every new account starts with a trial allowance. ... | Every new account starts with a trial allowance, given once for each email address. ... (DR-012, DR-013, DR-015) |
| FR-73 | The user can see how much of their allowance is left. When it runs out, NM says so before a new turn starts and tells them how to ask for more; a turn already running is finished (DR-012, DR-013). | The user can see how much of their allowance is left, brought up to date after every message. NM checks what is left before every model call. When it runs out, NM says so and tells them how to ask for more; a turn under way pauses with its work kept, and can be continued once there is more (DR-012, DR-013, DR-015). |
| FR-76 | — | A user who has forgotten their password can set a new one with a one-time code sent to their email address (DR-015). Must. |
| FR-77 | — | A user confirms a mobile number with a code sent by SMS. It guards the trial allowance, and is a second proof for a new device and a new password. Planned for version 2 (DR-015). Won't. |
| UJ10 | ... signs in with their Google account, registers, tries NM on a matter within the trial allowance. | ... signs in with their Google account, or with an email address and password, registers, and tries NM on a matter within the trial allowance. |
| Section 3, out of scope | — | A mobile number confirmed by SMS. Planned for version 2 (FR-77). |
| Glossary | — | One-time code |

FR-23 keeps its words. NM still never asks for a password or a code in a reply, a draft or a question, and sends no link: a code is
typed on NM's own sign-in pages, and the mail that carries it has no link.

In 02 (version 1.7 to 1.8):
- **Section 2 and figure 1:** NM's mail account also sends a user a code, or a notice about their own account.
- **Section 3 and AD-11:** the front door also signs people in with an email address and password; the gateway also checks the
  allowance before every model call.
- **Section 6, step 1:** a message is not taken when nothing is left.
- **Section 7:** what happens when the allowance runs out during a turn.
- **Section 8:** what an account holds.
- **Section 10 and AD-15:** the third way to sign in.
- **Section 12:** the archive's password code and codes by email become candidates for reuse.
- **Sections 14 and 15:** FR-76 and FR-77, and two more tests.

## Consequences

- **NM takes on work Google and Microsoft otherwise do:** guarding passwords, limiting guesses and running resets.
- **In version 1 the mailbox is the key** for those who choose a password. Whoever controls it can set a new password. The current
  standard does not accept email for sign-in codes, for that reason
  ([NIST](https://pages.nist.gov/800-63-4/sp800-63b/authenticators), read 15 December 2026). FR-77 closes this in version 2.
- **A turn can now stop before its answer is written.** Nothing is lost, and the warning before it runs out is there to make it
  rare.
- **NM remembers something after an account is closed:** the mark of the email address, for a year. The privacy notice must say so.
- **Mail has a ceiling.** Gmail stops an account that sends more than 500 mails a day
  ([Google](https://support.google.com/mail/answer/22839), seen in search results on 15 December 2026), and NM's alerts use the
  same account. Well before that NM needs a mail service of its own, at about 1 to 3 paise a mail on list prices seen that day.
- **Launch waits on one thing more from the owner:** how much the trial gives.
- **For version 2, found on 15 December 2026:**
  - a sender of codes by SMS must first be registered, with its sender name and the wording of each message
    ([TRAI](https://trai.gov.in/advice-to-senders));
  - one provider asks for a PAN card, proof of the business and a letter of authority, says an individual may register, and
    gives the fee as Rs. 5,900, once
    ([Infobip](https://www.infobip.com/docs/essentials/asia-registration/dlt-registration)). Another provider's is given as
    yearly, so it must be confirmed;
  - each SMS costs about 10 to 45 paise on providers' own pages, seen in search results;
  - a code from an authenticator app costs nothing and needs no registration. It is worth weighing as the second proof, though it
    does not guard the trial.
