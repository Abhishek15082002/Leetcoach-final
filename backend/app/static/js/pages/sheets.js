import { el, mine, whoami } from "../core.js";
import { back, bar, head, hiddenNote, level, sheetProblems } from "../parts.js";

const ABOUT = {
  "blind-75": "The original short list. Best when time is tight.",
  "grind-75": "An updated Blind 75 in a suggested study order.",
  "neetcode-150": "Blind 75 plus 75 more, grouped by pattern. Best for learning properly.",
};

export async function sheets() {
  const [me, all] = await Promise.all([whoami(), mine("/sheets")]);
  const famous = all.filter((s) => s.kind === "famous").sort((a, b) => a.total - b.total || a.name.localeCompare(b.name));
  return el("div", {}, head("Sheets", "Well-known problem lists. Your solved problems are ticked for you."), hiddenNote(me),
    el("div", { class: "sheet-cards" }, famous.map((s) => el("a", { class: "sheet-card", href: `#/sheets/${s.slug}` },
      el("h2", {}, s.name), el("p", {}, ABOUT[s.slug]),
      el("span", { class: "fig num" }, me.hidden ? [el("b", {}, s.total), " problems"] : [el("b", {}, s.solved), ` of ${s.total} solved`]), !me.hidden && bar(s.percent, s.name)))));
}

export async function sheet(slug) {
  const [me, d] = await Promise.all([whoami(), mine(`/sheets/${encodeURIComponent(slug)}`)]);
  const next = d.next_up;
  return el("div", {}, back("#/sheets", "All sheets"), head(d.sheet.name, me.hidden ? `${d.progress.total} problems` : `${d.progress.solved} of ${d.progress.total} solved`), hiddenNote(me),
    !me.hidden && bar(d.progress.percent, d.sheet.name),
    next && !me.hidden && el("div", { style: "display:flex;flex-wrap:wrap;gap:14px 24px;align-items:center;margin:26px 0" },
      el("a", { class: "btn", href: next.url, target: "_blank", rel: "noopener", style: "white-space:normal;padding-block:10px" }, `Next: ${next.title}`),
      level(next.difficulty)),
    sheetProblems(d), el("p", { class: "quiet small", style: "margin-top:24px" }, `Source: ${d.sheet.source}`));
}
