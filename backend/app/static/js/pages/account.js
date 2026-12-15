import { api, el, state, whoami, mine } from "../core.js";
import { block, head, note } from "../parts.js";

function connected(url, actions) {
  const msg = el("div");
  const disconnect = async () => {
    try { await api(url, { method: "DELETE" }); actions.refresh(); } catch (e) { msg.replaceChildren(note(true, e.message)); }
  };
  return block("Full history", null, el("p", {}, "Connected. LeetCoach learns from all your attempts, including the wrong ones."),
    el("button", { class: "btn line", style: "margin:16px 0", onclick: disconnect }, "Disconnect"), msg);
}

function connectForm(url, me, expired, user, actions) {
  const session = el("input", { type: "password", id: "cookieSession", autocomplete: "off", required: true, minlength: 20 });
  const csrf = el("input", { type: "password", id: "cookieCsrf", autocomplete: "off", required: true, minlength: 10 });
  const button = el("button", { class: "btn" }, "Connect");
  const msg = el("div");

  async function submit(e) {
    e.preventDefault();
    button.disabled = true; button.textContent = "Checking with LeetCode…"; msg.replaceChildren();
    try {
      const r = await api(url, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session: session.value, csrf_token: csrf.value }) });
      session.value = csrf.value = "";
      await actions.follow(r.job_id, user);
    } catch (err) { msg.replaceChildren(note(true, err.message)); }
    button.disabled = false; button.textContent = "Connect";
  }

  return block("Connect your full history", null,
    expired && note(true, "Your LeetCode login has expired. Connect again to keep syncing everything."),
    el("p", { style: "max-width:40em" }, me.hidden ? `LeetCode keeps your ${me.solved.toLocaleString()} solved problems private. To read them, LeetCoach needs two cookies from your browser.`
      : "LeetCode only shows your last 20 or so solves to the public. To read the rest, LeetCoach needs two cookies from your browser."),
    el("ol", { class: "steps" },
      el("li", {}, "Open leetcode.com in Chrome and log in."),
      el("li", {}, "Press F12, then open Application, Cookies, https://leetcode.com."),
      el("li", {}, "Copy the values of ", el("code", {}, "LEETCODE_SESSION"), " and ", el("code", {}, "csrftoken"), " into the boxes below.")),
    el("form", { class: "stack", onsubmit: submit }, el("label", {}, "LEETCODE_SESSION", session), el("label", {}, "csrftoken", csrf), button, msg),
    el("p", { class: "quiet small", style: "margin-top:14px;max-width:40em" },
      "These cookies work like a password. They are stored encrypted on this computer and sent only to LeetCode."));
}

/** `actions` comes from app.js: {follow, refresh, leave}. */
export default async function account(_, actions) {
  const user = state.user;
  const [status, summary] = await Promise.all([mine("/connect"), whoami()]);
  const url = `/users/${encodeURIComponent(user)}/connect`;
  const synced = summary.last_synced_at && new Date(summary.last_synced_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
  return el("div", {}, head(summary.username, synced && `Last synced ${synced}`),
    status.connected ? connected(url, actions) : connectForm(url, summary, status.expired, user, actions),
    block("Use another username", null, el("p", {}, "Your synced data stays saved."),
      el("button", { class: "btn line", style: "margin-top:16px", onclick: actions.leave }, "Change username")));
}
