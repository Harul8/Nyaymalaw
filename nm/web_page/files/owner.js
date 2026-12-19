// S26 narrow owner controls. The page sees opaque account references and numbers, never matter content.
const at = (id) => document.getElementById(id);

export function ownerPanel({ ask, newRequest, Refused }) {
  let generation = 0, busy = false, operationsGeneration = 0;

  function paragraph(parent, words) {
    const node = document.createElement("p");
    node.textContent = words;
    parent.append(node);
    return node;
  }

  function button(parent, words, action) {
    const node = document.createElement("button");
    node.type = "button";
    node.className = "text-button";
    node.textContent = words;
    node.addEventListener("click", action);
    parent.append(node);
    return node;
  }

  function control(form, label, name, type, value = "") {
    const wrap = document.createElement("label");
    const node = document.createElement(type === "textarea" ? "textarea" : "input");
    if (type !== "textarea") node.type = type;
    node.name = name;
    node.value = value;
    node.required = true;
    if (type === "number") { node.min = 0; node.step = 1; node.max = 1000000000000; }
    wrap.append(label, node);
    form.append(wrap);
    return node;
  }

  function edit(form, account, action, credit) {
    form.replaceChildren();
    if (action === "grant" || action === "plan") control(form, action === "plan" ? "Monthly plan amount" : "Grant amount", "amount", "number");
    if (action === "plan") {
      control(form, "Plan starts", "begins", "date");
      control(form, "Plan ends", "ends", "date");
    }
    if (credit) paragraph(form, `Credit the original ${credit.earned} earned units once.`);
    control(form, "Reason for change", "reason", "textarea");
    const confirm = document.createElement("button");
    confirm.type = "submit";
    confirm.className = "button";
    confirm.textContent = "Confirm " + action;
    form.append(confirm);
    button(form, "Cancel", () => form.replaceChildren());
    form.querySelector("input,textarea").focus();
    let pending = null;
    form.onsubmit = async (event) => {
      event.preventDefault();
      if (busy) return;
      const given = Object.fromEntries(new FormData(form));
      const body = { target: account.reference, expected: account.balance.revision, action, reason: given.reason,
        amount: credit ? credit.earned : Number(given.amount ?? 0), begins: given.begins ?? "", ends: given.ends ?? "",
        ...(credit ? { unit: credit.unit } : {}) };
      const comparable = JSON.stringify(body);
      if (!pending || pending.comparable !== comparable) pending = { comparable, operation: newRequest() };
      const current = generation;
      busy = true;
      confirm.disabled = true;
      try {
        await ask("/api/owner/accounts", { ...body, operation: pending.operation });
        if (current !== generation) return;
        pending = null;
        await show("Change saved.");
      } catch (error) {
        if (current !== generation) return;
        if (error instanceof Refused) pending = null;
        at("owner-status").textContent = error.told ?? "Could not confirm the change. Retry the same operation.";
        at("owner-status").scrollIntoView({ block: "center" });
      } finally {
        busy = false;
        confirm.disabled = false;
      }
    };
  }

  function draw(found) {
    at("owner-accounts").replaceChildren();
    const settings = document.createElement("section");
    settings.className = "owner-account";
    const title = document.createElement("h2");
    title.textContent = "Registration settings";
    settings.append(title);
    paragraph(settings, `Trial allowance: ${found.settings.trial} units \u00b7 Daily joining limit: ${found.settings.daily}`);
    const form = document.createElement("form");
    button(settings, "Set trial allowance", () => changeSetting(form, found.settings, "trial"));
    button(settings, "Set daily joining limit", () => changeSetting(form, found.settings, "daily"));
    settings.append(form);
    at("owner-accounts").append(settings);
    for (const account of found.accounts) {
      const section = document.createElement("section");
      section.className = "owner-account";
      const heading = document.createElement("h2");
      heading.textContent = account.email;
      section.append(heading);
      const balance = account.balance;
      paragraph(section, `Settled ${balance.settled} \u00b7 Held ${balance.held} \u00b7 Available ${balance.available} units`);
      paragraph(section, balance.suspended ? "Suspended" : "Active");
      if (account.begins) paragraph(section, `Monthly plan ${account.plan} \u00b7 ${account.begins} to ${account.ends}`);
      const total = account.actual.known;
      const qualification = found.actual_reconciled ? "Recorded confirmed expense" : "Last recorded confirmed expense (reconciliation incomplete)";
      paragraph(section, `${qualification} USD ${Math.floor(total / 1000000)}.${String(total % 1000000).padStart(6, "0")} \u00b7 pending ${account.actual.pending} \u00b7 disputed ${account.actual.disputed}`);
      const form = document.createElement("form");
      button(section, "Give allowance", () => edit(form, account, "grant"));
      button(section, "Set individual plan", () => edit(form, account, "plan"));
      button(section, balance.suspended ? "Lift suspension" : "Suspend account",
        () => edit(form, account, balance.suspended ? "lift" : "suspend"));
      for (const [index, credit] of account.credits.entries()) {
        button(section, `Credit earning ${index + 1} (${credit.earned} units)`, () => edit(form, account, "credit", credit));
      }
      section.append(form);
      at("owner-accounts").append(section);
    }
  }

  function changeSetting(form, settings, action) {
    form.replaceChildren();
    control(form, action === "trial" ? "Trial units" : "Daily limit", "amount", "number", settings[action]);
    control(form, "Reason for setting change", "reason", "textarea");
    const confirm = document.createElement("button");
    confirm.type = "submit";
    confirm.className = "button";
    confirm.textContent = "Confirm setting";
    form.append(confirm);
    button(form, "Cancel", () => form.replaceChildren());
    form.querySelector("input").focus();
    let pending = null;
    form.onsubmit = async (event) => {
      event.preventDefault();
      if (busy) return;
      const values = Object.fromEntries(new FormData(form));
      const body = { action, expected: settings.revision, amount: Number(values.amount), reason: values.reason };
      const comparable = JSON.stringify(body);
      if (!pending || pending.comparable !== comparable) pending = { comparable, operation: newRequest() };
      const current = generation;
      busy = true;
      confirm.disabled = true;
      try {
        await ask("/api/owner/settings", { ...body, operation: pending.operation });
        if (current !== generation) return;
        await show("Setting saved.");
      } catch (error) {
        if (current !== generation) return;
        if (error instanceof Refused) pending = null;
        at("owner-status").textContent = error.told ?? "Could not confirm the setting. Retry the same operation.";
      } finally {
        busy = false;
        confirm.disabled = false;
      }
    };
  }

  const workerStates = {
    unconfigured: "Schedule not configured",
    missing: "No worker observation",
    stale: "Worker observation overdue",
    build_mismatch: "Worker build differs from the running release",
    failed: "Worker reported a problem",
    current: "Current worker observation"
  };

  async function showOperations() {
    const current = generation, request = ++operationsGeneration;
    at("owner-incidents").replaceChildren();
    at("owner-operations-status").textContent = "Checking operational status.";
    try {
      const found = await ask("/api/owner/operations");
      if (current !== generation || request !== operationsGeneration) return;
      const health = found.health;
      at("owner-operations-status").textContent = health.records_problem ? "Operational attention needed"
        : health.working && health.worker !== "unconfigured" ? "Available"
        : health.worker === "unconfigured" ? "Awaiting schedule configuration" : "Operational attention needed";
      const parent = at("owner-incidents");
      paragraph(parent, workerStates[health.worker]);
      if (health.worker_at) paragraph(parent, "Last worker probe: " + health.worker_at);
      if (health.worker_build) paragraph(parent, "Worker build: " + health.worker_build);
      if (health.records_problem) paragraph(parent, "Records have an unresolved problem.");
      if (!found.incidents.length) paragraph(parent, "No missed work within the records window.");
      for (const incident of found.incidents) {
        const section = document.createElement("section");
        const heading = document.createElement("h3");
        heading.textContent = incident.job === "checkpoint" ? "Missed checkpoint" : "Missed scheduled work";
        section.append(heading);
        paragraph(section, "Due: " + incident.due);
        paragraph(section, "Deadline: " + incident.deadline);
        paragraph(section, "Reason: " + incident.reason);
        paragraph(section, incident.began ? "Started: " + incident.began : "Never started");
        paragraph(section, incident.finished ? "Verified completion: " + incident.finished : "Unresolved");
        if (incident.detected) paragraph(section, "First detected: " + incident.detected);
        paragraph(section, "Alert: " + incident.alert);
        parent.append(section);
      }
    } catch (error) {
      if (current !== generation || request !== operationsGeneration) return;
      at("owner-operations-status").textContent = error.told ?? "Could not read operational status. Try refreshing.";
    }
  }

  at("owner-operations-refresh").addEventListener("click", showOperations);

  async function show(message = "") {
    const current = ++generation;
    at("owner-panel").hidden = false;
    try {
      const found = await ask("/api/owner/accounts");
      if (current !== generation) return;
      draw(found);
      if (!at("owner-operations-status").textContent)
        at("owner-operations-status").textContent = "Select Refresh operations to inspect current status.";
      at("owner-status").textContent = message;
      if (message) at("owner-status").scrollIntoView({ block: "center" });
      else at("owner-title").focus();
    } catch (error) {
      if (current !== generation) return;
      at("owner-accounts").replaceChildren();
      at("owner-status").textContent = error.told ?? "Could not read current account balances.";
    }
  }

  return { show, hide() {
    generation++;
    operationsGeneration++;
    at("owner-incidents").replaceChildren();
    at("owner-operations-status").textContent = "";
    at("owner-accounts").replaceChildren();
    at("owner-status").textContent = "";
    at("owner-panel").hidden = true;
  } };
}
