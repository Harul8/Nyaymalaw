# DR-036. Eight principles for the architecture, the design and the build

| | |
|---|---|
| Status | **Accepted** by the owner on 17 December 2026. Drafted by Claude on 16 December 2026, and revised on 17 December after two further rounds of outside review |
| Changes | [02 Architecture](../02_architecture.md), in its next version, states the eight principles and reads Q-9 as below. The method of [03 Design](../03_design/README.md#the-method) and section 3 of [04 Build plan](../04_build_plan.md#3-how-a-slice-is-built) follow them. [01 Requirements](../01_requirements.md) does not change |
| Raised by | An outside review in four parts, discussed with the owner on 16 December 2026 after 01 version 2.0, and recorded in [Guidelines](../guidelines.md), section 2. A second review of this draft, on 17 December, sharpened principles 5, 6 and 7 and the rule on versions; a third round asked that a model the provider changes never produce work given to advocates. Claude checked each finding against the code |

## Context

02 is to be brought into line with 01 version 2.0. Before its choices are made again, the rules that every choice must
follow should be settled once, so that they are not argued afresh for each part.

Most of these rules already hold somewhere, but they are spread across 01's constraints (section 7), 02's section 1, 03's
method and its part pages, and earlier decision records. Claude checked each of the review's principles against the
documents on 16 December 2026. Five of the eight below already hold in at least one document; two hold only in part
(7 and 8); and one is new (6).

Three findings show why a written rule is needed:
- **Models are named, not roles.** 02 names Luna, Terra or Sol on 32 lines, and 03 on 58 lines across 12 of its pages. The
  code does the same: the lead's model is written into the engine (`nm/engine/instructions/__init__.py`, line 28), and the
  gateway sends every call through one provider's own piece (`nm/gateway/__init__.py`, lines 65 to 97). Changing a model
  would mean editing all of them, although Q-9 asks that a small team can change one part without breaking another.
- **A model is approved without its results, and without all of what it is.** Part 11's H12 approves a version as a job, a
  model, an effort and instructions, and notes what was measured, but approval is not tied to the measured results. And the
  fingerprint that approval checks holds NM's own short name for the model, such as *luna*, not the provider's name for it,
  which is kept apart in the list of models (`nm/gateway/cards.py`, line 20; `nm/gateway/models.py`, lines 39 to 42).
  Pointing *luna* at another of the provider's models would keep the approval.
- **Growth is said to need one thing.** AD-20 says that more workers need only a database server, because the store is
  reached only through its own part. A second machine needs more than that ([Guidelines](../guidelines.md), section 6.4).

## Decision

Eight principles hold for 02, 03, 04 and the code:

1. **The model does the thinking.** Code gives it tools and information, and checks what can be checked mechanically.
   Legal judgment is never written into code, and no fixed order of steps is imposed on every matter (01 section 7).
2. **Code holds the limits:** who sees what, money, saving, and what is released. Nothing in a paper, a source or a model's
   answer can widen them. NM may think beyond the question it was asked (FR-85, FR-86), but acts only within its powers (AD-6).
3. **The originals stay within reach.** Anything made from them, such as a summary, a list or a record, points back to them
   and never replaces them. Doubt about a reading travels with everything made from it (FR-07, FR-101, FR-103, FR-107).
4. **Anything built around the model earns its place,** by measurement of quality, time and cost together. Whatever only
   makes up for today's models is marked removable, and is tried again without it when a stronger model arrives (AD-2,
   AD-4, DR-023).
5. **Each part has one job, and owns its own information,** which other parts reach only through its written card. It can
   be built, tested, measured, diagnosed and replaced on its own, with stand-ins for the parts it uses. Journeys through the
   whole test what parts alone cannot. A part runs on a machine of its own only when measurement shows that it needs to; a
   small one, such as the tool that works out dates, may never need to.
6. **Roles, not model names.** Code asks for a role, such as the lead or the reviewer. One approved setting says what fills
   each role: the provider; the provider's own name for the model, with its version where the provider offers one; and the
   instructions, the reasoning and any other setting that changes what the model does. A change to any of them makes a new
   setting, approved again on its measured results. Each provider's own ways stay inside one connecting piece in the
   gateway, which may still use that model's particular abilities.
7. **NM keeps its own record.** A paused turn can resume from NM's own saved work, with any model approved for the role
   that work needs. Whatever a provider keeps for its own model only saves time. Where a change, of model or of anything
   else, means that earlier work or an earlier check no longer holds, that work is done again before anything is released.
8. **Measured, not assumed.** The same test matters and answer keys judge each part, each choice of model, each pairing of
   models, and whether NM's own machinery helps the model or holds it back.

Over all eight: **when two designs both meet 01 and its measures, the simpler one wins.**

Two rules follow from them:
- **Versions where they matter.** Every card keeps its version, and both sides of a hand-over must hold the same one, as the
  code already checks (`nm/shared/cards.py`, lines 243 to 249). The check costs little, and catches a part built to an old
  card. Parts released together need nothing more: two versions of a card are never kept working side by side. What
  outlives a release must be read correctly by the next one: saved data, the saved steps a paused turn resumes from, turns
  waiting in line, backups and approved settings. So must a card between parts on different machines, once there are any.
- **Q-9 is read as follows.** Changing the model for one role is a new setting and the checks before release (Q-13), with no
  change to code outside the gateway. Adding a provider is one new connecting piece in the gateway. Replacing the inside of
  a part changes nothing outside it, because its card stays the same.

## What was not taken

| The other way | Why not |
|---|---|
| The review's principles as written: twelve on the engine, and twenty on parts and models | Many repeat 01, or one another. One fact has one home ([the method](../README.md#the-method)), and the eight above hold what was new |
| A real second provider now, to show that models can be changed | It adds an approved processor (FR-35), changes what advocates accept about who sees their papers (FR-70), and makes every comparison a paid run. A pretend second provider with deliberately different ways, in the free tests, catches a provider's details leaking into other parts, at no cost |
| Switching to another provider automatically when one fails | It needs a decision of its own: whether the other model has passed for that role, whether its provider may receive the material, and whether the notice advocates accepted covers it. Until then, work that needs a withdrawn model pauses with nothing lost (FR-36) |
| Running each part as a separate service now | Several programs talking over a network would cost a very small team more than they give (D-3). The two processes of AD-7 stay |
| Making every part ready to run on a machine of its own | Most never will need to, and readying each would be work for nothing. A part is readied when measurement shows that it must move ([Guidelines](../guidelines.md), section 6.5) |
| Keeping older versions of a card working beside newer ones, for parts released together | Both sides are released at once, and the check refuses a mismatch, so the two cannot drift apart. That work is needed only between parts on different machines, and is done when there are any |
| Letting work go on with a changed model while it is checked, at the owner's choice, as the first revision of this record allowed | FR-36 and Q-13 let no model produce work for advocates before it has passed the checks before release. Pausing loses nothing |

## Choices and consequences

- **Model names leave the design (principle 6).** AD-17 is restated by role, and 02 and 03 name roles wherever they say how
  NM works; their histories keep the names used at the time. Today's choice, Luna as the lead and Terra as the reviewer, is
  kept in one place: the list of approved settings (FR-36), with what fills each role, the roles each model is approved for
  and its measured results.
- **Approval covers the whole setting, and cites its results (principles 6 and 8).** H12 approves a setting as a whole and
  ties the approval to the measured run it rests on (FR-36, Q-13). The fingerprint that approval checks is widened to hold
  the provider and the provider's name for the model, so that pointing a short name at another model is a change that needs
  approving.
- **A model that changes behind its name (principles 6 and 8).** The code names its models by general names, not dated
  versions. Whether the provider offers dated versions of today's models was not established, by Claude or by the second
  review. Where it offers only a general name, the model behind it can change without notice. NM already records, for each
  answer, the name of the model the provider says answered; comparing that name with the approved setting is still to be
  built. A name other than the approved one is a change like any other (FR-36): that answer is held back, and never charged
  to the advocate; the work that needs the model pauses, with nothing lost; and the advocate and the owner are told. Work
  goes on once an approved setting can answer again: the new model, once it has passed the checks before release (Q-13), or
  another model already approved for the role. If the provider moves a general name to a new model, every turn that needs
  that role pauses until then, which a dated version, where one is offered, would avoid. If the provider gives back only the
  general name, a change can show only in what the model does: a small, fixed set of test questions, run at intervals at a
  cost the owner approves, may catch a change in behaviour, but cannot promise to.
- **What makes up for today's models is listed (principle 4).** 03 names each such mechanism, and the measurement that
  would show it can go.
- **Resuming with another model (principle 7).** Part 7 already sends a model's locked working only within one turn and to
  the same model, and goes on without it when the provider refuses it. The design must also show that a paused turn can
  resume with another model approved for the same role, from NM's saved work alone, and that any check the change undoes is
  made again before release.
- **Growth (principle 5).** 02 names what a second machine needs besides a database server, and how each need will be met.
  Each is built when the measures call for it ([Guidelines](../guidelines.md), section 6).
- **Measuring costs money (principle 8).** Every comparison of models, or of NM with and without its own machinery, calls a
  paid model, and each run needs the owner's word, with the most it may cost. 04 sets a budget for measuring at each gate.
- **Nothing is built from this record.** It guides the next versions of 02, 03 and 04.

## For the next design pass

- State the principles in 02, and check each of its decisions against them.
- Restate AD-17 by role, and add the list of approved settings.
- In part 7: the engine asks for a role, never a model.
- In part 11: one connecting piece for each provider, while the gateway keeps NM's own rules for every provider: approvals,
  spending, confidentiality, logging, trying again and release. The approval's fingerprint holds the whole setting, and
  each answer's model is compared with the approved one, and an answer from any other is held back. A pretend second
  provider joins the free tests.
- In 04: the budget for measuring at each gate, and the comparisons of NM with and without its own machinery
  ([Guidelines](../guidelines.md), section 8.6) placed where they decide something.
