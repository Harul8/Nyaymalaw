// NM's page (docs/03_design/part-01-web-page.md). It keeps nothing of its own beyond the screen: everything shown comes from the front
// door, and what is typed is kept only in this page's memory, never in the browser's storage, because chambers share computers.

import { laidOut, quotedBefore, withMarked } from "/static/reply.js";
import { papers } from "/static/papers.js";
import { emailAccess } from "/static/email-access.js";

const at = (id) => document.getElementById(id);
const FIRST_TRY = 2000, SLOWEST_TRY = 30000, SEND_TRIES = 3;
const NOT_SIGNED_IN = {
  "did-not-finish": "Signing in did not finish. Please try again.",
  "not-open": "NM is not taking new accounts at present. If you already have an account, sign in with its existing method.",
};
const DOING = { waiting: "NM at work", running: "NM at work", paused: "paused", stopped: "stopped" };

const page = { value: null, matter: null, last: 0, revision: 0, stream: null, tries: 0, timer: null, sending: false, view: null };
const COMMAND_VERSION = 3;
let serverView, viewTail = Promise.resolve(), navigation = 0;
const pendingMessages = new Map();
const pendingControls = new Map();
const drafts = new Map();   // what is typed in each matter's box, and in a new one's
const authSignals = typeof BroadcastChannel === "function" ? new BroadcastChannel("nm-session-change") : null; // no account details or content

// ---------------------------------------------------------------------------------------------------------- asking the front door ---

class Refused extends Error {
  constructor(status, told) { super(told); this.status = status; this.told = told; }
}

async function ask(address, change, keepalive = false, signal) {
  const answer = await fetch(address, change === undefined ? { signal } : {
    method: "POST", keepalive, headers: { "content-type": "application/json", "x-nm-page": page.value }, body: JSON.stringify(change),
  });
  if (answer.ok) return answer.json();
  const said = await answer.json().catch(() => ({}));
  if (answer.status === 401) signInAgain();
  throw new Refused(answer.status, said.told ?? "Something went wrong.");
}

// A reply may arrive after another tab has changed its cookies and command view.
async function currentView(view, signal) {
  if (!view || page.view !== view || at("again").open) return false;
  const { view: current } = await ask("/api/view", undefined, false, signal);
  if (page.view !== view || at("again").open) return false;
  if (current === view) return true;
  if (await verifySession(signal) && page.view === view) {
    page.view = null;
    serverView = undefined;
    stopFollowing();
    closeReading(false);
    page.papers?.clear();
    at("send").disabled = true;
    say("send-told", "This view has changed. Reopen it to continue.");
  }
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

function showEntry(entry) {
  if (at(`entry-${entry.number}`)) return;
  const one = made("li", undefined, entry.whose === "message" ? "yours" : "nms");
  one.id = `entry-${entry.number}`;
  const whose = made("p", entry.whose === "message" ? "You" : "NM", "whose");
  const time = made("time", when(entry.at));
  time.dateTime = entry.at;
  whose.append(" · ", time);
  if (entry.whose === "message") one.append(whose, ...entry.words.split(/\n{2,}/).map((words) => made("p", words, "words")));
  else {
    const reply = made("div", undefined, "reply");
    reply.append(laidOut(entry.words, entry.sources, (source, button) => read(entry.number, source, button)));
    one.append(whose, reply);
  }
  at("conversation").append(one);
}

// -------------------------------------------------------------------------------------------------------------- the reading pane ---

async function read(number, source, button) {
  const matter = page.matter, view = page.view;
  closeReading(false);
  page.reading = button;
  button.setAttribute("aria-current", "true");
  at("reading-title").textContent = button.textContent;
  at("reading-title").removeAttribute("title");
  at("reading-words").replaceChildren("Opening…");
  at("reading").hidden = false;
  document.body.classList.add("reading");
  at("reading-title").focus();
  try {
    const found = await ask(`/api/matters/${matter}/entries/${number}/sources/${source}`);
    if (page.reading !== button || !await currentView(view) || page.reading !== button) return;
    if (found.edition) {
      const short = found.edition.startsWith("library-") ? found.edition.slice(8, 20) : found.edition;
      at("reading-title").textContent = `${button.textContent} · recorded edition ${short}`;
      at("reading-title").title = found.edition;
    }
    at("reading-words").replaceChildren(...withMarked(found.words, quotedBefore(button)));
    at("reading-words").querySelector("mark")?.scrollIntoView({ block: "center" });
  } catch (refused) {
    if (page.reading === button) at("reading-words").textContent = refused.told ?? "NM cannot be reached just now.";
  }
}

function closeReading(back = true) {
  at("reading").hidden = true;
  document.body.classList.remove("reading");
  page.reading?.removeAttribute("aria-current");
  if (back) page.reading?.focus();
  page.reading = null;
}

function showProgress(news) {
  const doing = {
    waiting: news.ahead ? `Waiting in line: ${news.ahead} ahead of you` : "Received. NM is about to start",
    running: news.progress.at(-1) ?? (page.doing || "NM is at work"),
    paused: `NM has paused. ${news.told ?? ""}`,
    stopped: "NM has stopped",
  }[news.state];
  page.doing = news.state === "running" ? doing : "";
  page.turnState = news.state;
  page.turnId = news.control;
  page.turnChange = news.turn_change;
  const control = pendingControls.get(page.matter);
  const button = at("turn-control");
  button.hidden = !doing && !control;
  button.textContent = control ? "Retry " + (control.action === "stop" ? "Stop" : "Continue")
    : ["paused", "stopped"].includes(news.state) ? "Continue" : "Stop";
  button.disabled = !!page.controlling || !page.view;
  at("progress").hidden = !doing && !control;
  at("progress").dataset.state = news.state;
  if (!doing) return;
  at("doing").textContent = doing;
  at("doing-more").textContent = news.state === "stopped" ? "Further messages are saved until work is continued."
    : news.state === "paused" ? "Write to NM to carry on." : "You can close this page: the reply will be here when you come back.";
}

async function showMatters() {
  const view = page.view, value = page.value, visit = navigation;
  if (!value || at("again").open) return;
  const { matters } = await ask("/api/matters");
  if (visit !== navigation || page.view !== view || page.value !== value) return;
  // Recent matters are a session-scoped read. Even a refused target view
  // leaves the signed-in advocate free to return to their authorised matters.
  const authorized = view ? await currentView(view) : await verifySession();
  if (!authorized || visit !== navigation || page.view !== view || page.value !== value || at("again").open) return;
  at("recent").hidden = !matters.length;
  at("matters").replaceChildren(...matters.map((matter) => {
    const item = made("li"), link = made("a");
    link.append(made("span", matter.name, "matter-name"));
    link.href = `#${matter.matter}`;
    if (matter.matter === page.matter) link.setAttribute("aria-current", "page");
    const mark = matter.question_waiting ? "NM asks" : matter.new_reply && matter.matter !== page.matter ? "new reply" : DOING[matter.doing];
    if (mark && !page.papers) link.append(" ", made("span", mark, "mark-of-work"));
    item.append(link);
    return item;
  }));
}

// ----------------------------------------------------------------------------------------------------------- following a matter ---

function take(news) {
  if (news.last < page.last) return;
  page.last = news.last;
  page.revision = Math.max(page.revision ?? 0, news.revision);
  at("matter-name").textContent = news.name;
  document.title = `${news.name} – Nyaymalaw`;
  news.entries.forEach(showEntry);
  if (!page.papers) showProgress(news);
  page.papers?.ready();
  if (news.entries.length) at("conversation").lastElementChild.scrollIntoView({ block: "nearest" });
}

async function controlTurn() {
  if (!page.view || !page.matter || page.controlling || !page.turnId || !Number.isInteger(page.turnChange)) return;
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
          const news = await ask("/api/matters/" + matter);
          if (await currentView(view)) { take(news); say("send-told"); }
        }
        return;
      } catch (error) {
        if (error instanceof Refused && error.status < 500) {
          pendingControls.delete(matter);
          if (page.view === view) {
            say("send-told", "The turn has changed. Read its current status before trying again.");
            const news = await ask("/api/matters/" + matter);
            if (await currentView(view)) take(news);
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
      if (pendingControls.has(matter)) button.textContent = command.action === "stop" ? "Retry Stop" : "Retry Continue";
    }
  }
}

function stopFollowing() {
  page.stream?.close();
  clearTimeout(page.timer);
  page.stream = null;
}

function follow() {
  stopFollowing();
  const matter = page.matter, view = page.view;
  const stream = page.stream = new EventSource(`/api/matters/${matter}/progress?after=${page.last}`);
  stream.onopen = () => { page.tries = 0; say("connection"); };
  stream.onmessage = (sent) => {
    if (page.matter !== matter || page.view !== view || page.stream !== stream || at("again").open) return;
    take(JSON.parse(sent.data));
    showMatters().catch(() => {});
  };
  stream.onerror = async () => {
    stream.close();
    if (page.stream !== stream) return;
    page.timer = setTimeout(follow, nextTry(page.tries++));
    try {
      const me = await ask("/api/me");
      if (!me.signed_in) { stopFollowing(); signInAgain(); }
    } catch {
      say("connection", "The connection to NM was lost. Reconnecting…");
    }
  };
}

async function open(matter) {
  const visit = ++navigation;
  if (page.shown !== undefined) drafts.set(page.shown, at("words").value);
  stopFollowing();
  Object.assign(page, { matter, shown: matter ?? "new", last: 0, revision: matter ? null : 0, tries: 0, doing: "", view: null, turnId: null, turnChange: null });
  page.papers?.clear();
  for (const id of ["connection", "send-told"]) say(id);
  at("progress").hidden = true;
  closeReading(false);
  at("conversation").replaceChildren();
  at("start").hidden = Boolean(matter);
  at("matter").hidden = !matter;
  at("words").value = drafts.get(page.shown) ?? "";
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
      if (error.status === 404) await showMatters();
    }
    return;
  }
  if (visit !== navigation) return;
  at("send").disabled = page.sending;
  page.papers?.(matter);
  page.papers?.ready();
  if (!matter) {
    document.title = "Nyaymalaw";
    await showMatters();
    return;
  }
  try {
    const news = await ask(`/api/matters/${matter}`);
    if (visit !== navigation || !await currentView(page.view) || visit !== navigation) return;
    take(news);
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
  const matter = location.hash.slice(1);
  at("write").hidden = false;
  open(matter || null).then(() => at(matter ? "matter-name" : "start-title").focus({ preventScroll: true })).catch(() => {});
}

// --------------------------------------------------------------------------------------------------------------------- sending ---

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
  const from = page.shown;
  const view = page.view;
  let message = pendingMessages.get(from);
  if (message && message.words !== words) {
    return say("send-told", "An earlier submission is unconfirmed. Restore its text and retry it unchanged first.");
  }
  if (!message) {
    message = Object.freeze({ matter: page.matter ?? "new", words, request: newRequest(), expected_revision: page.revision });
    pendingMessages.set(from, message);
  }
  page.sending = at("send").disabled = true;
  say("send-told");
  try {
    let saved;
    for (let tries = 0; !saved && tries < SEND_TRIES; tries++) {
      if (page.view !== view) return;  // retry only after explicitly reopening its intended matter
      try {
        const receipt = await ask("/api/messages", { ...message, version: COMMAND_VERSION, view });
        if (!matchesReceipt(receipt, message)) throw new Error("Incomplete message receipt");
        saved = receipt;
      } catch (refused) {
        if (refused instanceof Refused) throw refused;
        if (tries + 1 < SEND_TRIES) {
          say("send-told", "Checking whether your message was saved…");
          await wait(nextTry(tries));
        }
      }
    }
    if (!saved) {
      return say("send-told", "NM cannot confirm receipt. Your message is still in the box. Retry it unchanged.");
    }
    pendingMessages.delete(from);
    if (page.view === view && !await currentView(view)) return;
    if (page.view === view) page.revision = Math.max(page.revision ?? 0, saved.number);
    say("send-told");
    drafts.delete(from);
    if (page.view === view) {
      if (at("words").value === words) at("words").value = "";
      else if (from === "new") {
        // The advocate edited the box during this send; keep that unsent correction in the created matter.
        drafts.set(saved.matter, at("words").value);
        at("words").value = "";
      }
      if (from === "new") location.hash = saved.matter;
    }
  } catch (refused) {
    if (refused.status >= 400 && refused.status < 500 && refused.status !== 401) pendingMessages.delete(from);
    if (refused.status !== 401) say("send-told", `${refused.told} Your message is still in the box.`);
  } finally {
    page.sending = false;
    at("send").disabled = !page.view;
  }
}

// ------------------------------------------------------------------------------------------------------------------ signing in ---

function signInAgain() {
  if (page.value && !at("again").open) {
    stopFollowing();
    closeReading(false);
    page.papers?.clear();
    at("work").hidden = at("places").hidden = true;
    at("again").showModal();
  }
}

// Explicit sign-out across tabs or a different signed-in identity retires all
// earlier private DOM and pending actions, including those awaiting a response.
function retirePrivate() {
  navigation++;
  stopFollowing();
  page.view = null;
  serverView = undefined;
  pendingMessages.clear();
  pendingControls.clear();
  drafts.clear();
  at("words").value = "";
  page.papers?.clear();
  closeReading(false);
  at("conversation").replaceChildren();
  at("matters").replaceChildren();
  at("matter-name").textContent = "";
  at("reading-words").replaceChildren();
  at("reading-title").textContent = "";
  at("doing").textContent = at("doing-more").textContent = "";
  say("send-told");
  say("connection");
  document.title = "Nyaymalaw";
  at("work").hidden = at("places").hidden = true;
  signInAgain();
}

async function verifySession(signal) {
  if (!page.value) return false;
  const value = page.value, me = await ask("/api/me", undefined, false, signal);
  if (value !== page.value) return false;
  if (!me.signed_in) { signInAgain(); return false; }
  if (me.person !== page.person || (!at("again").open && me.page_value !== value)) {
    retirePrivate();
    location.replace(location.pathname);
    return false;
  }
  return me.page_value === value;
}

if (authSignals) authSignals.onmessage = async (event) => {
  if (!page.value) return;
  try {
    if (event.data === "signed-out") retirePrivate();
    else if (at("again").open) await seeWhetherSignedInAgain();
    else await verifySession();
  } catch { /* Keep the current signed-out or visibly disconnected state. */ }
};

async function seeWhetherSignedInAgain() {
  if (!at("again").open) return;
  const me = await ask("/api/me").catch(() => ({}));
  if (!me.signed_in) return;
  // Someone else has signed in: nothing of the first person's stays on the screen.
  if (me.person !== page.person) {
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
  const why = NOT_SIGNED_IN[new URLSearchParams(location.search).get("sign-in")];
  if (location.search) history.replaceState(null, "", location.pathname + location.hash);
  if (!me.signed_in) {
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
  page.emailSignIn = me.email_enabled;
  if (me.paper_evaluation) page.papers = papers(page, ask, newRequest, currentView);
  at("contact-status").hidden = !me.contact_unconfirmed;
  at("work").hidden = at("places").hidden = false;
  if (changed) say("password-changed", `Your password was changed on ${when(changed)}.`);
  // In the workspace the name starts a matter: leaving for the public pages would lose what is being written.
  at("name").href = "#";
  openWhatTheAddressSays();
}

at("write").addEventListener("submit", send);
at("turn-control").addEventListener("click", () => controlTurn().catch(() => {}));
at("reading-close").addEventListener("click", () => closeReading());
document.addEventListener("keydown", (event) => { if (event.key === "Escape" && page.reading && !at("again").open) closeReading(); });
at("sign-out").addEventListener("click", () => ask("/api/sign-out", {}).then(() => {
  authSignals?.postMessage("signed-out");
  retirePrivate();
  location.replace(location.pathname);
}).catch(() => {}));
at("again-open").addEventListener("click", () => window.open(page.emailSignIn ? "/app" : "/sign-in/google", "nm-sign-in", "width=520,height=640"));
at("again").addEventListener("cancel", (event) => event.preventDefault());
window.addEventListener("hashchange", openWhatTheAddressSays);
window.addEventListener("focus", async () => {
  try {
    if (at("again").open) await seeWhetherSignedInAgain();
    else if (await verifySession()) await showMatters();
  } catch { /* An offline tab cannot establish a new identity. */ }
});
begin();
