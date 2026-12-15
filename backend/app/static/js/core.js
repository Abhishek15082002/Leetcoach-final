// Small helpers shared by every page.
// Anything that comes from the API goes in with text nodes / attributes, never innerHTML.

export const $ = (id) => document.getElementById(id);
export const TZ = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
export const state = { user: null };

/** el("a", {class: "t", href: url}, "text", otherNode) */
export function el(tag, props = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...kids.flat(Infinity).filter((c) => c != null && c !== false));
  return node;
}

export function svgEl(tag, attrs = {}, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text != null) node.textContent = text;
  return node;
}

export class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}

export async function api(path, options) {
  let res;
  try { res = await fetch(path, options); }
  catch { throw new ApiError("LeetCoach isn’t answering. Is the start-api window still open?", 0); }
  const body = await res.json().catch(() => null);
  if (res.ok) return body;
  if (res.status >= 500) throw new ApiError("The server had a problem. Check that Docker Desktop is running, then try again.", res.status);
  throw new ApiError(typeof body?.detail === "string" ? body.detail : "Please check what you typed.", res.status);
}

// Answers are remembered until the next sync, so moving between pages is instant.
const cache = new Map();
export const clearCache = () => cache.clear();
export function mine(path, user = state.user) {
  const url = `/users/${encodeURIComponent(user)}${path}`;
  if (!cache.has(url)) {
    const answer = api(url);
    cache.set(url, answer);
    answer.catch(() => { if (cache.get(url) === answer) cache.delete(url); }); // never remember an error
  }
  return cache.get(url);
}

/** Who this is, and whether LeetCode hides their solves from us.
 *  hidden = they have solved problems, but we can't see which ones. */
export async function whoami(user = state.user) {
  const [summary, totals] = await Promise.all([mine("/summary", user), mine("/totals", user).catch(() => null)]);
  const full = summary.history_mode === "full";
  return {
    ...summary, full, totals,
    solved: full || !totals ? summary.solved : totals.solved,
    solved_by_difficulty: full || !totals ? summary.solved_by_difficulty : totals.by_difficulty,
    hidden: !full && summary.solved === 0 && totals?.solved > 0,
  };
}

export const store = {
  get(key) { try { return localStorage.getItem(key); } catch { return null; } },
  set(key, value) {
    try { if (value == null) localStorage.removeItem(key); else localStorage.setItem(key, value); } catch { /* private window */ }
  },
};

export const plural = (n, word) => `${n.toLocaleString()} ${word}${n === 1 ? "" : "s"}`;
export const localDate = (iso) => new Date(`${iso}T00:00:00`);
export const day = (iso, opts = { day: "numeric", month: "short", year: "numeric" }) => localDate(iso).toLocaleDateString(undefined, opts);
export const isoDay = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

export function tip(event, text) {
  const t = $("tip");
  t.hidden = !text;
  if (!text) return;
  t.textContent = text;
  t.style.left = `${Math.max(8, Math.min(event.clientX + 14, innerWidth - t.offsetWidth - 8))}px`;
  t.style.top = `${Math.max(8, event.clientY - t.offsetHeight - 12)}px`;
}
