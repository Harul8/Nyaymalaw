# DR-028. NM on its public address early, for those the owner lets in

| | |
|---|---|
| Status | The first line is the owner's, 16 December 2026. The details under "Settled while building it" are Claude's, and the owner can overturn them. Later the same day [DR-029](DR-029-the-local-app-on-the-website.md) took its place for what the website runs and who can come in |
| Changes | 04 Build plan (version 1.5): a new slice, S37, in Phase 1; S17 and S24 have less left to build; sections 4, 6, 7 and 9. Nothing in 01, 02 or 03 changes |
| Raised by | The owner, when S34 was built and waited for its first paid turn |

## The owner's decision

**NM works on its public website, through Cloudflare, before the first paid turn.** The plan had the owner's own sign-in at S17 and the public address at S24.

## The question it raised

NM could be signed in to only with a pretend account, which lets anyone in. On a public address, anyone could have opened matters and spent the owner's money at the AI provider. So the website needs a real way
in before it is of any use, and until joining is built (S24) something has to say who may use it.

## Settled while building it

- **Signing in is through Google,** as the design already says (AD-15; H1, H33). Microsoft stays at S24.
- **Only a person whom the owner has let in gets an account.** The owner names the person's email address on the computer itself. NM keeps no more of it than a keyed fingerprint, from which the address cannot be
  read. Anyone else who signs in is told that NM is not open to new accounts yet, and nothing about them is saved. The list goes when joining comes, at S24.
- **Without Google's registration there is no way in at all.** The page is there, and says so.
- **The pretend sign-in is never on the website.** The website runs from a copy of the saved code, in a folder of its own, and the stand-ins are not in that copy.
- **It has its own store,** apart from the one that NM is built and tested with.
- **It reads the library where it lies.** This computer's disk has no room for a second copy yet (04, section 9), so the website's own copy of the library stays at S17.
- **The pilot's tunnel and its two Windows tasks are used again,** as DR-003 allowed for the tunnel. The tasks had been switched off, and start at sign-in.

## What it does not change

- **No real matter goes into it yet.** Backups, deleting for good and alarms come at S17 to S20, and the first real matters are at S20, as before.
- **The tunnel's provider, Cloudflare, can see what passes** (02, section 9; DR-003), and so can Norton (DR-026).
- **The website is there only while this computer is on, awake and signed in to Windows.**
- **It is not a yes to the first paid turn,** which is still asked for by itself. Once NM holds the key to the AI provider, every message sent on the website is paid for, each turn within its stop.
