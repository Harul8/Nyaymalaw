# DR-024. The design accepted, and the go-ahead for Phase 1

| | |
|---|---|
| Status | Accepted by the owner, 16 December 2026 |
| Changes | 03 Design, draft 0.38 to version 1.0, in all its files. 04 Build plan, version 1.1 to 1.2: its status |
| Raised by | [DR-022](DR-022-build-plan-accepted.md), "Found while planning": a document is accepted before the next one relies on it |

## The owner's decisions

1. **03 Design is accepted as version 1.0,** in all its files. The words of each file are those of its last draft, unchanged. From now on a file changes only through a decision record, and its version goes up by one step.
2. **Phase 1 of the build plan may be built** (S1 to S3, then S34 to S36). Each finished slice is reported, each paid run is asked for first, and everything waits at Gate 1.

## What this does not settle

The settings in 03 stay what it calls them: assumptions, each with how it will be measured. A measured figure takes the place of a guess in the slice that measures it, and the slice's line in 04 says so.

## Consequences

- If building shows that the design is wrong, that piece of work stops, and the change comes through a decision record (04, section 3).
