// The public pages ask one thing only: whether someone is signed in here. If so, the ways in say so (part-01-web-page.md, section 3.1).
// If NM does not answer, they stay as they were, and still lead to the right place.
const answer = await fetch("/api/me").catch(() => null);
const me = answer && answer.ok ? await answer.json().catch(() => ({})) : {};
if (me.signed_in) for (const way of document.querySelectorAll("[data-signed-in]")) way.textContent = way.dataset.signedIn;
if (me.email_enabled || me.email_sign_in) {
  const notice = document.querySelector(".being-built p");
  if (notice) {
    const heading = document.createElement("strong");
    heading.textContent = "NM is still being built.";
    notice.replaceChildren(heading, " You can sign in with an email address and password. Please do not write about a real matter yet.");
  }
  const methods = document.getElementById("home-sign-in-methods");
  if (methods) methods.textContent = "Create an account or sign in with your email address and password.";
}
