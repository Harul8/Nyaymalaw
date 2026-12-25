// NM's page (docs/03_design/part-01-web-page.md). It keeps nothing of its own beyond the screen: everything shown comes from the front
// door, and what is typed is kept only in this page's memory, never in the browser's storage, because chambers share computers.

import { laidOut, quotedBefore, withMarked } from "/static/reply.js";
import { papers, originalMedia, originalNotes, retireAudio, chosenEffort, LARGEST_PAPER, LARGEST_MESSAGE } from "/static/papers.js";
import { emailAccess } from "/static/email-access.js";
import { account } from "/static/account.js";
import { ownerPanel } from "/static/owner.js";
import { folderPanel } from "/static/folder.js";
import { privateAccess, privateStream } from "/static/private-access.js";

const at = (id) => document.getElementById(id);
const FIRST_TRY = 2000, SLOWEST_TRY = 30000, SEND_TRIES = 3;
const RECEIPT_WAIT = 3000;
const NOT_SIGNED_IN = {
  "did-not-finish": "Signing in did not finish. Please try again.",
  "not-open": "NM is not taking new accounts at present. If you already have an account, sign in with its existing method.",
};
const DOING = { waiting: "NM at work", running: "NM at work", paused: "paused", stopped: "stopped" };

const page = { value: null, matter: null, last: 0, revision: 0, stream: null, tries: 0, timer: null, sending: false, view: null, held: false };
let balanceRequest, balanceAgain = false;
const COMMAND_VERSION = 3;
let serverView, viewTail = Promise.resolve(), navigation = 0;
let deletionAttempt = null, closureAttempt = null, confirmationTransition = false;
const pendingMessages = new Map();
const pendingControls = new Map();
const drafts = new Map();   // what is typed in each matter's box, and in a new one's
const waitingPapers = new Map();   // the papers attached there and not sent yet: never another matter's
const answerDrafts = new Map(); // the selected question, bound to its unsent matter
const authSignals = typeof BroadcastChannel === "function" ? new BroadcastChannel("nm-session-change") : null; // no account details or content
const privacy = privateAccess({ clear: concealPrivate, waiting: privateWaiting });

// ---------------------------------------------------------------------------------------------------------- asking the front door ---

class Refused extends Error {
  constructor(status, told, recheck = false) { super(told); this.status = status; this.told = told; this.recheck = recheck; }
}

async function ask(address, change, keepalive = false, signal, view = null) {
  if (privacy.enabled() && !privacy.active() && address !== "/api/me" && address !== "/api/closure/status") {
    throw new Error("The earlier private view has closed.");
  }
  const captured = privacy.epoch();
  const answer = await fetch(address, change === undefined ? { signal, headers: { ...privacy.headers(), ...(view ? { "x-nm-view": view } : {}) } } : {
    method: "POST", keepalive, signal, headers: { ...privacy.headers(), "content-type": "application/json", "x-nm-page": page.value }, body: JSON.stringify(change),
  });
  if (answer.ok) return privacy.load(answer, captured, address === "/api/sign-out" || answer.headers.get("x-nm-terminal-receipt") === "closure");
  const said = await answer.json().catch(() => ({}));
  if (privacy.enabled() && answer.status === 409 && said.retry === "fresh") throw new Error(said.told);
  if (privacy.enabled() && answer.status === 503 && said.retry === "same") {
    if (said.clear && captured === privacy.epoch() && !confirmationTransition) {
      privateWaiting(said.told);
      if (privacy.active()) await privacy.retire();
    }
    throw new Error(said.told);
  }
  if (privacy.enabled() && answer.status === 423 && answer.headers.get("x-nm-private-hold") === "authority" &&
      captured === privacy.epoch() && !confirmationTransition) {
    privateWaiting(said.told);
    if (privacy.active()) await privacy.retire();
  }
  if (answer.status === 401 && captured === privacy.epoch()) await revokedIdentity();
  throw new Refused(answer.status, said.told ?? "Something went wrong.", said.recheck === true);
}

// The usage circle before the microphone (the owner's word, 21 December 2026): green for the share of the allowance left, grey for
// the share used, from the same answer as the allowance line.
function showUsage(percent) {
  const left = Math.max(0, Math.min(100, percent)), usage = at("usage");
  // Drawn by the ring's own length, never an inline style, which the page's content policy refuses.
  at("usage-left").setAttribute("stroke-dasharray", `${left} ${100 - left}`);
  usage.setAttribute("aria-label", `Allowance: ${left}% remaining`);
  usage.title = `Allowance: ${left}% remaining`;
  usage.hidden = false;
}

function refreshAllowance() {
  if (!page.value || page.confirmation || page.restricted || !at("owner-panel").hidden || at("again").open) return;
  const value = page.value, epoch = privacy.epoch();
  if (balanceRequest) { balanceAgain = true; return balanceRequest; }
  balanceRequest = (async () => {
    try {
      // DR-044: with the live route on, the allowance is the account's dollars, shown only as the percentage left, as the retired site did.
      // It comes in the same answer: a second request could be overtaken by a send and refused when it arrived (21 December 2026).
      const balance = await ask("/api/allowance");
      if (page.value !== value || epoch !== privacy.epoch() || page.restricted || at("again").open || !at("owner-panel").hidden) return;
      const live = Number.isInteger(balance.dollars_left);
      const percent = live ? balance.dollars_left : balance.funded > 0 ? Math.floor(balance.available * 100 / balance.funded) : 0;
      at("allowance-values").textContent = live ? `Allowance: ${percent}% remaining`
        : `Allowance: ${balance.available} available · ${balance.held} held · ${balance.settled} settled units (${percent}% remaining)`;
      const reason = (live ? percent === 0 : balance.available === 0)
        ? "New work waits for allowance. Ask the owner for more. Covered work can continue."
        : percent <= 20 ? "Your available allowance is low. Ask the owner for more if needed." : "";
      say("allowance-reason", reason);
      // With the usage circle showing it, the plain percentage line is kept for screen readers only, and the panel shows only to warn
      // (the owner's word, 21 December 2026).
      at("allowance-values").classList.toggle("unseen", live);
      at("allowance-panel").hidden = live && !reason;
      showUsage(percent);
    } catch (error) {
      if (page.value !== value || page.restricted || at("again").open) return;
      at("allowance-values").textContent = "Allowance could not be confirmed. New charges wait.";
      at("allowance-values").classList.remove("unseen");
      at("usage").hidden = true;
      say("allowance-reason", "Retry when the account is recovered.");
      at("allowance-panel").hidden = false;
    } finally {
      balanceRequest = null;
      if (balanceAgain) { balanceAgain = false; refreshAllowance(); }
    }
  })();
  return balanceRequest;
}

// A reply may arrive after another tab has changed its cookies and command view.
async function currentView(view, signal, position) {
  const captured = privacy.epoch();
  if (!view || page.view !== view || at("again").open) return false;
  let found;
  try { found = await ask(position === undefined ? "/api/view" : "/api/view?position=1", undefined, false, signal, view); }
  catch (error) {
    if (error.status === 404 && page.view === view && captured === privacy.epoch()) { denyMatter(); return false; }
    throw error;
  }
  if (page.view !== view || at("again").open || captured !== privacy.epoch()) return false;
  if (found.view === view) return position === undefined || found.position === position;
  if (await verifySession(signal) && page.view === view) denyMatter("This view has changed. Reopen it to continue.", false);
  return false;
}

function newRequest() {
  const letters = "23456789abcdefghijkmnpqrstuvwxyz";
  return "request-" + Array.from(crypto.getRandomValues(new Uint8Array(16)), (one) => letters[one & 31]).join("");
}

const wait = (time) => new Promise((done) => setTimeout(done, time));
const nextTry = (tries) => Math.min(FIRST_TRY * 2 ** tries, SLOWEST_TRY);

function openView(matter, visit) {
  const result = viewTail.then(async () => {
    if (visit !== navigation) return;
    if (serverView === undefined) serverView = (await ask("/api/view")).view ?? null;
    const command = { version: COMMAND_VERSION, matter: matter ?? "new", previous: serverView, operation: newRequest() };
    for (let tries = 0; tries < SEND_TRIES; tries++) {
      try {
        const saved = await ask("/api/view", command);
        if (!/^[0-9a-f]{64}$/.test(saved.view)) throw new Error("Incomplete view receipt");
        serverView = saved.view;
        if (visit === navigation) page.view = serverView;
        return;
      } catch (error) {
        if (error instanceof Refused || tries + 1 === SEND_TRIES) throw error;
        await wait(nextTry(tries));
      }
    }
  });
  viewTail = result.catch(() => {});
  return result;
}

// ---------------------------------------------------------------------------------------------------------------------- showing ---

function say(id, words) {
  at(id).textContent = words ?? "";
  at(id).hidden = !words;
}

function made(tag, words, name) {
  const one = document.createElement(tag);
  if (words !== undefined) one.textContent = words;
  if (name) one.className = name;
  return one;
}

function when(moment) {
  const zone = { timeZone: "Asia/Kolkata" }, then = new Date(moment);
  const day = (one) => one.toLocaleDateString("en-IN", { ...zone, day: "numeric", month: "long", year: "numeric" });
  const time = then.toLocaleTimeString("en-IN", { ...zone, hour: "numeric", minute: "2-digit" });
  return day(then) === day(new Date()) ? time : `${day(then)}, ${time}`;
}

// CR-19: a last day is counted by India's day and the server's clock, whatever this device says.
const ONE_DAY = 86400000, INDIA_AHEAD = 19800000;
let serverAhead = 0;
const dayInWords = (day) => new Date(day + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });

function daysLeft(day) {
  const last = new Date(day + "T00:00:00Z");
  if (Number.isNaN(last.getTime()) || last.toISOString().slice(0, 10) !== day) return "";
  const left = last.getTime() / ONE_DAY - Math.floor((Date.now() + serverAhead + INDIA_AHEAD) / ONE_DAY);
  if (left < 0) return left === -1 ? "Passed yesterday" : `Passed ${-left} days ago`;
  return left === 0 ? "Today is the last day" : left === 1 ? "1 day left" : `${left} days left`;
}

function daysLeftShown(day) {
  const count = made("span", daysLeft(day), "days-left");
  count.dataset.lastDay = day;
  return count;
}

// The board's count goes on with the day, also on a page that stays open.
function countAgain() {
  for (const count of document.querySelectorAll(".days-left")) {
    const now = daysLeft(count.dataset.lastDay);
    if (count.textContent !== now) count.textContent = now;
  }
}
setInterval(countAgain, 60000);
window.addEventListener("focus", countAgain);
document.addEventListener("visibilitychange", countAgain);

// What NM adds below a reply by itself: how many days were left when it was made, which never changes, and the date of its law's text.
function addedShown(entry) {
  const block = made("div", undefined, "added");
  block.setAttribute("role", "note");
  const lines = (heading, rows) => {
    const list = made("ul");
    for (const row of rows) list.append(made("li", row));
    block.append(made("p", heading), list);
  };
  const was = (left) => left > 1 ? `${left} days left` : left === 1 ? "1 day left" : left === 0 ? "the last day itself"
    : left === -1 ? "passed the day before" : `passed ${-left} days before`;
  if (entry.days_left) {
    lines(`Days left on ${dayInWords(entry.days_left.on)}, the day of this reply:`,
      entry.days_left.last_days.map((one) => `${dayInWords(one.day)} · ${one.purpose} · ${was(one.left)}`));
  }
  if (entry.law_as_of) {
    lines("Date of the law's text in NM's library:",
      entry.law_as_of.map((one) => `${one.named.join("; ")}: ${one.version ?? "the library gives no date"}`));
  }
  return block;
}

function showEntry(entry) {
  const there = at(`entry-${entry.number}`), raised = entry.objections?.points ?? [];
  if (there) {
    // CR-17: what was shown before its independent reading is read afterwards, and what that reading raised is added below it.
    if (raised.length && !there.querySelector(".objections:not(.checks)")) {
      there.append(objectionsShown(entry, entry.objections, raised.filter((point) => point.weight === "must fix"), false));
    }
    return;
  }
  const one = made("li", undefined, entry.whose === "message" ? "yours" : "nms");
  one.id = `entry-${entry.number}`;
  const whose = made("p", entry.whose === "message" ? "You" : "NM", "whose");
  const time = made("time", when(entry.at));
  time.dateTime = entry.at;
  whose.append(" · ", time);
  // CR-16: a rehearsal of the other side's questions is marked, since neither side of it speaks for the matter there.
  if (entry.rehearsal || entry.rehearsed) {
    whose.append(" · ", made("span", entry.rehearsal ? `Rehearsal: NM takes the part of ${entry.rehearsal}` : "In the rehearsal", "rehearsal"));
  }
  if (entry.whose === "message") one.append(whose, ...entry.words.split(/\n{2,}/).map((words) => made("p", words, "words")));
  else {
    const reply = made("div", undefined, "reply");
    if (entry.draft) {
      whose.append(` · Draft M${entry.number}`);
      if (entry.draft.previous) whose.append(" · ", boardLink(`Open draft M${entry.draft.previous}`, entry.draft.previous));
    }
    reply.append(laidOut(entry.words, entry.sources, (source, button) => read(entry.number, source, button)));
    // DR-047: what NM's independent reading raised and the reply was shown with, below the reply (the owner's word, 23 December 2026), and
    // what NM's own checks could not confirm (CR-06). A draft with a fault still open is not to be sent, and is neither copied nor downloaded
    // until the advocate says they have read the red points.
    const objections = entry.objections, faults = (objections?.points || []).filter((point) => point.weight === "must fix");
    const openFaults = Boolean(objections?.checks?.length || (objections?.open && faults.length));
    const heldCopy = Boolean(entry.draft && openFaults && !objections.acknowledged);
    if (heldCopy) {
      reply.classList.add("held-copy");
      reply.addEventListener("copy", (event) => event.preventDefault());
    }
    one.append(whose, reply);
    if (entry.days_left || entry.law_as_of) one.append(addedShown(entry));
    if (objections?.checks?.length) one.append(checksShown(objections.checks, heldCopy));
    if (objections?.points.length) one.append(objectionsShown(entry, objections, faults, heldCopy));
    if (heldCopy) {
      const status = made("p", "", "told");
      status.setAttribute("role", "status");
      const seen = made("button", "I have read the red points", "text-button");
      seen.type = "button";
      seen.onclick = async () => {
        const view = page.view, matter = page.matter;
        seen.disabled = true;
        try {
          await ask(`/api/matters/${matter}/entries/${entry.number}/acknowledge`, {version: COMMAND_VERSION, view});
          if (page.view !== view || page.matter !== matter || !one.isConnected) return;
          const after = one.nextSibling;
          one.remove();
          showEntry({...entry, objections: {...objections, acknowledged: true}});
          const shown = at(`entry-${entry.number}`);
          at("conversation").insertBefore(shown, after);
          shown.tabIndex = -1;
          shown.focus({preventScroll: true});
        } catch (error) {
          status.textContent = error.told || error.message || "That could not be recorded. Retry.";
          seen.disabled = false;
        }
      };
      const held = made("div", undefined, "export-controls");
      held.append(made("p", "Copy and download open once you say you have read the red points.", "told"), seen, status);
      one.append(held);
    } else if (entry.fault_held) {
      one.append(made("p","Earlier work needs checking after a product fault. Do not rely on it or download it as current.","told"));
      const notice=made("button","Review product notices","text-button"); notice.type="button";
      notice.onclick=()=>showFaultNotices(); one.append(notice);
    } else if (entry.draft) {
      // Only a draft can be downloaded (the owner's word, 23 December 2026).
      const controls = made("div", undefined, "export-controls");
      controls.append(made("p", "Check every fact and authority before you use this. A court may require you to declare that AI was used.", "told"));
      if (entry.draft.incomplete) controls.append(made("p", "Incomplete draft. Review the separate omission note before use.", "told"));
      const status = made("p", "", "told");
      status.setAttribute("role", "status");
      const download = async (format, button) => {
        const view = page.view, matter = page.matter;
        button.disabled = true;
        status.textContent = "Preparing and checking the file…";
        try {
          const file = await ask(`/api/matters/${matter}/export`, {version:COMMAND_VERSION, view, number:entry.number, format});
          if (page.view !== view || page.matter !== matter || !one.isConnected) return;
          if (file.caution !== (page.issueCaution || "")) {
            status.textContent = "Your lawyer declaration has changed. Return to the matter and check the current caution before downloading.";
            return;
          }
          await privacy.download(file, "draft" + (format === "word" ? ".docx" : ".pdf"));
          status.textContent = "The inspected file was given to your browser." + (file.omission_notice ? " " + file.omission_notice : "");
        } catch (error) {
          status.textContent = error.told || error.message || "The file could not be checked. Retry.";
        } finally { button.disabled = false; }
      };
      for (const [format, title] of [["word","Download Word"],["pdf","Download PDF"]]) {
        const button = made("button", title, "text-button");
        button.type = "button";
        button.onclick = () => download(format,button);
        controls.append(button);
      }
      controls.append(status);
      one.append(controls);
    }
  }
  at("conversation").append(one);
}

// CR-07 and CR-08: what NM showed or asked while it worked says so until the independent reading has come to it.
function markUnreviewed(numbers) {
  for (const entry of at("conversation").querySelectorAll(".nms")) {
    const mark = entry.querySelector(".not-yet-reviewed"), waits = numbers.includes(Number(entry.id.slice(6)));
    if (waits && !mark) entry.querySelector(".whose").append(made("span", " · Not yet reviewed", "not-yet-reviewed"));
    else if (!waits) mark?.remove();
  }
}

// CR-06: what NM's own checks are certain of and could not get put right. The reply above is whole; each point says what in it is meant.
function checksShown(checks, heldCopy) {
  const block = made("div", undefined, heldCopy ? "objections checks held" : "objections checks"), items = made("ul", undefined, "fault");
  block.setAttribute("role", "note");
  for (const one of checks) {
    const item = made("li");
    item.append(made("strong", /[.?!:]["”']?$/.test(one.about) ? one.about : one.about + "."), " " + one.wrong);
    items.append(item);
  }
  block.append(made("p", "NM's own checks could not confirm these points. Check them before you rely on them:", "objections-heading fault"), items);
  return block;
}

function objectionsShown(entry, objections, faults, heldCopy) {
  const block = made("div", undefined, "objections");
  block.setAttribute("role", "note");
  const toAdd = objections.points.filter((point) => point.weight !== "must fix");
  const list = (points, name) => {
    const items = made("ul", undefined, name);
    for (const point of points) {
      const item = made("li");
      item.append(laidOut(`**${point.about}.** ${point.wrong}`, [], () => {}));   // the reader marks its words as a reply does
      items.append(item);
    }
    return items;
  };
  if (faults.length) {
    const opening = objections.open
      ? (entry.draft ? "Do not send until the red points are resolved. NM's independent reading did not clear this draft after three readings:"
                     : "Not cleared by NM's independent reading after three readings. These points are still open:")
      : "NM's independent reading raised:";
    block.append(made("p", opening, "objections-heading fault"), list(faults, "fault"));
  }
  if (toAdd.length) block.append(made("p", "NM's independent reading suggests adding:", "objections-heading to-add"), list(toAdd, "to-add"));
  if (heldCopy) block.classList.add("held");
  return block;
}

function boardLink(words, number) {
  const button = made("button", words, "text-button");
  button.type = "button";
  button.onclick = () => {
    foldOnPhone();
    const item = at("entry-" + number);
    if (item) {
      item.tabIndex = -1;
      item.focus({preventScroll: true});
      item.scrollIntoView({block: "center"});
    }
  };
  return button;
}

// The matter board, its own column beside the conversation (the owner's word, 21 December 2026): where the matter stands first, then each
// dispute and where it stands, then what waits. Each item opens the reply behind it, and its sources open as that reply's do (FR-30).
// Words with their sources named in place, for a line that is itself a button.
function namedInPlace(words, sources) {
  return words.replace(/\ue000\d+\ue001(?:[\s,;]*\ue000\d+\ue001)*/g, (group) =>
    "(" + [...group.matchAll(/\ue000(\d+)\ue001/g)].map(([, number]) => sources?.[number - 1] ?? "source").join("; ") + ")");
}

function boardWords(words, sources, reply) {
  const held = made("div", undefined, "board-words");
  held.append(laidOut(words, sources ?? [], (source, button) => read(reply, source, button)));
  return held;
}

function showBoard(board, unreviewed) {
  const body = at("board-body");
  body.replaceChildren();
  function section(title, rows, name) {
    if (!rows.length) return;
    const part = made("section", undefined, name);
    part.append(made("h3", title));
    const list = made("ul");
    for (const row of rows) list.append(row);
    part.append(list);
    body.append(part);
  }
  const stands = made("section", undefined, "board-stands");
  stands.append(made("h3", "Where the matter stands"), made("p", board.state === "archived" ? "Archived matter" : "Current matter", "quiet"));
  const request = made("p", undefined, "board-request");
  request.append(boardLink("Original request", board.intent.number), " · ", board.intent.words);
  stands.append(request);
  if (board.missing_revision) {
    stands.append(made("p", `Input M${board.missing_revision} is missing after recovery. Please resupply its original words before relying on earlier work.`, "told"));
  }
  const situation = board.situation;
  if (situation) {
    const rows = [];
    for (const [field, label] of [["urgent", "Urgent"], ["stage", "Stage"], ["next", "Next steps"], ["missing", "Missing evidence"]]) {
      if (!situation[field]) continue;
      const line = made("li");
      line.append(boardLink(label, situation.reply), boardWords(situation[field], situation.sources, situation.reply));
      rows.push(line);
    }
    if (rows.length) {
      if (situation.earlier) stands.append(made("p", "Earlier checked situation; later input needs review.", "quiet"));
      if (unreviewed.includes(situation.reply)) stands.append(made("p", "Not yet reviewed", "step-mark"));
      const list = made("ul", undefined, "board-situation");
      list.append(...rows);
      stands.append(list);
    }
  }
  body.append(stands);
  // DR-018: the last days that still hold, nearest first, each with what it is for and how code counted it; where its starting date and
  // its period are written opens in the reading pane.
  section("Last days that hold", (board.last_days ?? []).map(one => {
    const row = made("li", undefined, "last-day");
    const inWords = (day) => new Date(day + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
    row.append(made("strong", inWords(one.day)));
    // CR-06: a wrong last day is marked beside the date itself, and not only below the reply.
    if (one.counted || one.unconfirmed) row.append(" ", made("span", (one.counted ? `NM's own count gives ${inWords(one.counted)}.` : "NM's own checks could not confirm what this date rests on.")
      + " Check this date before you rely on it.", "last-day-doubted"));
    row.append(" · " + one.purpose);
    const marks = [one.issue ?? "Whole matter"];
    if (one.earlier) marks.push("Earlier; later input needs review");
    const line = made("p", marks.join(" · "), "dispute-marks");
    if (daysLeft(one.day)) line.prepend(daysLeftShown(one.day), " · ");
    row.append(line);
    row.append(made("p", one.working, "last-day-working"));
    const opens = [[one.start, "Where the date is written"], [one.period, "Where the period is written"]];
    for (const [place, words] of opens.filter(([place]) => place)) {
      const open = made("button", words, "text-button source");
      open.type = "button";
      open.onclick = () => read(one.reply, place, open);
      row.append(open, " ");
    }
    return row;
  }), "board-last-days");
  // DR-047: what NM put on the board as it read and worked, before its reply. Each entry shows the words it rests on and where they are
  // written; it is marked until NM's independent reading has read the reply it belongs to.
  const kinds = {"party": "Party", "paper": "Paper", "date": "Date", "amount": "Amount", "fact": "Fact", "dispute": "Dispute",
                 "last day": "Last day"};
  section("From the papers and the work so far", (board.in_steps ?? []).map(one => {
    const row = made("li", undefined, "board-step");
    row.append(made("strong", (kinds[one.kind] ?? "Entry") + " · "), one.words);
    if (one.day) {
      const day = new Date(one.day + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
      row.append(" · ", made("strong", day));
      if (daysLeft(one.day)) row.append(" · ", daysLeftShown(one.day));
    }
    if (one.status !== "settled") {
      row.append(made("p", one.status === "unverified" ? "Unverified: NM's independent reading left a fault open in that reply"
                                                         : "Not yet reviewed", one.status === "unverified" ? "step-mark unverified" : "step-mark"));
    }
    row.append(made("p", `“${one.quote}” · ${one.source}`, "board-step-quote"));
    return row;
  }), "board-in-steps");
  const selected = answerDrafts.get(page.shown);
  if (selected && !board.questions.some(one => one.number === selected) && !pendingMessages.has(page.shown)) {
    answerDrafts.delete(page.shown);
    say("send-told", "This question was already answered. You can send any correction as a new message.");
  }
  showAnswering();
  section("Disputes", board.issues.map(one => {
    const row = made("li", undefined, one.state === "removed" ? "dispute closed" : "dispute");
    row.append(boardLink(one.name, one.reply));
    const marks = [one.state === "removed" ? "Closed" : one.priority ? `Priority ${one.priority}` : "Current"];
    if (one.earlier) marks.push("Earlier standing; later input needs review");
    row.append(made("p", marks.join(" · "), "dispute-marks"));
    if (one.standing) row.append(boardWords(one.standing, one.sources, one.reply));
    return row;
  }), "board-disputes");
  // CR-13 to CR-15: a question that something has been said of says where it stands, opens the message that says so, and can be answered all the same.
  const itStands = {"answered": ["You answered it", ". NM has not said yet whether that settles it."],
                    "answered in part": ["Answered in part", ". The rest is still missing."],
                    "somebody is finding out": ["Somebody is finding out", "."],
                    "the client does not know": ["Still missing: the client does not know", "."],
                    "the paper is lost or never was": ["Still missing: the paper is lost, or there never was one", "."],
                    "the client would rather not say": ["Still missing: the client would rather not say", "."],
                    "go on without it": ["Still missing: you said to go on without it", "."]};
  const questions = (left) => board.questions.filter(one => (Boolean(one.stands) && one.stands !== "somebody is finding out") === left).map(one => {
    const row = made("li");
    row.append(boardLink(namedInPlace(one.words, one.sources), one.number));
    if (one.stands) {
      const [before, after] = itStands[one.stands], said = made("p", before + " ", "dispute-marks"), source = made("span", "(");
      source.append(boardLink("your message", one.answer), ")");
      said.append(source, after);
      row.append(said);
    }
    const answer = made("button", "Answer this question", "text-button");
    answer.type = "button";
    answer.setAttribute("aria-pressed", String(answerDrafts.get(page.shown) === one.number));
    answer.onclick = () => {
      if (!page.view || page.masked || page.sending || pendingMessages.has(page.shown)) return;
      foldOnPhone();
      answerDrafts.set(page.shown, one.number);
      for (const other of body.querySelectorAll("button[aria-pressed]")) other.setAttribute("aria-pressed", String(other === answer));
      showAnswering();
      at("words").focus();
    };
    row.append(" ", answer);
    return row;
  });
  section("Questions awaiting an answer", questions(false));
  section("Questions left open", questions(true));
  section("Papers to confirm", board.gaps.map(one => {
    const row = made("li"), button = made("button", "Possibly missing · " + one.reference, "text-button");
    button.type = "button";
    button.onclick = () => { foldOnPhone(); at(one.anchor)?.click(); at(one.anchor)?.focus(); };
    row.append(button);
    return row;
  }));
  if (board.papers_held) body.append(made("p", "Original documentary coverage is currently unavailable."));
  section("Saved work", board.work.map(one => {
    const row = made("li");
    row.append(boardLink(one.form, one.number));
    if (one.earlier) row.append(" · Earlier saved work; later input needs review");
    return row;
  }));
  at("board").hidden = false;
}

// The matter board is always its own pane on the left, a fifth of the width, and can be collapsed to a strip (the owner's word,
// 21 December 2026). The choice is kept on this device. A phone has no room for two columns, so there it starts collapsed and,
// opened, lies over the conversation until something on it is chosen.
const phone = matchMedia("(max-width: 39.99rem)");
// The effort choice is remembered in this browser; it starts at Medium.
at("effort").value = ["low", "medium", "high"].includes(localStorage.getItem("nm.effort")) ? localStorage.getItem("nm.effort") : "medium";
at("effort").addEventListener("change", () => localStorage.setItem("nm.effort", chosenEffort()));
function boardFolded(folded) {
  document.body.classList.toggle("board-folded", folded);
  at("board-fold").setAttribute("aria-expanded", String(!folded));
  const says = folded ? "Expand the matter board" : "Collapse the matter board";
  at("board-fold").setAttribute("aria-label", says);
  at("board-fold").title = says;
  at("board-fold").textContent = folded ? "›" : "‹";
}
function foldOnPhone() { if (phone.matches) boardFolded(true); }
function showBoardColumn() { document.body.classList.toggle("with-board", !at("board").hidden); }
new MutationObserver(showBoardColumn).observe(at("board"), { attributes: true, attributeFilter: ["hidden"] });
boardFolded(phone.matches || localStorage.getItem("nm.board") === "folded");
phone.addEventListener("change", () => boardFolded(phone.matches || localStorage.getItem("nm.board") === "folded"));
at("board-fold").addEventListener("click", () => {
  const folded = !document.body.classList.contains("board-folded");
  boardFolded(folded);
  if (!phone.matches) localStorage.setItem("nm.board", folded ? "folded" : "open");
});
// The panes beside the conversation start just below the top bar, whose height changes as its links wrap. Its height is given as a
// class: the page's content policy refuses an inline style.
const topBar = document.querySelector(".top");
new ResizeObserver(() => {
  const height = topBar.getBoundingClientRect().height;
  for (const [name, fits] of [["top-mid", height > 70 && height <= 112], ["top-tall", height > 112 && height <= 132], ["top-taller", height > 132]]) {
    document.body.classList.toggle(name, fits);
  }
}).observe(topBar);

function showAnswering() {
  at("answering").hidden = !answerDrafts.has(page.shown);
}

at("cancel-answer").addEventListener("click", () => {
  if (page.sending || pendingMessages.has(page.shown)) return;
  answerDrafts.delete(page.shown);
  for (const button of at("board-body").querySelectorAll("button[aria-pressed]")) button.setAttribute("aria-pressed", "false");
  showAnswering();
  at("words").focus();
});

// -------------------------------------------------------------------------------------------------------------- the reading pane ---

async function read(number, source, button) {
  const matter = page.matter, view = page.view;
  closeReading(false);
  page.reading = button;
  page.readingOffset = button.getBoundingClientRect().top;
  button.setAttribute("aria-current", "true");
  at("reading-title").textContent = button.textContent;
  at("reading-title").removeAttribute("title");
  at("reading-words").replaceChildren("Opening…");
  at("reading").hidden = false;
  document.body.classList.add("reading");
  at("reading-title").focus();
  try {
    const found = await ask(`/api/matters/${matter}/entries/${number}/sources/${source}`, undefined, false, undefined, view);
    if (page.reading !== button || !await currentView(view) || page.reading !== button) return;
    if (found.edition) {
      const short = found.edition.startsWith("library-") ? found.edition.slice(8, 20) : found.edition;
      at("reading-title").textContent = `${button.textContent} · recorded edition ${short}`;
      at("reading-title").title = found.edition;
    } else at("reading-title").textContent = found.called || button.textContent;
    at("reading-words").replaceChildren(...withMarked(found.words, quotedBefore(button)));
    if (found.original) {
      const original = found.original, place = Number(original.anchor.split(".").at(-1));
      at("reading-words").dir = "auto";
      at("reading-original").append(originalNotes(original, false), originalMedia(original, place));
    }
    at("reading-words").querySelector("mark")?.scrollIntoView({ block: "center" });
    privacy.confirm(found);
  } catch (refused) {
    if (refused.status === 404 && page.view === view) {
      try { if (!await currentView(view)) return; }
      catch { return; }
    }
    if (page.reading === button) at("reading-words").textContent = refused.told ?? "NM cannot be reached just now.";
  }
}

function closeReading(back = true) {
  at("reading").hidden = true;
  document.body.classList.remove("reading");
  retireAudio(at("reading-original"));
  at("reading-original").replaceChildren();
  at("reading-words").replaceChildren();
  at("reading-words").removeAttribute("dir");
  at("reading-title").textContent = "";
  at("reading-title").removeAttribute("title");
  const button = page.reading;
  button?.removeAttribute("aria-current");
  if (back && button?.isConnected) {
    button.focus({preventScroll: true});
    window.scrollBy(0, button.getBoundingClientRect().top - page.readingOffset);
  }
  page.reading = null;
}

function showProgress(news) {
  const doing = {
    waiting: "Waiting for a work slot",
    running: news.progress.at(-1) ?? (page.doing || "NM is at work"),
    paused: `NM has paused. ${news.told ?? ""}`,
    stopped: "NM has stopped",
    // CR-17: what the advocate has already is being read. Nothing that they write waits for it.
    ...(news.reading_later && { waiting: "The marked reply will now be read independently", running: "The marked reply is being read independently" }),
  }[news.state];
  page.doing = news.state === "running" ? doing : "";
  page.turnState = news.state;
  page.turnId = news.control;
  page.turnChange = news.turn_change;
  const control = pendingControls.get(page.matter);
  // Here a button stands only to continue, or to try either again: work is stopped from the message box (the owner's word, 23 December 2026).
  const button = at("turn-control");
  button.hidden = !control && !["paused", "stopped"].includes(news.state);
  button.textContent = control ? "Retry " + (control.action === "stop" ? "Stop" : "Continue") : "Continue";
  // Continuing paused work waits for the current notices (FR-70.3); Stop never does.
  button.disabled = !!page.controlling || !page.view || (page.held && button.textContent.endsWith("Continue"));
  at("progress").hidden = !doing && !control;
  at("progress").dataset.state = news.state;
  if (!doing) return;
  at("doing").textContent = doing;
  at("doing-more").textContent = news.reading_later && news.state === "stopped" ? "The marked reply has not been read independently. Continue to have it read."
    : news.reading_later && news.state !== "paused" ? "You can write to NM meanwhile. If anything in it is wrong, NM says so here."
    : news.state === "stopped" ? "Further messages are saved until work is continued."
    : news.state === "paused" ? "Write to NM to carry on." : "You can close this page: the reply will be here when you come back.";
  // When NM's independent check held the reply back more often than NM corrects, what it found is shown with the pause.
  const findings = news.state === "paused" ? page.pausedFindings : null;
  at("paused-findings").hidden = !findings;
  at("paused-findings-words").textContent = findings ?? "";
}

// One small menu for a matter in the Recent work list, opened where it was asked for.
const matterMenu = made("div", undefined, "matter-menu");
matterMenu.setAttribute("role", "menu");
matterMenu.hidden = true;
function closeMatterMenus() { matterMenu.hidden = true; }
function openMatterMenu(matter, item) {
  const remove = made("button", "Delete", "");
  remove.type = "button";
  remove.setAttribute("role", "menuitem");
  remove.setAttribute("aria-label", `Delete this matter: ${matter.name}`);
  remove.addEventListener("click", async () => {
    closeMatterMenus();
    if (page.matter !== matter.matter || page.masked) await open(matter.matter);
    if (page.matter === matter.matter && page.view && !page.masked) chooseDeletion();
  });
  matterMenu.replaceChildren(remove);
  // Under the matter's name; the page's content policy refuses an inline position at the pointer.
  item.append(matterMenu);
  matterMenu.hidden = false;
  remove.focus();
}
document.addEventListener("click", (event) => { if (!matterMenu.contains(event.target)) closeMatterMenus(); });
document.addEventListener("keydown", (event) => { if (event.key === "Escape") closeMatterMenus(); });
window.addEventListener("wheel", closeMatterMenus, { passive: true });

async function showMatters() {
  if (page.restricted || page.confirmation || !at("owner-panel").hidden) return false;
  const view = page.view, value = page.value, visit = navigation;
  const same = () => visit === navigation && page.view === view && page.value === value && !at("again").open;
  if (!value || !same()) return false;
  // Recent matters are a session-scoped read. Even a refused target view
  // leaves the signed-in advocate free to return to their authorised matters.
  for (let attempt = 0; attempt < 2 && same(); attempt++) {
    let found;
    try { found = await ask("/api/matters"); }
    catch (error) { if (error instanceof Refused || !same()) throw error; else continue; }
    const { matters, position } = found;
    if (!same() || !/^[0-9a-f]{64}$/.test(position)) return false;
    const authorized = view ? await currentView(view, undefined, position)
      : await verifySession() && (await ask("/api/view?position=1")).position === position;
    if (!same()) return false;
    if (!authorized) {
      at("matters").replaceChildren();
      at("recent").hidden = true;
      continue;
    }
    at("recent").hidden = !matters.length;
    at("open-recent").hidden = !matters.length;
    if (!matters.length) browse(false);
    at("matters").replaceChildren(...matters.map((matter) => {
      const item = made("li"), link = made("a");
      link.append(made("span", matter.name, "matter-name"));
      link.href = `#${matter.matter}`;
      if (matter.matter === page.matter) link.setAttribute("aria-current", "page");
      const mark = matter.question_waiting ? "NM asks" : matter.new_reply && matter.matter !== page.matter ? "new reply" : DOING[matter.doing];
      if (mark && !page.papers) link.append(" ", made("span", mark, "mark-of-work"));
      if (matter.state === "archived") link.append(" ", made("span", "Archived", "mark-of-work"));
      item.append(link);
      // A matter's Delete opens with a right click on its name, or a long press on a phone (the owner's word, 21 December 2026).
      if (page.deletionEnabled) {
        link.addEventListener("contextmenu", (event) => {
          event.preventDefault();
          openMatterMenu(matter, item);
        });
        let pressed = null;
        link.addEventListener("pointerdown", (event) => {
          if (event.pointerType !== "touch") return;
          pressed = setTimeout(() => { pressed = "opened"; openMatterMenu(matter, item); }, 550);
        });
        for (const ending of ["pointerup", "pointercancel", "pointermove"]) {
          link.addEventListener(ending, () => { if (pressed && pressed !== "opened") clearTimeout(pressed); if (pressed !== "opened") pressed = null; });
        }
        link.addEventListener("click", (event) => { if (pressed === "opened") { event.preventDefault(); event.stopPropagation(); pressed = null; } });
      }
      return item;
    }));
    privacy.confirm(found);
    return true;
  }
  return false;
}

// ----------------------------------------------------------------------------------------------------------- following a matter ---

function takeStatus(news) {
  if (news.view !== page.view || page.masked || news.last < page.last) return;
  page.last = news.last;
  page.revision = Math.max(page.revision ?? 0, news.revision);
  showProgress(news);
  page.papers?.ready();
  refreshAllowance();
  privacy.confirm(news);
}

function take(news) {
  if (news.view !== page.view || (!news.reset && !page.masked && news.last < page.last)) return;
  if (page.masked || news.reset) {
    at("conversation").replaceChildren();
    if (page.masked) at("words").value = drafts.get(page.shown) ?? "";
    showAttached();
  }
  page.masked = false;
  at("write").hidden = false;
  page.last = news.last;
  page.contentLast = news.last;
  page.entryLast = news.entry_last;
  page.revision = news.revision;
  serverAhead = Date.parse(news.now) - Date.now();
  at("matter-name").textContent = news.name;
  at("delete-matter").hidden = !page.deletionEnabled;
  document.title = "Nyaymalaw";
  // What a downloaded file says at its top. The page says what NM is once, under the message box, and in no reply (the owner's word,
  // 23 December 2026).
  page.issueCaution = news.issue_caution || "";
  const before = at("conversation").lastElementChild;
  // Work can come in parts (CR-09): the page stays where it is while someone reads what stands above its end.
  const atTheEnd = !before || before.getBoundingClientRect().bottom <= window.innerHeight;
  news.entries.forEach(showEntry);
  markUnreviewed(news.unreviewed ?? []);
  // The conversation stands alone until NM has taken something in it for legal work: from then on its board and papers show beside it
  // (the owner's word, 23 December 2026).
  const begins = !page.legal && Boolean(news.legal);
  page.legal = Boolean(news.legal);
  if (page.legal) showBoard(news.board, news.unreviewed ?? []); else at("board").hidden = true;
  showBoardColumn();   // at once, because where the page then moves to depends on the width that the board leaves
  if (begins && page.stream) page.papers?.refresh(page.matter);
  page.standingChange = news.standing_change;
  page.boardSteps = news.board_steps;
  const historical=new Map();
  const assessment=news.standing;
  if (assessment?.state==="pending" || assessment?.state==="held") {
    for (const label of assessment.scope ?? news.board.work.map(work=>"M"+work.number)) historical.set(label,"held");
  }
  for (const point of assessment?.points ?? []) {
    if (historical.get(point.entry)!=="held" && (point.state!=="unchanged" || !historical.has(point.entry))) historical.set(point.entry,point.state);
  }
  for (const reply of at("conversation").querySelectorAll(".nms")) {
    reply.querySelector(".historical-work")?.remove();
    const state=historical.get("M"+reply.id.slice(6)), controls=reply.querySelector(".export-controls");
    if (controls) controls.hidden=!!state && state!=="unchanged";
    if (state) {
      const mark=made("p",state==="unchanged" ? "Earlier work · independently checked unchanged" : "Earlier work · current use held. Review the current standing before relying on it.", "historical-work told");
      reply.insertBefore(mark,reply.querySelector(".reply"));
    }
  }
  if (news.standing?.notice) {
    const box = made("section", "", "told");
    box.id = "current-standing";
    box.append(made("h3", "Earlier work · current standing"), made("p", news.standing.notice));
    for (const point of news.standing.points ?? []) {
      const line = made("p", "");
      line.append(boardLink("Earlier work " + point.entry, Number(point.entry.slice(1))),
        " · " + (point.topic ? point.topic + " · " : "") + point.state + " · " + point.reason);
      if (point.action) line.append(" · " + point.action);
      box.append(line);
      if (point.copies?.length) {
        const affected=made("details");
        affected.append(made("summary",point.copies.length+" affected or possible prior copies"));
        const copies=made("ul");
        for (const copy of point.copies) copies.append(made("li",copy.certainty+" "+copy.format+" copy · "+when(new Date(copy.at))));
        affected.append(copies);
        box.append(affected);
      }
      for (const source of point.sources ?? []) {
        const original=made("details");
        original.append(made("summary", "Read original · "+source.name),made("p", source.words));
        box.append(original);
      }
    }
    if (news.standing.export_ready) {
      const controls=made("div",undefined,"export-controls");
      const status=made("p","","told"); status.setAttribute("role","status");
      for (const [format,title] of [["word","Download corrected Word"],["pdf","Download corrected PDF"]]) {
        const button=made("button",title,"text-button"); button.type="button";
        button.onclick=async()=>{
          const view=page.view,matter=page.matter; button.disabled=true;
          status.textContent="Preparing and checking the updated comparison…";
          try {
            const file=await ask(`/api/matters/${matter}/export`,{version:COMMAND_VERSION,view,number:news.standing.work,format});
            if (page.view!==view || page.matter!==matter || !box.isConnected) return;
            if (file.caution!==(page.issueCaution || "")) throw new Error("The declaration changed. Reopen this matter.");
            await privacy.download(file,"corrected-comparison"+(format==="word"?".docx":".pdf"));
            status.textContent="The inspected updated comparison was given to your browser.";
          } catch(error) { status.textContent=error.told || error.message; }
          finally { button.disabled=false; }
        };
        controls.append(button);
      }
      controls.append(status);
      box.append(controls);
    }
    if (news.standing.points?.some(point=>point.state!=="unchanged")) box.append(made("p","Earlier changed or unexamined instruments remain held until their own revised versions are checked.","told"));
    // Just under "Where the matter stands", which stays the board's top item (the owner's word, 21 December 2026).
    const stands = at("board-body").querySelector(".board-stands");
    if (stands) stands.after(box); else at("board-body").prepend(box);
  }
  page.pausedFindings = news.findings ?? null;
  showProgress(news);
  page.papers?.ready();
  refreshAllowance();
  at("send").disabled = page.sending || page.paperStaged || page.held;
  if (atTheEnd && news.entries.length) {
    const last = at("conversation").lastElementChild, first = before?.nextElementSibling ?? last;
    // A long message of the advocate's own is shown by its end: what NM shows and asks next comes below it (CR-07).
    const seen = last.classList.contains("yours") ? [at("progress")] : [last, first];
    // While the advocate writes, the box they write in stays in sight below it: an answer to a question can be under way when the next ones come.
    if (document.activeElement === at("words") && (at("words").value || !at("answering").hidden)) seen.push(at("write"));
    // A matter opened from the list of recent work leaves the list in sight: on a phone it stands above the matter, and not beside it.
    if (!before && document.body.classList.contains("browsing")) seen.push(at("recent"));
    for (const one of seen) one.scrollIntoView({ block: "nearest" });
  }
  remindPendingMessage();
  privacy.confirm(news);
}

async function readWorkspace(matter, view, after = 0) {
  const captured = privacy.epoch();
  const read = async operation => {
    const controller = new AbortController(), limit = setTimeout(() => controller.abort(), 3000);
    try { return await operation(controller.signal); }
    finally { clearTimeout(limit); }
  };
  for (let attempt = 0; attempt < 2 && page.view === view && captured === privacy.epoch(); attempt++) {
    try {
      const found = await read(signal => ask(`/api/matters/${matter}?after=${after}`, undefined, false, signal, view));
      if (captured !== privacy.epoch()) return null;
      if (found.view !== view) throw new Refused(404, "This view could not be confirmed.");
      return await read(signal => currentView(view, signal)) ? found : null;
    } catch (error) {
      if (captured !== privacy.epoch()) return null;
      if (error.status === 404 && page.view === view) {
        if (await read(signal => currentView(view, signal))) denyMatter();
        return null;
      }
      if (attempt || (error.status && error.status < 500)) throw error;
    }
  }
  return null;
}

// Remove every visible private projection before reconnecting. A transient
// break retains the unsent message and pending receipts only in memory.
function maskMatter() {
  folderView.clear();
  if (!page.masked) drafts.set(page.shown, at("words").value);
  page.masked = true;
  at("words").value = ""; showHalt();
  at("attached").replaceChildren();
  at("write").hidden = true;
  at("delete-matter").hidden = true;
  at("send").disabled = true;
  at("progress").hidden = true;
  at("turn-control").hidden = at("turn-control").disabled = true;
  at("doing").textContent = at("doing-more").textContent = "";
  at("matter-name").textContent = "Checking current access…";
  document.title = "Nyaymalaw";
  at("conversation").replaceChildren();
  at("board-body").replaceChildren();
  at("board").hidden = true;
  closeReading(false);
  page.papers?.mask();
  for (const link of at("matters").querySelectorAll("a")) {
    if (link.getAttribute("href") === "#" + page.matter) link.closest("li").remove();
  }
}

function denyMatter(message = "This could not be found.", permanent = true) {
  stopFollowing();
  maskMatter();
  if (permanent) {
    drafts.delete(page.shown);
    waitingPapers.delete(page.shown);
    answerDrafts.delete(page.shown);
    pendingMessages.delete(page.shown);
    pendingControls.delete(page.matter);
  }
  page.papers?.clear();
  page.view = null;
  serverView = undefined;
  at("matter-name").textContent = message;
  say("connection");
  say("send-told", message);
  showMatters().catch(() => {});
}

async function refreshDeletionStatuses() {
  const value = page.value, epoch = privacy.epoch();
  if (!value || !page.deletionEnabled || page.confirmation) return;
  const found = await ask("/api/deletion/pending", {});
  if (page.value !== value || epoch !== privacy.epoch() || !await verifySession() || epoch !== privacy.epoch()) return;
  const list = at("deletion-receipt-list");
  list.replaceChildren();
  for (const receipt of found.receipts) {
    const item = made("li");
    if (receipt.phase === "prepared") {
      item.textContent = "A deletion was prepared. It has not been confirmed.";
      if (receipt.challenge) {
        const cancel = made("button", "Cancel preparation", "text-button");
        cancel.type = "button";
        cancel.addEventListener("click", async () => {
          try {
            await ask("/api/deletion/cancel", { operation: receipt.operation, challenge: receipt.challenge });
            await refreshDeletionStatuses();
            await showMatters();
          } catch { say("send-told", "NM could not confirm the cancellation. Retry it."); }
        });
        item.append(" ", cancel);
      }
    } else {
      item.textContent = receipt.phase === "accepted"
        ? `Deleted from NM. Remaining copies due by ${when(receipt.deadline)} IST.`
        : `Access stopped. Protected deletion pending. Deadline ${when(receipt.deadline)} IST.`;
      if (receipt.phase === "frozen") {
        const check = made("button", "Check status", "text-button");
        check.type = "button";
        check.addEventListener("click", async () => {
          try {
            await ask("/api/deletion/status", { operation: receipt.operation });
            await refreshDeletionStatuses();
          } catch { say("send-told", "NM could not confirm the status. Retry it."); }
        });
        item.append(" ", check);
      }
    }
    list.append(item);
  }
  at("deletion-receipts").hidden = !found.receipts.length;
}

const proofNames = { google: "Google", microsoft: "Microsoft", password: "Email and password" };
async function enterConfirmation(attempt, kind) {
  if (!privacy.enabled()) return attempt;
  // Keep only the opaque preparation and same-identity check. Retiring the
  // original document clears all ordinary displays, input and queued actions.
  const saved = {operation: attempt.operation, challenge: attempt.challenge, person: attempt.person, phase: "prepared"};
  confirmationTransition = true;
  try {
    if (!await privacy.retire() || !await privacy.start(true)) return null;
    const me = await ask("/api/me");
    if (!me.signed_in || me.person !== saved.person) {
      await privacy.retire();
      return null;
    }
    page.value = me.page_value;
    page.person = me.person;
    page.restricted = Boolean(me.restricted);
    page.confirmation = true;
    at("starting").hidden = true;
    if (kind === "deletion") {
      deletionAttempt = saved;
      at("delete-target").textContent = "";
      at("delete-status").textContent = "This selection is prepared. Confirm or cancel.";
      at("delete-next").textContent = "Confirm deletion";
      at("delete-next").hidden = at("delete-cancel").hidden = false;
      at("delete-dialog").showModal();
    } else {
      closureAttempt = saved;
      at("closure-told").textContent = "";
      at("closure-confirm").disabled = false;
      at("closure-dialog").showModal();
    }
    return saved;
  } finally {
    confirmationTransition = false;
  }
}

async function leaveConfirmation(matter = null) {
  if (!privacy.enabled()) return matter ? open(matter) : begin();
  confirmationTransition = true;
  try {
    if (!await privacy.retire()) return;
    if (matter) history.replaceState(null, "", location.pathname + "#" + matter);
  } finally {
    confirmationTransition = false;
  }
  await begin();
}

async function showFreshProof(attempt, id) {
  await privacy.drain();
  const found = await ask("/api/account-security");
  if (attempt !== deletionAttempt && attempt !== closureAttempt) return;
  const methods = found.restricted ? found.proof_methods : found.methods.map(method => method.provider);
  const host = at(id);
  host.replaceChildren();
  const offered = [...new Set(methods)].filter(method => method === "password" || found.providers.includes(method));
  if (!offered.length) throw new Error("No proof method");
  const label = document.createElement("label");
  label.textContent = "Confirm your identity";
  const select = document.createElement("select");
  for (const method of offered) {
    const option = document.createElement("option");
    option.value = method;
    option.textContent = proofNames[method];
    select.append(option);
  }
  label.append(select);
  const passwordLabel = document.createElement("label");
  passwordLabel.textContent = "Current password";
  const password = document.createElement("input");
  password.type = "password";
  password.autocomplete = "current-password";
  passwordLabel.append(password);
  const update = () => { passwordLabel.hidden = select.value !== "password"; password.value = ""; };
  select.addEventListener("change", update);
  host.append(label, passwordLabel);
  update();
  attempt.fresh = { select, password, revision: found.revision, operation: newRequest() };
}

async function prove(attempt, action) {
  await privacy.drain();
  if (!attempt.fresh) throw new Error("No proof method");
  const {select, password, revision, operation} = attempt.fresh;
  const values = select.value === "password" ? {password: password.value} : {proof_provider: select.value};
  password.value = "";
  const answer = await ask("/api/account-security", {operation, expected: revision, action,
    fields: {target: attempt.operation, challenge: attempt.challenge}, ...values});
  if (answer.page) {
    if (!privacy.enabled() || await privacy.retire()) location.assign(answer.page);
    return null;
  }
  return answer;
}

function chooseDeletion() {
  if (!page.deletionEnabled || !page.matter || !page.view || page.masked || !Number.isInteger(page.revision)) return;
  deletionAttempt = { matter: page.matter, view: page.view, revision: page.revision, operation: newRequest(),
    phase: "preview", person: page.person };
  at("delete-proof").replaceChildren();
  at("delete-target").textContent = at("matter-name").textContent;
  at("delete-status").textContent = "";
  at("delete-next").textContent = "Prepare deletion";
  at("delete-next").hidden = at("delete-cancel").hidden = false;
  at("delete-dialog").showModal();
}

async function deletionResult(result, attempt) {
  if (deletionAttempt !== attempt || page.person !== attempt.person) return;
  attempt.phase = result.phase;
  if (result.phase === "prepared") {
    attempt.challenge = result.challenge;
    if (result.feedback_pending) {
      stopFollowing();
      maskMatter();
      at("delete-target").textContent="";
      at("delete-proof").replaceChildren();
      at("delete-status").textContent="A private feedback view is clearing. This preparation is reversible. Retry before confirming.";
      at("delete-next").textContent="Retry preparation";
      attempt.phase="preparing";
      return;
    }
    if (privacy.enabled() && !page.confirmation) {
      attempt = await enterConfirmation(attempt, "deletion");
      if (!attempt) return;
    } else {
      navigation++;
      stopFollowing();
      maskMatter();
      page.view = null;
      serverView = undefined;
      at("delete-target").textContent = "";
      at("delete-status").textContent = "This selection is prepared. Confirm or cancel.";
      at("delete-next").textContent = "Confirm deletion";
    }
    try { await showFreshProof(attempt, "delete-proof"); }
    catch (error) { at("delete-status").textContent = error.told ?? "The earlier private view must be cleared. Retry this preparation."; }
  } else if (result.phase === "cancelled") {
    const matter = result.matter;
    deletionAttempt = null;
    at("delete-proof").replaceChildren();
    at("delete-dialog").close();
    if (privacy.enabled()) await leaveConfirmation(matter);
    else open(matter ?? attempt.matter).catch(() => {});
  } else if (["frozen", "accepted"].includes(result.phase)) {
    at("delete-proof").replaceChildren();
    at("delete-target").textContent = "";
    at("delete-cancel").hidden = true;
    at("delete-next").textContent = result.phase === "accepted" ? "Close" : "Check status";
    at("delete-status").textContent = result.phase === "accepted"
      ? `Deleted from NM. Remaining copies are due by ${when(result.deadline)} IST.`
      : `Access has been stopped. NM cannot yet confirm protected deletion. Deadline ${when(result.deadline)} IST.`;
    if (!privacy.enabled()) { denyMatter("This matter is unavailable."); refreshDeletionStatuses().catch(() => {}); }
    else if (result.phase === "accepted") {
      deletionAttempt = null;
      await leaveConfirmation();
    }
  }
}

async function deletionAction(cancel = false) {
  const attempt = deletionAttempt;
  if (!attempt || attempt.person !== page.person) return;
  if (attempt.phase === "preview" && cancel) {
    deletionAttempt = null; at("delete-dialog").close(); return;
  }
  if (attempt.phase === "accepted") {
    deletionAttempt = null; at("delete-dialog").close(); if (page.confirmation) await leaveConfirmation(); return;
  }
  const recoveringPreparation = attempt.phase === "preparing";
  const action = attempt.phase === "preview" || recoveringPreparation ? "prepare"
    : cancel ? "cancel" : attempt.phase === "prepared" ? "confirm" : "status";
  const fields = action === "prepare" ? { matter: attempt.matter, revision: attempt.revision, view: attempt.view }
    : action === "status" ? {} : { challenge: attempt.challenge };
  if (action === "prepare") attempt.phase = "preparing";
  at("delete-next").disabled = at("delete-cancel").disabled = true;
  try {
    let result;
    if (action === "confirm") {
      if (!attempt.fresh) { await showFreshProof(attempt, "delete-proof"); return; }
      const accepted = await prove(attempt, "delete_proof");
      if (!accepted) return;
      result = accepted.deletion;
    } else result = await ask(`/api/deletion/${action}`, { operation: attempt.operation, ...fields });
    if (cancel && action === "prepare" && result.phase === "prepared") {
      result = await ask("/api/deletion/cancel", { operation: attempt.operation, challenge: result.challenge });
    }
    await deletionResult(result, attempt);
  } catch (error) {
    at("delete-status").textContent = error.told ?? "NM could not confirm this step. Retry the same operation.";
  } finally {
    at("delete-next").disabled = at("delete-cancel").disabled = false;
  }
}

at("delete-matter").addEventListener("click", chooseDeletion);
at("delete-next").addEventListener("click", () => deletionAction());
at("delete-cancel").addEventListener("click", () => deletionAction(true));
at("delete-dialog").addEventListener("cancel", event => { event.preventDefault(); });

async function prepareClosure() {
  if (closureAttempt && !closureAttempt.preparing) return;
  let attempt = closureAttempt ?? { operation: newRequest(), person: page.person };
  closureAttempt=attempt;
  at("closure-told").textContent = "";
  at("closure-proof").replaceChildren();
  at("closure-confirm").disabled = true;
  at("closure-dialog").showModal();
  try {
    const found = await ask("/api/closure/prepare", {operation: attempt.operation});
    if (closureAttempt !== attempt) return;
    attempt.challenge = found.challenge;
    if (found.feedback_pending) {
      attempt.preparing=true;
      at("closure-confirm").textContent="Retry preparation";
      at("closure-confirm").disabled=false;
      at("closure-told").textContent="A private feedback view is clearing. This preparation is reversible. Retry before confirming.";
      return;
    }
    attempt.preparing=false;
    at("closure-confirm").textContent="Confirm account closure";
    if (privacy.enabled()) {
      attempt = await enterConfirmation(attempt, "closure");
      if (!attempt) return;
    }
    await showFreshProof(attempt, "closure-proof");
    if (closureAttempt === attempt) at("closure-confirm").disabled = false;
  } catch (error) { at("closure-told").textContent = error.told ?? "Could not prepare closure. Cancel and try again."; }
}

async function confirmClosure() {
  const attempt = closureAttempt;
  if (!attempt || attempt.person !== page.person) return;
  if (attempt.preparing) { await prepareClosure(); return; }
  at("closure-confirm").disabled = at("closure-cancel").disabled = true;
  try {
    const done = await prove(attempt, "close_proof");
    if (!done) return;
    if (done.closure) {
      authSignals?.postMessage("signed-out");
      if (privacy.enabled()) await privacy.retire();
      retirePrivate();
      location.replace("/app?closure=1");
    }
  } catch (error) {
    at("closure-told").textContent = error.told ?? "NM could not confirm closure. Check its status.";
    // The prepared cookie is opaque and is available even if the account was frozen before the reply was lost.
    at("closure-retry-from-dialog").hidden = false;
  } finally {
    at("closure-confirm").disabled = at("closure-cancel").disabled = false;
  }
}

async function cancelClosure() {
  const attempt = closureAttempt;
  try {
    if (attempt?.challenge) await ask("/api/closure/cancel", {operation: attempt.operation, challenge: attempt.challenge});
    closureAttempt = null;
    at("closure-proof").replaceChildren();
    at("closure-dialog").close();
    if (page.confirmation) await leaveConfirmation();
  } catch (error) { at("closure-told").textContent = error.told ?? "Could not cancel this preparation. Retry."; }
}
async function checkClosure() {
  try {
    const found = await ask("/api/closure/status");
    at("closure-status").textContent = found.phase === "accepted"
      ? `Account closed. Remaining copies are due by ${when(found.deadline)} IST.`
      : found.phase === "frozen" ? `Access stopped. Protected removal pending. Deadline ${when(found.deadline)} IST.`
      : "Closure has not been confirmed.";
  } catch { at("closure-status").textContent = "NM could not confirm the closure status. Try again."; }
}
at("account-close").addEventListener("click", prepareClosure);
at("closure-confirm").addEventListener("click", confirmClosure);
at("closure-cancel").addEventListener("click", cancelClosure);
at("closure-dialog").addEventListener("cancel", event => { event.preventDefault(); });
at("closure-retry").addEventListener("click", checkClosure);
at("closure-retry-from-dialog").addEventListener("click", () => location.replace("/app?closure=1"));

async function controlTurn() {
  if (!page.view || page.masked || !page.matter || page.controlling || !page.turnId || !Number.isInteger(page.turnChange)) return;
  const matter = page.matter, view = page.view;
  let command = pendingControls.get(matter);
  if (!command) {
    command = Object.freeze({ matter, control: page.turnId, expected_change: page.turnChange, expected_revision: page.revision,
      action: ["paused", "stopped"].includes(page.turnState) ? "continue" : "stop", request: newRequest() });
    pendingControls.set(matter, command);
  }
  page.controlling = true;
  at("turn-control").disabled = true;
  try {
    for (let tries = 0; tries < SEND_TRIES; tries++) {
      if (page.view !== view) return;
      try {
        const receipt = await ask("/api/control", { ...command, version: COMMAND_VERSION, view });
        if (receipt.control !== command.control || receipt.state !== (command.action === "stop" ? "stopped" : "waiting")
            || !Number.isInteger(receipt.change) || receipt.change <= command.expected_change) throw new Error("Incomplete control receipt");
        pendingControls.delete(matter);
        if (page.view === view) {
          const news = await readWorkspace(matter, view, page.contentLast);
          if (news) { take(news); say("send-told"); }
        }
        return;
      } catch (error) {
        if (error instanceof Refused && error.status < 500) {
          pendingControls.delete(matter);
          if (page.view === view) {
            say("send-told", "The turn has changed. Read its current status before trying again.");
            const news = await readWorkspace(matter, view, page.contentLast);
            if (news) take(news);
          }
          return;
        }
        if (tries + 1 < SEND_TRIES) await wait(nextTry(tries));
      }
    }
    if (page.view === view) say("send-told", "The control is unconfirmed. Retry the same action to check its receipt.");
  } finally {
    page.controlling = false;
    if (page.view === view) {
      const button = at("turn-control");
      button.disabled = false;
      if (pendingControls.has(matter)) {
        button.textContent = command.action === "stop" ? "Retry Stop" : "Retry Continue";
        button.hidden = false;
      }
    }
  }
}

function stopFollowing() {
  page.stream?.close();
  clearTimeout(page.timer);
  page.stream = null;
}

function follow(after = page.last) {
  stopFollowing();
  const matter = page.matter, view = page.view;
  if (!matter || !view) return;
  const path = `/api/matters/${matter}/progress?after=${after}`;
  const stream = page.stream = privacy.enabled() ? privateStream(path, privacy) : new EventSource(path);
  let updates = Promise.resolve();
  const active = () => page.matter === matter && page.view === view && page.stream === stream && !at("again").open;
  const lost = () => {
    if (!active()) return;
    const resume = page.last;
    stopFollowing();
    maskMatter();
    say("connection", "The connection to NM was lost. Reconnecting…");
    async function recover() {
      if (page.view !== view || page.matter !== matter || at("again").open) return;
      try {
        const found = await readWorkspace(matter, view);
        if (!found) return;
        take(found);
        page.papers?.refresh(matter);
        follow(resume);
        say("connection");
        showMatters().catch(() => {});
      } catch {
        if (page.view === view && !at("again").open) page.timer = setTimeout(recover, nextTry(page.tries++));
      }
    }
    page.timer = setTimeout(recover, nextTry(page.tries++));
  };
  stream.onopen = () => { if (active()) { page.tries = 0; say("connection"); } };
  stream.onmessage = (sent) => {
    updates = updates.then(async () => {
      if (!active()) return;
      const news = sent.value ?? JSON.parse(sent.data);
      if (news.view !== view) { denyMatter("This view has changed. Reopen it to continue.", false); return; }
      if (!news.reset && news.last <= page.last) return;
      // Work that has just paused is read again in full: what NM's independent check found comes with the matter, never with progress.
      const paused = news.state === "paused" && page.turnState !== "paused";
      if (news.reset || paused || news.entry_last !== page.entryLast || news.standing_change !== page.standingChange ||
          news.board_steps !== page.boardSteps || Boolean(news.legal) !== page.legal) {
        const found = await readWorkspace(matter, view, news.reset ? 0 : page.contentLast);
        if (active() && found) take(found);
        if (active()) showMatters().catch(() => {});
      } else if (await showMatters() && active()) {
        takeStatus(news);
      } else if (active()) lost();
    }).catch(lost);
  };
  stream.addEventListener("closed", lost);
  stream.onerror = lost;
}

async function open(matter) {
  folderView.clear();
  const visit = ++navigation;
  if (privacy.enabled()) privacy.invalidate();
  if (page.shown !== undefined && !page.masked) drafts.set(page.shown, at("words").value);
  stopFollowing();
  Object.assign(page, { matter, shown: matter ?? "new", last: 0, contentLast: 0, entryLast: 0, masked: false,
    revision: matter ? null : 0, tries: 0, doing: "", view: null, turnId: null, turnChange: null, legal: false });
  page.papers?.clear();
  for (const id of ["connection", "send-told"]) say(id);
  at("progress").hidden = true;
  closeReading(false);
  at("conversation").replaceChildren();
  at("board-body").replaceChildren();
  at("board").hidden = true;
  at("matter-name").textContent = "";
  document.title = "Nyaymalaw";
  at("start").hidden = Boolean(matter);
  at("matter").hidden = !matter;
  at("delete-matter").hidden = true;
  at("words").value = drafts.get(page.shown) ?? "";
  showAttached();
  showAnswering();
  at("words").placeholder = matter ? "Write to NM, or correct a fact" : "What has happened, and what you need";
  at("new-matter").toggleAttribute("aria-current", !matter);
  at("send").disabled = true;
  try {
    await openView(matter, visit);
  } catch (error) {
    if (visit === navigation) {
      say("send-told", error.told ?? "The current view could not be confirmed. Reopen this page to retry.");
      if (matter) at("matter-name").textContent = error.told ?? "This matter could not be opened.";
      at("write").hidden = error.status === 404;
      if (error.status === 404) { denyMatter(); await showMatters(); }
    }
    return;
  }
  if (visit !== navigation) return;
  at("send").disabled = !!matter || page.sending || page.held;
  if (!matter) {
    page.papers?.(matter);
    page.papers?.ready();
    document.title = "Nyaymalaw";
    remindPendingMessage();
    await showMatters();
    return;
  }
  try {
    const view = page.view, captured = privacy.epoch();
    const news = await readWorkspace(matter, page.view);
    if (visit !== navigation || captured !== privacy.epoch() || page.view !== view) return;
    if (!news) {
      if (!page.masked) {
        at("matter-name").textContent = "The current view could not be confirmed.";
        say("send-told", "Reopen this matter to retry.");
      }
      await showMatters();
      return;
    }
    take(news);
    page.papers?.(matter);
    page.papers?.ready();
    follow();
  } catch (refused) {
    if (visit === navigation && refused.status !== 401) {
      at("matter-name").textContent = refused.told ?? "NM cannot be reached just now.";
      at("write").hidden = refused.status === 404;
    }
  }
  await showMatters();
}

function openWhatTheAddressSays() {
  if (!page.value || (privacy.enabled() && !privacy.active()) || page.restricted || page.confirmation ||
      confirmationTransition || !at("owner-panel").hidden) return;
  const matter = location.hash.slice(1);
  const visit = navigation + 1;
  at("write").hidden = false;
  return open(matter || null).then(() => {
    if (visit !== navigation || !page.value) return;
    at(matter ? "matter-name" : "start-title").focus({ preventScroll: true });
    refreshAllowance();
    refreshDeletionStatuses().catch(() => {});
  }).catch(() => {});
}

// --------------------------------------------------------------------------------------------------------------------- sending ---

function remindPendingMessage() {
  // A transient masked workspace can recover after a send lost its current-view
  // confirmation. Keep the original operation and invite its exact retry.
  if (page.sending || page.masked || !page.view || page.restricted || page.confirmation ||
      at("again").open || (privacy.enabled() && !privacy.active())) return;
  const message = pendingMessages.get(page.shown), told = at("send-told").textContent;
  if (!message || (told && told !== "Checking whether your message was saved…")) return;
  const same = at("words").value === message.words && answerDrafts.get(page.shown) === message.answers;
  say("send-told", same
    ? "NM cannot confirm receipt. Your message is still in the box. Retry it unchanged."
    : "An earlier submission is unconfirmed. Restore its text and retry it unchanged first.");
}

function matchesReceipt(receipt, message) {
  return receipt && typeof receipt === "object" && !Array.isArray(receipt)
    && Object.keys(receipt).sort().join(",") === "ahead,matter,number,request"
    && receipt.request === message.request
    && typeof receipt.matter === "string" && /^matter-[23456789abcdefghijkmnpqrstuvwxyz]{16}$/.test(receipt.matter)
    && Number.isSafeInteger(receipt.number) && receipt.number > message.expected_revision
    && Number.isSafeInteger(receipt.ahead) && receipt.ahead >= 0
    && (message.matter === "new" ? receipt.number === 1 : receipt.matter === message.matter);
}

async function send(event) {
  event.preventDefault();
  const words = at("words").value;
  if (page.sending || page.paperStaged || !words.trim()) return;
  if (!Number.isInteger(page.revision) || !page.view) return say("send-told", "Wait for the current conversation to open.");
  if (attached().length && page.papers) return sendWithPapers(words);
  const from = page.shown;
  const view = page.view, value = page.value;
  const active = () => page.view === view && page.value === value && !page.masked && !at("again").open;
  let message = pendingMessages.get(from);
  const answers = answerDrafts.get(from);
  if (message && (message.words !== words || message.answers !== answers)) {
    return say("send-told", "An earlier submission is unconfirmed. Restore its text and retry it unchanged first.");
  }
  if (!message) {
    message = Object.freeze({ matter: page.matter ?? "new", words, request: newRequest(), expected_revision: page.revision,
                              effort: chosenEffort(), ...(answers === undefined ? {} : {answers}) });
    pendingMessages.set(from, message);
  }
  page.sending = at("send").disabled = true;
  say("send-told");
  try {
    let saved;
    for (let tries = 0; !saved && tries < SEND_TRIES; tries++) {
      if (!active()) return;  // retry only in its still-admitted matter and session
      let timedOut = false;
      // The receipt and each current-view read are distinct bounded requests.
      // A slow successful send must still have time to check current authority.
      const bounded = async operation => {
        const controller = new AbortController(), deadline = setTimeout(() => controller.abort(), RECEIPT_WAIT);
        try { return await operation(controller.signal); }
        finally { timedOut = controller.signal.aborted; clearTimeout(deadline); }
      };
      try {
        if (tries && !await bounded(signal => currentView(view, signal))) return;
        if (!active()) return;
        const receipt = await bounded(signal => ask("/api/messages", { ...message, version: COMMAND_VERSION, view }, false, signal));
        if (!matchesReceipt(receipt, message)) throw new Error("Incomplete message receipt");
        if (!active() || !await bounded(signal => currentView(view, signal)) || !active()) return;
        saved = receipt;
      } catch (refused) {
        // "Try again shortly" (503) saved nothing. The same request goes again on the usual schedule; the store answers a
        // repeated request with its first receipt, so it can never be saved twice. The last refusal is shown as it is.
        if (refused instanceof Refused && (refused.status !== 503 || tries + 1 === SEND_TRIES)) throw refused;
      }
      if (!saved && tries + 1 < SEND_TRIES && active()) {
        say("send-told", "Checking whether your message was saved…");
        if (!timedOut) await wait(nextTry(tries));
      }
    }
    if (!active()) return;
    if (!saved) {
      return say("send-told", "NM cannot confirm receipt. Your message is still in the box. Retry it unchanged.");
    }
    pendingMessages.delete(from);
    if (from!=="new" && page.matter===saved.matter) page.papers?.refresh(saved.matter);
    refreshAllowance();
    if (page.view === view) page.revision = Math.max(page.revision ?? 0, saved.number);
    say("send-told");
    drafts.delete(from);
    answerDrafts.delete(from);
    if (page.view === view) {
      showAnswering();
      if (at("words").value === words) { at("words").value = ""; showHalt(); }
      else if (from === "new") {
        // The advocate edited the box during this send; keep that unsent correction in the created matter.
        drafts.set(saved.matter, at("words").value);
        at("words").value = ""; showHalt();
      }
      if (from === "new") location.hash = saved.matter;
    }
  } catch (refused) {
    if (active() && refused.status >= 400 && refused.status < 500 && refused.status !== 401) pendingMessages.delete(from);
    if (active() && refused.status !== 401) say("send-told", `${refused.told} Your message is still in the box.`);
  } finally {
    page.sending = false;
    at("send").disabled = !page.view || page.masked || at("again").open || !Number.isInteger(page.revision) || !!page.paperStaged || page.held;
    remindPendingMessage();
  }
}

// ------------------------------------------------------------------------------------------------------------------ signing in ---

function signInAgain() {
  if (page.value && !at("again").open) {
    accountView.retire();
    ownerView.hide();
    at("allowance-values").textContent = "";
    at("allowance-panel").hidden = true;
    stopFollowing();
    closeReading(false);
    page.papers?.clear();
    at("work").hidden = at("places").hidden = true;
    at("again").showModal();
  }
}

async function revokedIdentity() {
  if (!privacy.enabled()) return signInAgain();
  if (!await privacy.retire()) return;
  // Show only the familiar neutral sign-in-again control after the full
  // prior private document has positively retired.
  if (!at("sign-in").hidden) return;
  at("starting").hidden = true;
  at("again-note").textContent = "Your sign-in has ended. This view has been cleared. Sign in again to check your saved work.";
  if (!at("again").open) at("again").showModal();
}

// Explicit sign-out across tabs or a different signed-in identity retires all
// earlier private DOM and pending actions, including those awaiting a response.
function retirePrivate() {
  folderView.clear();
  at("fault-panel").hidden=true; at("fault-notices").replaceChildren(); at("fault-status").textContent="";
  faultContinue=null; faultGeneration++;
  page.confirmation = false;
  accountView.retire();
  closureAttempt = null;
  at("closure-proof").replaceChildren();
  if (at("closure-dialog").open) at("closure-dialog").close();
  at("delete-proof").replaceChildren();
  deletionAttempt = null;
  at("deletion-receipt-list").replaceChildren();
  at("deletion-receipts").hidden = true;
  at("delete-target").textContent = at("delete-status").textContent = "";
  if (at("delete-dialog").open) at("delete-dialog").close();
  navigation++;
  stopFollowing();
  Object.assign(page, {matter:null, shown:null, view:null, revision:0, last:0, contentLast:0, entryLast:0, turnId:null, turnChange:null, doing:""});
  serverView = undefined;
  pendingMessages.clear();
  pendingControls.clear();
  drafts.clear();
  waitingPapers.clear();
  answerDrafts.clear();
  showAnswering();
  at("words").value = "";
  showAttached();
  page.papers?.clear();
  page.papers = null;
  closeReading(false);
  at("conversation").replaceChildren();
  at("board-body").replaceChildren();
  at("board").hidden = true;
  at("matters").replaceChildren();
  at("matter-name").textContent = "";
  at("reading-words").replaceChildren();
  at("reading-title").textContent = "";
  at("doing").textContent = at("doing-more").textContent = "";
  say("send-told");
  say("connection");
  document.title = "Nyaymalaw";
  at("work").hidden = at("places").hidden = true;
  ownerView.hide();
  at("allowance-values").textContent = "";
  at("allowance-panel").hidden = true;
  signInAgain();
}

function concealPrivate() {
  retirePrivate();
  page.value = page.person = null;
  at("again").close();
  at("account").hidden = at("recent").hidden = at("sign-in").hidden = true;
  at("starting").hidden = false;
  history.replaceState(null, "", location.pathname);
}

function privateWaiting(words = "Private work is waiting for current authority. Retry after clearance.") {
  concealPrivate();
  at("starting-status").textContent = words;
}

async function verifySession(signal) {
  if (!page.value || (privacy.enabled() && !privacy.active())) return false;
  const value = page.value, epoch = privacy.epoch(), me = await ask("/api/me", undefined, false, signal);
  if (value !== page.value || epoch !== privacy.epoch()) return false;
  if (!me.signed_in) { await revokedIdentity(); return false; }
  if (me.person !== page.person || Boolean(me.restricted) !== Boolean(page.restricted) || (!at("again").open && me.page_value !== value)) {
    retirePrivate();
    location.replace(location.pathname);
    return false;
  }
  return me.page_value === value;
}

if (authSignals) authSignals.onmessage = async (event) => {
  if (!page.value) return;
  try {
    if (event.data === "signed-out") { if (privacy.enabled() && privacy.active()) await privacy.retire(); else retirePrivate(); }
    else if (at("again").open) await seeWhetherSignedInAgain();
    else await verifySession();
  } catch { /* Keep the current signed-out or visibly disconnected state. */ }
};

async function seeWhetherSignedInAgain() {
  if (!at("again").open || (privacy.enabled() && !privacy.active())) return;
  const epoch = privacy.epoch();
  const me = await ask("/api/me").catch(() => ({}));
  if (!me.signed_in || epoch !== privacy.epoch()) return;
  // Someone else has signed in: nothing of the first person's stays on the screen.
  if (me.person !== page.person || me.restricted) {
    retirePrivate();
    return location.replace(location.pathname);
  }
  page.value = me.page_value;
  serverView = undefined;
  at("again").close();
  at("work").hidden = at("places").hidden = false;
  openWhatTheAddressSays();
}

async function begin(changed = null) {
  if (confirmationTransition || page.confirmation) return;
  at("open-owner").hidden = true;
  if (new URLSearchParams(location.search).get("closure") === "1") {
    at("starting").hidden = true;
    at("closure-receipt").hidden = false;
    await checkClosure();
    return;
  }
  if (!await privacy.start()) return;
  let me;
  for (let tries = 0; !me; tries++) {
    const controller = new AbortController();
    const deadline = setTimeout(() => controller.abort(), 3000);
    try {
      const candidate = await ask("/api/me", undefined, false, controller.signal);
      if (candidate?.signed_in === true && /^[0-9a-f]{64}$/.test(candidate.page_value) && /^[0-9a-f]{64}$/.test(candidate.person)) {
        me = candidate;
      } else if (candidate?.signed_in === false && Array.isArray(candidate.ways_in) &&
                 candidate.ways_in.every(way => ["google", "microsoft"].includes(way))) {
        me = candidate;
      }
    } catch { /* A missing reply cannot establish whether someone is signed in. */ }
    finally { clearTimeout(deadline); }
    if (!me) {
      at("starting-status").textContent = "NM has not confirmed your sign-in. Trying again…";
      await wait(nextTry(tries));
    }
  }
  at("starting").hidden = true;
  const query = new URLSearchParams(location.search);
  const why = NOT_SIGNED_IN[query.get("sign-in")];
  const securityResult = query.get("security");
  if (location.search) history.replaceState(null, "", location.pathname + location.hash);
  if (!me.signed_in) {
    // A restored history entry may carry the neutral revoked-session
    // dialog. The confirmed public sign-in page is now the active surface.
    if (page.value) concealPrivate();
    at("again").close();
    at("starting").hidden = true;
    for (const way of me.ways_in) at(way).hidden = false;
    if (me.email_sign_in) {
      at("sign-in-how").hidden = true;
      emailAccess(me.email_sign_in, begin, me.joining_open);
    } else if (!me.ways_in.length) {
      at("sign-in-how").textContent = "There is no way to sign in to this copy of NM yet.";
      at("sign-in-note").hidden = true;
    }
    at("sign-in-note").hidden = !me.ways_in.length;
    if (why) say("sign-in-told", why);
    at("sign-in").hidden = false;
    return;
  }
  authSignals?.postMessage("signed-in");
  if (window.name === "nm-sign-in" && window.opener) return window.close();
  at("sign-in").hidden = true;
  page.value = me.page_value;
  page.person = me.person;
  page.restricted = Boolean(me.restricted);
  if (page.restricted) {
    await privacy.mode("profile");
    if (privacy.enabled()) me = await ask("/api/me");
    at("places").hidden = at("work").hidden = at("recent").hidden = true;
    return accountView.show(me.account, "restricted", accountExtras(me),
      securityResult === "saved" ? "Change saved." : securityResult ? "The account change could not be confirmed." : "");
  }

  page.deletionEnabled = me.deletion_enabled === true;
  // Registering reaches no matter and no workspace: only the registration screen and sign-out (S24).
  if (me.account?.state !== "active") {
    await privacy.mode("profile");
    if (privacy.enabled()) me = await ask("/api/me");
    at("places").hidden = at("work").hidden = true;
    accountView.show(me.account, "register", accountExtras(me));
    privacy.confirm(me);
    return;
  }
  if (securityResult) {
    await privacy.mode("profile");
    if (privacy.enabled()) me = await ask("/api/me");
    at("work").hidden = at("places").hidden = true;
    accountView.show(me.account, "profile", accountExtras(me),
      securityResult === "saved" ? "Change saved." : "The account change could not be confirmed. Start again from your profile.");
    privacy.confirm(me);
    return;
  }
  try { await privacy.mode("workspace"); if (privacy.enabled()) me = await ask("/api/me"); }
  catch { privateWaiting(); return; }
  at("open-owner").hidden = !me.owner;
  at("account").hidden = true;
  if (me.fault_notices) {
    faultContinue=()=>showWorkspace(me,changed);
    await showFaultNotices();
    return;
  }
  showWorkspace(me,changed);
}

function showWorkspace(me,changed) {
  at("fault-panel").hidden=true;
  at("fault-notices").replaceChildren();
  showNoticeChanged(me.account);
  page.emailSignIn = me.email_enabled;
  if (me.paper_evaluation) page.papers = papers(page, ask, newRequest, currentView, async () => {
    if (at("words").value.trim() && at("words").value !== "Take it in") {
      say("send-told","Send your current message to take in the waiting papers, or finish it first.");
      at("words").focus();
      return;
    }
    at("words").value="Take it in";
    await send({preventDefault() {}});
  }, me.papers_live === true);
  at("attach").hidden = !(page.papers && me.papers_live === true);
  // The unverified-email line is no longer shown (the owner's word, 21 December 2026); its words stay in the page for the record.
  at("contact-status").hidden = true;
  at("work").hidden = at("places").hidden = false;
  if (changed) say("password-changed", `Your password was changed on ${when(changed)}.`);
  // In the workspace the name starts a matter: leaving for the public pages would lose what is being written.
  at("name").href = "#";
  openWhatTheAddressSays();
}

let faultContinue=null, faultGeneration=0;
const faultOperations=new Map();
async function showFaultNotices() {
  const captured=privacy.epoch(), generation=++faultGeneration;
  at("work").hidden=at("places").hidden=at("recent").hidden=true;
  at("fault-panel").hidden=false;
  at("fault-notices").replaceChildren();
  at("fault-continue").disabled=true;
  at("fault-status").textContent="Checking current product notices.";
  try {
    const found=await ask("/api/faults/notices");
    if (captured!==privacy.epoch() || generation!==faultGeneration) return;
    const area=at("fault-notices"); area.replaceChildren();
    if (!found.notices.length && !found.waiting) {
      at("fault-panel").hidden=true; faultContinue?.(); return;
    }
    const controls=[];
    for (const notice of found.notices) {
      const section=made("section",undefined,"owner-account");
      section.append(made("h2",(notice.harm==="urgent"?"Urgent · ":"")+notice.reason),
        made("p",`Earlier work needs checking (${notice.effect}). Check any deadline or irreversible step before relying on it.`),
        made("p","Affected work: "+Object.entries(notice.affected).map(([entry,certainty])=>entry+" ("+certainty+")").join(", ")),
        made("p","Notice revision "+notice.revision));
      for (const copy of notice.copies) {
        section.append(made("p",`${copy.format} · ${copy.certainty} · ${copy.at?when(copy.at):"Issue date unknown"} · ${copy.work?.length?copy.work.join(", "):"Earlier work uncertain"} · Ref ${copy.reference}`));
      }
      const action=made("button",notice.seen?"Request covered correction":"Acknowledge this notice","button");
      action.type="button"; action.disabled=true; controls.push(action);
      action.onclick=async()=>{
        if (generation!==faultGeneration) return;
        action.disabled=true;
        const key=notice.notice+"/"+notice.revision;
        try {
          if (notice.seen) {
            const result=await ask("/api/faults/correct",{notice:notice.notice,revision:notice.revision,digest:notice.digest});
            at("fault-status").textContent=result.standing.notice ?? "Covered correction requested.";
          } else {
            const operation=faultOperations.get(key)??newRequest(); faultOperations.set(key,operation);
            await ask("/api/faults/ack",{notice:notice.notice,revision:notice.revision,digest:notice.digest,challenge:notice.challenge,operation});
            await showFaultNotices();
          }
        } catch(error) { if (generation===faultGeneration) at("fault-status").textContent=error.told??"Could not confirm this action. Check the current notice and retry."; }
        finally { if (action.isConnected && generation===faultGeneration) action.disabled=false; }
      };
      section.append(action,made("p",notice.seen?"Acknowledged":"Not yet acknowledged."));
      if (notice.seen) {
        const open=made("button","Open earlier work","text-button");
        open.type="button"; open.onclick=()=>{ history.replaceState(null,"",location.pathname+"#"+notice.matter); faultContinue?.(); };
        open.disabled=true; controls.push(open); section.append(open);
      }
      area.append(section);
    }
    // This confirms the exact H65 presentation, never the user's seen gesture.
    const confirmed=await privacy.confirm(found);
    if (captured!==privacy.epoch() || generation!==faultGeneration) return;
    if (!confirmed?.confirmed && privacy.enabled()) {
      at("fault-status").textContent="Notice delivery could not be confirmed. Check the notices again.";
      return;
    }
    for (const button of controls) button.disabled=false;
    at("fault-continue").disabled=found.waiting;
    at("fault-status").textContent=found.waiting?"Assessment is still underway. Review urgent notices and check again.":"Review each notice. Unrelated eligible work can continue.";
    at("fault-title").focus();
  } catch(error) {
    if (captured===privacy.epoch()) at("fault-status").textContent=error.told??"Product assessment is unavailable. Try again.";
  }
}
at("fault-retry").onclick=()=>showFaultNotices();
at("fault-continue").onclick=()=>{history.replaceState(null,"",location.pathname); faultContinue?.();};
at("fault-profile").onclick=()=>openProfile().catch(()=>{});
at("fault-signout").onclick=()=>signOutHere();

function accountExtras(me) {
  return { caution_text: me.caution_text, contact_unconfirmed: me.contact_unconfirmed, closure_enabled: me.closure_enabled === true };
}

// A changed notice, or details not yet given, holds anything new; the matters stay open to read (FR-70.3).
function showNoticeChanged(standing) {
  const changed = standing.notices.filter((notice) => standing.needs.includes(notice.name)).map((notice) => notice.title);
  const words = changed.length
    ? `${changed.join(", ")} ${changed.length === 1 ? "has" : "have"} changed or not yet been accepted. Review and accept before sending anything new or continuing paused work. Your matters stay open to read.`
    : standing.complete ? "" : "Give your name and say which statement describes you before sending anything new. Your matters stay open to read.";
  at("notice-changed-words").textContent = words;
  at("notice-changed").hidden = !words;
  const was = page.held;
  page.held = Boolean(words);
  if (page.held) at("send").disabled = true;
  // Once accepted, the matter on screen is opened again by its usual path, so Send and Continue come back as they would be.
  else if (was && !at("work").hidden) openWhatTheAddressSays();
  const button = at("turn-control");
  if (page.held && button.textContent.endsWith("Continue")) button.disabled = true;
}

async function refreshAccount(how) {
  const me = await ask("/api/me");
  if (!me.signed_in) return location.replace(location.pathname);
  if (me.restricted) return accountView.show(me.account, "restricted", accountExtras(me));
  if (me.account.state !== "active") return accountView.show(me.account, "register", accountExtras(me));
  showNoticeChanged(me.account);
  if (how === "profile") return accountView.show(me.account, "profile", accountExtras(me));
  if (how === "work-banner") return;
  at("account").hidden = true;
  return begin();
}

function signOutHere() {
  if (privacy.enabled()) {
    maskMatter();
    stopFollowing();
    navigation++;
    page.view = null;
    privacy.invalidate();
    at("account").hidden = at("work").hidden = true;
  }
  return ask("/api/sign-out", {}).then(async () => {
    authSignals?.postMessage("signed-out");
    if (privacy.enabled() && !await privacy.retire()) return;
    retirePrivate();
    location.replace(location.pathname);
  }).catch(() => {});
}

const accountView = account({ ask, newRequest, Refused, reload: refreshAccount, signOut: signOutHere,
                              leaveForProvider: async (url) => {
                                if (!privacy.enabled() || await privacy.retire()) location.assign(url);
                              },
                              back: async () => {
                                if (privacy.enabled()) {
                                  try { await privacy.mode("workspace"); return begin(); }
                                  catch { privateWaiting(); return; }
                                }
                                at("work").hidden = false; refreshAccount("work-banner").catch(() => {});
                              } });
const ownerView = ownerPanel({ ask, newRequest, Refused,
  retireFeedback:async()=>{ if (privacy.active()) await privacy.retire(); privateWaiting("Feedback access changed. Reopen NM after the private view clears."); } });
const folderView = folderPanel({ask, newRequest, epoch: () => privacy.epoch()});

at("open-owner").addEventListener("click", async () => {
  if (page.restricted) return;
  navigation++;
  maskMatter();
  stopFollowing();
  page.view = null;
  at("matters").replaceChildren();
  closeReading(false);
  at("account").hidden = at("work").hidden = at("recent").hidden = true;
  await privacy.mode("profile");
  at("fault-panel").hidden=true;
  ownerView.show();
});
at("owner-back").addEventListener("click", async () => {
  if (ownerView.hasFeedback() && privacy.enabled()) {
    if (await privacy.retire()) await begin();
    return;
  }
  ownerView.hide();
  if (privacy.enabled()) { await privacy.mode("workspace"); return begin(); }
  at("work").hidden = false;
  openWhatTheAddressSays();
});

async function openProfile() {
  browse(false);
  if (document.body.classList.contains("in-folder")) leaveFolder();
  at("fault-panel").hidden=true;
  at("fault-notices").replaceChildren();
  if (ownerView.hasFeedback() && privacy.enabled()) {
    if (await privacy.retire()) await begin();
    return;
  }
  if (privacy.enabled()) {
    navigation++;
    maskMatter();
    stopFollowing();
    page.view = null;
    at("matters").replaceChildren();
    at("recent").hidden = true;
    await privacy.mode("profile");
  }
  const me = await ask("/api/me");
  if (!me.signed_in) return;
  ownerView.hide();
  at("work").hidden = true;
  accountView.show(me.account, me.restricted ? "restricted" : me.account.state === "active" ? "profile" : "register", accountExtras(me));
  privacy.confirm(me);
}

// One Settings menu holds Profile, Personal folder and Sign out (the owner's word, 21 December 2026).
function closeSettings(focusButton = false) {
  at("settings-list").hidden = true;
  at("settings-button").setAttribute("aria-expanded", "false");
  if (focusButton) at("settings-button").focus();
}
at("settings-button").addEventListener("click", () => {
  const opening = at("settings-list").hidden;
  at("settings-list").hidden = !opening;
  at("settings-button").setAttribute("aria-expanded", String(opening));
  if (opening) at("open-profile").focus();
});
at("settings-list").addEventListener("click", (event) => { if (event.target.closest("button")) closeSettings(); });
at("settings").addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !at("settings-list").hidden) { event.stopPropagation(); closeSettings(true); }
});
document.addEventListener("click", (event) => { if (!at("settings").contains(event.target)) closeSettings(); });
at("settings").addEventListener("focusout", (event) => { if (!at("settings").contains(event.relatedTarget)) closeSettings(); });

async function openFolder() {
  if (at("work").hidden) {
    // From the profile or the owner console, go back to the work first, by the page's own way back.
    const back = !at("account").hidden && !at("account-back").hidden ? at("account-back")
      : !at("owner-panel").hidden ? at("owner-back") : null;
    if (!back) return;
    back.click();
    for (let waited = 0; waited < 100 && at("work").hidden; waited++) await new Promise((done) => setTimeout(done, 100));
    if (at("work").hidden) return;
  }
  const folder = at("personal-folder");
  browse(false);
  document.body.classList.add("in-folder");
  folder.hidden = false;
  folder.open = true;
  folder.scrollIntoView({ block: "start" });
  folder.querySelector("summary").focus();
}

// The message box's tools (the owner's picture, 21 December 2026): + attaches papers, the microphone speaks into the box, and the square
// ends NM's current work, as the Stop under "What NM is doing" does.
// DR-046: PDFs (text or scanned), Word, plain text, photographs, recordings and video, 10 MB each and 25 MB with one message.
const MOST_PAPERS = 8, PAPER_KINDS = /\.(pdf|docx|txt|jpe?g|png|mp3|m4a|wav|ogg|mp4|mov)$/i;
const attached = () => waitingPapers.get(page.shown) ?? [];
function showAttached() {
  const list = at("attached"), papers = attached();
  list.replaceChildren(...papers.map((file) => {
    const item = document.createElement("li"), name = document.createElement("span"), remove = document.createElement("button");
    name.textContent = file.name;
    remove.type = "button";
    remove.textContent = "\u00d7";
    remove.setAttribute("aria-label", "Remove " + file.name);
    remove.addEventListener("click", () => {
      waitingPapers.set(page.shown, papers.filter((one) => one !== file));
      showAttached();
      at("words").focus();
    });
    item.append(name, remove);
    return item;
  }));
  list.hidden = !papers.length;
  showHalt();
}
function attachPapers(files) {
  const refused = [], papers = [...attached()];
  for (const file of files) {
    const together = papers.reduce((total, one) => total + one.size, 0);
    if (!PAPER_KINDS.test(file.name)) refused.push(`${file.name} is not a kind NM reads (PDF, Word .docx, text, photograph, recording or video)`);
    else if (!file.size || file.size > LARGEST_PAPER) refused.push(`${file.name} is larger than 10 MB`);
    else if (papers.some(one => one.name === file.name && one.size === file.size)) continue;
    else if (papers.length >= MOST_PAPERS) refused.push(`only ${MOST_PAPERS} papers go with one message`);
    else if (together + file.size > LARGEST_MESSAGE) refused.push(`${file.name} would take this message's papers past 25 MB`);
    else papers.push(file);
  }
  waitingPapers.set(page.shown, papers);
  showAttached();
  say("send-told", refused.length ? "Not attached: " + refused.join("; ") + "." : "");
}
async function sendWithPapers(words) {
  const from = page.shown;
  page.sending = at("send").disabled = true;
  say("send-told", "Uploading and checking your papers…");
  try {
    if (await page.papers.sendWith(attached(), words)) {
      waitingPapers.delete(from);
      drafts.delete(from);
      if (at("words").value === words) at("words").value = "";
      showAttached();
      say("send-told");
    } else if (page.shown === from) say("send-told", at("paper-status").textContent || "The papers could not be sent. Try again.");
  } finally {
    page.sending = false;
    at("send").disabled = false;
  }
}
at("attach").addEventListener("click", () => at("attach-file").click());
at("attach-file").addEventListener("change", () => {
  attachPapers(Array.from(at("attach-file").files));
  at("attach-file").value = "";
  at("words").focus();
});

const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
let listening = null;
if (Speech) {
  at("speak").hidden = false;
  at("speak").addEventListener("click", () => {
    if (listening) { listening.stop(); return; }
    const hearing = new Speech();
    hearing.lang = "en-IN";
    hearing.continuous = true;
    hearing.interimResults = false;
    const before = at("words").value;
    let heard = "";
    hearing.onresult = (event) => {
      for (let index = event.resultIndex; index < event.results.length; index++) {
        if (event.results[index].isFinal) heard += event.results[index][0].transcript;
      }
      at("words").value = (before ? before.replace(/\s*$/, " ") : "") + heard.trim(); showHalt();
    };
    hearing.onerror = (event) => say("send-told", event.error === "not-allowed"
      ? "The browser was not allowed to use the microphone." : "Speaking stopped: the browser could not hear.");
    hearing.onend = () => { listening = null; at("speak").setAttribute("aria-pressed", "false"); at("words").focus(); };
    listening = hearing;
    at("speak").setAttribute("aria-pressed", "true");
    say("send-told");
    hearing.start();
  });
}

// One button for Send and Stop (the owner's word, 21 December 2026). While NM works and nothing is in the box, the button stops the
// work; once words or papers are in the box it sends them, so a message can still go in, and it stops again once the box is emptied.
function showHalt() {
  const working = !at("progress").hidden && ["waiting", "running"].includes(page.turnState)
    && (page.controlling || !pendingControls.has(page.matter));
  const stop = working && !at("words").value.trim() && !attached().length;
  at("halt").hidden = !stop;
  at("halt").disabled = !!page.controlling || !page.view;
  at("send").hidden = stop;
}
new MutationObserver(showHalt).observe(at("turn-control"), { attributes: true, childList: true, characterData: true, subtree: true });
new MutationObserver(showHalt).observe(at("progress"), { attributes: true, attributeFilter: ["hidden"] });
at("words").addEventListener("input", showHalt);
at("halt").addEventListener("click", () => controlTurn().catch(() => {}));

// Closing the folder puts the work back; it shows no matter while it is open (the owner's word, 21 December 2026).
function leaveFolder() {
  document.body.classList.remove("in-folder");
  at("personal-folder").open = false;
  at("personal-folder").hidden = true;
}
at("personal-folder").addEventListener("toggle", () => { if (!at("personal-folder").open) leaveFolder(); });
window.addEventListener("hashchange", () => { if (document.body.classList.contains("in-folder")) leaveFolder(); });

// Recent work, a tab (the owner's word, 21 December 2026): the matters are listed only while it is open, beside the chosen matter to
// read; Resume returns to that matter as a conversation. Nothing else lists them.
function browse(on) {
  document.body.classList.toggle("browsing", on);
  at("open-recent").setAttribute("aria-pressed", String(on));
  if (on && document.body.classList.contains("in-folder")) leaveFolder();
}
at("open-recent").addEventListener("click", () => {
  const on = !document.body.classList.contains("browsing");
  browse(on);
  if (!on) return;
  const first = at("matters").querySelector("a");
  if (!page.matter && first) location.hash = first.getAttribute("href");
  (at("matters").querySelector("a[aria-current]") ?? first)?.focus({ preventScroll: true });
  // On a phone the list stands above the work, out of sight once the page has been read down.
  at("recent").scrollIntoView({ block: "nearest" });
});
at("resume").addEventListener("click", () => {
  browse(false);
  at("words").focus();
});
at("new-matter").addEventListener("click", () => { browse(false); if (document.body.classList.contains("in-folder")) leaveFolder(); });
at("open-owner").addEventListener("click", () => { browse(false); if (document.body.classList.contains("in-folder")) leaveFolder(); });
at("open-folder").addEventListener("click", () => openFolder().catch(() => {}));
at("open-profile").addEventListener("click", () => openProfile().catch(() => {}));
at("retry-connection").addEventListener("click", event => { event.preventDefault(); begin().catch(() => privateWaiting()); });
at("notice-review").addEventListener("click", () => openProfile().catch(() => {}));
at("write").addEventListener("submit", send);
at("turn-control").addEventListener("click", () => controlTurn().catch(() => {}));
at("reading-close").addEventListener("click", () => closeReading());
document.addEventListener("keydown", (event) => { if (event.key === "Escape" && page.reading && !at("again").open) closeReading(); });
at("sign-out").addEventListener("click", signOutHere);
at("again-open").addEventListener("click", async () => {
  if (privacy.enabled()) {
    if (await privacy.retire()) location.assign(page.emailSignIn ? "/app" : "/sign-in/google");
  } else window.open(page.emailSignIn ? "/app" : "/sign-in/google", "nm-sign-in", "width=520,height=640");
});
at("again").addEventListener("cancel", (event) => event.preventDefault());
window.addEventListener("hashchange", openWhatTheAddressSays);
window.addEventListener("focus", async () => {
  try {
    if (confirmationTransition || page.confirmation) return;
    if (privacy.enabled() && !privacy.active()) { await begin(); return; }
    if (at("again").open) await seeWhetherSignedInAgain();
    else if (await verifySession() && !page.restricted && at("owner-panel").hidden) { await showMatters(); refreshAllowance(); }
  } catch { /* An offline tab cannot establish a new identity. */ }
});
window.addEventListener("pagehide", () => { if (privacy.enabled()) privacy.retire({leaving:true}); });
document.addEventListener("visibilitychange", () => {
  if (!privacy.enabled()) return;
  if (document.hidden && privacy.active()) privacy.retire({leaving:true}).then(done => {
    if (done && !document.hidden) begin().catch(() => privateWaiting());
  });
  else if (!document.hidden && !privacy.active()) begin().catch(() => privateWaiting());
});
window.addEventListener("pageshow", (event) => { if (event.persisted && privacy.enabled()) begin().catch(() => privateWaiting()); });
begin().catch(() => privateWaiting());
