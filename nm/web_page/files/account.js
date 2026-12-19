// Registration and the profile (S24; FR-53 and FR-70). What a person types stays in this page's memory, and is sent only to NM. Each
// notice is accepted on its own, by its revision; saving details never accepts one. A lost reply is retried under the same operation.

import { securityPanel } from "/static/security.js";

const at = (id) => document.getElementById(id);
const TRIES = 3;

function say(id, words) {
  at(id).textContent = words ?? "";
  at(id).hidden = !words;
}

// A refusal or what is still missing is said where the person can see it, even on a phone scrolled down to the button.
function tell(words) {
  say("account-told", words);
  if (words) at("account-told").scrollIntoView({ block: "center" });
}

function dated(text) {
  const moment = new Date(text);
  return Number.isNaN(moment.getTime()) ? "" : moment.toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" });
}

export function account({ ask, newRequest, Refused, reload, back, signOut, leaveForProvider }) {
  let standing = null, mode = null, pending = null, busy = false;
  const security = securityPanel({ ask, newRequest, Refused, reload, leaveForProvider });

  function chosenDeclaration() {
    return at("account-form").querySelector('input[name="declaration"]:checked')?.value ?? "";
  }

  function showCaution() {
    const declaration = chosenDeclaration();
    at("account-qualification-field").hidden = declaration !== "other";
    // Someone who has not declared enrolment is told, at registration, that NM is built for lawyers (FR-58).
    say("account-caution", declaration && declaration !== "advocate" ? standing.caution_text : "");
  }

  function noticeRows() {
    const list = at("account-notice-list");
    list.replaceChildren();
    for (const notice of standing.notices) {
      const row = document.createElement("div");
      row.className = "notice";
      const title = document.createElement("p");
      const link = document.createElement("a");
      link.href = `/legal/notices/${notice.name}/${notice.revision}`;
      link.target = "_blank";
      link.rel = "noopener";
      link.textContent = notice.title;
      title.append(link, ` · revision ${notice.revision}, published ${dated(notice.published)}`);
      row.append(title);
      if (notice.summary) {
        const changed = document.createElement("p");
        changed.className = "quiet";
        changed.textContent = `What changed: ${notice.summary}`;
        row.append(changed);
      }
      if (notice.previous.length) {
        const earlier = document.createElement("details");
        const heading = document.createElement("summary");
        heading.textContent = "Previous versions";
        earlier.append(heading);
        for (const version of notice.previous) {
          const paragraph = document.createElement("p");
          const previous = document.createElement("a");
          previous.href = `/legal/notices/${notice.name}/${version.revision}`;
          previous.target = "_blank";
          previous.rel = "noopener";
          previous.textContent = `Revision ${version.revision}, published ${dated(version.published)}`;
          paragraph.append(previous);
          earlier.append(paragraph);
        }
        row.append(earlier);
      }
      const label = document.createElement("label");
      const box = document.createElement("input");
      box.type = "checkbox";
      box.dataset.notice = notice.name;
      box.dataset.revision = String(notice.revision);
      box.checked = box.disabled = Boolean(notice.accepted);
      label.append(box, notice.accepted ? ` Accepted on ${dated(notice.accepted)}` : ` I accept the ${notice.title} (revision ${notice.revision})`);
      row.append(label);
      list.append(row);
    }
  }

  function render(next, how) {
    standing = next;
    mode = how;
    const registering = how === "register";
    const restricted = how === "restricted";
    at("account-title").textContent = registering ? "Register" : restricted ? "Your restricted profile" : "Your profile";
    at("account-suspended").hidden = !restricted;
    at("account-separate").hidden = !registering;
    at("account-contact").hidden = !standing.contact_unconfirmed;
    at("account-name").value = standing.name;
    for (const radio of at("account-form").querySelectorAll('input[name="declaration"]')) radio.checked = radio.value === standing.declaration;
    at("account-qualification").value = standing.qualification;
    at("account-save").hidden = at("account-accept").hidden = registering;
    at("account-accept").hidden = registering || restricted || !standing.needs.length;
    at("account-notices").hidden = restricted;
    at("account-register").hidden = !registering;
    at("account-back").hidden = registering || restricted;
    at("account-close").hidden = registering || !standing.closure_enabled;
    noticeRows();
    showCaution();
    at("account").hidden = false;
  }

  function ticked() {
    const accepted = {};
    for (const box of at("account-notice-list").querySelectorAll("input[type=checkbox]")) {
      if (box.checked && !box.disabled) accepted[box.dataset.notice] = Number(box.dataset.revision);
    }
    return accepted;
  }

  function details() {
    const declaration = chosenDeclaration();
    const fields = { name: at("account-name").value.trim(), declaration, expected: standing.revision };
    if (declaration === "other") fields.qualification = at("account-qualification").value.trim();
    return fields;
  }

  async function settle(action, fields) {
    if (busy) return;
    const same = pending && pending.action === action && JSON.stringify(pending.fields) === JSON.stringify(fields);
    if (pending && !same) return tell("An earlier save is unconfirmed. Retry the same details before changing them.");
    if (!same) pending = { action, fields, operation: newRequest() };
    busy = true;
    for (const id of ["account-register", "account-save", "account-accept"]) at(id).disabled = true;
    say("account-told");
    say("account-status", "Saving…");
    try {
      for (let tries = 0; tries < TRIES; tries++) {
        try {
          const done = await ask(`/api/registration/${action}`, { operation: pending.operation, fields: pending.fields });
          pending = null;
          return finished(done.standing);
        } catch (error) {
          if (error instanceof Refused) {
            if (error.status < 500) pending = null;
            tell(error.told);
            // A notice may have changed while it was being read: show the current one.
            if (error.status === 403 || error.status === 400) await reload(mode);
            return;
          }
          if (tries + 1 === TRIES) tell("NM could not confirm this. Your details are still here: try again.");
        }
      }
    } finally {
      busy = false;
      if (at("account-status").textContent === "Saving…") say("account-status");
      for (const id of ["account-register", "account-save", "account-accept"]) at(id).disabled = false;
    }
  }

  function finished(next) {
    if (mode === "register" && next.state === "active") return reload("workspace");
    render({ ...next, caution_text: standing.caution_text, contact_unconfirmed: standing.contact_unconfirmed, closure_enabled: standing.closure_enabled }, mode);
    if (next.state === "registering") {
      const missing = next.notices.filter((notice) => !notice.accepted).map((notice) => notice.title);
      if (!next.complete) tell("Give your name and say which statement describes you.");
      else if (missing.length) tell(`You have not accepted: ${missing.join(", ")}. NM can be used once each notice is accepted.`);
      else return reload("workspace");
    } else {
      say("account-status", "Saved.");
    }
  }

  at("account-form").addEventListener("change", showCaution);
  at("account-form").addEventListener("submit", (event) => { event.preventDefault(); if (mode !== "register") settle("edit", details()); });
  at("account-register").addEventListener("click", () => settle("register", { ...details(), accepted: ticked() }));
  at("account-accept").addEventListener("click", () => {
    const accepted = ticked();
    if (!Object.keys(accepted).length) return tell("Tick each notice you accept first.");
    settle("accept", { accepted });
  });
  at("account-back").addEventListener("click", () => { security.hide(); at("account").hidden = true; back(); });
  at("account-sign-out").addEventListener("click", () => { security.hide(); signOut(); });

  return {
    retire() {
      security.hide();
      at("account").hidden = true;
      at("account-form").reset();
      at("account-notice-list").replaceChildren();
      standing = mode = pending = null;
      say("account-told");
      say("account-status");
      say("account-caution");
    },
    show(next, how, extra, securityMessage = "") {
      render({ ...next, ...extra }, how);
      if (how === "profile" || how === "restricted") security.show().then(() => { if (securityMessage) security.tell(securityMessage); });
      else security.hide();
      at("account-title").focus();
    },
  };
}
