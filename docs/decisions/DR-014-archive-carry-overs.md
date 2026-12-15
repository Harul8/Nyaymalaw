# DR-014. Four things carried over from the archived screens

| | |
|---|---|
| Status | Accepted by the owner, 15 December 2026. Decision 3 was later changed by [DR-018](DR-018-late-papers-restores-last-days.md): the board shows only the last days that still hold. |
| Changes | 03 Design only: [part-01-web-page.md](../03_design/part-01-web-page.md), sections 3, 6, 11 and 15; [handovers.md](../03_design/handovers.md), H53; [data.md](../03_design/data.md), the signed-in session. 01 and 02 do not change. |
| Raised by | 03 Design draft 0.13, as DQ-10, after the owner asked that anything in the archive that could make the screens better be proposed |

## Context

The archived screens had four things that 01 does not ask for. Each fits the new design without changing 01 or 02.

## The owner's decision

All four are kept:
1. **Dictation in the message box.** The microphone records, the approved speech model (02 AD-18) turns the recording into words,
   and the words appear in the box for the advocate to correct before sending. It is a model call through the gateway like any
   other (H53). Only the archive's first mode is kept, in which the words appear when the advocate stops speaking. The live mode,
   which streamed the voice while the advocate spoke, is left out.
2. **"How NM checked this reply,"** folded under each reply. It says what code checked, whether Terra reviewed the reply, and
   whether any research was not completed. It shows only what is already saved with the reply (H26).
3. **Time limits on the board.** Beside the disputes, each last day code worked out (H50), with its working, nearest first.
4. **Signed-in devices on the profile.** The user sees each device signed in to their account, and can sign one out.

## What it replaces

Nothing in 01 or 02. In 03:
- **Part 1:** each of the four takes its place in the screens of section 3, with Playwright scenarios in section 11.
- **The map:** H53, *dictate a message*, is no longer a proposal. Its card is written with part 2.
- **The data:** the signed-in session also records the browser and system it was signed in from, as the browser names them, so
  the profile can show which device is which.

## Consequences

- **Dictation sends the advocate's voice to the AI model provider,** which is already approved for voice notes (FR-35). The
  privacy notice says so. The outgoing-data log records each recording by its size and time, never its words.
- **The fold costs nothing to work out.** It reads what the reply already records.
- **The board's time limits are code's own dates,** each with its working, so they can be checked like any C label.
- **Device names are what the browser reports,** such as "Chrome on Windows". They are kept only while the session lasts.
