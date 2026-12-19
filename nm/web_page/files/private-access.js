// S43. Local controls never grant server authority. A retiring document may
// retry its exact anonymous challenge even after its ordinary session ends.
const NAME = "nm-private-document";
const WAIT = "NM is already open in another tab. Return there and clear the view before continuing here.";
const HOLD = "Private work is waiting for current authority. Retry after clearance.";

function nonce() {
  return Array.from(crypto.getRandomValues(new Uint8Array(32)), one => one.toString(16).padStart(2, "0")).join("");
}

async function control(action, fields, signal) {
  const response = await fetch(`/api/continuity/${action}`, {
    method: "POST", headers: {"content-type": "application/json"}, body: JSON.stringify(fields), keepalive: action === "retire", signal,
  });
  const value = await response.json();
  if (!response.ok) throw new Error(value.told || HOLD);
  return value;
}

export function privateAccess({ clear, waiting }) {
  let enabled = null, documentId = null, unlock = null, port = null, held = false;
  let clearance = null, generation = null, active = false, retiring = false, opening = null, epoch = 0, currentMode = null;
  const presentations = new WeakMap();
  const revealed = new Set();
  const pending = new Map();
  const revealing = new Map();

  function invalidate() {
    epoch++;
    for (const request of revealing.values()) request.abort();
  }

  function worker(action, fields = {}) {
    return new Promise(resolve => {
      const request = nonce();
      const timer = setTimeout(() => { pending.delete(request); resolve(false); }, 1500);
      pending.set(request, allowed => { clearTimeout(timer); resolve(allowed); });
      port.postMessage({ action, document: documentId, request, ...fields });
    });
  }

  async function localClaim() {
    if (!navigator.locks || typeof SharedWorker !== "function") return false;
    if (!unlock) {
      const found = await new Promise(resolve => {
        navigator.locks.request(NAME, { ifAvailable: true }, lock => {
          if (!lock) return resolve(false);
          return new Promise(release => { unlock = release; resolve(true); });
        }).catch(() => resolve(false));
      });
      if (!found) return false;
    }
    if (!port) {
      port = new SharedWorker("/static/private-worker.js", NAME).port;
      port.onmessage = ({ data }) => {
        const receive = pending.get(data.request);
        if (receive) { pending.delete(data.request); receive(data.allowed === true); }
      };
      port.start();
    }
    held = await worker("claim");
    if (!held) held = await worker("claim");
    return held;
  }

  async function releaseLocal() {
    if (held && port) {
      if (!await worker("release")) return false;
    }
    held = false;
    port?.close();
    port = null;
    if (unlock) { const release = unlock; unlock = null; release(); }
    return true;
  }

  async function start(confirmation = false) {
    if (enabled === null) {
      const response = await fetch("/api/continuity");
      enabled = (await response.json()).required === true;
    }
    if (!enabled || active) return true;
    if (retiring) return false;
    if (clearance && !await retire()) return false;
    documentId = documentId || nonce();
    if (!await localClaim()) {
      await releaseLocal();
      waiting(WAIT);
      return false;
    }
    for (let attempt = 0; attempt < 3; attempt++) {
      try {
        const found = await control("register", { document: documentId, ...(confirmation ? {confirmation: true} : {}) });
        if (!found.signed_in) {
          await releaseLocal();
          documentId = null;
          return true;
        }
        if (!Number.isInteger(found.generation) || !/^[0-9a-f]{64}$/.test(found.clearance)) throw new Error(HOLD);
        generation = found.generation;
        clearance = found.clearance;
        if (!await worker("bind", {generation})) throw new Error(HOLD);
        active = true;
        currentMode = confirmation ? "profile" : null;
        epoch++;
        return true;
      } catch {
        // Retry only the same unresolved registration. A timer grants nothing.
        if (attempt < 2) await new Promise(resolve => setTimeout(resolve, 150 * (attempt + 1)));
      }
    }
    waiting(WAIT);
    return false;
  }

  async function retire({ leaving = false } = {}) {
    if (!enabled) return true;
    if (!active && !clearance) return !unlock;
    if (retiring) return false;
    retiring = true;
    active = false;
    invalidate();
    revealed.clear();
    clear();
    try {
      const found = await control("retire", { document: documentId, generation, clearance });
      if (found.retired !== true || found.generation !== generation) throw new Error(HOLD);
      if (!await releaseLocal()) throw new Error(HOLD);
      clearance = generation = documentId = currentMode = null;
      return true;
    } catch {
      if (!leaving) waiting("The private view is concealed. Retry its clearance before opening another.");
      return false;
    } finally {
      retiring = false;
    }
  }

  async function reveal(id, text, captured) {
    if (!enabled) return;
    function current() {
      return active && held && unlock && captured === epoch && !document.hidden;
    }
    if (!current() || revealed.has(id) || revealing.has(id)) throw new Error(HOLD);
    const request = new AbortController();
    revealing.set(id, request);
    try {
      const digest = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text))),
                                one => one.toString(16).padStart(2, "0")).join("");
      if (!current() || !await worker("check") || !current()) throw new Error(HOLD);
      const found = await control("reveal", {document: documentId, delivery: id}, request.signal);
      if (!current() || found.digest !== digest || !await worker("check") || !current()) throw new Error(HOLD);
      revealed.add(id);
    } finally {
      revealing.delete(id);
    }
  }

  function confirm(value) {
    const delivery = presentations.get(value);
    if (delivery && enabled && active && delivery.epoch === epoch) {
      presentations.delete(value);
      return control("confirm", {document: documentId, delivery: delivery.id}).catch(() => null);
    }
  }

  return {
    enabled: () => enabled,
    active: () => active,
    epoch: () => epoch,
    headers: () => enabled && active ? {"x-nm-document": documentId} : {},
    start(confirmation = false) { opening = opening || start(confirmation).finally(() => { opening = null; }); return opening; },
    drain: () => enabled && active ? control("drain", {document: documentId}) : Promise.resolve({ready:true}),
    retire, invalidate,
    async mode(mode) {
      if (enabled && active && currentMode !== mode) {
        invalidate();
        await control("mode", { document: documentId, mode });
        currentMode = mode;
      }
    },
    async load(response, captured, neutral = false) {
      const text = await response.text();
      const delivery = response.headers.get("x-nm-delivery");
      if (enabled && active && !delivery && !neutral) throw new Error(HOLD);
      if (delivery) await reveal(delivery, text, captured);
      const value = JSON.parse(text);
      if (delivery && value && typeof value === "object") presentations.set(value, {id: delivery, epoch: captured});
      return value;
    },
    async streamFrame(text, captured) {
      const data = text.split("\n").find(line => line.startsWith("data: "));
      if (!data) return null;
      const value = JSON.parse(data.slice(6));
      const delivery = value._nmDelivery;
      if (enabled && !delivery) throw new Error(HOLD);
      if (delivery) {
        await reveal(delivery, text + "\n\n", captured);
        delete value._nmDelivery;
        presentations.set(value, {id: delivery, epoch: captured});
      }
      return value;
    },
    async download(value, name) {
      const delivery = presentations.get(value);
      if (!delivery || !active || !held || !unlock || document.hidden || delivery.epoch !== epoch) throw new Error(HOLD);
      const raw = Uint8Array.from(atob(value.data), char => char.charCodeAt(0));
      const digest = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", raw)), b => b.toString(16).padStart(2,"0")).join("");
      if (digest !== value.digest || !await worker("check") || !active || delivery.epoch !== epoch || document.hidden) throw new Error(HOLD);
      const type = value.format === "word" ? "application/vnd.openxmlformats-officedocument.wordprocessingml.document" : "application/pdf";
      const url = URL.createObjectURL(new Blob([raw], {type}));
      const link = document.createElement("a");
      link.href = url;
      link.download = name;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 0);
      confirm(value);
    },
    confirm,
    WAIT,
  };
}

// EventSource cannot send the document binding as a header. The protected
// route uses the same SSE frames via a cancellable fetch with current H62.
export function privateStream(path, privacy) {
  const controller = new AbortController(), captured = privacy.epoch();
  const stream = { close: () => controller.abort(), addEventListener(name, callback) { if (name === "closed") stream.closed = callback; } };
  (async () => {
    try {
      const response = await fetch(path, {headers: privacy.headers(), signal: controller.signal});
      if (!response.ok) throw new Error(HOLD);
      stream.onopen?.();
      const reader = response.body.getReader(), decoder = new TextDecoder();
      let kept = "";
      for (;;) {
        const next = await reader.read();
        if (next.done) break;
        kept += decoder.decode(next.value, {stream:true});
        for (let end = kept.indexOf("\n\n"); end >= 0; end = kept.indexOf("\n\n")) {
          const frame = kept.slice(0, end);
          kept = kept.slice(end + 2);
          if (controller.signal.aborted) return;
          if (frame.startsWith("event: closed")) { stream.closed?.(); return; }
          const value = await privacy.streamFrame(frame, captured);
          if (value && !controller.signal.aborted) stream.onmessage?.({data: JSON.stringify(value), value});
        }
      }
      if (!controller.signal.aborted) stream.closed?.();
    } catch {
      if (!controller.signal.aborted) stream.onerror?.();
    }
  })();
  return stream;
}
