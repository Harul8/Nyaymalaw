// The doorman at NM's public address (plan AN.48, D176, piece 48f13; the owner's decisions of 11 Nov 2026).
//
// A Cloudflare Worker on the owner's free plan, in front of nyaymalaw.in. While NM's main server is up, every request goes through
// to it unchanged. While it sleeps (switched off when quiet, to keep the bill low) or is still starting, the tunnel cannot reach it:
// the doorman then shows a page that says so, with Start. Start asks the wake function (operations/aws/wake_function.py) to start
// the server; the page watches until NM answers, then opens it. Only a person pressing Start, from this page, wakes the server - a
// crawler reading the address does not. NM's own answers carry X-NM (nm/app/api.py), so that NM's own errors are never taken for
// sleep. Nothing of any matter passes through here other than as it always did, untouched; the doorman keeps nothing.
//
// Settings (wrangler.toml and the owner's secret): WAKE_URL - the wake function's address; WAKE_SECRET - the secret both share.

const NOT_REACHED = new Set([502, 503, 504, 520, 521, 522, 523, 524, 530]);

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/__nm/start") return start(request, env, url);
    if (url.pathname === "/__nm/status") return status(env, url);
    let answer = null;
    try {
      answer = await fetch(request);
    } catch {
      answer = null;
    }
    if (answer && (answer.headers.get("x-nm") === "1" || !NOT_REACHED.has(answer.status))) return answer;
    return asleep(url);
  },
};

function asleep(url) {
  if (url.pathname.startsWith("/api/")) {
    return json(503, {code: "nm_asleep", why: "NM is asleep to save cost. Open the page and press Start; it is ready in a few minutes."});
  }
  return new Response(PAGE, {status: 503, headers: {"content-type": "text/html; charset=utf-8", "cache-control": "no-store",
    "retry-after": "60", "x-robots-tag": "noindex"}});
}

async function start(request, env, url) {
  if (request.method !== "POST") return json(405, {error: "use POST"});
  // From this page only: a crawler, or another site, cannot start the server.
  if (request.headers.get("origin") !== url.origin || request.headers.get("x-nm-doorman") !== "start") {
    return json(403, {error: "not from the page"});
  }
  const state = await wake(env, "start");
  return json(state ? 200 : 502, {state: state || "unknown"});
}

async function status(env, url) {
  try {
    const health = await fetch(new Request(`${url.origin}/api/health`, {headers: {accept: "application/json"}}));
    if (health.ok && health.headers.get("x-nm") === "1") return json(200, {ready: true});
  } catch {
    // not answering yet
  }
  return json(200, {ready: false, state: (await wake(env, "status")) || "unknown"});
}

async function wake(env, action) {
  if (!env.WAKE_URL || !env.WAKE_SECRET) return null;
  try {
    const answer = await fetch(env.WAKE_URL, {method: "POST", body: JSON.stringify({action}),
      headers: {authorization: `Bearer ${env.WAKE_SECRET}`, "content-type": "application/json"}});
    if (!answer.ok) return null;
    const said = await answer.json();
    return typeof said.state === "string" ? said.state : null;
  } catch {
    return null;
  }
}

function json(status, body) {
  return new Response(JSON.stringify(body), {status, headers: {"content-type": "application/json", "cache-control": "no-store"}});
}

export const PAGE = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Nyaymalaw is asleep</title>
<style>
  :root { --ink: #1d1d1b; --soft: #5f5e5a; --page: #ffffff; --line: #d9d6cf; --act: #1f4e79; --act-ink: #ffffff; }
  @media (prefers-color-scheme: dark) { :root { --ink: #ecebe6; --soft: #b4b2a9; --page: #1c1c1a; --line: #3d3c38; --act: #8fb6dc; --act-ink: #10202f; } }
  * { box-sizing: border-box; }
  body { margin: 0; min-height: 100vh; display: grid; place-items: center; background: var(--page); color: var(--ink);
         font: 16px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; padding: 16px; }
  main { max-width: 30rem; width: 100%; border: 1px solid var(--line); border-radius: 12px; padding: 28px 24px; }
  h1 { font-size: 1.35rem; margin: 0 0 8px; }
  p { margin: 0 0 16px; color: var(--soft); }
  button { font: inherit; font-weight: 600; border: 0; border-radius: 8px; padding: 10px 20px; background: var(--act);
           color: var(--act-ink); cursor: pointer; }
  button[disabled] { opacity: .6; cursor: default; }
  #said { margin-top: 16px; color: var(--ink); min-height: 1.5em; }
</style>
</head>
<body>
<main>
  <h1>Nyaymalaw is asleep</h1>
  <p>To keep hosting costs low, NM switches its server off when no one is using it. Press Start and it is ready in about two to four minutes; your conversations are all kept.</p>
  <button id="start" type="button">Start NM</button>
  <div id="said" role="status" aria-live="polite"></div>
</main>
<script>
  const button = document.getElementById("start"), said = document.getElementById("said");
  let began = 0, asked = 0;
  function say(text) { said.textContent = text; }
  async function ask() {
    asked = Date.now();
    const answer = await fetch("/__nm/start", {method: "POST", headers: {"x-nm-doorman": "start"}});
    if (!answer.ok) throw new Error("not started");
  }
  async function watch() {
    try {
      const answer = await fetch("/__nm/status", {cache: "no-store"});
      const now = await answer.json();
      if (now.ready) { say("NM is ready. Opening it..."); location.reload(); return; }
      if ((now.state === "stopped" || now.state === "stopping") && Date.now() - asked > 15000) await ask();
      const seconds = Math.round((Date.now() - began) / 1000);
      say(now.state === "stopping" ? "NM was just going to sleep; it starts again in a moment..." : "Starting NM... " + seconds + " s");
    } catch (error) {
      say("Still starting...");
    }
    if (Date.now() - began > 15 * 60 * 1000) { say("NM could not be started just now. Try again in a few minutes."); button.disabled = false; return; }
    setTimeout(watch, 5000);
  }
  button.addEventListener("click", async () => {
    button.disabled = true; began = Date.now(); say("Starting NM...");
    try { await ask(); } catch (error) { say("NM could not be started just now. Try again in a few minutes."); button.disabled = false; return; }
    setTimeout(watch, 5000);
  });
</script>
</body>
</html>`;
