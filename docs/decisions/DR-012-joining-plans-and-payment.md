# DR-012. Joining NM: registration and the profile, the public website, and plans, usage and payment

| | |
|---|---|
| Status | Accepted by the owner, 15 December 2026 |
| Changes | 01 Requirements, version 1.9 to 1.10: section 3, UJ10, FR-23, FR-57, FR-70 to FR-75 and the glossary. 02 Architecture, version 1.5 to 1.6: section 2 and figure 1, section 3 and figure 2, section 6, section 8, section 10, AD-15, sections 12, 14 and 15. 03 Design: DQ-7 to DQ-9 are no longer proposals, DD-4 is recorded, and [data.md](../03_design/data.md) gains the registration details, plans and payments. |
| Raised by | The owner, before the screens (03 parts 1 to 4) were designed. Proposed in 03 as DQ-7 to DQ-9. |

## Context

Before the screens were designed, the owner looked again at the archived screens: the public website, signing in and
registering, the app with its matter board and reading pane, and the admin area. The owner wants their look kept (DD-4 in 03).
Three things the archive had were missing from the accepted requirements:
- **Registration details.** 01 asked at sign-up only for the statement of FR-53. There was no place for a user's name, their
  acceptance of the terms of use and the privacy notice, or the details a tax invoice needs, and no page to update them.
- **The public website.** 01 and 02 described only the app. Nothing required pages that explain NM before anyone signs up.
- **Plans, usage and payment.** 01 had no trial, no plans, no allowance and no way to pay. Its out-of-scope "billing" meant
  billing the advocate's clients, which could be confused with NM's own plans.

## The owner's decisions

1. **Signing in stays Google and Microsoft only.** The owner first asked for an email sign-in as well, then decided, to keep NM
   simple, against it. FR-34 and AD-15 stand: NM keeps no passwords and sends no sign-in email. Instead, a user registers at
   their first sign-in and can update their details on a profile page (FR-70).
2. **A public website** explains NM before anyone signs up (FR-71). Its words name no other product. They say what NM does
   well compared with general-purpose and legal AI tools, as statements about NM itself. A picture of how NM works, stage by
   stage, with what NM adds at each stage, is drawn once and used on the site and inside the app.
3. **Plans, usage and payment are in version 1** (FR-72 to FR-74).
4. **Payment and tax records are permanent, and the owner sees them all together** (FR-75). The proposal was to keep them for as
   long as tax law requires. When accepting, the owner asked that every payment and its tax details be gathered in the owner's
   console and kept permanently.

## What it replaces

In 01 (version 1.9 to 1.10):

| | Was (01 version 1.9) | Is (01 version 1.10) |
|---|---|---|
| FR-23 | NM never asks for a password, a code or a card number, and never sends a link. | NM never asks for a password, a code or a card number in a reply, draft or question, and never sends a link. A card number is given only on the payment service's own page (DR-012). |
| FR-57 | ... Only the user can close their own account; closing deletes the account and all its matters, as FR-51 deletes a matter (DR-009). | ... Only the user can close their own account; closing deletes the account and all its matters, as FR-51 deletes a matter, and keeps only its payment and tax records (FR-75) (DR-009, DR-012). |
| FR-70 | — | At their first sign-in, a user registers: their name, the statement FR-53 asks for, and their acceptance of the terms of use and the privacy notice. They can see and change their details at any time on their profile page, including those a tax invoice needs. NM asks only for details it uses (DR-012). Must. |
| FR-71 | — | Anyone can read, before signing up, what NM does and does not do, how it works, what law it holds, how matters are kept private, the plans and their prices, the privacy notice and the terms of use. What these pages say about NM is true of NM as built (DR-012). Must. |
| FR-72 | — | Every new account starts with a trial allowance. After it, the user chooses a plan. The owner sets the plans, their prices and their allowances, and can give a user a plan of their own, such as for chambers (DR-012). Must. |
| FR-73 | — | The user can see how much of their allowance is left, and what they have paid. When the allowance runs out, NM says so before a new turn starts and offers a plan; a turn already running is finished (DR-012). Must. |
| FR-74 | — | A user pays for a plan online, through a payment service the owner has approved. NM never sees or keeps a card number. Each payment gets a receipt, and a tax invoice where the law requires one. A user can cancel, and the plan then runs to the end of the period paid for (DR-012). Must. |
| FR-75 | — | Every payment, with its tax details, its receipt and any tax invoice, is kept permanently, even after the account is closed. The owner sees them all together in the owner's console and can download them for the accounts. They carry no matter content (DR-012). Must. |
| UJ10 | — | **Joining.** Someone reads the public website, signs in with their Google account, registers, tries NM on a matter within the trial allowance, and then chooses and pays for a plan. |
| Section 3, in scope | — | The public website (FR-71); registering and the profile (FR-70); plans, usage and payment (FR-72 to FR-75). |
| Section 3, out of scope | Case management, billing or a diary. | Case management, billing the advocate's clients, or a diary. |
| Glossary | — | *Allowance:* how much use of NM a user's trial or plan covers. *Plan:* what a user pays for, set by the owner. |

In 02 (version 1.5 to 1.6):
- **Section 2 and figure 1.** A payment service joins NM's neighbours. It receives who pays and how much, never matter
  material, and tells NM when a payment is made. The owner's console also shows payments.
- **Section 3 and figure 2.**
  - **Part 1, the web page,** also serves the public pages, which read no matter.
  - **Part 2, the front door,** also owns registration, the profile, the allowance check before a turn starts, plans and payment.
  - **Part 3, the owner's console,** also sets the plans and shows every payment and its tax details.
- **Section 6.** Before a turn is queued, the front door checks that the user's allowance is not used up.
- **Section 8.** The accounts gain the registration details. Plans and payment records are added, and payment records are kept
  permanently.
- **Section 10.** The payment service is approved by the owner before payment is switched on, and is on the gateway's list. A
  payment notice is checked as genuine before any plan changes.
- **AD-15.** At the first sign-in the user registers (FR-70).
- **Section 12.** The archived public pages and the look of the app are candidates for reuse (DD-4).
- **Section 14** traces FR-70 to FR-75.
- **Section 15** adds two permanent tests: a plan changes only on a genuine payment notice; closing an account leaves only its
  payment and tax records.

## Consequences

- **Launch waits on four things,** besides what it waited on already:
  - the payment service chosen and approved, with the owner's merchant account opened with it;
  - the prices set (the archived plans are the starting values: Pro at Rs 5,000 and Elite at Rs 10,000 a month, Enterprise by
    agreement, all before GST);
  - the privacy notice and the terms of use written;
  - the public pages checked against NM as built (FR-71).
- **No card details in NM.** The user pays on the payment service's own page, so NM never handles a card number (FR-23, FR-74).
  The payment service learns who pays and how much, never anything about a matter.
- **Permanent payment records.** They hold no matter content, so FR-64 is unaffected. They do hold personal details: the
  user's name and email address, and any tax details they gave. India's data protection law expects personal data to be erased
  once its purpose is served, unless another law requires it to be kept. Before launch, the privacy notice must say that
  payment records are kept permanently, and the owner should take legal advice on keeping them beyond what tax law requires.
- **A running turn always finishes.** If the allowance runs out during a turn, the turn finishes. What it can cost beyond the
  allowance is bounded by the turn's safety stops (AD-8).
- **The allowance is measured from what NM already meters.** The gateway meters every call's cost (FR-57), so the allowance
  needs no new counting.
- **Signing in is unchanged.** There are still no passwords and no sign-in email (AD-15).
