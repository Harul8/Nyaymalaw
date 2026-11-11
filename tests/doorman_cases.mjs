// Plan AN.48, D176 (48f13): the doorman's cases, run with node by tests/test_the_server_switches_itself_off.py. The worker's own
// fetch is replaced by a stand-in for the origin (NM through the tunnel) and the wake function; each case prints what came back.
import worker, {PAGE} from "../operations/aws/doorman/worker.mjs";

const ENV = {WAKE_URL: "https://wake.example/", WAKE_SECRET: "doorman-secret"};
const HOST = "https://nyaymalaw.in";
const results = {page_title: /<title>([^<]*)<\/title>/.exec(PAGE)[1]};

const nm = (status, body = "the app") => () => new Response(body, {status, headers: {"x-nm": "1"}});
const tunnel = (status) => () => new Response("tunnel error", {status});
const failing = () => { throw new TypeError("fetch failed"); };

async function run(name, origin, request, wakeAnswer = null) {
  const calls = [];
  globalThis.fetch = async (input, init = {}) => {
    const url = typeof input === "string" ? input : input.url;
    const headers = Object.fromEntries(new Headers(init.headers || (typeof input === "string" ? {} : input.headers)).entries());
    calls.push({url, method: init.method || (typeof input === "string" ? "GET" : input.method), headers, body: init.body || null});
    if (url.startsWith(ENV.WAKE_URL)) {
      return wakeAnswer ? new Response(JSON.stringify(wakeAnswer), {status: 200}) : new Response("no", {status: 500});
    }
    return origin(url);
  };
  const answer = await worker.fetch(request, ENV);
  const text = await answer.text();
  results[name] = {status: answer.status, nm: answer.headers.get("x-nm"), type: answer.headers.get("content-type"),
                   body: text.slice(0, 300), calls};
}

const get = (path, headers = {}) => new Request(HOST + path, {headers});
const post = (path, headers = {}) => new Request(HOST + path, {method: "POST", headers});

await run("awake", nm(200), get("/"));
await run("nm_own_error", nm(503, '{"code":"message_not_saved"}'), post("/api/turn"));
await run("not_found_passes", () => new Response("not found", {status: 404}), get("/missing"));
await run("asleep_page", tunnel(530), get("/"));
await run("asleep_api", tunnel(530), get("/api/chats"));
await run("starting", tunnel(502), get("/"));
await run("unreachable", failing, get("/"));
await run("crawler_start", tunnel(530), post("/__nm/start"), {state: "pending"});
await run("other_site_start", tunnel(530), post("/__nm/start", {origin: "https://elsewhere.example", "x-nm-doorman": "start"}),
          {state: "pending"});
await run("get_start", tunnel(530), get("/__nm/start", {origin: HOST, "x-nm-doorman": "start"}), {state: "pending"});
await run("page_start", tunnel(530), post("/__nm/start", {origin: HOST, "x-nm-doorman": "start"}), {state: "pending"});
await run("wake_fails", tunnel(530), post("/__nm/start", {origin: HOST, "x-nm-doorman": "start"}), null);
await run("status_ready", (url) => (url.endsWith("/api/health") ? nm(200, "{}")() : tunnel(530)()), get("/__nm/status"),
          {state: "running"});
await run("status_starting", tunnel(502), get("/__nm/status"), {state: "pending"});

console.log(JSON.stringify(results));
