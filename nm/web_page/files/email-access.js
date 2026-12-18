// Account fields stay in the current page and are sent only to NM.
const at = (id) => document.getElementById(id);
const steps = {
  "sign-in": "Sign in",
  register: "Create account",
  join: "Send registration code",
  reset: "Send password reset code",
  "confirm-join": "Create account",
  "confirm-reset": "Set new password",
  "confirm-device": "Confirm this device",
};

export function emailAccess(token, signedIn, emailCodes, joiningOpen = false) {
  const form = at("email-form"), email = at("email-address"), code = at("email-code"), password = at("email-password");
  const repeat = at("email-password-again");
  const submit = at("email-submit"), status = at("email-status"), notice = at("sign-in-told");
  let action, busy = false;

  function say(element, words) {
    element.textContent = words;
    element.hidden = !words;
  }

  function show(step, focus = true) {
    action = step;
    const confirming = step.startsWith("confirm-"), signingIn = step === "sign-in";
    const registering = step === "register";
    const newPassword = registering || step === "confirm-join" || step === "confirm-reset";
    say(status, "");
    say(notice, "");
    password.value = repeat.value = code.value = "";
    at("sign-in").querySelector("h1").textContent = signingIn ? "Sign in" :
      registering || step.endsWith("join") ? "Create an account" : step.endsWith("reset") ? "Reset your password" : "Confirm this device";
    email.readOnly = confirming;
    at("email-code-field").hidden = code.disabled = !(code.required = confirming);
    at("email-password-field").hidden = password.disabled = !(password.required = signingIn || newPassword);
    at("email-repeat-field").hidden = repeat.disabled = !(repeat.required = registering);
    at("email-password-hint").hidden = !newPassword;
    password.autocomplete = newPassword ? "new-password" : "current-password";
    password.minLength = newPassword ? 6 : 0;
    at("email-password-label").textContent = newPassword ? "New password" : "Password";
    at("email-join").hidden = !signingIn || !joiningOpen;
    at("email-reset").hidden = !signingIn || !emailCodes;
    at("email-back").hidden = signingIn;
    at("email-resend").hidden = !confirming || step === "confirm-device";
    submit.textContent = steps[step];
    if (focus) (confirming ? code : email).focus();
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
        password.value = code.value = "";
        return signedIn(data.password_changed);
      }
      if (data.next === "device") show("confirm-device");
      else if (step === "join" || step === "reset") show(`confirm-${step}`);
      else if (step === "confirm-reset" || step === "register") show("sign-in");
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
  at("email-join").onclick = () => { if (!busy && joiningOpen) show(emailCodes ? "join" : "register"); };
  at("email-reset").onclick = () => { if (!busy) show("reset"); };
  at("email-back").onclick = () => { if (!busy) show("sign-in"); };
  at("email-resend").onclick = () => send(action.replace("confirm-", ""), { email: email.value });
  show("sign-in", false);
  at("email-access").hidden = false;
}
