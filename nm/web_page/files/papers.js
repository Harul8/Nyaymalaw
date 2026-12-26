// S35. Only the explicitly enabled synthetic evaluator sees these controls.
const at = (id) => document.getElementById(id);
const valid = (value, kind) => typeof value === "string" && new RegExp("^" + kind + "-[23456789abcdefghijkmnpqrstuvwxyz]{16}$").test(value);

/* How hard the lead reasons on the work this message starts: the advocate's choice beside the usage circle, Medium by default. */
export function chosenEffort() {
  const value = document.getElementById("effort")?.value;
  return ["low", "medium", "high"].includes(value) ? value : "medium";
}

export function retireAudio(container) {
  for (const player of container.querySelectorAll("audio[data-object-url]")) {
    player.pause();
    URL.revokeObjectURL(player.dataset.objectUrl);
    player.removeAttribute("src");
    player.load();
  }
}

// Each separate protected read has its own transport deadline. A successful
// paper response does not consume the deadline of its fresh view check.
async function boundedRead(read) {
  const controller = new AbortController();
  const deadline = setTimeout(() => controller.abort(), 3000);
  try { return await read(controller.signal); }
  finally { clearTimeout(deadline); }
}

// Read-only paper access gets one bounded retry. Never carry a private
// response into another view, or extend a command's staging authority.
async function readWithRetry(read, current) {
  for (let attempt = 0; attempt < 2 && current(); attempt++) {
    try { return await read(boundedRead); }
    catch (error) {
      if (attempt || (error.status && error.status < 500) || !current()) throw error;
    }
  }
  return null;
}

// CR-31: what NM takes, as the program gives it with the page: the figures, and the words that tell them. None of them stands here.
let takes = null;

// A hidden character in a name can turn the direction of writing, and with it the whole sentence. It is left out where a name is told.
const quoted = (file) => "“" + file.name.replace(/\p{Bidi_Control}/gu, "") + "”";
const listed = (names) => names.length > 1 ? names.slice(0, -1).join(", ") + " and " + names.at(-1) : names[0];
const refusal = (told) => Object.assign(Error(), { told });

/* Which of these files can go with the message, beside those attached to it already, and what the advocate is told of the rest: each by its
   name, why, and what can be done. */
export function fitting(files, attached) {
  const papers = [...attached], refused = new Map();
  for (const file of files) {
    const why = !takes.endings.some(ending => file.name.toLowerCase().endsWith(ending)) ? takes.refused.PaperEnding
      : !file.size ? "NM cannot take an empty file. Check the original, and attach it again."
      : file.size > takes.file ? takes.refused.PaperLarge
      : papers.some(one => one.name === file.name && one.size === file.size) ? "A file of the same name and size is attached already. "
        + "If this is another paper, give it another name, and attach it again."
      : papers.length >= takes.papers ? takes.refused.PaperMany
      : papers.reduce((total, one) => total + one.size, file.size) > takes.message ? takes.refused.PaperTogether : null;
    const size = why === takes.refused.PaperLarge ? " (" + Math.ceil(file.size / 104857.6) / 10 + " MB)" : "";
    if (why) refused.set(why, [...refused.get(why) ?? [], quoted(file) + size]);
    else papers.push(file);
  }
  return { papers, told: Array.from(refused, ([why, names]) => "Not attached: " + listed(names) + ". " + why).join("\n") };
}

function asBase64(bytes) {
  let text = "";
  for (let start = 0; start < bytes.length; start += 8192) text += String.fromCharCode.apply(null, bytes.subarray(start, start + 8192));
  return btoa(text);
}

export function originalMedia(page, index) {
  // A page of Word or plain text, and a part of a recording read on the live route (DR-046), has its words and no picture.
  if (!page.audio && !page.image) return document.createElement("span");
  const media = document.createElement(page.audio ? "audio" : "img");
  if (page.audio) {
    media.controls = true;
    media.preload = "metadata";
    const bytes = Uint8Array.from(atob(page.audio), letter => letter.charCodeAt(0));
    media.src = media.dataset.objectUrl = URL.createObjectURL(new Blob([bytes], {type: "audio/wav"}));
    media.setAttribute("aria-label", "Original recording interval " + index);
  } else {
    media.alt = "Original page " + index;
    media.src = (page.image.startsWith("/9j/") ? "data:image/jpeg;base64," : "data:image/png;base64,") + page.image;
  }
  return media;
}

function clock(seconds) {
  const whole = Math.floor(seconds), minutes = Math.floor(whole / 60);
  return minutes + ":" + String(whole % 60).padStart(2, "0");
}

export function originalNotes(page, includeText = true) {
  const notes = document.createElement("div");
  const original = document.createElement("pre");
  original.dir = "auto";
  if (["hi", "te", "ur"].includes(page.translation?.language)) original.lang = page.translation.language;
  original.textContent = [
    page.speaker ? "Speaker: " + page.speaker : "",
    page.audio ? "Original frames " + page.start_frame + " to " + page.end_frame + " (exclusive), " + page.sample_rate + " Hz" : "",
    !page.audio && page.sample_rate ? "Recording, " + clock(page.start_frame / page.sample_rate) + " to " + clock(page.end_frame / page.sample_rate) : "",
    includeText ? page.text : "", page.status === "read" ? "" : "Reading uncertain or unavailable: " + page.reason,
    page.alternatives?.length ? "Possible readings: " + page.alternatives.join(" / ") : ""
  ].filter(Boolean).join("\n");
  if (original.textContent) notes.append(original);
  const languages = {hi: "Hindi", te: "Telugu", ur: "Urdu", unestablished: "Language unestablished"};
  function translation(reading, earlier) {
    const heading = document.createElement("p"), name = document.createElement("strong");
    name.textContent = (earlier ? "Earlier NM translation" : "NM translation") + " · " + languages[reading.language] + " · M" + reading.revision;
    heading.append(name);
    const words = document.createElement("p");
    words.lang = "en";
    words.textContent = reading.english || "English rendering unavailable.";
    notes.append(heading, words);
    if (reading.status !== "read") {
      const uncertainty = document.createElement("p");
      uncertainty.textContent = (reading.status === "unread" ? "Translation unavailable: " : "Translation uncertain: ") + reading.reason;
      notes.append(uncertainty);
    }
    if (reading.alternatives.length) {
      const alternatives = document.createElement("p");
      alternatives.textContent = "Possible English readings: " + reading.alternatives.join(" / ");
      notes.append(alternatives);
    }
  }
  if (page.translation) translation(page.translation, false);
  for (const earlier of page.prior_translations ?? []) translation(earlier, true);
  return notes;
}

function citation(container, pages, authorized) {
  const original = document.createElement("div");
  original.className = "original-reading";
  original.tabIndex = -1;
  let selection = 0;
  pages.forEach((page, index) => {
    const {audio, anchor} = page;
    const open = document.createElement("button");
    open.className = "text-button";
    open.id = anchor;
    open.setAttribute("aria-expanded", "false");
    open.textContent = "Open " + (audio ? "interval " : "page ") + (index + 1) + " · " + anchor;
    const excerpt = document.createElement("blockquote");
    const summarize = shown => {
      excerpt.textContent = shown.status === "read" ? shown.quote : (shown.status === "unread" ? "Unread" : "Uncertain") + " · " + shown.reason;
      if (shown.translation) excerpt.append(" · NM translation " + (shown.translation.status === "read" ? "available"
        : shown.translation.status === "unread" ? "unavailable" : "uncertain"));
    };
    summarize(page);
    open.onclick = async () => {
      const chosen = ++selection;
      for (const player of container.querySelectorAll("audio")) player.pause();
      retireAudio(original);
      for (const item of container.querySelectorAll("button")) item.setAttribute("aria-expanded", "false");
      original.textContent = "Checking access to the original…";
      let shown;
      try {
        const allowed = await readWithRetry(read => authorized(read, page), () => selection === chosen && open.isConnected);
        if (selection !== chosen || !open.isConnected) return;
        if (!allowed) { original.replaceChildren(); return; }
        shown = allowed === true ? page : allowed;
      } catch {
        if (selection === chosen && open.isConnected) original.textContent = "Access to the original could not be confirmed. Select it again to retry.";
        return;
      }
      const scan = originalMedia(shown, index + 1);
      for (const player of container.querySelectorAll("audio")) player.pause();
      for (const item of container.querySelectorAll("button")) item.setAttribute("aria-expanded", String(item === open));
      original.replaceChildren(originalNotes(shown), scan);
      summarize(shown);
      original.focus();
    };
    container.append(open, excerpt);
  });
  container.append(original);
}

// CR-28: what the advocate can put right in the list of the papers: the name of it, its label in the form, and how it is told of afterwards.
const SAYS = [["what", "What it is", "what it is"], ["from_whom", "From whom", "whom it is from"], ["to_whom", "To whom", "whom it is to"],
  ["dated", "Its date", "its date"]];
const made = (tag, words = "", name = "") => Object.assign(document.createElement(tag), { textContent: words, className: name });
const aButton = (words, act, name = "text-button") => Object.assign(made("button", words, name), { type: "button", onclick: act });
const span = (one, unit) => one.last > one.first ? unit + "s " + one.first + " to " + one.last : unit + " " + one.first;

/* One paper in the list: what it is, from whom and to whom, its date, where it stands, and what is missing. `files` are the files by their number. */
function paperRow(one, files, openPage, messageLink) {
  const row = made("li"), title = made("p"), said = [one.from_whom && "From " + one.from_whom, one.to_whom && "To " + one.to_whom, one.dated].filter(Boolean);
  title.append(made("strong", one.what ?? "NM has not said yet what this is"));
  if (one.new) title.append(" ", made("span", "New", "mark-of-work"));
  row.append(title);
  if (said.length) row.append(made("p", said.join(" · ")));
  for (const place of one.places) {
    const file = files.get(place.file), where = made("p", "", "quiet"), unit = file.recording ? "Part" : "Page";
    where.append(aButton(span(place, unit), () => openPage(place)),
                 " of " + (file.recording ? "the recording " : "") + (file.name ? quoted(file) : "file " + file.file));
    if (file.came) where.append(", came with ", messageLink("message " + file.came, file.came));
    for (const time of file.again ?? []) {
      where.append(", came again with ", messageLink("message " + time.came, time.came), time.name ? " as " + quoted(time) : "");
    }
    row.append(where);
    const unread = (file.unread ?? []).filter(number => number >= place.first && number <= place.last);
    if (unread.length) {
      row.append(made("p", "NM could not read " + unit.toLowerCase() + (unread.length > 1 ? "s " : " ") + listed(unread.map(String)) + ".", "paper-lacks"));
    }
  }
  if (one.missing) row.append(made("p", "Mentioned there and not among the papers: " + one.missing, "paper-lacks"));
  const theirs = SAYS.filter(([name]) => one.corrected?.includes(name)).map(([, , words]) => words);
  if (theirs.length) row.append(made("p", "You put right " + listed(theirs) + ".", "quiet"));
  return row;
}

export function papers(page, ask, newRequest, currentView, takeWaiting, live, limits, messageLink) {
  const input = at("paper-file"), stage = at("stage-paper"), cancel = at("cancel-paper"), submit = at("submit-paper");
  const question = at("paper-question"), status = at("paper-status"), evidence = at("paper-pages"), inventory = at("paper-inventory");
  const dictate = at("dictate-paper"), park = at("wait-paper"), list = at("paper-list");
  const rejected = "Scan refused a file. Upload discarded. Choose a safe file.";
  let upload, visit = 0, evidenceVisit = 0, working = false, sent = false;
  // What the list says of the matter that is open, and the entry that the advocate is putting right, with what they have typed so far.
  let listing = null, correcting = null, drawn = "";
  at("papers").hidden = false;
  takes = limits;
  input.accept = takes.endings.join(",");
  at("paper-choose").textContent = takes.choose;
  if (live) {
    // The owner's live route (21 December 2026): papers are attached with the message, from the + in the message box, and read for
    // real. This panel then only shows their progress and the pages, under plain words.
    at("paper-title").textContent = "Papers";
    at("paper-exercise").hidden = true;
    at("paper-actions").hidden = true;
    at("papers").hidden = true;  // shown with an upload or a matter's papers, not as an empty box on the start page
    // CR-31: what can be attached, under the message box, to be read before anything is sent.
    at("attach-file").accept = input.accept;
    at("paper-limits").replaceChildren(takes.attach, document.createElement("br"));
    at("paper-limits").hidden = false;
    // Each refused paper stands on a line of its own, and a long name is broken. Set directly, as a style attribute is refused.
    Object.assign(at("send-told").style, { whiteSpace: "pre-line", overflowWrap: "anywhere" });
  }

  function controls(busy) {
    const ready = !!page.view && Number.isInteger(page.revision);
    stage.disabled = cancel.disabled = submit.disabled = busy || !ready;
    input.disabled = busy || !!upload || !ready;
    question.disabled = busy || !!upload?.sending;
    stage.hidden = !!upload?.cleared || !!upload?.cancelling || !!upload?.infected;
    cancel.hidden = !upload || !!upload.sending;
    submit.hidden = !upload?.cleared || !!upload.cancelling || !!upload.infected;
    dictate.hidden = !upload?.cleared || upload.items.length !== 1 || upload.items[0].kind !== "audio" || !!upload.infected;
    dictate.disabled = busy || !ready;
    park.hidden = !page.matter || !upload?.cleared || !!upload.cancelling || !!upload.infected || !!upload.sending;
    park.disabled = busy || !ready;
    stage.textContent = upload ? "Retry upload" : "Stage paper";
    submit.textContent = upload?.sending ? "Retry submission" : "Submit paper";
    page.paperStaged = !!upload;
    at("send").disabled = !ready || busy || page.sending || page.paperStaged;
    inventory.replaceChildren(...(upload?.items ?? []).map((item, index) => {
      const line = document.createElement("li");
      line.textContent = "Paper " + (index + 1) + " · " + item.state;
      return line;
    }));
  }

  async function command(action, expected, extra = {}, item = null) {
    const current = upload, owner = item || current;
    const step = action + (extra.position ?? "");
    const request = owner.ids[step] ??= newRequest();
    const body = item
      ? { ...current.scope, ...item.spec, paper: item.paper, request, ...extra }
      : { ...current.scope, root: current.root, request, ...extra };
    const answer = await ask("/api/papers/" + action, body, action.endsWith("cancel"));
    const infected = ["submit", "set_submit", "finalise", "dictate"].includes(action) && answer.state === "infected";
    if (answer.request !== request || (!infected && answer.state !== expected)) throw Error();
    const shape = item ? (action === "dictate" ? (infected ? "cost,paper,request,state" : "cost,paper,request,state,text")
      : action === "submit" && !infected ? "entry,matter,paper,request,state,turn" : "paper,request,state")
      : action === "set_start" ? "papers,request,root,state"
      : action === "set_submit" && !infected ? "entry,matter,request,root,state,turn" : "request,root,state";
    const handle = item ? answer.paper : answer.root, known = item ? item.paper : current.root;
    if (Object.keys(answer).sort().join(",") !== shape || !valid(handle, "paper") || (known && known !== handle)) throw Error();
    if (action === "dictate" && (answer.cost !== 0 || (!infected && typeof answer.text !== "string"))) throw Error();
    if (action === "set_start" && (!Array.isArray(answer.papers) || answer.papers.length !== current.items.length
        || answer.papers.some(value => !valid(value, "paper")) || new Set(answer.papers).size !== answer.papers.length)) throw Error();
    if (action === "dictate" || action === "submit" || action === "set_submit") {
      current.answered = true;
      if (!await currentView(current.scope.view)) throw Error();
    }
    if (current !== upload) {
      if (action === "start") { item.paper = answer.paper; dispose(current); }
      else if (action === "set_start") { current.root = answer.root; dispose(current); }
      throw Error();
    }
    return answer;
  }

  function reset(message) {
    if (upload?.dictated) question.value = "";
    upload = null;
    input.value = "";
    status.textContent = message;
    inventory.replaceChildren();
    page.paperStaged = false;
  }

  // CR-31: an advocate has no button to retry or to cancel an upload with. One that NM turned back goes, every paper of it, and the words
  // and papers stay in the message box, where Send works again.
  function turnBack(told) {
    const old = upload;
    reset("Nothing was sent. Your words and papers are still in the box. " + told);
    status.hidden = true;  // the line by the message box says it
    dispose(old);
  }

  function why(error) {
    return error.status === 423 ? "The safety scan could not be finished. Try again in a moment."
      : error.status === 413 ? "Your words are too long to go with papers. Send the papers with a short message, and then the rest."
      : error.told ?? "The connection was interrupted. Try again in a moment.";
  }

  function dispose(old) {
    if (!old) return;
    const single = old.items.length === 1, item = old.items[0];
    if (!(single ? item.paper : old.root) || (single && item.state === "infected")) return;
    const body = single
      ? { ...old.scope, ...item.spec, paper: item.paper, request: item.ids.cancel ??= newRequest() }
      : { ...old.scope, root: old.root, request: old.ids.set_cancel ??= newRequest() };
    ask("/api/papers/" + (single ? "cancel" : "set_cancel"), body, true).catch(() => {
      if (!upload) status.textContent = "Upload closed locally. Check recent work for any submission. Unsubmitted files expire in 15 minutes.";
    });
  }

  function mask() {
    evidenceVisit++;
    retireAudio(evidence);
    evidence.replaceChildren();
    list.replaceChildren();
    at("papers").hidden = true;
  }

  function showList() {
    // A form that is open stays as it is: what NM has said of the papers since is drawn once it is closed. Nor is anything drawn again that has not changed.
    const told = JSON.stringify(listing), held = list.contains(document.activeElement) ? document.activeElement : null, its = held?.closest("li").dataset.entry;
    if (list.querySelector("form") || (told === drawn && list.childElementCount)) return;
    const files = new Map((listing?.files ?? []).map(file => [file.file, file]));
    list.replaceChildren(...(listing?.papers ?? []).map(one => {
      const row = paperRow(one, files, openPage, messageLink);
      if (one.entry && one.entry === correcting?.entry) row.append(correction(one));
      else if (one.entry) {
        const begin = aButton("Correct", () => {
          correcting = { entry: one.entry, typed: Object.fromEntries(SAYS.map(([name]) => [name, one[name] ?? ""])) };
          redraw("input");
        });
        begin.setAttribute("aria-label", "Correct " + one.what);
        row.append(begin);
      }
      row.dataset.entry = one.entry ?? one.places[0].file + "." + one.places[0].first;
      return row;
    }));
    drawn = told;
    at("paper-listed").hidden = !listing;
    // Whoever is in the list with the keyboard keeps their place in it.
    if (held) [...list.querySelectorAll(`li[data-entry="${its}"] button`)].find(one => one.textContent === held.textContent)?.focus({ preventScroll: true });
  }

  function redraw(focus, entry = correcting?.entry) {
    list.replaceChildren();
    showList();
    list.querySelector(`li[data-entry="${entry}"] ${focus}`)?.focus();
  }

  function openPage(place) {
    const button = at("D" + place.file + "." + place.first);
    (button ?? evidence).scrollIntoView({ block: "center" });
    button?.click();
  }

  function correction(one) {
    const form = made("form"), told = made("p", "", "told"), save = made("button", "Save", "button");
    form.append(...SAYS.map(([name, label]) => {
      const line = made("label", label), input = made("input");
      Object.assign(input, { value: correcting.typed[name], maxLength: 300, required: name === "what",
                             oninput: () => { correcting.typed[name] = input.value; } });
      line.append(input);
      return line;
    }));
    told.setAttribute("role", "status");
    told.hidden = true;
    form.append(save, aButton("Leave it as it was", () => { const entry = one.entry; correcting = null; redraw("> button", entry); }), told);
    form.onsubmit = async event => {
      event.preventDefault();
      const view = page.view, matter = page.matter, now = correcting;
      if (!now.typed.what.trim()) {
        told.textContent = "Say what this paper is.";
        told.hidden = false;
        return;
      }
      const changed = SAYS.map(([name]) => [name, now.typed[name].trim().replace(/\s+/g, " ")]).filter(([name, words]) => words !== (one[name] ?? ""));
      save.disabled = true;
      try {
        if (changed.length) await ask(`/api/matters/${matter}/papers/${one.entry}`, { version: 3, view, ...Object.fromEntries(changed) });
        if (page.view !== view || page.matter !== matter || correcting !== now) return;
        // What was saved shows at once. The list that NM sends next has it as well.
        const kept = listing?.papers.find(other => other.entry === one.entry);
        for (const [name, words] of kept ? changed : []) {
          if (words) kept[name] = words; else delete kept[name];
          kept.corrected = SAYS.map(([each]) => each).filter(each => each === name || kept.corrected?.includes(each));
        }
        correcting = null;
        redraw("> button", one.entry);
      } catch (error) {
        told.textContent = error.told || error.message || "That could not be saved. Try again.";
        told.hidden = save.disabled = false;
      }
    };
    return form;
  }

  function leave() {
    visit++;
    working = false;
    dispose(upload);
    reset("");
    question.value = "";
    controls(false);
    mask();
  }
  window.addEventListener("pagehide", leave);

  async function selected(here) {
    const files = Array.from(input.files);
    if (!files.length || files.length > takes.papers || files.some(file => !file.size || file.size > takes.file)
        || files.reduce((total, file) => total + file.size, 0) > takes.message) {
      status.textContent = takes.choose;
      return;
    }
    const items = [];
    for (const file of files) {
      const data = new Uint8Array(await file.arrayBuffer().catch(() => {
        throw refusal(quoted(file) + " can no longer be read from this device. It may have been moved or changed. Take it out, and attach it again.");
      }));
      const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", data));
      const digest = Array.from(hash, value => value.toString(16).padStart(2, "0")).join("");
      const kind = file.type.startsWith("audio/") || /\.wav$/i.test(file.name) ? "audio" : "paper";
      items.push({data, spec: {length: data.length, digest}, ids: {}, index: 0, state: "selected", kind, name: file.name});
    }
    if (visit !== here || !page.view) return;
    const twins = items.map(one => items.filter(other => other.spec.digest === one.spec.digest)).find(same => same.length > 1);
    if (twins) throw refusal(listed(twins.map(quoted)) + " are the same file. Take one out, then send again.");
    upload = { items, ids: {}, scope: {version: 3, view: page.view, matter: page.matter ?? "new", expected_revision: page.revision} };
    controls(true);
  }

  async function act(action) {
    if (working) return;
    working = true;
    controls(true);
    const here = visit;
    try {
      if (!upload) {
        if (!page.view || !Number.isInteger(page.revision)) {
          status.textContent = "Wait for the current view to open, or reopen the page to retry.";
          return;
        }
        await selected(here);
        if (!upload) return;
      }
      const single = upload.items.length === 1, first = upload.items[0];
      if (action === "cancel") upload.cancelling = true;
      if (!upload.root) {
        // CR-28: the list of the papers has each file by the name that it has here. It goes with the beginning of its upload, and with nothing else.
        const called = one => ({ name: new TextDecoder().decode(new TextEncoder().encode(one.name.slice(0, 255))) });
        if (single) upload.root = first.paper = (await command("start", "started", called(first), first)).paper;
        else {
          const saved = await command("set_start", "started", { files: upload.items.map(one => ({ ...one.spec, ...called(one) })) });
          upload.root = saved.root;
          upload.items.forEach((item, index) => { item.paper = saved.papers[index]; });
        }
      }
      if (action === "cancel") {
        await command(single ? "cancel" : "set_cancel", "cancelled", {}, single ? first : null);
        reset("Upload cancelled. No matter was started.");
      } else if (action === "wait") {
        await command("wait", "waiting", {papers:upload.items.map(one=>one.paper)});
        reset("Cleared paper retained. No reading or work started.");
        await open(page.matter,true);
      } else if (action === "dictate") {
        const saved = await command("dictate", "dictated", {}, first);
        if (saved.state === "infected") return reset(rejected);
        upload.dictated = true;
        question.value = saved.text;
        status.textContent = "Scripted dictation draft. No matter or provider charge. Verify before submitting, or cancel to discard.";
      } else if (action === "stage") {
        const refused = [];
        const refuse = (item, why) => refused.push("Not taken: " + quoted(item) + ". " + why);
        for (const [index, item] of upload.items.entries()) {
          if (item.state === "cleared") continue;
          item.state = "quarantined";
          controls(true);
          const piece = takes.piece, pieces = Math.ceil(item.data.length / piece);
          while (item.index * piece < item.data.length) {
            const start = item.index * piece;
            status.textContent = "Uploading paper " + (index + 1) + " of " + upload.items.length
              + (pieces > 1 ? ", " + Math.floor(100 * item.index / pieces) + "%" : "") + "…";
            const chunk = asBase64(item.data.subarray(start, start + piece));
            await command("part", "received", { position: item.index, chunk }, item);
            item.index++;
          }
          status.textContent = "Checking safety…";
          const proof = await command("finalise", "cleared", {}, item).catch(error => {
            // CR-31: NM does not take this paper, and says why. The others are looked at all the same, so that all is told at once.
            if (!live || (error.status !== 422 && error.status !== 423)) throw error;
            refuse(item, why(error));
          });
          if (!proof) continue;
          if (proof.state === "infected") {
            item.state = "infected";
            if (live) {
              refuse(item, "The safety scan refused it. Use a copy from a source that you trust.");
              continue;
            }
            if (single) reset(rejected);
            else { upload.infected = true; status.textContent = rejected; }
            return;
          }
          item.state = "cleared";
        }
        if (refused.length) {
          return turnBack(["Take out what is named here to send the rest.", ...refused].join("\n"));
        }
        upload.cleared = true;
        status.textContent = "Scan cleared. Submit to read the selected papers. No matter has started.";
      } else {
        if (!question.value.trim()) {
          status.textContent = "Describe what to check in the paper.";
          question.focus();
          return;
        }
        upload.sending ??= question.value;
        status.textContent = "Confirming clearance and submission…";
        const saved = await command(single ? "submit" : "set_submit", "submitted",
          single ? {words: upload.sending, effort: chosenEffort()}
                 : {words: upload.sending, effort: chosenEffort(), papers: upload.items.map(one => one.paper)}, single ? first : null);
        if (saved.state === "infected") {
          if (live) {
            first.state = "infected";
            return turnBack("The safety scan refused a paper. Use a copy from a source that you trust.");
          }
          if (single) reset(rejected);
          else {
            upload.infected = true;
            upload.sending = null;
            upload.items.forEach(one => { one.state = "held for recheck"; });
            status.textContent = rejected;
          }
          return;
        }
        if (!valid(saved.matter, "matter") || !valid(saved.turn, "turn") || !/^M[1-9][0-9]*$/.test(saved.entry)
            || Number(saved.entry.slice(1)) <= upload.scope.expected_revision
            || (upload.scope.matter !== "new" && saved.matter !== upload.scope.matter)) throw Error();
        sent = true;
        reset("");
        question.value = "";
        if (visit === here) {
          if (page.matter === saved.matter) await open(saved.matter);
          else location.hash = saved.matter;
        }
      }
    } catch (error) {
      if (visit !== here) return;
      if (error.status === 404) return reset("This upload is no longer available. Check recent work before starting again.");
      // Until the message itself is submitted nothing can have been sent, whatever went wrong. After that, only a refusal of the message
      // says so, and not one of the page's next look at its view, by when the message has gone.
      if (live && (action === "stage" || (upload && !upload.answered && error.status < 500))) return turnBack(why(error));
      if ((error.status === 422 || error.status === 423) && upload) upload.sending = null;
      status.textContent = error.told ?? "Connection interrupted. Retry this same action to confirm the result.";
    } finally {
      if (visit === here) { working = false; controls(false); }
    }
  }
  stage.onclick = () => act("stage");
  cancel.onclick = () => act("cancel");
  submit.onclick = () => act("submit");
  dictate.onclick = () => act("dictate");
  park.onclick = () => act("wait");

  const open = async (matter, preserveUpload = false) => {
    if (!preserveUpload) leave();
    at("papers").hidden = live && !(matter && page.legal);
    showList();
    const here = ++evidenceVisit, view = page.view;
    status.hidden = false;
    if (!matter) return;
    const current = () => evidenceVisit === here && !!view && page.view === view;
    async function load() {
      if (!current()) return;
      evidence.textContent = "Checking access to the original pages…";
      try {
        const found = await readWithRetry(async read => {
          const result = await read(signal => ask("/api/papers/" + matter, undefined, false, signal, view));
          return current() && await read(signal => currentView(view, signal)) && current() ? result : null;
        }, current);
        if (!current()) return;
        if (!found) {
          evidence.textContent = "Access to the original pages is no longer confirmed. Reopen this matter.";
          return;
        }
        const { papers, gaps, waiting } = found;
        if (!waiting && !upload && status.textContent.startsWith("Cleared paper retained")) {
          status.textContent="Paper taken in. Check the original and current work.";
        }
        evidence.textContent = live ? (papers.length ? "Papers in this matter" : "No paper attached yet.")
          : papers.length ? "Cleared paper · simulated lead citations" : "No approved paper attached.";
        if (waiting) {
          const note=document.createElement("p"), button=document.createElement("button");
          note.textContent=waiting+" cleared paper(s) waiting. Reading starts only when you take them in or send your next message.";
          button.textContent="Take it in";
          button.type="button";
          button.className="button";
          button.onclick=takeWaiting;
          evidence.append(note,button);
        }
        for (const paper of papers) citation(evidence, paper.pages, async (read, opened) => {
          if (!current()) return null;
          if (!opened.translation) return await read(signal => currentView(view, signal)) && current();
          // A derivative can be revised while this matter stays open. Fetch
          // its current scoped version rather than reusing the earlier text.
          const latest = await read(signal => ask("/api/papers/" + matter, undefined, false, signal, view));
          if (!current() || !await read(signal => currentView(view, signal)) || !current()) return null;
          return latest.papers.find(one => one.paper === paper.paper)?.pages.find(one => one.anchor === opened.anchor) ?? null;
        });
        for (const gap of gaps ?? []) {
          const line = document.createElement("p");
          line.textContent = "Possibly missing · " + gap.reference + " mentioned at " + gap.anchor + ". Please supply or confirm.";
          evidence.append(line);
        }
      } catch (error) {
        if (!current()) return;
        evidence.textContent = error.told ?? "Access to the original pages could not be confirmed.";
        if (!error.status || error.status >= 500) {
          const retry = document.createElement("button");
          retry.className = "text-button";
          retry.textContent = "Retry original pages";
          retry.onclick = load;
          evidence.append(" ", retry);
        }
      }
    }
    await load();
  };
  // The message box's attachments (21 December 2026): the same safe path as the panel's own buttons, one after the other. Each file is
  // uploaded and scanned, and only then is the message sent with them. Answers whether it was sent.
  open.sendWith = async (files, words) => {
    if (working || upload) {
      status.textContent = "An upload is already in progress. Wait for it, or cancel it, first.";
      return false;
    }
    at("papers").hidden = !page.legal;  // its status line tells the upload's progress; before legal work, the line by the message does
    const transfer = new DataTransfer();
    for (const file of files) transfer.items.add(file);
    input.files = transfer.files;
    question.value = words;
    status.hidden = sent = false;
    await act("stage");
    if (upload?.cleared) await act("submit");
    return sent;
  };
  open.busy = () => working || !!upload;
  open.ready = () => controls(working);
  open.listed = found => { listing = found ?? null; showList(); };
  open.clear = () => { listing = correcting = null; leave(); showList(); };
  open.mask = mask;
  open.refresh = matter => open(matter, true);
  return open;
}
