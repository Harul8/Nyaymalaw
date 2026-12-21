// The original is kept only in the active private document while editing.
const at = (id) => document.getElementById(id);

export function folderPanel({ask, newRequest, epoch}) {
  let generation = 0, selected = null, pending = null, busy = false;
  const panel = at("personal-folder");
  const active = (token, authority) => panel.open && token === generation && authority === epoch();
  const tell = (words = "", normal = false) => {
    at("folder-told").textContent = words;
    at("folder-told").hidden = !words;
    at("folder-told").classList.toggle("waiting", normal);
    if (words) at("folder-told").scrollIntoView({block: "center"});
  };
  const reset = () => {
    selected = pending = null;
    at("folder-form").reset();
    at("folder-new").hidden = true;
    at("folder-original").textContent = "";
    at("folder-original").hidden = true;
  };
  const clear = () => {
    generation++;
    busy = false;
    panel.open = false;
    at("folder-items").replaceChildren();
    at("folder-save").disabled = false;
    reset();
    tell();
  };
  function button(text, action) {
    const node = document.createElement("button");
    node.type = "button";
    node.textContent = text;
    node.onclick = action;
    return node;
  }
  function command(fields) {
    const digest = JSON.stringify(fields);
    if (!pending || pending.digest !== digest) pending = {digest, request: newRequest()};
    return {...fields, request: pending.request};
  }
  async function originalInput() {
    const file = at("folder-file").files[0];
    if (!file) {
      if (!at("folder-source").value.trim()) throw new Error("Paste template text or select a cleared PDF or simple Word document.");
      return {source: at("folder-source").value};
    }
    if (file.size > 65536 || file.size < 1) throw new Error("Use an approved template up to 64 KiB.");
    const bytes = new Uint8Array(await file.arrayBuffer());
    const digest = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)), one => one.toString(16).padStart(2, "0")).join("");
    return {file: {name: file.name, digest, data: btoa(Array.from(bytes, one => String.fromCharCode(one)).join(""))}};
  }
  async function load() {
    const token = generation, authority = epoch();
    try {
      const found = await ask("/api/folder");
      if (!active(token, authority)) return;
      const host = at("folder-items");
      host.replaceChildren();
      for (const item of found.items) {
        const row = document.createElement("article");
        const title = document.createElement("strong");
        title.textContent = item.name;
        const identity = document.createElement("p");
        identity.textContent = `Version ${item.revision} · ${item.purpose} · ${item.item}`;
        identity.className = "quiet";
        const style = document.createElement("p");
        style.textContent = Object.entries(item.style).map(([name, value]) =>
          `${name}: ${Array.isArray(value) ? value.join(", ") : value}`).join(" · ");
        const edit = button("Edit " + item.name, async () => {
          if (busy) return;
          const opened = ++generation, current = epoch();
          try {
            const original = await ask(`/api/folder/${item.item}?expected=${item.revision}`);
            if (!active(opened, current)) return;
            selected = original;
            pending = null;
            at("folder-name").value = original.name;
            at("folder-source").value = original.source;
            at("folder-purpose").value = original.purpose;
            at("folder-file").value = "";
            at("folder-original").textContent = original.file_name ? `Retained template: ${original.file_name}. Edit the text as a new text version or select a replacement cleared template.` : "";
            at("folder-original").hidden = !original.file_name;
            at("folder-new").hidden = false;
            at("folder-name").focus();
          } catch (error) { if (active(opened, current)) tell(error.message); }
        });
        const remove = button("Remove " + item.name, () => {
          if (busy) return;
          remove.hidden = true;
          row.append(button("Confirm removal", async () => {
            if (busy) return;
            busy = true;
            const token = generation, authority = epoch();
            try {
              await ask("/api/folder/remove", command({item: item.item, expected: item.revision}));
              if (!active(token, authority)) return;
              reset();
              await load();
              if (active(token, authority)) tell("Removed. Pending use of this version has been revoked.", true);
            } catch (error) { if (active(token, authority)) tell(error.message); }
            finally { if (token === generation) busy = false; }
          }), button("Cancel removal", () => load()));
        });
        row.append(title, identity, style, edit, remove);
        host.append(row);
      }
    } catch (error) { if (active(token, authority)) tell(error.message); }
  }
  panel.addEventListener("toggle", () => {
    if (panel.open) load();
    else {
      panel.hidden = true;  // the folder is opened from Settings and leaves the page when it is closed (21 December 2026)
      generation++;
      at("folder-items").replaceChildren();
      reset();
      busy = false;
      at("folder-save").disabled = false;
    }
  });
  at("folder-new").onclick = reset;
  at("folder-form").onsubmit = async (event) => {
    event.preventDefault();
    if (busy) return;
    busy = true;
    const token = generation, authority = epoch();
    at("folder-save").disabled = true;
    tell("Assessing presentation guidance…", true);
    try {
      const original = await originalInput();
      if (!active(token, authority)) return;
      await ask("/api/folder/save", command({item: selected?.item ?? null, expected: selected?.revision ?? 0,
        name: at("folder-name").value, purpose: at("folder-purpose").value, ...original}));
      if (!active(token, authority)) return;
      reset();
      await load();
      if (active(token, authority)) tell("Saved. Only the approved presentation fields are used in matters.", true);
    } catch (error) { if (active(token, authority)) tell(error.message); }
    finally {
      if (token === generation) {
        busy = false;
        at("folder-save").disabled = false;
      }
    }
  };
  return {clear};
}
