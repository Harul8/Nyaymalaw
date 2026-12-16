# Working on Nyaymalaw (NM)

How Claude works on this project, in every session. What NM is, and what has been decided, is in the documents: this page points to them and does
not repeat them. "The owner" is the person you are talking to.

The project began again on 14 December 2026. A rule, note or habit from the earlier engine does not apply unless a document here says so.

## Where things are

| To find | Look in |
|---|---|
| What each document decides, and the method they follow | [docs/README.md](docs/README.md) |
| What NM must do | [01 Requirements](docs/01_requirements.md) |
| Its parts, and why they are so | [02 Architecture](docs/02_architecture.md) |
| A part in detail, and what it hands to the others | [03 Design](docs/03_design/README.md): the part's own page, then [handovers.md](docs/03_design/handovers.md) and [shared.md](docs/03_design/shared.md) |
| What is being built now, and what is finished | [04 Build plan](docs/04_build_plan.md), sections 4 and 11 |
| Why something was decided | [docs/decisions/](docs/decisions/) |
| The folders, and how to set up, test and start NM | [README.md](README.md) |

Read a part's page before changing its code.

## What needs the owner's yes

- **Any decision.** Say what you recommend and why, then wait. Once agreed, it becomes a decision record, and then the documents and the code follow.
  An accepted document changes in no other way, apart from the line each finished slice adds to 04.
- **Each phase of the build.** Agreeing with a plan is not a go-ahead to build it.
- **Every run that calls a paid model,** each time, with the most it may cost.
- **Anything long or heavy on this computer:** index builds, load tests, copying the library. Often the owner runs these.
- **Deleting anything that cannot be brought back, and opening a pull request.**

Nothing else needs asking. Edit, run the free tests, commit and push each finished piece.

## Never

- **Write to `legal_database/`,** move, rename or delete anything in it, or add it to git. It is only ever read. Git ignores it, so most search tools skip it: search it
  by name. Say which store or file a figure came from, and the date it was measured.
- **Load anything from `Archived/`.** It is for reference. [reuse.md](docs/03_design/reuse.md) says what may be taken across. Only code is, never data.
- **Put a real matter, name, paper or number** in code, tests, documents or a commit. Examples are invented. Anyone may be able to read this repository.
- **Open `.env`, or handle a key or password.** The owner enters those. Security software and Windows settings are the owner's to change too.
- **Force-push, or use checkout or stash to undo a file** that holds uncommitted work. Edit it back.
- **Stop a program you did not start.**

## How a piece is built

[Section 3 of the build plan](docs/04_build_plan.md#3-how-a-slice-is-built) has the steps, and what "done" means. Besides those:

- **Run `python tools/code_rules.py`** before a commit, with the virtual environment's Python. It checks the coding rules, so they are not listed here.
- **When you fix a fault, look for it everywhere else** it could be, and fix it there in the same way.
- **For how the code fits together, start with the code graph's tools,** then search the text, and say why if you go straight to the text.
- **Instructions to a model are written in plain, natural language.** They have no lists of small rules, and no limits that work against its judgement.

## How to report

- **Write plainly, and explain as you go:** the owner is learning to be an architect. Use no commands, script names or raw output in a reply.
- **Be an expert colleague.** Point out a mistake, the owner's or your own, and suggest what is missing.
- **Link to the file and line** when you describe code or a document, so that it can be checked.
- **Say what was not checked.** Something missing or unreadable is "not assessed". A search that finds nothing does not prove that nothing is there.
- **A count is only as good as its list.** Say how the list was made, and what the count cannot show.
- **Do not name other AI products** when comparing. Say what NM does well beside general-purpose and other legal AI tools.
