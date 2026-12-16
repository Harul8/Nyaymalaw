# NM documents

A clean slate, begun 14 December 2026. The earlier work is kept in `Archived/` for reference only. A piece of it is reused only
where it fits the new design, and each reuse is named where it is made.

## The documents, in the order they are written

| # | Document | Answers | Status |
|---|---|---|---|
| 01 | [Requirements](01_requirements.md) | What NM must do, for whom, how well, and within what limits | Accepted 14 December 2026 (version 1.0); versions 1.1 to 1.15 apply DR-001 to DR-005, DR-007, DR-009 to DR-013, DR-015, DR-018, DR-019 and DR-032 |
| 02 | [Architecture](02_architecture.md) | The parts, how they talk to each other, how they fail and recover, and why | Accepted 15 December 2026 (version 1.0); versions 1.1 to 1.17 apply DR-007 to DR-013, DR-015, DR-017 to DR-019, DR-021, DR-022, DR-025, DR-026, DR-031 and DR-032 |
| 03 | [Design](03_design/README.md) | Each part in detail: its contracts, its data, the words its model is given | Accepted 16 December 2026 (version 1.0, DR-024); versions 1.1 to 1.6 apply DR-025 to DR-027 and DR-030 to DR-032: the method, the shared conventions, the map of hand-overs, the data, the foundation parts (matter store, records, gateway), the turn runner, the engine with its tools (parts 7 to 10), and parts 1 to 4, the web page, the front door, the owner's console and export, the journeys followed through all of them, with DQ-4 to DQ-31 answered; the archive inspected for reuse; and every screen drawn and accepted. No question is open |
| 04 | [Build plan](04_build_plan.md) | The phases and thin slices, each with the checks that show it works | Accepted 16 December 2026 (version 1.0, DR-022); versions 1.1 to 1.9 apply DR-023 to DR-026 and DR-028 to DR-032: seven phases, 39 slices, a simple engine from end to end first. Phase 1 has its go-ahead, 16 December 2026, and is being built (section 11) |
| — | [`decisions/`](decisions/) | One short record per decision: its context, the options, the choice, its consequences | [DR-001](decisions/DR-001-malware-records-backups.md) malware checks, how long records are kept, and backups; [DR-002](decisions/DR-002-architecture-answers.md) the owner's answers to the architecture questions AQ-1 to AQ-9; [DR-003](decisions/DR-003-review-and-tunnel.md) which replies are reviewed, and the tunnel's provider; [DR-004](decisions/DR-004-time-limits-not-reviewed.md) time-limit replies leave the review list; [DR-005](decisions/DR-005-architecture-decisions-accepted.md) the architecture decisions accepted; [DR-006](decisions/DR-006-labels-and-web-search.md) labels and the rules for web search; [DR-007](decisions/DR-007-web-search-on-request.md) web search only when the advocate asks; [DR-008](decisions/DR-008-gateway-shared-code.md) the gateway as shared code; [DR-009](decisions/DR-009-data-decisions.md) the database, locking, web queries in the log, and closing an account; [DR-010](decisions/DR-010-advocates-own-folder.md) the advocate's own folder; [DR-011](decisions/DR-011-engine-decisions.md) keeping a point the reviewer faulted, a tool for dates and amounts, and the web search service; [DR-012](decisions/DR-012-joining-plans-and-payment.md) registration and the profile, the public website, and plans, usage and payment; [DR-013](decisions/DR-013-payment-in-version-2.md) paying online and prices in version 2; [DR-014](decisions/DR-014-archive-carry-overs.md) four things carried over from the archived screens; [DR-015](decisions/DR-015-sign-in-codes-and-allowance.md) email and password, codes by email, and the allowance checked before every model call; [DR-016](decisions/DR-016-owners-console.md) the owner's console: signing in, approvals, joining and plans; [DR-017](decisions/DR-017-export.md) export: its tools, the clean draft, and saying that AI was used; [DR-018](decisions/DR-018-late-papers-restores-last-days.md) a paper read late, deletions after a restore, and the last days on the board (all 15 December 2026); [DR-019](decisions/DR-019-reuse-connections-and-agreeing.md) what is taken from the archive, the case index, connections that nothing opens on the way, and what a user agrees to; [DR-020](decisions/DR-020-defender-on-nms-computer.md) Windows' own Defender on NM's computer; [DR-021](decisions/DR-021-what-windows-may-send.md) what Windows itself may send to Microsoft; [DR-022](decisions/DR-022-build-plan-accepted.md) the build plan accepted, and what NM is written with; [DR-023](decisions/DR-023-simple-engine-first.md) a simple engine from end to end first, then each piece tightened; [DR-024](decisions/DR-024-design-accepted.md) the design accepted, and the go-ahead for Phase 1; [DR-025](decisions/DR-025-looks-that-find-no-news.md) a look that finds no news leaves nothing in the records; [DR-026](decisions/DR-026-norton-until-launch.md) Norton stays until the public launch; [DR-027](decisions/DR-027-graphics-card-and-models.md) searching on the graphics card, and the models confirmed; [DR-028](decisions/DR-028-on-the-website-early.md) on the public address early; [DR-029](decisions/DR-029-the-local-app-on-the-website.md) the website shows the local app as it is; [DR-030](decisions/DR-030-the-public-website-early.md) the public website early, in front of the workspace; [DR-031](decisions/DR-031-email-and-password-first.md) email and password first, built early, and the owner's account carried in; [DR-032](decisions/DR-032-codes-in-version-2.md) codes by email, and a new password for a forgotten one, in version 2 (all fourteen 16 December 2026) |

## The method

1. **Each document traces to the one before it.**
   - Every architecture choice names the requirement or quality it serves.
   - Every design detail names the part of the architecture it belongs to.
   - Every build slice names the design it builds.
   
   A choice that serves no requirement is not made.
2. **One fact, one home.** A fact is written in one document and referred to everywhere else.
3. **Accepted before it is depended on.** The owner accepts a document before the next one relies on it. After that it changes
   only through a decision record, which says what it replaces.
4. **Requirements say what, never how.** "Every reply is independently checked before it is shown" is a requirement. "A
   reviewer agent reads each reply" is an architecture choice, and belongs in 02.

## Inputs waiting for later documents

The design discussion of 14 December 2026 is kept in the appendix of `Archived/docs/architecture/ARCHITECTURE.md`. It covers the
research on how a lead agent and its sub-agents should be built, the proposed agent team, the handshake between agents, silent
failures in the earlier engine, and checkpoints. It is input to 02 and 03, not a decision.
