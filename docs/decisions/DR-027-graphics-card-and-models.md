# DR-027. Searching on the graphics card; the models confirmed

| | |
|---|---|
| Status | Accepted by the owner, 16 December 2026. The details under "Settled while writing it in" are Claude's, and the owner can overturn them |
| Changes | 03 Design (version 1.3): [part 10](../03_design/part-10-authority-sources.md), section 2 (version 1.1). It adds to DQ-25 ([DR-019](DR-019-reuse-connections-and-agreeing.md)). It changes nothing in AD-3 or AD-17 of 02, and says so |
| Raised by | The owner, during S34 |

## The owner's decisions

1. **NM uses the computer's graphics card for searching, and wherever else it is useful.**
2. **The latest Luna is the model for everything. Terra reviews, sparingly, the critical pieces only.**
3. **NM uses the key to the AI provider that the owner already has** in a file of settings on this computer.

## What was measured

On the owner's computer (an NVIDIA RTX 4060 for laptops, with 8 GB of its own memory), on 16 December 2026, with eight questions of law asked three times each:

| What | On the processor | On the card |
|---|---|---|
| Turning a question into meaning | 0.055 seconds | 0.009 |
| Searching 351,184 passages of Acts by meaning | 0.047 | 0.003 |
| Searching 990,668 passages of judgments by meaning | 0.131 | 0.009 |
| Eight questions at once, all of it | 1.9 | 0.2 |

- **The results are the same.** For every question, and with the search narrowed to a court and years, the first 100 passages were the same ones in the same order.
- It takes 4.1 GB of the card's memory.
- **What it is worth.** One search was already fast beside a call to a model, which takes many seconds. The card matters when several search agents, or several advocates, search at the
  same time (S10, S32).

## Settled while writing it in

- **A computer without such a card works all the same,** on its processor. If the card fails during a search, the processor finishes it, and the failure is recorded. So a restore to another
  computer (S32) does not depend on the card.
- **How the two agree exactly.** The card keeps the passages' numbers at half their size, to save its memory, and only chooses the likeliest 200. Those are then compared at full size.
- **"Wherever it is useful" is, for now, only the search.** Nothing else in NM runs a model on this computer: reading scans, translating and hearing voice notes are the provider's work (AD-17, AD-18). A
  part that comes to run one here uses the card in the same way.
- **The models are as AD-3 and AD-17 already say.** The newest of each, on the provider's own pages on 16 December 2026, are GPT-6 Luna and GPT-6.1 Terra, and both are in the gateway's list. Terra is first
  called at S11, and only for the replies that FR-25 names.
- **How the key is taken.** The owner starts the installation's own step, which reads that one line from the file and keeps the key as part 11, section 2, says: protected by Windows, and in no record, log
  or file of the code. The key is not shown, and the file is left as it was. Claude does not open the file.
- **One package fewer than DQ-25 named.** `sentence-transformers` is not needed: the model gives the same numbers without it.
