// The public pages ask one thing only: whether someone is signed in here. If so, the ways in say so (part-01-web-page.md, section 3.1).
// If NM does not answer, they stay as they were, and still lead to the right place.
const answer = await fetch("/api/me").catch(() => null);
const me = answer && answer.ok ? await answer.json().catch(() => ({})) : {};
if (me.signed_in) for (const way of document.querySelectorAll("[data-signed-in]")) way.textContent = way.dataset.signedIn;
