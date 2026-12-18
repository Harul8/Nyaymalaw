// Account fields stay in the current page and are sent only to NM.
const at = (id) => document.getElementById(id);

export function emailAccess(token, signedIn, joiningOpen = false) {
  const form = at("email-form"), email = at("email-address"), password = at("email-password");
  const repeat = at("email-password-again");
  const submit = at("email-submit"), status = at("email-status"), notice = at("sign-in-told");
  let action, busy = false;

  function say(element, words) {
    element.textContent = words;
    element.hidden = !words;
  }

  function show(step, focus = true) {
    action = step;
    const registering = step === "register";
    say(status, "");
    say(notice, "");
    password.value = repeat.value = "";
    at("sign-in").querySelector("h1").textContent = registering ? "Create an account" : "Sign in";
    password.required = true;
    at("email-repeat-field").hidden = repeat.disabled = !(repeat.required = registering);
    at("email-password-hint").hidden = !registering;
    password.autocomplete = registering ? "new-password" : "current-password";
    password.minLength = registering ? 6 : 0;
    at("email-password-label").textContent = registering ? "New password" : "Password";
    at("email-join").hidden = registering || !joiningOpen;
    at("email-back").hidden = !registering;
    submit.textContent = registering ? "Create account" : "Sign in";
    if (focus) email.focus();
  }

  async function send(step, fields) {
    if (busy) return;
    busy = submit.disabled = true;
    say(notice, "");
    try {
      const response = await fetch(`/api/email-access/${step}`, {
        method: "POST",
        headers: { "content-type": "application/json", "x-nm-page": token },
        body: JSON.stringify(fields),
      });
      const data = await response.json();
      if (!response.ok) return say(notice, data.told ?? "This step could not be completed.");
      if (data.signed_in) {
        password.value = repeat.value = "";
        return signedIn();
      }
      if (step === "register") show("sign-in");
      say(status, data.told ?? "");
    } catch {
      say(notice, "NM cannot be reached just now. Please try again.");
    } finally {
      busy = submit.disabled = false;
    }
  }

  form.onsubmit = (event) => {
    event.preventDefault();
    send(action, Object.fromEntries(new FormData(form)));
  };
  at("email-join").onclick = () => { if (!busy && joiningOpen) show("register"); };
  at("email-back").onclick = () => { if (!busy) show("sign-in"); };
  show("sign-in", false);
  at("email-access").hidden = false;
}
