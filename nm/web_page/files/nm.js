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

const page = { value: null, matter: null, last: 0, revision: 0, stream: null, tries: 0, timer: null, sending: false };
const pendingMessages = new Map();
const drafts = new Map();   // what is typed in each matter's box, and in a new one's

// ---------------------------------------------------------------------------------------------------------- asking the front door ---

class Refused extends Error {
  constructor(status, told) { super(told); this.status = status; this.told = told; }
}

async function ask(address, change, keepalive = false) {
  const answer = await fetch(address, change === undefined ? {} : {
    method: "POST", keepalive, headers: { "content-type": "application/json", "x-nm-page": page.value }, body: JSON.stringify(change),
  });
  const said = await answer.json().catch(() => ({}));
  if (answer.ok) return said;
  if (answer.status === 401) signInAgain();
  throw new Refused(answer.status, said.told ?? "Something went wrong.");
}

function newRequest() {
  const letters = "23456789abcdefghijkmnpqrstuvwxyz";
  return "request-" + Array.from(crypto.getRandomValues(new Uint8Array(16)), (one) => letters[one & 31]).join("");
}

const wait = (time) => new Promise((done) => setTimeout(done, time));
const nextTry = (tries) => Math.min(FIRST_TRY * 2 ** tries, SLOWEST_TRY);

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
  const matter = page.matter;
  closeReading(false);
  page.reading = button;
  button.setAttribute("aria-current", "true");
  at("reading-title").textContent = button.textContent;
  at("reading-words").replaceChildren("Opening…");
  at("reading").hidden = false;
  document.body.classList.add("reading");
  at("reading-title").focus();
  try {
    const found = await ask(`/api/matters/${matter}/entries/${number}/sources/${source}`);
    if (page.reading !== button) return;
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
  at("progress").hidden = !doing;
  at("progress").dataset.state = news.state;
  if (!doing) return;
  at("doing").textContent = doing;
  at("doing-more").textContent = news.state === "stopped" ? "Further messages are saved until work is continued."
    : news.state === "paused" ? "Write to NM to carry on." : "You can close this page: the reply will be here when you come back.";
}

async function showMatters() {
  const { matters } = await ask("/api/matters");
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
  page.last = news.last;
  page.revision = Math.max(page.revision ?? 0, news.revision);
  at("matter-name").textContent = news.name;
  document.title = `${news.name} – Nyaymalaw`;
  news.entries.forEach(showEntry);
  if (!page.papers) showProgress(news);
  if (news.entries.length) at("conversation").lastElementChild.scrollIntoView({ block: "nearest" });
}

function stopFollowing() {
  page.stream?.close();
  clearTimeout(page.timer);
  page.stream = null;
}

function follow() {
  stopFollowing();
  const matter = page.matter;
  const stream = page.stream = new EventSource(`/api/matters/${matter}/progress?after=${page.last}`);
  stream.onopen = () => { page.tries = 0; say("connection"); };
  stream.onmessage = (sent) => {
    if (page.matter !== matter) return;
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
  if (page.shown !== undefined) drafts.set(page.shown, at("words").value);
  stopFollowing();
  Object.assign(page, { matter, shown: matter ?? "new", last: 0, revision: matter ? null : 0, tries: 0, doing: "" });
  if (page.papers) page.papers(matter);
  for (const id of ["connection", "send-told"]) say(id);
  at("progress").hidden = true;
  closeReading(false);
  at("conversation").replaceChildren();
  at("start").hidden = Boolean(matter);
  at("matter").hidden = !matter;
  at("words").value = drafts.get(page.shown) ?? "";
  at("words").placeholder = matter ? "Write to NM, or correct a fact" : "What has happened, and what you need";
  at("new-matter").toggleAttribute("aria-current", !matter);
  if (!matter) {
    document.title = "Nyaymalaw";
    await showMatters();
    return;
  }
  try {
    const news = await ask(`/api/matters/${matter}`);
    if (page.matter !== matter) return;
    take(news);
    follow();
  } catch (refused) {
    if (page.matter === matter && refused.status !== 401) {
      at("matter-name").textContent = refused.told ?? "NM cannot be reached just now.";
      at("write").hidden = !!page.papers || refused.status === 404;
    }
  }
  await showMatters();
}

function openWhatTheAddressSays() {
  const matter = location.hash.slice(1);
  at("write").hidden = !!page.papers;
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
  if (page.sending || !words.trim()) return;
  if (!Number.isInteger(page.revision)) return say("send-told", "Wait for the current conversation to open.");
  const from = page.shown;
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
      try {
        const receipt = await ask("/api/messages", message);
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
    if (page.shown === from) page.revision = Math.max(page.revision ?? 0, saved.number);
    say("send-told");
    drafts.delete(from);
    if (page.shown === from) {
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
    page.sending = at("send").disabled = false;
  }
}

// ------------------------------------------------------------------------------------------------------------------ signing in ---

function signInAgain() {
  if (page.value && !at("again").open) at("again").showModal();
}

async function seeWhetherSignedInAgain() {
  if (!at("again").open) return;
  const me = await ask("/api/me").catch(() => ({}));
  if (!me.signed_in) return;
  // Someone else has signed in: nothing of the first person's stays on the screen.
  if (me.person !== page.person) return location.replace(location.pathname);
  page.value = me.page_value;
  at("again").close();
  if (page.matter) follow();
}

async function begin(changed = null) {
  let me;
  for (let tries = 0; !me; tries++) {
    me = await ask("/api/me").catch(() => null);
    if (!me) await wait(nextTry(tries));
  }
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
  if (window.name === "nm-sign-in" && window.opener) return window.close();
  at("sign-in").hidden = true;
  page.value = me.page_value;
  page.person = me.person;
  page.emailSignIn = me.email_enabled;
  if (me.paper_evaluation) page.papers = papers(page, ask, newRequest);
  at("contact-status").hidden = !me.contact_unconfirmed;
  at("work").hidden = at("places").hidden = false;
  if (changed) say("password-changed", `Your password was changed on ${when(changed)}.`);
  // In the workspace the name starts a matter: leaving for the public pages would lose what is being written.
  at("name").href = "#";
  openWhatTheAddressSays();
}

at("write").addEventListener("submit", send);
at("reading-close").addEventListener("click", () => closeReading());
document.addEventListener("keydown", (event) => { if (event.key === "Escape" && page.reading && !at("again").open) closeReading(); });
at("sign-out").addEventListener("click", () => ask("/api/sign-out", {}).then(() => location.replace(location.pathname)).catch(() => {}));
at("again-open").addEventListener("click", () => window.open(page.emailSignIn ? "/app" : "/sign-in/google", "nm-sign-in", "width=520,height=640"));
at("again").addEventListener("cancel", (event) => event.preventDefault());
window.addEventListener("hashchange", openWhatTheAddressSays);
window.addEventListener("focus", () => { seeWhetherSignedInAgain(); if (page.value && !at("again").open) showMatters().catch(() => {}); });
begin();
