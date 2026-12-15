# DR-013. Paying online, and plans with prices, move to version 2

| | |
|---|---|
| Status | Accepted by the owner, 15 December 2026 |
| Changes | 01 Requirements, version 1.10 to 1.11: section 3, UJ10, FR-70 to FR-75 and the glossary. 02 Architecture, version 1.6 to 1.7: sections 2, 3, 6, 8, 10, 14 and 15, and figures 1 and 2. 03 Design: [data.md](../03_design/data.md), the plan and payment records. It replaces part of [DR-012](DR-012-joining-plans-and-payment.md). |
| Raised by | The owner, on reading the list of what launch would wait on in DR-012 |

## Context

DR-012 put plans, usage and payment in version 1. Its consequences listed what launch would then wait on, including a payment
service chosen and approved with the owner's merchant account opened, and the plans' prices set.

## The owner's decisions

1. **The payment service and the merchant account come in version 2,** and so does paying online (FR-74), with the payment and
   tax records it produces (FR-75).
2. **The plans' prices come in version 2.** In version 1 every account starts with a trial allowance, and the owner can give any
   user more, or a plan of their own.
3. **The privacy notice and the terms of use start from the archive's** (`Archived/nm/site/legal.html` and `trust.html`), brought
   up to date with NM as now designed. This is a design instruction, recorded in 03 part 1, and changes nothing here.

## What it replaces

In 01 (version 1.10 to 1.11):

| | Was (01 version 1.10) | Is (01 version 1.11) |
|---|---|---|
| FR-70 | ... They can see and change their details at any time on their profile page, including those a tax invoice needs. NM asks only for details it uses (DR-012). | ... They can see and change their details at any time on their profile page. NM asks only for details it uses (DR-012, DR-013). |
| FR-71 | ... how matters are kept private, the plans and their prices, the privacy notice and the terms of use ... | ... how matters are kept private, what the trial allowance gives and how to get more, the privacy notice and the terms of use ... (DR-012, DR-013) |
| FR-72 | Every new account starts with a trial allowance. After it, the user chooses a plan. The owner sets the plans, their prices and their allowances, and can give a user a plan of their own, such as for chambers (DR-012). | Every new account starts with a trial allowance. The owner can give any user more allowance, or a plan of their own, such as for chambers. Plans with prices that users choose and pay for themselves are planned for version 2 (FR-74) (DR-012, DR-013). |
| FR-73 | The user can see how much of their allowance is left, and what they have paid. When the allowance runs out, NM says so before a new turn starts and offers a plan; a turn already running is finished (DR-012). | The user can see how much of their allowance is left. When it runs out, NM says so before a new turn starts and tells them how to ask for more; a turn already running is finished (DR-012, DR-013). |
| FR-74 | Must | Won't: planned for version 2, with the plans' prices (DR-013). Its words are unchanged. |
| FR-75 | Must | Won't: planned for version 2, with FR-74 (DR-013). Its words are unchanged. |
| UJ10 | ... tries NM on a matter within the trial allowance, and then chooses and pays for a plan. | ... tries NM on a matter within the trial allowance. When it runs out, they ask for more. Choosing and paying for a plan comes in version 2. |
| Section 3, in scope | Plans, usage and payment (FR-72 to FR-75) | The trial allowance and usage (FR-72, FR-73) |
| Section 3, out of scope | — | Paying online, and plans with prices. Planned for version 2 (FR-74, FR-75). |
| Glossary, Plan | What a user pays for, set by the owner | The allowance a user has, set by the owner. Plans with prices that users pay for come in version 2 |

FR-23 and FR-57 keep their words. What they say about the payment service's page and payment records applies from version 2.

In 02 (version 1.6 to 1.7):
- **Sections 2 and 10, and figures 1 and 2:** the payment service is marked as coming in version 2. The owner's console gives
  allowances.
- **Section 3:** the front door owns the allowance; payment is marked version 2.
- **Section 6:** when the allowance is used up, NM tells the user how to ask for more.
- **Section 8:** payment and tax records are marked version 2.
- **Section 14:** FR-74 and FR-75 join the requirements that are Won't in version 1.
- **Section 15:** the two payment tests are marked version 2.

## Consequences

- **Launch no longer waits on a payment service or on prices.** It still waits on the privacy notice and the terms of use, and on
  the public pages being checked against NM as built (FR-71).
- **More allowance is given by hand.** A user whose allowance runs out asks for more, and the owner gives it in the console.
  This suits a small number of users, and it is how chambers would be set up even in version 2.
- **Version 2 needs no new design for accounts.** The account already records its allowance. Plans with prices and payments
  are added to it without changing what version 1 keeps.
