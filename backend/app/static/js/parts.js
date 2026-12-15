// Pieces of the interface used on more than one page.
import { el } from "./core.js";

const LEVELS = { Easy: 1, Medium: 2, Hard: 3 };
/** Difficulty as text plus 1-3 filled pips, so it never depends on colour alone. */
export function level(name) {
  if (!LEVELS[name]) return null;
  const pips = el("i", { "aria-hidden": "true" }, [1, 2, 3].map((n) => el("b", { class: n <= LEVELS[name] ? "on" : null })));
  return el("span", { class: "level" }, pips, name);
}

export const out = (p) => el("a", { class: "t", href: p.url, target: "_blank", rel: "noopener" }, p.title);

/** One problem: title and difficulty, then why it's here and an optional note. */
export function row(p, why, note) {
  return el("li", {}, out(p), el("span", { class: "x" }, level(p.difficulty)),
    why && el("span", { class: "w" }, why), note && el("span", { class: "side-note" }, note));
}
export const rows = (items) => el("ol", { class: "rows" }, items);

export function bar(percent, label) {
  const v = Math.max(0, Math.min(100, percent));
  return el("span", { class: "bar", role: "img", "aria-label": `${label}: ${Math.round(v)}%` }, el("i", { style: `width:${v}%` }));
}

export const empty = (text) => el("p", { class: "empty" }, text);
export const note = (bad, ...kids) => el("div", { class: `note${bad ? " bad" : ""}` }, kids);
export const head = (title, text) => el("header", { class: "head" }, el("h1", {}, title), text && el("p", {}, text));
export const back = (href, text) => el("a", { class: "back", href }, `← ${text}`);

export function block(title, aside, ...kids) {
  return el("section", { class: "block" },
    el("div", { class: "block-h" }, el("h2", {}, title), aside && el("span", { class: "quiet small" }, aside)), kids);
}

/** Shown instead of wrong numbers when LeetCode hides which problems someone solved. */
export function connectPanel(me, title = "Connect your account to start") {
  return [
    el("h1", {}, title),
    el("p", { class: "why" }, `You have solved ${me.solved.toLocaleString()} problems, but LeetCode keeps the list private. Until you connect, LeetCoach can’t tell which ones are done.`),
    el("a", { class: "btn light", href: "#/account" }, "Connect my account"),
  ];
}

export const hiddenNote = (me) => me.hidden && el("div", { style: "margin-bottom:24px" },
  note(false, "LeetCode keeps your solved list private, so nothing can be ticked yet.", el("a", { href: "#/account" }, "Connect my account")));

export const waiting = (...heights) =>
  el("div", { "aria-busy": "true", "aria-label": "Loading" }, heights.map((h) => el("div", { class: "wait", style: `height:${h}px` })));

/** Show the first `n` items, the rest behind a button. `wrap` turns a list of items into one node. */
export function capped(items, n, wrap, moreText) {
  const box = el("div", {}, wrap(items.slice(0, n)));
  if (items.length > n) {
    box.append(el("button", { class: "text-btn", type: "button", onclick: () => box.replaceChildren(wrap(items)) }, moreText));
  }
  return box;
}

const STATES = { solved: ["✓", "Solved"], attempted: ["", "Tried, not solved"], todo: ["", "Not solved"] };

function sheetRow(p) {
  const [sign, meaning] = STATES[p.status];
  return el("li", { class: p.status === "solved" ? "done" : null },
    el("span", { class: "item" },
      el("span", { class: `state ${p.status}`, role: "img", "aria-label": meaning, title: meaning }, sign),
      el("span", {}, out(p), p.premium && el("span", { class: "quiet small" }, " (Premium)"))),
    el("span", { class: "x" }, level(p.difficulty)));
}

/** Every problem in a sheet, by section, with a "hide solved" switch. */
export function sheetProblems(detail) {
  const box = el("div");
  const draw = (hide) => {
    const parts = detail.sections.flatMap((s) => {
      const left = s.problems.filter((p) => p.status !== "solved");
      const show = hide ? left : s.problems;
      if (!show.length) return [];
      const title = detail.sections.length > 1 && el("div", { class: "plist-h" }, el("h3", {}, s.name),
        el("span", { class: "quiet small num" }, `${s.problems.length - left.length} of ${s.problems.length}`));
      return [title, rows(show.map(sheetRow))].filter(Boolean);
    });
    box.replaceChildren(...(parts.length ? parts : [empty("Everything here is solved.")]));
  };
  draw(false);
  return el("div", {},
    el("label", { class: "tick" }, el("input", { type: "checkbox", onchange: (e) => draw(e.target.checked) }), "Hide solved problems"), box);
}
