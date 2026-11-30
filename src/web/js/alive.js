// The app has no window of its own: it closes a minute after its last page in the browser is closed (OpenPages in
// server.py). A page shows that it is open by keeping a request to the editor open, /api/alive. One page per browser
// is enough, so the pages take turns with a Web Lock: when the page holding it is closed, the next one takes it.
import { CLOSES_WITH_BROWSER, TOKEN } from "./state.js";
import { h } from "./util.js";

const sleep = ms => new Promise(r => setTimeout(r, ms));
let bar;

// a bar across the top of the page, or none (null)
function notice(text) {
  if (!text) { bar?.remove(); bar = null; return; }
  bar ??= document.body.appendChild(h("div", { id: "closed-bar", role: "alert" }));
  bar.textContent = text;
}

async function stayOpen() {
  for (let failures = 0; ; await sleep(2000)) {
    try {
      const r = await fetch("/api/alive", { headers: { "X-Token": TOKEN }, cache: "no-store" });
      // another editor answers (it was opened again meanwhile): its pages are the ones to use
      if (r.status === 403) return notice("This page is out of date: reload it (F5).");
      if (!r.ok) throw new Error(`Error ${r.status}`);
      notice(null);
      failures = 0;
      const reader = r.body.getReader();
      while (!(await reader.read()).done) { /* a dot every few seconds, until the editor ends */ }
    } catch { /* the editor did not answer */ }
    if (++failures >= 3) notice("CV Editor has closed. Open it again to go on.");
  }
}

if (CLOSES_WITH_BROWSER) {
  if (navigator.locks) navigator.locks.request("cv-editor-alive", stayOpen);
  else stayOpen();
}
