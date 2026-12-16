# Nyaymalaw (NM)

A clean slate, begun 14 December 2026.

- `docs/` holds the documents: [the requirements](docs/01_requirements.md), the architecture, the design and
  [the build plan](docs/04_build_plan.md). [docs/README.md](docs/README.md) explains the order and the method.
- `nm/` is NM itself, with one folder for each part of the architecture, and `nm/shared/` for what they all agree on.
- `tests/` holds its tests. They call no model, cost nothing, and reach nothing outside the computer.
- `tools/` holds what is used to build NM and is no part of it, such as the check that reads NM's own code.
- `operations/` holds what Windows starts by itself on the owner's computer.
- [CLAUDE.md](CLAUDE.md) says how Claude works on this project.
- `Archived/` holds all earlier work, for reference only. Nothing is loaded from it. A piece that is reused is named in
  [docs/03_design/reuse.md](docs/03_design/reuse.md), and in the file it went into.

## On a new computer

    python -m venv .venv                                                        (Python 3.12.14)
    .venv\Scripts\python -m pip install -r requirements.txt -r requirements-tests.txt
    .venv\Scripts\python -m pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cu130 --force-reinstall --no-deps
                                                                                (only with an NVIDIA graphics card: about 2 GB, and searching is ten times faster)
    .venv\Scripts\python -m playwright install chromium
    .venv\Scripts\python -m pytest                                              (the tests)
    .venv\Scripts\python -m nm.installation                                     (makes NM's store, once)
    .venv\Scripts\python -m nm.installation --key openai --from .env            (gives NM its key to the AI provider, from your own file of settings; or
                                                                                without --from, it asks for the key)
    .venv\Scripts\python -m standins.start                                      (NM, at http://127.0.0.1:8080, with a pretend sign-in and a pretend AI)
    .venv\Scripts\python -m standins.start --paid                               (the same with the real AI and the real library: every message is paid for)

## On the website

https://nyaymalaw.in opens on the public pages, and *Sign in* leads to the workspace, at `/app`
([DR-030](docs/decisions/DR-030-the-public-website-early.md)). It is the local app as it is, with its pretend sign-in and pretend AI, and a store of its own in `NM-website-data`
([DR-029](docs/decisions/DR-029-the-local-app-on-the-website.md)). Two Windows tasks start it at sign-in: "NM pilot server", which runs
`operations/pilot.ps1`, and "NM pilot tunnel". To bring newer code to it, stop the first and start it again.
