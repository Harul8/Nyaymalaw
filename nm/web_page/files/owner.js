// S26 narrow owner controls. The page sees opaque account references and numbers, never matter content.
const at = (id) => document.getElementById(id);

export function ownerPanel({ ask, newRequest, Refused, retireFeedback }) {
  let generation = 0, busy = false, operationsGeneration = 0, selectedPanel = null;
  const disclosed = new Set();
  let feedbackTimer = null, feedbackChecking = false;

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

  function drawSettings(found) {
    at("owner-settings").replaceChildren();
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
    at("owner-settings").append(settings);
    if (found.approvals) {
      for (const approval of found.approvals) paragraph(settings,`${approval.role} · version ${approval.revision} · ${approval.state} · ${approval.digest}`);
      if (!found.approvals.length) paragraph(settings,"No recorded approved evaluation setting in the current records window.");
    }
    const faults=document.createElement("section"); faults.id="owner-faults"; settings.append(faults);
    if (found.faults) drawFaults(faults,found.faults);
  }

  function drawFaults(area,register) {
    const heading=document.createElement("h2"); heading.textContent="Product faults"; area.append(heading);
    const form=document.createElement("form"), message=document.createElement("p");
    message.setAttribute("role","status");
    const field=control(form,"Contributor kind","field","text","reader");
    const value=control(form,"Exact contributor identity","value","text");
    const reason=control(form,"Coded reason","reason","text","reader error");
    const harm=control(form,"Harm order (urgent or ordinary)","harm","text","urgent");
    const withdraw=document.createElement("button"); withdraw.type="submit"; withdraw.className="button"; withdraw.textContent="Withdraw contributor";
    form.append(withdraw,message);
    let pending=null;
    async function change(action,body) {
      const signature=JSON.stringify(body);
      if (!pending || signature!==pending.signature) pending={signature,operation:newRequest()};
      try {
        const result=await ask("/api/owner/faults/"+action,{...body,expected:register.epoch,operation:pending.operation});
        if (area.isConnected) { area.replaceChildren(); drawFaults(area,result); }
      } catch(error) { message.textContent=error.told??"The fault change could not be confirmed. Retry the same operation."; }
    }
    form.onsubmit=event=>{event.preventDefault(); change("withdraw",{selector:{field:field.value,value:value.value},reason:reason.value,harm:harm.value});};
    area.append(form);
    for (const fault of register.faults) {
      const row=document.createElement("section"); row.className="owner-account";
      paragraph(row,`${fault.selector.field} · ${fault.selector.value} · ${fault.effect} · ${fault.harm}`);
      button(row,"Classify confirmed",()=>change("classify",{fault:fault.fault,effect:"confirmed"}));
      button(row,"Classify possible",()=>change("classify",{fault:fault.fault,effect:"possible"}));
      const status=document.createElement("div");
      async function statusPage(cursor=null) {
        try {
          const found=await ask("/api/owner/faults/"+fault.fault+"/status"+(cursor?"?cursor="+cursor:""));
          status.replaceChildren(); paragraph(status,`Confirmed matters ${found.confirmed} · Possible-only matters ${found.possible} · ${found.complete?"Assessment current":"Provisional totals · assessment incomplete"}`);
          for (const notice of found.rows) paragraph(status,`${notice.notice} · revision ${notice.revision} · ${notice.seen?"seen":"unseen"}`);
          if (found.cursor) button(status,"Next fault-status page",()=>statusPage(found.cursor));
        } catch(error) { status.textContent=error.told??"The impact status changed. Restart from Read fault status."; }
      }
      button(row,"Read fault status",()=>statusPage());
      const contacts=document.createElement("div");
      async function contactPage(cursor=null) {
        try {
          const found=await ask("/api/owner/faults/"+fault.fault+"/contacts"+(cursor?"?cursor="+cursor:""));
          contacts.replaceChildren();
          for (const one of found.contacts) paragraph(contacts,one.contact+" · "+one.message);
          if (!found.contacts.length) paragraph(contacts,"No unresolved urgent contacts on this page.");
          if (found.cursor) button(contacts,"Next urgent contact page",()=>contactPage(found.cursor));
        } catch(error) { contacts.textContent=error.told??"Urgent contacts changed. Restart the contact check."; }
      }
      button(row,"Read urgent account contacts",()=>contactPage());
      row.append(status,contacts); area.append(row);
    }
  }

  function draw(found) {
    at("owner-accounts").replaceChildren();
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
      const found = (await ask("/api/owner/panel/today")).data;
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

  async function listFeedback() {
    const request=generation;
    const found=(await ask("/api/owner/panel/feedback")).data;
    if (request!==generation) return;
    if ([...disclosed].some(ref=>!found.items.some(one=>one.feedback===ref))) {
      await retireFeedback(); return;
    }
    if (selectedPanel!=="feedback") return;
    const area=at("owner-feedback");
    const list=document.createElement("div"), details=document.createElement("div");
    if (!found.items.length) paragraph(list,"No eligible submitted feedback.");
    for (const item of found.items) {
      button(list,"Open "+item.mark+" feedback",async()=>{
        details.replaceChildren();
        disclosed.add(item.feedback);
        watchFeedback();
        try {
          const selected=await ask("/api/owner/feedback/"+item.feedback);
          if (request!==generation || !details.isConnected || selectedPanel!=="feedback") { await retireFeedback(); return; }
          const heading=document.createElement("h3"); heading.textContent="Submitted feedback"; details.append(heading);
          for (const [label,text] of [["Work",selected.projection.kind],["Mark",selected.projection.mark],
                                     ["Excerpt",selected.projection.excerpt],["Note",selected.projection.note]]) paragraph(details,label+": "+text);
          button(details,"Read this feedback again",()=>listFeedbackRead(item,details,request));
          watchFeedback();
        } catch { await retireFeedback(); }
      });
    }
    area.replaceChildren(list,details);
  }

  async function listFeedbackRead(item,details,request) {
    details.replaceChildren();
    try {
      const selected=await ask("/api/owner/feedback/"+item.feedback);
      if (request!==generation || !details.isConnected) { await retireFeedback(); return; }
      for (const [label,text] of [["Work",selected.projection.kind],["Mark",selected.projection.mark],
                                 ["Excerpt",selected.projection.excerpt],["Note",selected.projection.note]]) paragraph(details,label+": "+text);
      button(details,"Read this feedback again",()=>listFeedbackRead(item,details,request));
    } catch { await retireFeedback(); }
  }

  function watchFeedback() {
    if (feedbackTimer!==null) return;
    feedbackTimer=setInterval(async()=>{
      if (!disclosed.size || feedbackChecking) return;
      feedbackChecking=true;
      try {
        const found=(await ask("/api/owner/panel/feedback")).data;
        if ([...disclosed].some(ref=>!found.items.some(one=>one.feedback===ref))) await retireFeedback();
      } catch { await retireFeedback(); }
      finally { feedbackChecking=false; }
    },1000);
  }

  const regions={today:"owner-operations",turns:"owner-turns",accounts:"owner-accounts",settings:"owner-settings",feedback:"owner-feedback"};
  async function choose(panel) {
    selectedPanel=panel; const request=++generation;
    for (const [name,id] of Object.entries(regions)) at(id).hidden=name!==panel;
    at("owner-status").textContent="";
    try {
      if (panel==="feedback") return await listFeedback();
      if (panel==="today") return await showOperations();
      const found=(await ask("/api/owner/panel/"+panel)).data;
      if (request!==generation) return;
      if (panel==="accounts") draw(found);
      else if (panel==="settings") drawSettings(found);
      else {
        const area=at("owner-turns"); area.replaceChildren();
        paragraph(area,found.reconciled?"Provider totals reconciled":"Provider reconciliation incomplete");
        for (const event of found.events) paragraph(area,`${event.at} · ${event.part} · ${event.step} · ${event.outcome ?? event.edge}${event.code?" · "+event.code:""}${event.took!==null?" · "+event.took+" ms":""}${event.cost!==null?" · recorded cost "+event.cost:""}`);
        if (!found.events.length) paragraph(area,"No coded activity within the records window.");
      }
    } catch (error) { if (request===generation) at("owner-status").textContent=error.told ?? "This panel is unavailable. Retry."; }
  }
  for (const button of at("owner-panels").querySelectorAll("button")) button.onclick=()=>choose(button.dataset.panel);

  async function show(message = "") {
    const current = ++generation;
    at("owner-panel").hidden = false;
    if (!message) selectedPanel=null;
    try {
      const found=(await ask("/api/owner/panel/accounts")).data;
      if (current !== generation) return;
      draw(found); drawSettings(found);
      if (!selectedPanel) for (const [name,id] of Object.entries(regions)) at(id).hidden=!["today","accounts","settings"].includes(name);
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

  return { show, hasFeedback:()=>disclosed.size>0, hide() {
    generation++;
    selectedPanel=null; disclosed.clear(); clearInterval(feedbackTimer); feedbackTimer=null;
    at("owner-feedback").replaceChildren(); at("owner-turns").replaceChildren(); at("owner-settings").replaceChildren();
    operationsGeneration++;
    at("owner-incidents").replaceChildren();
    at("owner-operations-status").textContent = "";
    at("owner-accounts").replaceChildren();
    at("owner-status").textContent = "";
    at("owner-panel").hidden = true;
  } };
}
