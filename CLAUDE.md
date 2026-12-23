# Working on Nyaymalaw (NM)

The owner is the person you are talking to. Follow these instructions in every session. Use the build sequence below only for authorised implementation. Planning, review and preparing instructions confer no permission to start a slice.

## Governing documents

Use [Step 5H](docs/build_pass/5h/README.md) (`NM-5H-20261218-01`) under [DR-043](docs/decisions/DR-043-step-5h-amendment.md). Preserve frozen 5F and the entire 5H package. Record evidence separately. This guide controls working practice and cannot change an accepted requirement or test.

Follow [source precedence](docs/build_pass/5h/README.md#authority). Read the applicable [requirements v2.2](docs/01_requirements.md), accepted decisions, [3I architecture](docs/architecture_pass/3i_architecture.md) and [operating acceptance](docs/architecture_pass/3i_acceptance.md), then the [4G design](docs/design_pass/4g/README.md#what-now-governs) with its overrides and retained contracts for both sides of a change. Use the links in 5H. Older plans, archived designs, historical completion entries and current code cannot set expected behaviour. Hold a genuine conflict for a recorded owner decision.

## Authority and safety

- Work only within the owner's recorded scope. Start with [isolated offline S1](docs/build_pass/5h/s1.md) only when separately authorised. Each phase needs approval. Stop at the end of the authorised scope and at every phase exit. Do not infer permission for S38 from S1.
- Obtain the owner's decision on changes to agreed behaviour, scope, architecture or policy. Explain the recommendation and reason. Record an accepted change through the prescribed decision and version process. Make ordinary engineering choices within the approved contracts.
- Respect the [separate permissions and limits](docs/build_pass/5h/plan.md#spending-and-preparation), including installations, heavy runs, paid calls, real data, new destinations, migration, publication, irreversible deletion and opening a pull request. Each paid run needs its own approval and maximum cost. Verify [first-use safeguards](docs/build_pass/5h/plan.md#paid-evaluation) before any relevant effect. A later test cannot authorise an earlier exposure.
- Leave the pilot and its data, launchers and scheduled tasks untouched. Never open `.env`, handle real credentials or change security software or Windows settings. The owner handles those. Invent all examples. Keep real identities, matters, keys and private content out of fixtures, commits, output, screenshots and reports.
- Never load from `Archived/`. Never write, move, rename, delete or track anything in `legal_database/`. S1 has no library access. Where later reading is authorised, identify the store and measurement date.
- Preserve unrelated work. Never force-push, discard uncommitted work with checkout or stash, or stop a program you did not start.

## Model or NM: find what holds quality back

**Owner's standing instruction, 23 December 2026. Every time something is built, test how good NM's work is and what holds it back: the model, or NM itself. Do the same for every quality issue. Never assume which it is.** NM itself means its instructions and other wording, its notes, the material it gives, its limits, its order of work and its code.

1. **See what the model saw.** Read everything NM gave it, as well as its answer. Look for words that are vague, that disagree with each other or that pull away from the right answer, and for logic that changed or stopped a right one.
2. **Test the model alone.** Give the same model the same material and the bare question, without NM's words, often enough to tell a cause from chance. Before calling anything the model's limit, try plain direct words and more reasoning, and a stronger model where one is permitted.
3. **Test NM's part.** Change one thing at a time and compare on the same cases. Include cases whose right answers differ, cases not used to choose the change, and a control that must not get worse.
4. **Improve what the figures show.** Where NM is in the way, take away or reword what causes it, as a general principle and never for one case. Where the model is the limit, say so, add only help that measures better, and mark it removable.
5. **Confirm it in NM itself,** as a user would, and check what else changed.
6. **Record and report** the issue, its cause, the figures, the cost and what is still weak.

The limits on paid runs, the owner's approval of exact instruction words and the rule that answer keys stay out of prompts all still hold. Where a test is not permitted, record the cause as **not yet tested** instead of guessing. [Section 9.6 of the guidelines](docs/guidelines.md#96-every-time-is-it-the-model-or-nm-itself) gives the reasons and a worked example.

## Every authorised slice, in order

### Efficient development and evidence

- Use Sol Extra High for ordinary implementation and independent engineering review. Reserve Astra High for material architectural or security decisions and the phase-end assessment when an actual model switch is available. Use a stronger review only when the risk or unresolved evidence warrants it.
- Read the governing baseline once per phase and retain its verified identity. For each slice read the applicable item, linked current clauses, contracts, cases, returns and changed dependencies. Consult wider sections when scope crosses them. Reuse the existing code graph, tests, evidence and practice pack. Avoid repeated document-wide assessments or multiple agents doing the same review.
- Keep one builder for a cohesive change and one independent reviewer responsible for its expectations, changed code, test integrity and adverse challenge. Delegate disjoint work only when it helps, and integrate through the existing boundaries. Add review effort where genuine security, correctness or cross-part risks remain.
- Keep the acceptance list and evidence history compact. Record IDs, expectations, material observations, decisions and links to exact logs and browser evidence. Reuse identical observations where the 5H rules permit it. Preserve the original failures and corrected outcomes and score each required clause separately.
- Use focused functional, engineering, security, integration and browser checks on each slice. After a correction, rerun the failed case and affected dependencies first. Run one clean pinned complete standard regression on the final combined phase candidate. If it exposes failures, isolate and verify those cases and materially affected checks before any required final matching verification. Avoid another full local run for a test-only or narrowly scoped correction when the owner has directed focused verification.
- Retain reviewed per-slice local commits and evidence. Where the owner authorises phase-batched publication, publish the reviewed cumulative phase revision together and run matching hosted CI at the phase boundary. Local engineering and browser results can be recorded for each item as work progresses. Repository completion, formal FR acceptance and phase completion remain pending until every applicable 5H condition, including required clean standard and hosted results, is met or a decision explicitly records a deferral. Scope and evidence requirements are unchanged.
- Preserve real Chromium browser walkthroughs for both assigned matters and all applicable variants on every slice. Reuse the existing ten-matter pack and browser helpers, with desktop and phone-sized views as applicable. Inspect actual rendered results and exercise the relevant adverse path and recovery. Keep named human acceptance and physical qualification distinct.

### 1. Establish the starting point

Read the [work sequence](docs/build_pass/5h/plan.md#work-sequence) in displayed order, the [phase exits](docs/build_pass/5h/plan.md#phase-exits) and the exact [item](docs/build_pass/5h/items.md#reading-an-item). Use the item ID, not its numeric order. Check prerequisites, earlier returns due here, previous failures and the last verified revision. On resuming, reconcile the actual diff and evidence history before continuing.

At entry to an isolated build, verify the [snapshot and starting tree](docs/build_pass/5h/README.md#reproduction) against the detached digests. Follow [S1 before the first edit](docs/build_pass/5h/s1.md#before-the-first-edit), including proof that pilot access and external sends are denied. Thereafter verify the frozen inputs and the authorised chain of changes. These root instructions sit outside the snapshot. Read them separately when using an isolated checkout.

Before coding, give the owner a brief scope statement with item, authority, lead and receivers, intended behaviour, affected paths, exclusions, risks, cost limit, reversal and how success will be observed. Identify the independent reviewer and any named human participants. Stop affected work on missing prerequisites, uncertain isolation or scope drift.

### 2. Derive the acceptance list before seeing candidate output

Use one append-only evidence history outside the frozen packages. Build the expected list from the following sources. Keep the original IDs so omissions can be checked independently.

- From the item, take **Checkout, Build, Boundary, Required observation, Return** and any **Integration returns**. Include both **Accept** and **Exercise**. Trace each applicable numbered [register clause](docs/build_pass/5h/register.md) through architecture, design, owning code and evidence. An enabling item may have no primary FR.
- Apply [C1–C8](docs/build_pass/5h/standards.md#common-rules), named rules and any rules triggered by actual effects. Include handovers, faults, [shared controls](docs/build_pass/5h/controls.md), regressions, relevant journeys, library, quality and operational cases. Check exclusions for absence.
- Read all four [item cases](docs/build_pass/5h/tests.md#test-conditions) and linked requirement cases. List variants separately. Include a permitted control, refusal, interruption and recovery where applicable. Pin expected effects, prohibited effects, fixture, version, thresholds and evidence needed. Have the expectations independently reviewed before implementation.

Never delete, weaken, skip, relabel or regenerate an expected result to fit the candidate. Preserve a superseded expectation with its governing decision. A missing Must remains open. A Should omission requires the prescribed reason and review. A count or a test name alone earns no credit.

### 3. Build the smallest compliant change

Start code-impact analysis with the code graph, then verify against source. If unavailable or stale, explain and use direct inspection. Check both caller and receiver. Show the missing behaviour or original failure safely. For existing compliant behaviour retain evidence and challenge it with a deliberately wrong control. Preserve working code where it meets the contract.

Keep changes cohesive, typed at public boundaries, reversible and within the authorised item. Check authority, inputs, version compatibility, ownership, errors, retries, confidentiality and exact money handling. For a fault inspect related paths, fix affected authorised cases and record any wider work. Reopen dependent checks.

Follow [model work](docs/build_pass/5h/standards.md#model-work). Give NM natural-language goals, evidence, tools and constraints. Keep this engineering checklist and answer keys out of model prompts. Preserve freedom to investigate, distinct independent reading, original inspections, modularity and provider independence. Code controls authority, spending and release. Require [measured benefit](docs/build_pass/5h/plan.md#matched-comparisons) for optional helpers, repeated passes or added infrastructure.

### 4. Verify the actual candidate

| Family | Required observation |
|---|---|
| FT · Functional | Exercise actual behaviour and each relevant clause, including the expected user outcome. |
| ST · Security | Attempt the prohibited effect, inspect data and side effects, then prove the authorised path still works. |
| IT · Integration | Check both contract ends, incompatible inputs, interruption, retries and recovery. Exercise the real connection when due. |
| UAT · User or operator | The named participant performs the task. Record outcome, effort, help, errors and time. UI work requires the owner's browser demonstration. A screenshot or model's prediction cannot stand in for the participant. |

Run the focused cases, affected regressions and applicable engineering and security checks on the exact candidate. Apply [Model or NM](#model-or-nm-find-what-holds-quality-back) to the quality of any work a model does. Apply the phase-batched standard-suite procedure above while retaining the 5H repository and phase gates. Use the project's virtual environment and run `python tools/code_rules.py` before a commit. Follow the [S1 procedure](docs/build_pass/5h/s1.md#work-sequence-after-authority) for the baseline. Record actual selection, environment, skips, failures, calls, elapsed time and cost or verified zero. Preserve first failures, fixes and linked reruns. Never claim a check was run without its evidence.

### 5. Use the browser as a real user on every slice

**Owner instruction, 18 December 2026. The builder must personally exercise the candidate in a real browser before signing off any slice, including internal and enabling work.** Record a separate browser verdict. An automated suite, API response, screenshot, CI pass or someone else's walkthrough alone cannot satisfy this step.

Use the [ten-matter browser pack](docs/build_pass/browser/README.md#walkthroughs). For the current item run both assigned matters, A and B, plus all applicable 5H variants. Take the [expected outcomes](docs/build_pass/browser/matters.md) from the reviewer guide before inspecting results. Record each ID and verdict separately. Keep the answers and [research notes](docs/build_pass/browser/sources.md) outside NM. Use the minimum input the slice supports. S1 stays offline without library access. These practice files are separate from the frozen inputs and cannot count as unseen legal evaluations. A missing or failed required run blocks sign-off.

1. Before coding, name the task, role, starting state, affected path, expected visible outcome and safe failure or recovery. Link them to the slice and case IDs. Use a fresh isolated profile, authorised local candidate, normal entry point and invented data. Never use the pilot or live accounts.
2. Navigate using the controls a person would use. Read the screen, type, click, submit and follow through to the requested outcome. Check wording, focus, progress, usability and the final state. No direct API calls, hidden state edits or forced clicks to bypass the path. Browser automation may drive the gestures. The builder must inspect the actual rendered result.
3. Exercise a relevant adverse path and recovery, then verify the permitted path still works. Where applicable refresh, go back, retry, reopen, switch accounts or interrupt a connection. Check for stale data, wrong-user exposure, duplicate effects and misleading success. Exercise affected viewports and input modes. Preserve separate physical-device obligations.
4. For internal work, follow a real affected user or operator journey and correlate the visible result with independent technical evidence. For S1 use the authorised isolated browser runner and an existing safe journey, then verify the relevant local observations separately. Report exactly what the browser exercised and any substitutes. Do not build a new screen just to pass this check.
5. Record the exact build, browser and version, viewport or device, role, actions, expected and observed outcomes, failures, fixes, fresh rerun and a safe evidence link. Retain a sanitised screenshot or trace where useful and permitted. Recheck affected journeys on the final candidate.

If no relevant browser path can be exercised safely, record **browser pending** with the reason and earliest real opportunity. A failed, blocked, unrelated or missing walkthrough prevents slice sign-off. Preserve technical results separately. The builder's walkthrough supplements the named human UAT and owner's UI demonstration required by 5H.

### 6. Reconcile and challenge before sign-off

Have a reviewer independent of the implementation derive the due cases from 5H, compare the diff and observed results, and try at least one challenge the builder did not select. Inspect changed tests for lost assertions and check for unrequested behaviour. Keep engineering review, NM's legal reading and human acceptance distinct. Report unavailable review as pending.

Compare the expected IDs and variants with the actual evidence. One observation may support several obligations only when the setup and effect match. Score each separately. A due case with missing, skipped, failed, stale or inconclusive evidence blocks completion. Record deviations and reopen affected results after changes. Do not convert a failed investigation into approval of the route.

Where 5H schedules a later real connection, record **pending integration at Sx** with the original case, receiving part, expected effect and return item. Exercise the substitute locally and rerun the adverse case, permitted control and recovery at the real connection. Append the result to the original entry. A runnable test cannot be deferred. A pending return cannot pass an FR, phase or release condition.

### 7. Close only with evidence

Apply [5H completion and recording rules](docs/build_pass/5h/standards.md#completion). For S1 copy the [blank checklist](docs/build_pass/5h/s1.md#acceptance-checklist) into the evidence history. Record explicit disposition of each unavailable historical comparison before sign-off. Record returns at S3, S40 and S14. S1 alone awards no FR credit.

Only commit and push under the appropriate authority. For phase-batched publication, keep local slice verdicts and the final integrated review traceable to the cumulative revision. Verify successful required hosted checks on the **exact pushed revision** and append dated completion entries. Missing, cancelled, skipped or mismatched CI stays pending. Recheck affected cases after a revision changes. Without publication authority report local findings and hold repository completion.

## Evidence and owner report

Keep one record per slice with linked observations. Use it for handover and resumption. Do not create a second copy of the build plan.

| Record | Include |
|---|---|
| Identity | Baseline ID, phase, slice, authority, operator, date, starting and candidate revisions, environment and scoped diff |
| Observation | Case and variant, clause or rule, fixture, expected and actual effects, result, proof link, reviewer and date |
| Browser | User task and role, candidate, browser, steps, visible result, adverse path and recovery, evidence link and verdict |
| Exceptions | First failure, its cause (the model or NM itself, with the test that shows it), fix, retest, omissions, risks, unresolved decisions, affected checks and named returns |
| Decision | Independent challenge, human acceptance, calls, time, costs, reversal evidence, commit, hosted run and dated log |

Report **local**, **browser**, **integrated**, **legal**, **target** and **repository** status separately. Distinguish what passed, failed, remains pending or is outside scope with its reason. State what the user can do, what remains unverified and the next permitted action. Reserve **slice complete** for a reviewed candidate with a passed browser walkthrough, every condition due now met, no unresolved critical loss, required approvals, recorded evidence and repository completion. Name all later returns alongside that verdict. Stop at the authority boundary.

## How to report

Write plainly for the owner, who is learning to be an architect. Explain meaningful changes as you go. Link file and line for claims. Keep commands, script names and raw logs in the evidence. Give the basis and limits of any count. Say what was inaccessible or unassessed. Challenge mistakes respectfully and avoid naming other AI products in comparisons.
