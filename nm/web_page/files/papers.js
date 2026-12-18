// S35. Only the explicitly enabled synthetic evaluator sees these controls.
const at = (id) => document.getElementById(id);
const valid = (value, kind) => typeof value === "string" && new RegExp("^" + kind + "-[23456789abcdefghijkmnpqrstuvwxyz]{16}$").test(value);

function citation(container, pages) {
  const original = document.createElement("div");
  original.tabIndex = -1;
  pages.forEach(({ text, quote, image, anchor }, index) => {
    const open = document.createElement("button");
    open.className = "text-button";
    open.id = anchor;
    open.setAttribute("aria-expanded", "false");
    open.textContent = "Open page " + (index + 1) + " · " + anchor;
    const excerpt = document.createElement("blockquote");
    excerpt.textContent = quote;
    open.onclick = () => {
      const words = document.createElement("pre"), scan = document.createElement("img");
      words.textContent = text;
      scan.alt = "Original page " + (index + 1);
      scan.src = "data:image/png;base64," + image;
      for (const item of container.querySelectorAll("button")) item.setAttribute("aria-expanded", String(item === open));
      original.replaceChildren(words, scan);
      original.focus();
    };
    container.append(open, excerpt);
  });
  container.append(original);
}

export function papers(page, ask, newRequest) {
  const input = at("paper-file"), stage = at("stage-paper"), cancel = at("cancel-paper"), submit = at("submit-paper");
  const question = at("paper-question"), status = at("paper-status"), evidence = at("paper-pages");
  const rejected = "Scan refused this file. Upload discarded. Choose a safe file.";
  let upload, visit = 0;
  at("papers").hidden = false;

  function controls(busy) {
    stage.disabled = cancel.disabled = submit.disabled = busy;
    input.disabled = busy || !!upload;
    question.disabled = busy || !!upload?.sending;
    stage.hidden = !!upload?.cleared || !!upload?.cancelling;
    cancel.hidden = !upload || !!upload.sending;
    submit.hidden = !upload?.cleared || !!upload.cancelling;
    stage.textContent = upload ? "Retry upload" : "Stage paper";
    submit.textContent = upload?.sending ? "Retry submission" : "Submit paper";
  }

  async function command(action, expected, extra = {}) {
    const step = action + (extra.position ?? "");
    const request = upload.ids[step] ??= newRequest();
    const current = upload;
    const answer = await ask("/api/papers/" + action, { ...current.scope, paper: current.paper, request, ...extra }, action === "cancel");
    const refused = ["submit", "finalise"].includes(action) && answer.state === "infected";
    const shape = action === "submit" && !refused ? "entry,matter,paper,request,state,turn" : "paper,request,state";
    if (Object.keys(answer).sort().join(",") !== shape || answer.request !== request || !valid(answer.paper, "paper")
        || (current.paper && answer.paper !== current.paper) || (!refused && answer.state !== expected)) throw Error();
    if (current !== upload) {
      if (action === "start") dispose({ ...current, paper: answer.paper });
      throw Error();
    }
    return answer;
  }

  function reset(message) {
    upload = null;
    input.value = "";
    status.textContent = message;
  }

  function dispose(old) {
    if (!old?.paper) return;
    const request = old.ids.cancel ?? newRequest();
    ask("/api/papers/cancel", { ...old.scope, paper: old.paper, request }, true).catch(() => {
      if (!upload) status.textContent = "Upload closed locally. Check recent work for any submission. Unsubmitted files expire in 15 minutes.";
    });
  }

  function leave() {
    visit++;
    dispose(upload);
    reset("");
    question.value = "";
    controls(false);
    evidence.replaceChildren();
  }
  window.addEventListener("pagehide", leave);

  async function act(action) {
    controls(true);
    const here = visit;
    try {
      if (!upload) {
        const file = input.files[0];
        if (!file || !file.size || file.size > 65536) {
          status.textContent = "Choose an approved two-page PDF up to 64 KiB.";
          return;
        }
        const data = new Uint8Array(await file.arrayBuffer());
        const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", data));
        const digest = Array.from(hash, value => value.toString(16).padStart(2, "0")).join("");
        if (visit !== here) return;
        upload = { data, ids: {}, index: 0, scope: { view: newRequest(), matter: "new", expected_revision: 0, length: data.length, digest } };
      }
      if (action === "cancel") upload.cancelling = true;
      if (!upload.paper) upload.paper = (await command("start", "started")).paper;
      if (action === "cancel") {
        await command("cancel", "cancelled");
        reset("Upload cancelled. No matter was started.");
      } else if (action === "stage") {
        while (upload.index * 2048 < upload.data.length) {
          const start = upload.index * 2048;
          status.textContent = "Uploading part " + (upload.index + 1) + "…";
          const chunk = btoa(String.fromCharCode(...upload.data.slice(start, start + 2048)));
          await command("part", "received", { position: upload.index, chunk });
          upload.index++;
        }
        status.textContent = "Checking safety…";
        const proof = await command("finalise", "cleared");
        if (proof.state === "infected") reset(rejected);
        else {
          upload.cleared = true;
          status.textContent = "Scan cleared. Submit to read this paper. No matter has started.";
        }
      } else {
        if (!question.value.trim()) {
          status.textContent = "Describe what to check in the paper.";
          question.focus();
          return;
        }
        upload.sending ??= question.value;
        status.textContent = "Confirming clearance and submission…";
        const saved = await command("submit", "submitted", { words: upload.sending });
        if (saved.state === "infected") return reset(rejected);
        if (!valid(saved.matter, "matter") || !valid(saved.turn, "turn") || saved.entry !== "M1") throw Error();
        reset("");
        question.value = "";
        if (visit === here) location.hash = saved.matter;
      }
    } catch (error) {
      if (visit !== here) return;
      if (error.status === 404) return reset("This upload is no longer available. Check recent work before starting again.");
      if (error.status === 422 || error.status === 423) upload.sending = null;
      status.textContent = error.told ?? "Connection interrupted. Retry this same action to confirm the result.";
    } finally {
      if (visit === here) controls(false);
    }
  }
  stage.onclick = () => act("stage");
  cancel.onclick = () => act("cancel");
  submit.onclick = () => act("submit");

  return async (matter) => {
    leave();
    const here = visit;
    at("paper-actions").hidden = !!matter;
    evidence.replaceChildren();
    status.hidden = !!matter;
    if (!matter) return;
    evidence.textContent = "Checking access to the original pages…";
    try {
      const { papers } = await ask("/api/papers/" + matter);
      if (visit !== here) return;
      evidence.textContent = papers.length ? "Cleared paper · simulated lead citations" : "No approved paper attached.";
      for (const paper of papers) citation(evidence, paper.pages);
    } catch (error) {
      if (visit === here) evidence.textContent = error.told ?? "Pages unavailable. Reopen to retry.";
    }
  };
}
