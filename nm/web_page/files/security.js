// H56 profile actions. Sensitive fields stay in a live form and are cleared after an operation.
const title = { google: "Google", microsoft: "Microsoft", password: "Email and password" };

export function securityPanel({ ask, newRequest, reload, Refused, leaveForProvider }) {
  const box = document.createElement("section");
  box.id = "account-security";
  box.hidden = true;
  const heading = document.createElement("h2");
  heading.textContent = "Sign-in and devices";
  const body = document.createElement("div");
  const form = document.createElement("form");
  const status = document.createElement("p");
  status.setAttribute("role", "status");
  status.tabIndex = -1;
  box.append(heading, body, form, status);
  document.getElementById("account-notices").before(box);
  let view, operation, busy = false, generation = 0;

  function paragraph(words, parent = body) {
    const node = document.createElement("p");
    node.textContent = words;
    parent.append(node);
  }

  function button(words, action, parent = body) {
    const node = document.createElement("button");
    node.type = "button";
    node.className = "text-button";
    node.textContent = words;
    node.addEventListener("click", action);
    parent.append(node);
    return node;
  }

  function field(label, name, type, value = "") {
    const wrap = document.createElement("label");
    const input = document.createElement("input");
    input.type = type;
    input.name = name;
    input.value = value;
    input.required = true;
    if (type === "password") input.autocomplete = name === "password" ? "current-password" : "new-password";
    wrap.append(label, input);
    form.append(wrap);
    return input;
  }

  function selectProof() {
    const wrap = document.createElement("label");
    const select = document.createElement("select");
    select.name = "proof_provider";
    for (const provider of new Set(view.restricted ? view.proof_methods : view.methods.map((method) => method.provider))) {
      if (!view.providers.includes(provider)) continue;
      const option = document.createElement("option");
      option.value = provider;
      option.textContent = title[provider];
      select.append(option);
    }
    wrap.append("Confirm using your linked sign-in method", select);
    form.append(wrap);
  }

  function clear() {
    form.replaceChildren();
    operation = null;
    status.textContent = "";
  }

  function announce(words) {
    status.textContent = words;
    status.scrollIntoView({ block: "center" });
    status.focus();
  }

  function edit(action, fixed = {}, description = "") {
    clear();
    paragraph(description, form);
    if (action === "contact") field("New contact email", "email", "email", view.email);
    if (action === "password" || action === "add_password") {
      field("New password", "new_password", "password").maxLength = 256;
      field("Repeat new password", "password_again", "password").maxLength = 256;
      paragraph("Choose 6 to 12 characters. Keep a sign-in method you can use.", form);
    }
    if (action !== "revoke") {
      if (view.restricted ? view.proof_methods.includes("password") : view.methods.some((method) => method.provider === "password"))
        field("Current password", "password", "password");
      else selectProof();
    }
    const confirm = document.createElement("button");
    confirm.type = "submit";
    confirm.className = "button";
    confirm.textContent = action === "revoke" ? "Revoke this session" : "Confirm change";
    form.append(confirm);
    button("Cancel", clear, form);
    form.querySelector("input, select, button")?.focus();
    form.onsubmit = async (event) => {
      event.preventDefault();
      if (busy) return;
      const values = Object.fromEntries(new FormData(form));
      const password = values.password;
      const proof_provider = values.proof_provider;
      delete values.password;
      delete values.proof_provider;
      const fields = { ...fixed, ...values };
      const comparable = JSON.stringify({ action, fields, expected: view.revision });
      if (!operation || operation.comparable !== comparable) operation = { comparable, id: newRequest() };
      busy = true;
      confirm.disabled = true;
      const current = generation;
      try {
        const result = await ask("/api/account-security", { operation: operation.id, expected: view.revision, action, fields,
          ...(password !== undefined ? { password } : {}), ...(proof_provider !== undefined ? { proof_provider } : {}) });
        if (current !== generation) return;
        clear();
        if (result.page) return leaveForProvider(result.page);
        status.textContent = "Change saved.";
        await reload("profile");
      } catch (error) {
        if (current !== generation) return;
        announce(error instanceof Refused
          ? (action === "remove" && error.status === 404 ? "Keep at least one usable sign-in method." : error.told)
          : "NM could not confirm the change. Try again with the same details.");
        if (error instanceof Refused) operation = null;
      } finally {
        busy = false;
        confirm.disabled = false;
      }
    };
  }

  function draw(found) {
    view = found;
    heading.textContent = view.restricted ? "Contact details" : "Sign-in and devices";
    body.replaceChildren();
    paragraph(`Contact email: ${view.email} (${view.confirmed ? "confirmed by its provider" : "unconfirmed"})`);
    button("Change contact email", () => edit("contact", {}, "If you use a password, this also changes its sign-in address."));
    if (view.restricted) return;
    for (const method of view.methods) {
      const row = document.createElement("p");
      row.append(title[method.provider] + " ");
      button(`Remove ${title[method.provider]}`, () => edit("remove", { method: method.method }, "Keep a usable way to sign in."), row);
      body.append(row);
    }
    if (view.password_available) {
      const exists = view.methods.some((method) => method.provider === "password");
      button(exists ? "Change password" : "Add email and password", () => edit(exists ? "password" : "add_password"));
    }
    for (const provider of view.providers) {
      if (!view.methods.some((method) => method.provider === provider)) {
        button(`Link ${title[provider]}`, () => edit("link", { provider }, "Confirm your current identity and the other sign-in method. An existing account cannot be joined."));
      }
    }
    const devices = document.createElement("h3");
    devices.textContent = "Signed-in sessions";
    body.append(devices);
    for (const [index, device] of view.devices.entries()) {
      const row = document.createElement("p");
      row.append(`${device.current ? "This session" : `Other session ${index + 1}`} · ${title[device.provider]} · last used ${new Date(device.last_used).toLocaleString("en-IN")} `);
      button(device.current ? "Sign out this session" : `Revoke other session ${index + 1}`,
        () => edit("revoke", { device: device.device }, "End the selected session. Your matters remain saved."), row);
      body.append(row);
    }
  }

  return {
    async show() {
      box.hidden = false;
      const current = ++generation;
      try {
        const found = await ask("/api/account-security");
        if (current === generation) draw(found);
      }
      catch (error) { if (current === generation) status.textContent = error.told ?? "Could not read your sign-in methods. Try again."; }
    },
    hide() {
      generation++;
      box.hidden = true;
      body.replaceChildren();
      clear();
      view = null;
    },
    tell(words) { announce(words); },
  };
}
