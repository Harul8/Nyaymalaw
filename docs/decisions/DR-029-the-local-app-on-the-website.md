# DR-029. The website shows the local app as it is

| | |
|---|---|
| Status | Accepted by the owner, 16 December 2026. The details under "Settled while doing it" are Claude's, and the owner can overturn them |
| Changes | 04 Build plan (version 1.6): S37, S17 and S24; sections 4, 7 and 11. It takes the place of [DR-028](DR-028-on-the-website-early.md) for what the website runs and who can come in |
| Raised by | The owner, when the website was up and nobody could sign in to it yet |

## The owner's decision

**The public website is the local app, as it is, with no code added but the connection through Cloudflare.** So it has the pretend sign-in and the pretend AI, as on the owner's computer.

## What this means

- **Anyone who finds the address can come in,** as one of the two pretend advocates, and reads whatever anyone else wrote as that one. So only invented things are written there.
- **It costs nothing.** Its replies come from a stand-in, and say so. No AI model reads what is written.

## Settled while doing it

- **The website never runs with the real AI while its sign-in is pretend.** Any stranger could then spend the owner's money. It changes to the real AI only together with a real sign-in, at S17.
- **It has a store of its own,** so that nothing written on the owner's computer can be read on the website.
- **It runs from the project's own folder,** started by one short file (`operations/pilot.ps1`). Newer code reaches visitors when its Windows task is stopped and started again, or when Windows is. The separate copy that
  DR-028 described, and the tool that made it, are taken out. They come back in their full form at S17.
- **Signing in with Google, and the list of those let in, stay in the code, unused.** The plan needs them at S17, and they are tested.
