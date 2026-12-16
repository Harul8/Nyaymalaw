# DR-033. A new password has 6 to 12 characters

| | |
|---|---|
| Status | The decision is the owner's, 16 December 2026, in answer to Claude's recommendation of at least 15 ([DR-032](DR-032-codes-in-version-2.md)). The details under "Settled while building it" are Claude's, and the owner can overturn them |
| Changes | 03 Design (version 1.7): [part 2](../03_design/part-02-front-door.md), sections 3.7 and 5. It replaces "passwords of at least 12 characters" of [DR-015](DR-015-sign-in-codes-and-allowance.md), and part 2's "12 characters; up to 256 taken". 01, 02 and 04 do not change |
| Raised by | Claude, once DR-032 left a password as the only proof in version 1 |

## The owner's decision

**A new password has at least 6 characters and at most 12,** and is not one that many people use.

## Settled while building it

- **The list of common passwords now holds short ones too,** such as `123456` and `password1`. The earlier list held only ones of 12
  characters or more, because nothing shorter was taken. As before, a password is refused if it is the email address, the part
  before the `@`, or the name, and if it is a few characters repeated.
- **Only a new password is checked.** One made before, under the earlier rules, still opens its account, whatever its length. So
  does the owner's, carried in from the earlier NM ([DR-031](DR-031-email-and-password-first.md)).
- **The page does not cut a longer password short as it is typed or pasted.** That would quietly save a password other than the
  one the person meant, often one chosen by a password manager. NM refuses it instead, and says to use 6 to 12 characters.

## Consequences

- **This is well below the standard Claude recommended.** Where a password is the only proof, as it is in version 1, the standard
  asks for at least 15 characters, and for at least 64 to be taken
  ([NIST](https://pages.nist.gov/800-63-4/sp800-63b/authenticators), read 15 December 2026). Behind each password are privileged
  matters.
- **Guessing from outside stays slow,** because NM pauses after 5 wrong tries for one address, or 20 from one place, in 15 minutes.
  **Guessing from a stolen copy of the accounts file does not pause.** A 6-character password, even made one-way slowly, can
  then be found far sooner than a long one.
- **Long passphrases, and the long passwords that password managers make, are refused.** Part 2 said that pasting one from a
  password manager always works. Now it works only for one of 12 characters or fewer.
