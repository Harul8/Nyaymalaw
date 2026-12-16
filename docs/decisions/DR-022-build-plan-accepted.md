# DR-022. The build plan accepted, and what NM is written with

| | |
|---|---|
| Status | Accepted by the owner, 16 December 2026 (BQ-1 to BQ-6). The details under "Settled while writing it in" are Claude's, and the owner can overturn them. |
| Changes | 04 Build plan, draft 0.1 to version 1.0. 02 Architecture, version 1.12 to 1.13: a new decision, AD-21, and section 10. 03 Design, draft 0.37 to 0.38: [part-09-paper-reader.md](../03_design/part-09-paper-reader.md), section 3.1. |
| Raised by | [04 Build plan](../04_build_plan.md), draft 0.1, section 10 |

**This is not a go-ahead to build.** The owner gives one for each phase (decision 2 below), and none has been given yet.

## Context

01, 02 and 03 say what NM must do, what its parts are, and what each part does. They do not say in what order the parts are built, or what the owner's go-ahead covers. Nor did any of them say what language NM is
written in. 04 proposed the order, and asked six questions.

## The owner's decisions

| # | Question | Decided |
|---|---|---|
| 1 | BQ-1 | **The heart comes before the doors.** Reading papers, finding the law and advising are built and measured before sign-up, the console and the public website. |
| 2 | BQ-2 | **A go-ahead covers one phase.** Within it, each finished slice is reported, the owner can stop or change it at any time, and the next one begins. At the gate everything waits. Each paid run is still asked for. |
| 3 | BQ-3 | **Phase 2 may cost at most US$8 in paid model calls.** At each gate the owner sets the next phase's limit from what was measured. A run that would pass the limit is not started. |
| 4 | BQ-4 | **NM is measured on three invented matters in Phase 2, then on three real ones of the owner's in Phase 4.** Claude drafts each matter and its answer key. The owner, or an advocate the owner trusts, corrects the key before NM sees the matter. |
| 5 | BQ-5 | **NM is written in Python,** with FastAPI for the web server. Its screens are plain web pages with a little script, and no larger toolkit. Every outside package is fixed to one exact version, with a note saying why NM needs it. |
| 6 | BQ-6 | **NM opens to a few invited advocates first,** for about a month, with new accounts a day set low, and then to all. |

## What was not taken

| The other way | Why not |
|---|---|
| Sign-up and the website first | Everything would rest on advice that nobody had seen yet |
| A go-ahead for each slice | The work would wait 33 times. The owner can still stop it at any slice |
| Real matters from the start | Locking, deleting, backups and alerts would all have to come before the heart could be measured |
| A larger toolkit for the screens, such as React | A second language, and several hundred more packages to keep safe, for screens that are already drawn as plain pages |
| Opening to everyone at once | The first mistakes would be found by many people together, and before one month's bill had been seen |

## Settled while writing it in

- **NM has a copy of Python of its own,** in one exact version, installed with it. On this computer the pilot once ran on another program's copy, and that copy lost files more than once (noted in December 2026).
- **The limit in decision 3 is for the whole phase,** not for one run. What each run cost is reported with the slice.

## Found while planning

**The change from Norton to Defender is needed earlier than DR-020 says.** DR-020 asks for it before any real matter. But Norton opens the connection to the AI provider, and NM refuses a connection that something else has opened
(DR-019). NM would therefore refuse its very first real call, in slice S5, even on an invented matter. DR-020's decision stands; only its date moves.

**03 Design is still marked a draft.** Its questions and its screens have each been accepted, one by one, but the document as a whole has not. The method says that a document is accepted before the next one relies on it. So the owner is
asked for that before the first slice is built.

## What it replaces

| Where | It said | It says |
|---|---|---|
| 02 section 10; 03 part 9, section 3.1 | Defender takes Norton's place, and Windows' diagnostic setting is changed, before any real matter is worked on | Both are done before NM's first real call to the AI provider (04, slice S5) |
| 02 | Nothing about the language | AD-21 |

## Consequences

- **04 changes only through a decision record from now on,** apart from the line a finished slice adds to it.
- **For the first five phases only the owner can use NM.**
- **The owner has steps that wait on other people,** and are best begun early (04, section 7): a lawyer, people who read each script, and an advocate to correct the answer keys.
