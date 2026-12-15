# DR-009. The data: SQLite, NM's own locking, web queries by number, and closing an account

| | |
|---|---|
| Status | Accepted by the owner, 15 December 2026 |
| Changes | 01 Requirements, version 1.6 to 1.7: FR-51 and FR-57. 02 Architecture, version 1.2 to 1.3: section 8. 03 Design: [data.md](../03_design/data.md) and [README.md](../03_design/README.md) record the four as accepted. |
| Raised by | 03 Design, [data.md](../03_design/data.md): DD-1, DD-2, DD-3 and DQ-2 |

## Context

The data design set out every record NM keeps. Three of its choices were new (DD-1 to DD-3), and it found one gap in the
requirements (DQ-2). The owner accepted all four.

## The owner's decisions

1. **DD-1. The store is kept in SQLite,** in three database files (matters, accounts, records) and one folder of files.
   Several programs write to it safely: each change is saved whole or not at all, and writers take turns. Only the matter
   store's code opens the matters file. If NM later runs on several machines, only the parts that own the data change, to a
   database server.
2. **DD-2. NM locks matter content itself, with a store key.**
   - The store key is protected by Windows on the computer, with a copy in the owner's password manager.
   - Backups are locked again with a backup key in two halves. The half that unlocks is kept only in the owner's password
     manager.
3. **DD-3. The outgoing-data log records each web search by its number,** service, time and size. The words of the query stay
   with the matter, locked. This reads 02 AD-6 together with section 8, so 02 does not change for it.
4. **DQ-2. Suspending and closing an account.**
   - Suspending is the owner's step against misuse. It keeps everything and can be undone.
   - Only the user can close their own account. Closing deletes the account and all its matters, as FR-51 deletes a
     matter.

## What it replaces

| | Was | Is |
|---|---|---|
| FR-51, last sentence (01 version 1.6) | NM never deletes a matter otherwise: a matter is kept until the advocate deletes it (OQ-17, OQ-20). | NM never deletes a matter otherwise: a matter is kept until the advocate deletes it or closes their account (FR-57; OQ-17, OQ-20). |
| FR-57 (01 version 1.6) | The owner can see each user's account with its usage and cost, and can suspend or close it. | The owner can see each user's account with its usage and cost, and can suspend it or lift the suspension. A suspended account keeps everything. Only the user can close their own account; closing deletes the account and all its matters, as FR-51 deletes a matter (DR-009). |
| 02 section 8, accounts row | Kept until the account is closed | Kept until the user closes the account (FR-57) |
| 02 section 8, conversations row | Until the advocate deletes the matter (FR-51) | Until the advocate deletes the matter or closes their account (FR-51, FR-57) |

## Consequences

- No matter is left behind, kept for ever, with no one able to open it.
- The owner cannot delete a user's work. The owner's step against misuse is suspension, which loses nothing.
- Closing an account must be easy for the user to find and hard to do by accident. The page says plainly what will be
  deleted before the user confirms.

## Also raised

When accepting, the owner asked for the data design to leave room for a folder of the advocate's own: templates for drafts,
and standing instructions, like the skills feature of Claude. The design proposes it as DQ-3
([README.md](../03_design/README.md)). It will be recorded when the owner answers.
