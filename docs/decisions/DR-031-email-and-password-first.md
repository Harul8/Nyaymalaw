# DR-031. Email and password first, built early, and the owner's account carried in

| | |
|---|---|
| Status | The three decisions are the owner's, 16 December 2026. The details under "Settled while building it" are those of Codex, which built the piece, and of Claude, which wrote this record. The owner can overturn them. The last sentence of the second decision was Claude's reading, and [DR-032](DR-032-codes-in-version-2.md) replaces it |
| Changes | 02 Architecture (version 1.16): AD-15, and sections 11 and 12. 03 Design (version 1.5): [part 1](../03_design/part-01-web-page.md), sections 2 and 3.2; [part 2](../03_design/part-02-front-door.md), section 3.7; [the data](../03_design/data.md), section 13. 04 Build plan (version 1.8): S39 added, S17 and S25 changed; sections 1, 4 and 6. It replaces "the page offers Google and Microsoft first" of [DR-015](DR-015-sign-in-codes-and-allowance.md), and makes the one exception to "only code is reused, never data" of [DR-002](DR-002-architecture-answers.md). 01 does not change |
| Raised by | The owner, once the public website was up with only the pretend sign-in |

## The owner's decisions

1. **An email address and password is the main way to join NM and to sign in.** Google and Microsoft are offered beside it, as
   other ways in. DR-015 had the page offer them first.
2. **It is built now, ahead of its place in the plan,** so that people can make accounts of their own on the public website. For
   now it comes without codes by email, and a forgotten password cannot yet be replaced. Both stay in version 1, at S25, so FR-70
   and FR-76 keep their words. *(Claude's reading, written here by mistake as the owner's words. The owner moved both to
   version 2: [DR-032](DR-032-codes-in-version-2.md).)*
3. **The owner's own account in the earlier NM is carried in:** its email address and its password, so that the owner signs in
   with the password they already have.

## Settled while building it

- **Joining asks only for the email address and a password, typed twice.** The name, the statement FR-53 asks for and the three
  texts stay with S24 (FR-70).
- **Nothing confirms the address yet.** An account made this way is marked as not confirmed. The code for codes by email, known
  devices and a forgotten password is written and tested, and stays switched off until NM can send mail.
- **The password follows part 2, sections 3.7 and 5:** 12 to 256 characters, not a common one, and not the address or the name;
  kept only in its one-way form; the same words whether the address or the password was wrong; and a pause after too many tries
  for one address, or from one place.
- **An address that already has an account, or that is on the list of those let in ([DR-028](DR-028-on-the-website-early.md)),
  cannot be taken by joining.**
- **Carrying in the owner's account.** Each time the website starts, until the account is in, the installer reads the earlier NM's
  account records as data. It takes the one administrator's record, and from it only the email address, the name and the one-way
  form of the password: never a role, a session or any other account. It refuses if there is not exactly one such record, and never
  replaces an account already there. The password itself is not seen. The earlier one-way form is accepted until the first sign-in,
  which replaces it with today's. The password is not checked again against today's rules, so it may be shorter than 12 characters.
- **The account carried in is an ordinary one,** and reaches only its own matters. Part 2, section 3.2, stands: the owner's
  account, which reaches every account, is marked on the computer itself and opened only through Google or Microsoft. How the two
  accounts meet is settled at S17.
- **The website now runs NM's own sign-in, with the scripted answers,** in its own store (`operations/pilot.ps1`). This takes the
  place of the two pretend advocates of [DR-029](DR-029-the-local-app-on-the-website.md). The line at the top of every page
  ([DR-030](DR-030-the-public-website-early.md)) now says that one can join and sign in with an email address and password, and
  still asks for no real matter. Home says the same.

## Consequences

- **The page now puts NM's own guarding of passwords first.** DR-015 put Google and Microsoft first because those companies guard
  the password and notice a strange sign-in. With a password, all of that is NM's work, and until S25 nothing asks for a second
  proof on a device NM does not know.
- **Until S25, anyone can join with any address, even one that is not theirs.** The address's true holder cannot then join with it,
  and has no way to take it back. What becomes of the accounts made before codes are switched on is settled at S25.
- **Until S25, a forgotten password cannot be replaced.** Whoever forgets theirs cannot get back in, the owner included.
- **There is no daily number of new accounts yet, and no trial** (DR-015; S25 and S26). This costs nothing while the answers are
  scripted.
- **The real AI cannot come to the website at S17, as planned, while anyone can join.** Before it does, who may join is settled
  again, or the allowance (S26) comes first. Otherwise a stranger could spend the owner's money.
- **The website keeps the email address of everyone who joins,** in its own store. The privacy notice is still a draft (DR-030).
- **Data from the earlier NM is carried in for the first time:** one record, the owner's own. Nothing else of the earlier NM's data
  is.
- **The accepted sign-in boards on the design canvas still show Google and Microsoft first.** Part 1's words now lead. The boards
  are redrawn when the sign-in screen is next drawn.
