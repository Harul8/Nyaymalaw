// One named shared worker. Its port and document claim contain no private words.
let active = null;

async function retired(prior) {
  if (!Number.isInteger(prior.generation)) return false;
  // Only the exact positive server retirement can reconcile a vanished port.
  // Retry a pending read briefly; elapsed time never grants clearance.
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const result = await fetch("/api/continuity/reconcile", {
        method: "POST", headers: {"content-type": "application/json"},
        body: JSON.stringify({document: prior.document, generation: prior.generation}),
        signal: AbortSignal.timeout(450),
      });
      const found = await result.json();
      if (result.ok && found.retired === true && found.generation === prior.generation) return true;
    } catch { /* A missing receipt is not proof. */ }
    if (!attempt) await new Promise(resolve => setTimeout(resolve, 100));
  }
  return false;
}

onconnect = ({ ports: [port] }) => {
  port.onmessage = async ({ data }) => {
    const same = active?.port === port && active.document === data.document;
    let allowed = false;
    if (data.action === "claim") {
      const prior = active;
      if (!prior || same || (await retired(prior) && active === prior)) {
        if (!same) active = { port, document: data.document, generation: null };
        allowed = true;
      }
    } else if (data.action === "bind" && same && Number.isInteger(data.generation) && data.generation > 0) {
      if (active.generation === null || active.generation === data.generation) {
        active.generation = data.generation;
        allowed = true;
      }
    } else if (data.action === "check") {
      allowed = same && Number.isInteger(active.generation);
    } else if (data.action === "release" && same) {
      active = null;
      allowed = true;
    }
    port.postMessage({ request: data.request, allowed });
  };
  port.start();
};
