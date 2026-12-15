# DR-016. The owner's console: signing in, approvals, joining and plans

| | |
|---|---|
| Status | Accepted by the owner, 15 December 2026 |
| Changes | 03 Design only: [part-03-owners-console.md](../03_design/part-03-owners-console.md); [part-02-front-door.md](../03_design/part-02-front-door.md), H11 and sections 3.5 and 5; [part-06-turn-runner.md](../03_design/part-06-turn-runner.md), section 4; [part-11-gateway.md](../03_design/part-11-gateway.md), H12; [handovers.md](../03_design/handovers.md), [data.md](../03_design/data.md) and [shared.md](../03_design/shared.md). 01 and 02 do not change. |
| Raised by | 03 Design draft 0.23, as DQ-14 to DQ-17, while the owner's console was written |

## Context

Writing the console raised four questions that the accepted documents did not answer: what it asks for beyond signing in, what NM does
while new instructions wait for the owner, where the trial's amount and the number of new accounts a day are set, and what happens to
allowance left unused in a plan of an account's own.

## The owner's decisions

1. **The console asks for no code in version 1** (DQ-14). The owner signs in with Google or Microsoft, as DR-015 already says, and the
   console opens. This is about the owner's console only. The codes that DR-015 gives to users who join with an email address stay.
2. **New instructions wait for the owner, and NM waits with them** (DQ-15). After an update that brings new instructions, no turn starts
   until the owner has approved them.
3. **The trial's amount and the number of new accounts a day are set from the console** (DQ-16), each with a note. Every other setting
   stays in the code.
4. **Unused allowance in a plan is not carried over** (DQ-17). When a month begins, the balance is brought up to the plan's amount if it is
   below it, and left alone if it is above.

## What was not taken

- **For 1:** a code from an authenticator app each time the console is opened, proposed because the owner's Google account is likely to stay
  signed in on their computer, and Google does not let NM ask it to check the person again. And a console that opens only on NM's own
  computer.
- **For 2:** carrying on with the approved version until the new one is approved, proposed so that an update would not hold up users'
  work.
- **For 4:** adding each month's amount on top of what is left.

## What it replaces

Nothing in 01 or 02. In 03, the proposals of draft 0.23: the card H57 and its failure code are removed, and the rule for which version of
the instructions a turn uses is rewritten.

## Consequences

- **The owner's Google or Microsoft account is the key to the console.** Two-step sign-in should be on for it, and their computer locked when
  they leave it. Someone who got in could see users' names, email addresses and feedback, and could stop NM, but could not open
  another user's matter or delete their account. What they did would show in the day's summary. A second proof can be weighed
  again in version 2, with FR-77.
- **An update that changes instructions holds up everyone's work until the owner approves.** So approving is the last step of installing
  it, with the owner present. Messages are still taken and papers kept; the page says that NM is being updated. Turns keep their places
  and carry on by themselves once the owner approves. Nothing is lost, and nobody has to press Continue.
- **The owner can also turn the new version down.** NM then goes back to the last approved one, if the installed code can work with it.
- **The most a plan can cost in a month is known in advance.**
