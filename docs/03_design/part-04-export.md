# 03 Design: part 4, export

| | |
|---|---|
| Status | Draft 0.1, for the owner's review. Asks DQ-18 to DQ-20 (section 11) |
| Date | 15 December 2026 |
| Part of | [03 Design](README.md) |
| Built on | 02 section 3 (part 4) and section 8; AD-5, AD-14; [DR-010](../decisions/DR-010-advocates-own-folder.md), [DR-011](../decisions/DR-011-engine-decisions.md) |

*Why this part exists: an advocate's work leaves NM as a file. A draft is corrected in Word, signed and filed; a reply is printed,
or sent to a senior. Once it is a file, nothing on NM's screen can warn about it any more. So the file must carry the same words,
show what is missing, and say nothing NM did not say.*

## 1. Purpose

- **It owns:**
  - turning a reply or a draft into a Word file or a PDF (FR-28, FR-47);
  - laying a draft out in the advocate's own template, where they gave one (FR-45, FR-69);
  - what a file shows of NM's sources, blanks and notes, and what it leaves out;
  - checking that the file says exactly what was saved.
- **It never:**
  - changes the words. It sets them out, and nothing more (02 section 3);
  - calls a model, or sends anything out of NM. A download costs the advocate none of their allowance;
  - sends a file to anyone. It gives it to the advocate, who decides what becomes of it;
  - changes the advocate's template. It works on a copy.
- **It runs in the web server,** and is reached only through the front door (part 2).

## 2. Cards

**H9. Download**

| | |
|---|---|
| Used by | Web page, through the front door |
| Purpose | Give the advocate a reply or a draft as a file they can keep, print, correct or send. |
| Input | All strict. *Make:* the matter; the reply; for a draft, which of the reply's drafts; which file: *the reply*, *the draft* or *the checking copy* (section 3.3); *Word* or *PDF*; the request number. *Fetch:* the export's identifier. |
| Task | *Make:* 1. If this file was already made from this reply, by this version of export, gives that one again. 2. Reads the reply, its sources and the template (H44, H23). 3. Lays out the Word file (sections 3.1 to 3.4). 4. Reads the file back and compares its words with those saved (section 3.5). 5. For a PDF, makes it from that Word file (section 3.6). 6. Saves the file with the matter (H47). *Fetch:* gives the saved file. |
| Output | *Make:* the export's identifier; the file's name; and what the advocate should know: whether the template was used, and if not, why; and any words standing in the template's header or footer. *Fetch:* the file, to save and never to open inside NM's page ([part-02-front-door.md](part-02-front-door.md), section 3.6). |
| Failures | `export.failed`, `export.pdf_failed`, `export.template_not_used`; those every store card can give. |
| Side effects | The file is kept with the matter. Nothing else changes. |
| Bound | 5 seconds for a Word file, 60 seconds for a PDF. Assumptions, to be measured. |

*Why two calls, make and fetch:* making a file can fail, or can need something said about it. A browser that is already saving a
file has nowhere to say it. So the page is told first, and then fetches.

**Cards it uses:** H23 (what each label stands for), H34 (events), H44 (the reply, and the template's file), H47 (saving).

## 3. Stages and rules

### 3.1 What the lead's writing looks like in a file

The lead writes plainly, with the light marks for headings, lists, tables and bold that models use unasked. What each mark means is
in [shared.md](shared.md), section 9, because the page and the file must read them alike. In a Word file:

- **Each kind of text gets a real Word style:** heading, ordinary text, list, table, quotation. The advocate can then change every
  heading at once, as in any Word file of their own.
- **Paragraph numbers are Word's own,** so they follow when the advocate adds a paragraph. Where Word would show a different number
  from the one the lead wrote, the lead's is kept as typed.
- **Words in Hindi, Telugu or Urdu,** which appear in quotations (FR-38), get a font that has their script, and Urdu runs from right
  to left.

### 3.2 A reply as a file (FR-28)

It holds, in this order:
1. the matter's name, and the date and time of the reply;
2. FR-58's note, for a user who has not stated that they are an advocate;
3. the reply, its citations written out as on the screen (AD-5);
4. code's notes, each beside the point it concerns: what was not fully searched, what was withheld, and the reviewer's concern;
5. **Sources.** Each source once, with the passage relied on, word for word. A translated page gives the original and NM's
   translation. A web result is marked as found on the web and not held law. A date or a sum gives code's working;
6. **How NM checked this reply,** the same lines as on the screen (DR-014).

*Why the sources are at the end:* on the screen a citation opens its passage. On paper nothing opens, so the passage has to travel
with the reply, or the reader cannot check it.

### 3.3 A draft as a file (FR-45 to FR-47)

**The draft** is the document itself, ready to be corrected and signed:
- **The draft's words only.** What the lead said about the draft stays in the conversation.
- **No labels, and no list of sources.** One safeguard: the lead names each authority in the draft's own words, as a court document
  does. Code looks in the paragraph for that name: the Act and the section, or a party's name or a citation, as the held record gives
  them. Where it is not there, code writes the citation out in the label's place. So an authority is never lost with its label.
- **Each blank** (FR-46) is shown in square brackets and highlighted, for example *[date the notice was received]*.
- **A passage NM withheld** (FR-25) leaves a highlighted gap that says so. It never just disappears.
- **FR-58's note** stays at the top, for a user who has not stated that they are an advocate.
- **Nothing else.** The reviewer's concerns and the notes on research do not go into a document that may be filed.

**So that a clean file hides nothing,** the page says before the download what is still open: how many blanks there are, how many
passages were withheld, how many concerns the reviewer raised, and what was not fully searched. Each one leads to its place. It
never stops the download, because the advocate decides.

**The checking copy** (proposed, DQ-19) is the same draft with Word's own comments in the margin. Each fact and each authority has
its source and the passage relied on; each concern and each note stands beside the words it is about. It is for the advocate, or a
junior, to check the draft away from NM. Its first line and its file name both say *checking copy*, so that it is not filed by
mistake.

### 3.4 The advocate's template (FR-45, FR-69)

The lead names the template it drafted in: one of the matter's papers, or a file in the advocate's own folder. The lead follows its
form and wording. Export gives the draft its look.

1. **Export starts from a copy of the template.** Page size, margins, letterhead, header, footer, fonts and styles stay as they are.
2. **The template's own words are taken out of the body,** and the draft's words put in. A logo at the head of the body stays.
3. **Each paragraph of the draft takes the look of the template's paragraph it corresponds to:** the one with the same words, such as
   *IN THE HIGH COURT OF…* or *PRAYER*, or else the one in the same place in the order. The court's name then comes out centred and
   the prayer underlined, because that is how the template has them. Code does this by comparing the two texts. No model is asked.
4. **What must not travel is removed** from the copy:
   - tracked changes, comments and hidden text;
   - the author's and the firm's names in the file's hidden properties;
   - macros and embedded files;
   - anything that would make Word fetch something from elsewhere when the file is opened.

   *Why:* a template is often last year's petition. Its leftovers can name another client.
5. **The header and footer are kept, and their words are shown to the advocate** with the download: *"These words come from your
   template: …"* They may hold an old case number, and neither the lead nor export can tell.

**When the template cannot give the look,** the file is made in NM's plain layout, and the advocate is told why
(`export.template_not_used`). That happens when:
- it is a PDF, a scan or a photograph, whose form the lead can follow but whose look cannot be copied;
- it is damaged or locked;
- it has been removed from the folder since the draft was written.

**NM's plain layout** is used where there is no template. A draft is laid out as court papers commonly are (section 5); a legal
notice or a letter the same way, without the court's heading. Top headings are centred. Anything finer is the advocate's to do in
Word, or to give NM once as a template.

### 3.5 The words are checked after the file is made

- **Code opens the finished Word file, reads its words, and compares them with the saved ones.** Only what this section says may
  differ: marks turned into styles, labels written out or left out, code's notes, and what the template's header and footer hold.
- **If anything else differs, no file is given** (`export.failed`). A missing paragraph in a petition is worse than no petition.

### 3.6 The PDF (DQ-18)

- **A PDF is made from the checked Word file,** so the two look alike, and there is one layout to get right. A line may
  break in a different place than it does in Word.
- **It is made on NM's computer** by a converter that runs as a separate program. Nothing leaves NM.
- **The converter is kept in a small space:** for export, it opens only files that export has made and cleaned; it runs with no
  window and no macros, in its own settings folder; the computer's firewall does not let it reach the internet; and it is stopped
  if it passes its time.
- **One PDF is made at a time.** Others wait their turn, and the page shows that the file is being made.

### 3.7 Names, and what the file says about itself

- **The file's name** is the matter's name, what it is, and the date: *Rao v. Rao - Writ petition - 15 Dec 2026.docx*. Characters
  that a computer does not allow in a name are left out. The name goes only to the advocate's browser, never into a web address or an
  event.
- **Hidden properties.** The author is left empty, for the advocate's own Word to fill in. Nothing hidden in the file speaks of NM or
  of the matter.
- **Whether a draft says that NM helped to write it** is for the advocate, not for NM (DQ-20).

### 3.8 What is kept

- **Each file made is kept with the matter,** locked, and is deleted with it ([data.md](data.md), section 5.1). A saved reply never
  changes (FR-31), so asking again gives the same file.
- **When NM's layout is improved,** the next request makes a new file. The old one stays as the record of what was given.
- **What the advocate changes in Word is theirs.** NM does not see it unless they send it back as a paper.

## 4. Failures

| Code | When | What happens |
|---|---|---|
| `export.failed` | The Word file could not be made, or its words did not read back the same | No file. The advocate is told that the reply itself is safe, and can try again; the owner is emailed |
| `export.pdf_failed` | The converter failed, or passed its time | The Word file is offered instead; the owner is emailed if it repeats |
| `export.template_not_used` | The template cannot give its look (section 3.4) | The file is made in NM's plain layout, and the advocate is told why |
| Store codes | The reply or the template cannot be read, or the file cannot be saved | As part 5 says. A file that could not be saved is not given |

**Its health check (H36).** Each time, it sees that the converter is there to be started. Once a day, and whenever NM starts, a
one-page file kept for this is made into a Word file and a PDF, and read back.

## 5. Settings

| Setting | Starting value | Why | Measured by |
|---|---|---|---|
| A draft in NM's plain layout | A4; Times New Roman 14; line spacing one and a half; quotations in 12, single spaced; margins 4 cm left and right, 2 cm top and bottom | What the Supreme Court's circular of 5 March 2020 asks of papers filed there, [as LiveLaw quotes it](https://www.livelaw.in/amp/top-stories/sc-filings-to-be-in-a4-size-paper-with-both-sides-printing-from-april-1-153744). The circular itself, and whether it still stands, must be checked before this is built. Other courts have their own rules, which the advocate's template meets | What advocates change first in Word |
| A reply's layout | A4; an 11-point text font that comes with Word; margins 2.5 cm | A working paper, easy to read and to annotate | The owner's review of a sample |
| Fonts for Hindi, Telugu and Urdu | Chosen from those that come with Windows | The advocate's computer must have them too | Sample pages, read by someone who reads each script (with D-5) |
| How a blank is marked | Yellow highlight | It shows in Word and when printed | The owner's review of a sample |
| Longest time to make a file | 5 seconds for Word, 60 for a PDF | Long drafts, and others waiting | Times recorded for each file |
| PDFs made at one time | 1 | The converter is heavy, and downloads are few | How long files wait, in the load test |

## 6. Running it alone

- **What it needs:** the matter store's stand-in, holding one matter with a full advice, a chronology with a table, a draft with
  blanks, and a set of templates; and a stand-in converter that can be told to work, fail or hang.
- **The stand-in it offers:** gives a small set file for each request, and can be told to answer with each of its codes. The front
  door and the page are tested against it.

## 7. Tests

- **The same words.** A set of replies and drafts, with every kind of heading, list, table and quotation, is made into files and read
  back. Not a word differs. A word removed on purpose from a finished file is caught, and no file is given.
- **No label gets out.** No file of any kind contains one. A draft whose paragraph names its judgment shows it once; one that does not
  name it gets the citation written out.
- **Blanks and gaps.** Each blank and each withheld passage is highlighted in the draft, and the page's count before the download
  agrees with the file.
- **The draft is clean.** A draft with concerns and research notes: none is in the draft's file, all are in the checking copy, and the
  page names them before the download.
- **FR-58's note** is in every file of a user who has not stated that they are an advocate, and in none of an advocate's.
- **The template.** Templates written for the test in the forms advocates use: a letterhead, a writ petition, a plaint, a form
  with blanks. Page, margins, header and footer are unchanged, and the court's name, the headings and the prayer look as they do
  in the template.
- **Nothing left over.** A template is loaded with another client's name in a tracked change, a comment, hidden text, the hidden
  properties and an embedded file, and with a picture fetched from a website. The name is nowhere in the finished file, and opening
  the file fetches nothing.
- **Each template that cannot be used** gives the plain layout and its reason.
- **PDF.** It shows the same text in the same layout as the Word file. Hindi, Telugu and Urdu quotations are read by someone who reads them. A converter that
  hangs is stopped at its time, the Word file is offered, and the next PDF is made.
- **Whose file it is.** Another account's request for the reply, or for the finished file, gets "not found".
- **Pressed twice,** one file is made.
- **Opened in Word.** The sample files open in Microsoft Word with no repair message. Checked by hand once for each layout.

## 8. Reuse

02 section 12 names nothing for export. Looking for this part's work in the archive found two pieces that it did not list. The reuse
file inspects both, and neither is taken before then (AD-14):
- [`core_engine/research_note.py`](../../Archived/nm/core_engine/research_note.py) (429 lines) turned a saved answer into a Word
  file, with its sources quoted at the end. Its layout and its rule that the same answer always gives the same file are worth keeping.
  It wrote files from nothing, and cannot open a template. Its PDF was the browser's own print.
- [`open_matter/document_local.py`](../../Archived/nm/open_matter/document_local.py) (from line 141) checks that a Word file is
  sound before it is opened. A template needs the same check, and so does the paper reader.

Filling a template, the checking copy, the read-back and the converter are new.

## 9. Done

The part counts as built when:
- its card works as written, checked on both sides;
- the tests above pass, *the same words* and *nothing left over* above all;
- the owner has seen a sample of each file, in Word and on paper: a reply, a draft in the plain layout, a draft in a template of
  theirs, and, if DQ-19 is accepted, a checking copy.

## 10. Traces

| Requirement or decision | Where |
|---|---|
| FR-11, FR-44, AD-5 | Sections 3.2 and 3.3: citations written out, and never lost with a label |
| FR-14, FR-25, DR-011 | Section 3.2 (notes in a reply); section 3.3 (told before the download; the checking copy) |
| FR-24 | Sections 3.5 and 4: no file that was not checked and saved |
| FR-28 | Section 3.2; section 3.6 |
| FR-31 | Section 3.8 |
| FR-38 | Sections 3.1 and 3.2 |
| FR-45, FR-69 | Section 3.4 |
| FR-46, FR-47 | Section 3.3 |
| FR-51 | Section 3.8 |
| FR-55 | Files are fetched by the browser itself, on a phone as on a computer |
| FR-58 | Sections 3.2 and 3.3 |
| FR-67 | Section 4 |
| AD-14 | Section 8 |

## 11. Questions for the owner

**DQ-18. The two tools export needs.** Each is new to NM, so each needs your yes.

- **To write Word files and fill templates: python-docx,** a free library ([MIT licence](https://pypi.org/project/python-docx/)) that
  opens an existing Word file, keeps what is in it, and can add margin comments.
- **To make PDFs: LibreOffice,** a free office program that [businesses may use without paying](https://www.libreoffice.org/faq/) and
  that [can convert a Word file with no window](https://help.libreoffice.org/latest/en-US/text/shared/guide/start_parameters.html).
  It would be installed on NM's computer, where it is not yet, and nothing would leave that computer.

| Way to make a PDF | For | Against |
|---|---|---|
| **LibreOffice (proposed)** | The PDF looks like the Word file; runs on NM's computer; free | One more program to install and keep up to date. A line may break in a different place than in Word |
| Microsoft Word, already on this computer | The exact look | Microsoft [does not support](https://learn.microsoft.com/en-us/office/client-developer/integration/considerations-unattended-automation-office-microsoft-365-for-unattended-rpa) Word running with no one at the screen. It can stop and wait for a click that never comes |
| The browser's own print, as the archive did | Nothing to install | The PDF does not follow the advocate's template, looks different on each phone and computer, and cannot be checked or kept |
| No PDF; Word only | Simplest | FR-28 asks for one |

LibreOffice would also serve the paper reader, which must know where a Word file's printed pages fall and so far names no tool for it
([part-09-paper-reader.md](part-09-paper-reader.md), section 3.2). There it opens a paper only after the malware check. Saying yes adds it to
02 section 9, the list of what runs on the computer.

**DQ-19. A checking copy of a draft.** The clean draft, by design, does not show where each fact and authority came from. That can be
seen only on NM's screen. Proposed: a second download, the same draft with the sources, the reviewer's concerns and the notes as
comments in Word's margin (section 3.3). Everything it needs is already saved, so it costs no model call. Its one risk is that it is
filed by mistake, so its name and its first line say what it is. It is something new that NM does, so it needs a requirement of its
own. Proposed, a Should: *"A draft can also be downloaded as a checking copy, which shows beside the words it concerns the source of each fact
and authority, and each doubt NM has about it."* The alternative: the clean draft only, checked against the screen.

**DQ-20. Whether a draft says that AI helped to write it.** In June 2026 the Supreme Court published
[draft regulations on the use of AI in courts](https://allahabadhighcourt.in/Final_draft_with_Notice_v2.pdf), read for this question
on 15 December 2026. Draft regulation 43 would make an advocate who uses AI to prepare a document or a pleading say so when it is
filed, by "a duly executed declaration or certificate" in a set form. The court could also ask which AI was used, how far, and what was done
to check it. The regulations come into force only on dates that the Chief Justice of India and each High Court's Chief Justice notify.
[A tracker last updated on 3 December 2026](https://lawgix.tech/blog/ai-rules-indian-courts/) found no such notification, and no High
Court rule already in force that asks this of advocates.

Proposed: NM puts nothing about itself in a draft, seen or hidden, and tells the advocate instead. With every download of a draft, the
page says: *"Check every fact and authority before you use this. A court may require you to declare that AI was used."* Whether to
declare it stays with the advocate, who signs. If the regulations come into force, the sentence is made exact by a decision record, and
NM can draft the certificate like any other document. The alternative: a line at the end of every draft, which the advocate can delete.
It is harder to overlook. But it puts words the advocate did not ask for into a document for filing, and it would not be the
certificate the draft regulations ask for.
