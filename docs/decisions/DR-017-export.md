# DR-017. Export: its tools, the clean draft, and saying that AI was used

| | |
|---|---|
| Status | Accepted by the owner, 15 December 2026 |
| Changes | 02 section 9 (version 1.9): LibreOffice joins what runs on NM's computer. 03 Design: [part-04-export.md](../03_design/part-04-export.md); [part-01-web-page.md](../03_design/part-01-web-page.md), section 7; [part-05-matter-store.md](../03_design/part-05-matter-store.md), H47; [part-09-paper-reader.md](../03_design/part-09-paper-reader.md), section 3.2; [data.md](../03_design/data.md), section 5.1. 01 does not change. |
| Raised by | 03 Design draft 0.27, as DQ-18 to DQ-20, while export was written |

## Context

FR-28 and FR-47 ask for Word files and PDFs, and FR-45 for drafts in the advocate's own template. No accepted document named a tool for
either. A draft's file holds the document alone, so its sources and NM's doubts are seen only on NM's screen. And the Supreme Court has
published draft regulations that would have advocates declare the use of AI.

## The owner's decisions

1. **The tools** (DQ-18). Word files are written, and templates filled, with python-docx. PDFs are made from those Word files by
   LibreOffice, on NM's own computer. The paper reader uses LibreOffice too, to find where a Word file's printed pages fall.
2. **The clean draft only** (DQ-19). A draft is downloaded as the document alone. There is no second copy with the sources and doubts in
   Word's margin.
3. **A draft says nothing about AI; NM tells the advocate** (DQ-20). Nothing in the file, seen or hidden, says that NM helped to write it.
   With every download of a draft, the page says: *"Check every fact and authority before you use this. A court may require you to
   declare that AI was used."*

## What was not taken

**For 1,** the other ways to make a PDF:

| Way | Why not |
|---|---|
| Microsoft Word, already on this computer | Microsoft [does not support](https://learn.microsoft.com/en-us/office/client-developer/integration/considerations-unattended-automation-office-microsoft-365-for-unattended-rpa) Word running with no one at the screen. It can stop and wait for a click that never comes |
| The browser's own print, as the archive did | The PDF would not follow the advocate's template, would look different on each phone and computer, and could not be checked or kept |
| Word files only | FR-28 asks for a PDF |

**For 2:** a checking copy, proposed so that a draft could be checked away from NM: the same draft with each source, concern and note as a
comment in the margin. It would have needed a new requirement. Its risk was being filed by mistake.

**For 3:** a line at the end of every draft, which the advocate could delete. It is harder to overlook, but it puts words the advocate did
not ask for into a document for filing, and it would not be the certificate the draft regulations ask for.

## What the decisions rest on

- **python-docx** has the [MIT licence](https://pypi.org/project/python-docx/), and opens an existing Word file keeping what is in it.
  **LibreOffice** [may be used by businesses without paying](https://www.libreoffice.org/faq/) and
  [can convert a file with no window](https://help.libreoffice.org/latest/en-US/text/shared/guide/start_parameters.html). Neither has been
  tried yet with a real template.
- **The draft regulations** ([as published for comment](https://allahabadhighcourt.in/Final_draft_with_Notice_v2.pdf), June 2026, read on
  15 December 2026). Regulation 43 would have an advocate who uses AI to prepare a pleading disclose it when filing, by "a duly executed
  declaration or certificate" in a set form. The court could also ask which AI was used, how far, and how the result was checked. They
  come into force only on dates that the Chief Justice of India and each High Court's Chief Justice notify.
  [A tracker last updated on 3 December 2026](https://lawgix.tech/blog/ai-rules-indian-courts/) found no such notification, and no High
  Court rule in force that asks this of advocates.

## What it replaces

In 02, the list in section 9. In 03, the proposals of draft 0.27: the checking copy is removed from export, the matter store's card and
the data.

## Consequences

- **The screen is the one place to check a draft.** There the sources stand beside it, and the page counts what is still open before the
  download: blanks, passages withheld, the reviewer's concerns, and research that was not complete. Once the file is downloaded, it
  carries only its highlighted blanks and gaps.
- **LibreOffice is one more program to install and keep up to date.** It is not a processor under FR-35, because nothing leaves the
  computer. The firewall keeps it from the internet, and the health check sees that it works.
- **A line in a PDF may break in a different place than it does in Word.**
- **If the regulations come into force,** the sentence is made exact by a decision record. NM can draft the certificate like any other
  document. Until then, the owner watches for the notification.
