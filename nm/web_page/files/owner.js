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

  // DR-044: the retired Admin area's password check. A change refused for want of it asks for the password here, once, for ten minutes.
  function recheck(error) {
    if (!error?.recheck) return false;
    const area = at("owner-recheck");
    area.replaceChildren();
    const form = document.createElement("form");
    paragraph(form, "Enter your password again to make changes. It holds for ten minutes.");
    const field = control(form, "Password", "password", "password");
    field.autocomplete = "current-password";
    const confirm = document.createElement("button");
    confirm.type = "submit";
    confirm.className = "button";
    confirm.textContent = "Confirm password";
    form.append(confirm);
    const said = document.createElement("p");
    said.setAttribute("role", "status");
    form.append(said);
    form.onsubmit = async (event) => {
      event.preventDefault();
      confirm.disabled = true;
      try {
        await ask("/api/owner/recheck", { password: field.value });
        area.replaceChildren();
        at("owner-status").textContent = "Password confirmed for ten minutes. Confirm your change again.";
      } catch (failure) {
        said.textContent = failure.told ?? "The password could not be checked. Try again.";
      } finally {
        field.value = "";
        confirm.disabled = false;
      }
    };
    area.append(form);
    field.focus();
    return true;
  }

  function dollarsLine(d) {
    const money = (micro) => "$" + (micro / 1000000).toFixed(2);
    return `Dollar allowance: ${money(d.granted)} granted \u00b7 ${money(d.spent)} spent \u00b7 ${d.left}% remaining`;
  }

  function giveDollars(form, account) {
    form.replaceChildren();
    const amount = control(form, "Dollars to grant", "dollars", "number");
    amount.min = 0.01; amount.step = 0.01; amount.max = 1000;
    control(form, "Reason for change", "reason", "textarea");
    const confirm = document.createElement("button");
    confirm.type = "submit";
    confirm.className = "button";
    confirm.textContent = "Confirm grant";
    form.append(confirm);
    button(form, "Cancel", () => form.replaceChildren());
    amount.focus();
    form.onsubmit = async (event) => {
      event.preventDefault();
      if (busy) return;
      const given = Object.fromEntries(new FormData(form));
      const current = generation;
      busy = true;
      confirm.disabled = true;
      try {
        await ask("/api/owner/dollars", { target: account.reference, dollars: String(given.dollars), reason: given.reason });
        if (current !== generation) return;
        await show("Dollars granted.");
      } catch (error) {
        if (current !== generation) return;
        if (!recheck(error)) at("owner-status").textContent = error.told ?? "Could not confirm the grant. Check the balance before trying again.";
        at("owner-status").scrollIntoView({ block: "center" });
      } finally {
        busy = false;
        confirm.disabled = false;
      }
    };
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
        if (!recheck(error)) at("owner-status").textContent = error.told ?? "Could not confirm the change. Retry the same operation.";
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

  // The accounts as one table, after the retired Admin area's Users page (DR-044): find by email, sort by any column, the dollars left
  // as a bar, and each account's controls opened under its own row.
  let accountsFound = null, accountFilter = "", accountSort = { key: "joined", dir: 1 }, openAccount = null;
  const element = (name, attributes = {}, ...children) => {
    const node = document.createElement(name);
    for (const [key, value] of Object.entries(attributes)) {
      if (value === null || value === undefined) continue;
      if (key === "text") node.textContent = value; else if (key === "class") node.className = value; else node.setAttribute(key, value);
    }
    node.append(...children.flat().filter((child) => child !== null && child !== undefined));
    return node;
  };
  const shortDate = (written, withTime) => {
    if (!written) return "\u2014";
    const when = new Date(written);
    if (Number.isNaN(when.getTime())) return written;
    return when.toLocaleString("en-IN", withTime ? { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }
      : { day: "numeric", month: "short", year: "numeric" });
  };
  const money = (micro) => "$" + (micro / 1000000).toFixed(2);
  const ACCOUNT_COLUMNS = [
    ["email", "Account", (a) => a.email.toLowerCase()],
    ["status", "Status", (a) => (a.balance.suspended ? 1 : 0)],
    ["left", "Dollars left", (a) => (a.dollars ? a.dollars.left : -1)],
    ["spent", "Spent", (a) => (a.dollars ? a.dollars.spent : a.actual.known)],
    ["units", "Units available", (a) => a.balance.available],
    ["joined", "Joined", (a) => a.joined || ""],
    ["signin", "Last sign-in", (a) => a.last_signed_in || ""],
    ["devices", "Devices", (a) => a.devices ?? 0],
  ];
  const NUMERIC = new Set(["spent", "units", "devices"]);

  function meter(account) {
    if (!account.dollars) return element("span", { class: "quiet", text: "Live route off" });
    const d = account.dollars, left = Math.max(0, Math.min(100, d.left)), low = d.granted > 0 && left <= 10;
    const fill = element("span", { class: "owner-meter-fill" + (low ? " owner-low" : "") });
    fill.style.width = `${left}%`;  // set directly, never as a style attribute, which the page's policy refuses
    return element("div", { class: "owner-meter", title: `${money(d.granted)} granted, ${money(d.spent)} spent` },
      element("span", { class: "owner-meter-bar", "aria-hidden": "true" }, fill),
      element("span", { class: "owner-meter-text", text: d.granted > 0 ? `${d.left}% of ${money(d.granted)}` : "None granted" }));
  }

  function accountDetail(account, found) {
    const section = element("section", { class: "owner-account owner-detail" });
    section.append(element("h2", { text: account.email }));
    const balance = account.balance;
    if (account.dollars) paragraph(section, dollarsLine(account.dollars));
    paragraph(section, `Settled ${balance.settled} \u00b7 Held ${balance.held} \u00b7 Available ${balance.available} units`);
    paragraph(section, balance.suspended ? "Suspended" : "Active");
    if (account.begins) paragraph(section, `Monthly plan ${account.plan} \u00b7 ${account.begins} to ${account.ends}`);
    const total = account.actual.known;
    const qualification = found.actual_reconciled ? "Recorded confirmed expense" : "Last recorded confirmed expense (reconciliation incomplete)";
    paragraph(section, `${qualification} USD ${Math.floor(total / 1000000)}.${String(total % 1000000).padStart(6, "0")} \u00b7 pending ${account.actual.pending} \u00b7 disputed ${account.actual.disputed}`);
    const form = document.createElement("form");
    if (account.dollars) button(section, "Give dollars", () => giveDollars(form, account));
    button(section, "Give allowance", () => edit(form, account, "grant"));
    button(section, "Set individual plan", () => edit(form, account, "plan"));
    button(section, balance.suspended ? "Lift suspension" : "Suspend account",
      () => edit(form, account, balance.suspended ? "lift" : "suspend"));
    for (const [index, credit] of account.credits.entries()) {
      button(section, `Credit earning ${index + 1} (${credit.earned} units)`, () => edit(form, account, "credit", credit));
    }
    section.append(form);
    return section;
  }

  function drawAccounts() {
    const found = accountsFound, area = at("owner-accounts");
    if (!found) return;
    const needle = accountFilter.trim().toLowerCase();
    const column = ACCOUNT_COLUMNS.find((one) => one[0] === accountSort.key) ?? ACCOUNT_COLUMNS[0];
    const rows = found.accounts.filter((a) => !needle || a.email.toLowerCase().includes(needle))
      .sort((x, y) => (column[2](x) > column[2](y) ? 1 : column[2](x) < column[2](y) ? -1 : 0) * accountSort.dir);
    const suspended = found.accounts.filter((a) => a.balance.suspended).length;
    const summary = element("p", { class: "quiet", text: `${found.accounts.length} ${found.accounts.length === 1 ? "account" : "accounts"}`
      + (suspended ? `, ${suspended} suspended` : "") + ". The console shows account facts and allowance only, never matters." });
    const search = element("input", { type: "search", placeholder: "Find by email", "aria-label": "Find an account" });
    search.value = accountFilter;
    search.addEventListener("input", () => {
      accountFilter = search.value;
      const at_ = search.selectionStart;
      drawAccounts();
      const again = area.querySelector("input[type=search]");
      again.focus();
      again.setSelectionRange(at_, at_);
    });
    const heads = ACCOUNT_COLUMNS.map(([key, words]) => {
      const sort = element("button", { type: "button", class: "owner-sort", text: words });
      sort.addEventListener("click", () => {
        accountSort = { key, dir: accountSort.key === key ? -accountSort.dir : 1 };
        drawAccounts();
      });
      return element("th", { scope: "col", class: NUMERIC.has(key) ? "owner-num" : null,
        "aria-sort": accountSort.key === key ? (accountSort.dir === 1 ? "ascending" : "descending") : null }, sort);
    });
    heads.push(element("th", { scope: "col" }, element("span", { class: "visually-hidden", text: "Actions" })));
    const body = element("tbody");
    for (const account of rows) {
      const open = openAccount === account.reference;
      const manage = element("button", { type: "button", class: "text-button", "aria-expanded": String(open),
        "aria-label": `${open ? "Close" : "Manage"} ${account.email}`, text: open ? "Close" : "Manage" });
      manage.addEventListener("click", () => { openAccount = open ? null : account.reference; drawAccounts(); });
      const status = element("span", { class: "owner-chip " + (account.balance.suspended ? "owner-bad" : "owner-ok"),
        text: account.balance.suspended ? "Suspended" : "Active" });
      const spent = account.dollars ? account.dollars.spent : account.actual.known;
      body.append(element("tr", open ? { class: "owner-open" } : {},
        element("th", { scope: "row", class: "owner-who", text: account.email }),
        element("td", {}, status),
        element("td", {}, meter(account)),
        element("td", { class: "owner-num", text: money(spent) }),
        element("td", { class: "owner-num", text: String(account.balance.available) }),
        element("td", { class: "owner-nowrap", text: shortDate(account.joined, false) }),
        element("td", { class: "owner-nowrap", text: shortDate(account.last_signed_in, true) }),
        element("td", { class: "owner-num", text: String(account.devices ?? 0) }),
        element("td", {}, manage)));
      if (open) body.append(element("tr", { class: "owner-detail-row" },
        element("td", { colspan: String(ACCOUNT_COLUMNS.length + 1) }, accountDetail(account, found))));
    }
    const table = rows.length
      ? element("div", { class: "owner-scroll" }, element("table", { class: "owner-table" },
        element("caption", { class: "visually-hidden", text: "Accounts" }), element("thead", {}, element("tr", {}, heads)), body))
      : element("p", { class: "quiet", text: "No account matches." });
    area.replaceChildren(summary, element("div", { class: "owner-filter" }, search), table);
  }

  function draw(found) {
    accountsFound = found;
    if (openAccount && !found.accounts.some((a) => a.reference === openAccount)) openAccount = null;
    drawAccounts();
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
        if (!recheck(error)) at("owner-status").textContent = error.told ?? "Could not confirm the setting. Retry the same operation.";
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

  // CR-19: how often each of NM's own checks objected, in all matters together, and what became of it. What is known stands apart from what is only
  // taken to be so.
  const OWN_CHECKS = {
    "label": "A source that NM names and was not given",
    "quotation": "Words in quotation marks that are not where NM says they are",
    "line": "The line that a point rests on, not in the source that NM names for it",
    "translation": "NM's own translation, used without saying so",
    "secret": "A request for a password or card details",
    "issue": "An issue on the board that names no source",
    "last day": "What a last day rests on",
    "count": "NM's own count of a last day",
    "provision": "A provision that no message or paper names, shown before any reading",
    "date": "A date that no message or paper gives, shown before any reading",
    "rehearsal": "What was said in a rehearsal, taken for a fact",
  };
  const BECAME = [["changed", "Taken to be right", "NM then changed the point"], ["found", "Known to be wrong", "the reading found its place"],
    ["stayed", "Not known", "the point stayed as it was"], ["held back", "Not known", "not shown until it was changed"]];

  function drawChecks(found) {
    const area = at("owner-checks"), rows = new Map();
    for (const one of found.figures) {
      const row = one.check + (one.certain ? "" : ", in doubt");
      if (!rows.has(row)) rows.set(row, { check: one.check, certain: one.certain, times: {} });
      rows.get(row).times[one.outcome] = one.times;
    }
    area.replaceChildren(element("h2", { id: "owner-checks-title", text: "NM's own checks" }));
    paragraph(area, found.since ? `How often each check objected since ${shortDate(found.since, false)}, in all matters together. One point counts once in one piece of work.`
      : "No check has objected yet.");
    if (rows.size) {
      const count = (words) => element("td", { class: "owner-num", text: words });
      const body = [...rows.values()].map((row) => element("tr", {},
        element("th", { scope: "row", class: "owner-who", text: OWN_CHECKS[row.check] }), element("td", { text: row.certain ? "Certain" : "In doubt" }),
        count(String(Object.values(row.times).reduce((sum, one) => sum + one, 0))), BECAME.map(([outcome]) => count(String(row.times[outcome] ?? 0)))));
      area.append(element("div", { class: "owner-scroll" }, element("table", { class: "owner-table" },
        element("caption", { class: "visually-hidden", text: "NM's own checks" }),
        element("thead", {}, element("tr", {}, ["Check", "Code was", "Objected"].map((words) => element("th", { scope: "col", text: words })),
          BECAME.map(([, words, why]) => element("th", { scope: "col", class: "owner-num" }, words, element("br"), why)))),
        element("tbody", {}, body))));
    }
    const never = Object.keys(OWN_CHECKS).filter((check) => !found.figures.some((one) => one.check === check));
    if (rows.size && never.length) paragraph(area, `Never objected so far: ${never.map((check) => OWN_CHECKS[check]).join("; ")}.`);
    paragraph(area, "Known: where the independent reading found the place that the check had missed, the check was wrong. Taken to be so: where NM changed "
      + "the point afterwards, the check counts as right, though NM can also change what was right. Of the rest nobody knows which of the two was right.");
  }

  const regions={today:"owner-operations",turns:"owner-turns",accounts:"owner-accounts",settings:"owner-settings",feedback:"owner-feedback",checks:"owner-checks"};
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
      else if (panel==="checks") drawChecks(found);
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
    at("owner-feedback").replaceChildren(); at("owner-turns").replaceChildren(); at("owner-settings").replaceChildren(); at("owner-checks").replaceChildren();
    operationsGeneration++;
    at("owner-incidents").replaceChildren();
    at("owner-operations-status").textContent = "";
    at("owner-accounts").replaceChildren();
    at("owner-status").textContent = "";
    at("owner-panel").hidden = true;
  } };
}
