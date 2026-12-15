// Start here: decides between the public site and the app, and which page to show.
// Address: /?u=<username>#/today
import { $, api, clearCache, el, mine, state, store } from "./core.js";
import { note, row, waiting } from "./parts.js";
import { drawTrack } from "./track.js";
import account from "./pages/account.js";
import { companies, company } from "./pages/companies.js";
import contests from "./pages/contests.js";
import { sheet, sheets } from "./pages/sheets.js";
import today from "./pages/today.js";
import topics from "./pages/topics.js";

// page name -> [the page, the page for one item in it]
const PAGES = { today: [today], topics: [topics], sheets: [sheets, sheet], companies: [companies, company], contests: [contests], account: [account] };
const say = (...kids) => $("status").replaceChildren(...kids);
let turn = 0; // goes up on every page change, so a slow old answer can't replace a newer page

function showSite() {
  turn++;
  state.user = null;
  $("app").hidden = true; $("site").hidden = false;
  document.title = "LeetCoach";
}

async function showPage() {
  const [, name, arg] = location.hash.split("/");
  const page = Object.hasOwn(PAGES, name ?? "") ? name : "today";
  const myTurn = ++turn;
  $("tip").hidden = true;
  for (const a of $("nav").children) {
    if (a.hash === `#/${page}`) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  document.title = `${page[0].toUpperCase()}${page.slice(1)} | LeetCoach`;
  const slow = setTimeout(() => $("page").replaceChildren(waiting(220, 60, 60, 60)), 120);
  try {
    const summary = await mine("/summary"); // first, because it tells us if this user was ever synced
    const [list, one] = PAGES[page];
    const node = await (arg && one ? one(arg, actions) : list(null, actions));
    if (myTurn !== turn) return;
    $("meName").textContent = summary.username;
    $("meSynced").textContent = summary.last_synced_at
      ? `Synced ${new Date(summary.last_synced_at).toLocaleDateString(undefined, { day: "numeric", month: "short" })}` : "";
    clearTimeout(slow);
    $("page").replaceChildren(node);
  } catch (e) {
    if (myTurn !== turn) return;
    clearTimeout(slow);
    if (e.status === 404 && /synced yet/.test(e.message)) { sync(true); return; }
    $("page").replaceChildren(note(true, e.message, el("button", { class: "text-btn", onclick: showPage }, "Try again")));
  } finally { clearTimeout(slow); }
}

/** Wait for a background job, showing how far it is. */
async function follow(jobId, user) {
  for (;;) {
    const job = await api(`/jobs/${encodeURIComponent(jobId)}`);
    if (state.user !== user) return;
    if (job.status === "finished") break;
    if (job.status === "failed") throw new Error((job.error || "The sync failed.").replace(/^[\w.]*Error: /, ""));
    say(note(false, job.progress?.pages ? `Reading your history, page ${job.progress.pages}…` : "Reading your LeetCode history…"));
    await new Promise((r) => setTimeout(r, 1200));
  }
  say();
  clearCache();
  await showPage();
}

async function sync(firstTime = false) {
  const user = state.user, button = $("syncBtn");
  button.disabled = true; button.textContent = "Syncing…";
  if (firstTime) $("page").replaceChildren(waiting(220, 60, 60, 60));
  say(note(false, "Reading your LeetCode history…"));
  try {
    const { job_id } = await api(`/sync/users/${encodeURIComponent(user)}`, { method: "POST" });
    await follow(job_id, user);
  } catch (e) {
    if (state.user === user) {
      if (firstTime) $("page").replaceChildren();
      say(note(true, e.message, ...(firstTime ? [el("button", { class: "text-btn", onclick: actions.leave }, "Use another username")] : [])));
    }
  } finally { button.disabled = false; button.textContent = "Sync now"; }
}

function enter(user) {
  state.user = user;
  store.set("lc-user", user);
  clearCache(); say();
  $("meName").textContent = user; $("meSynced").textContent = "";
  $("site").hidden = true; $("app").hidden = false;
  history.replaceState(null, "", `/?u=${encodeURIComponent(user)}${location.hash.startsWith("#/") ? location.hash : "#/today"}`);
  scrollTo(0, 0);
  showPage();
}

const actions = {
  follow,
  refresh() { clearCache(); showPage(); },
  leave() {
    store.set("lc-user", null);
    say();
    history.replaceState(null, "", "/");
    showSite();
    scrollTo(0, 0);
    $("startUser").focus();
  },
};

// ---------- Public site ----------
const COMPANIES = ["Amazon", "Google", "Microsoft", "Adobe", "Goldman Sachs", "Uber", "Atlassian", "Flipkart", "Oracle", "Bloomberg", "PayPal", "Walmart"];

function fillSite() {
  drawTrack($("track"));
  const p = (title, difficulty) => ({ title, difficulty, url: `https://leetcode.com/problems/${title.toLowerCase().replaceAll(" ", "-")}/` });
  $("sampleRows").append(
    row(p("Binary Search", "Easy"), "Your weakest topic. Begin with the basic pattern."),
    row(p("Koko Eating Bananas", "Medium"), "The same idea, one step harder."),
    row(p("Number of Islands", "Medium"), "You tried it and stopped. Finish it today."),
    row(p("Valid Parentheses", "Easy"), "Revision: you solved this three days ago."));
  $("sampleNames").append(...COMPANIES.map((n) => el("li", {}, n)));
  $("startForm").addEventListener("submit", (e) => {
    e.preventDefault();
    // People often paste their profile link, so accept that too.
    const name = $("startUser").value.trim().replace(/^.*leetcode\.com\/(u\/)?/i, "").replace(/^@/, "").replace(/[/?#].*$/, "");
    if (name) enter(name);
  });
  $("backToStart").addEventListener("click", (e) => {
    e.preventDefault();
    scrollTo({ top: 0 });
    $("startUser").focus({ preventScroll: true });
  });
}

addEventListener("hashchange", () => {
  if (!state.user || !location.hash.startsWith("#/")) return;
  scrollTo({ top: 0, behavior: "instant" });
  showPage();
});
$("syncBtn").addEventListener("click", () => sync());
document.querySelector(".skip").addEventListener("click", (e) => {
  if (state.user) { e.preventDefault(); $("main").focus(); }
});

fillSite();
const saved = new URLSearchParams(location.search).get("u") || store.get("lc-user");
if (saved) enter(saved); else showSite();
