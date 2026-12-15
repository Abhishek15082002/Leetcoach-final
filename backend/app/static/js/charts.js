// The two charts: a year of activity, and contest rating over time.
import { day, el, localDate, plural, svgEl, tip } from "./core.js";
import { empty } from "./parts.js";

const shade = (n) => (n <= 2 ? n : n <= 4 ? 3 : 4);

export function heatmap(days) {
  const lead = localDate(days[0].date).getDay(); // line the first day up with its weekday
  const months = [];
  const cells = Array.from({ length: lead }, () => el("i", { style: "visibility:hidden" }));
  days.forEach((d, i) => {
    if (localDate(d.date).getDate() === 1) {
      months.push(el("span", { style: `grid-column:${Math.floor((i + lead) / 7) + 1}` }, day(d.date, { month: "short" })));
    }
    cells.push(el("i", { "data-l": shade(d.solved), "data-t": `${d.solved ? plural(d.solved, "problem") : "Nothing"} solved, ${day(d.date)}` }));
  });
  const grid = el("div", { class: "cells", onpointermove: (e) => tip(e, e.target.dataset.t), onpointerleave: (e) => tip(e) }, cells);
  const active = days.filter((d) => d.solved);
  const total = active.reduce((n, d) => n + d.solved, 0);
  const box = el("div", { class: "heat", tabindex: "0", role: "img",
    "aria-label": `${plural(total, "problem")} solved on ${plural(active.length, "day")} in the last year` }, el("div", { class: "months" }, months), grid);
  // Newest days in view as soon as the chart is on the page.
  new ResizeObserver((_, me) => { if (box.scrollWidth) { box.scrollLeft = box.scrollWidth; me.disconnect(); } }).observe(box);
  return el("div", {}, box,
    el("div", { class: "key", "aria-hidden": "true" }, "Less", [0, 1, 2, 3, 4].map((n) => el("i", { style: `background:var(--h${n})` })), "More"));
}

const BADGES = [["Knight", 1850], ["Guardian", 2200]];

export function ratingChart(history) {
  if (history.length < 2) return empty("Your rating chart starts after your second contest.");
  const box = el("div", { class: "chart" });
  const points = history.map((c) => ({ t: new Date(c.start_time).getTime(), r: c.rating, c }));
  const first = points[0], last = points.at(-1);
  const values = points.map((p) => p.r);
  const lo = Math.floor((Math.min(...values) - 40) / 100) * 100;
  const hi = Math.ceil((Math.max(...values) + 40) / 100) * 100;
  const set = (node, attrs) => Object.entries(attrs).forEach(([k, v]) => node.setAttribute(k, v));
  const month = (t) => new Date(t).toLocaleDateString(undefined, { month: "short", year: "numeric" });

  function draw() {
    const W = box.clientWidth;
    if (!W) return;
    const H = W < 600 ? 240 : 320, L = 46, R = 62, T = 12, B = 30;
    const x = (t) => L + ((t - first.t) / (last.t - first.t || 1)) * (W - L - R);
    const y = (r) => T + (1 - (r - lo) / (hi - lo)) * (H - T - B);
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, height: H, role: "img",
      "aria-label": `Rating over ${points.length} contests, from ${Math.round(first.r)} to ${Math.round(last.r)}` });
    const gap = Math.max(100, Math.ceil((hi - lo) / 500) * 100);
    for (let v = lo; v <= hi; v += gap) {
      svg.append(svgEl("line", { class: "g", x1: L, x2: W - R, y1: y(v), y2: y(v) }),
        svgEl("text", { x: L - 8, y: y(v) + 5, "text-anchor": "end" }, v.toLocaleString()));
    }
    const marks = BADGES.filter(([, v]) => v > lo && v < hi);
    for (const [, v] of marks) svg.append(svgEl("line", { class: "ref", x1: L, x2: W - R, y1: y(v), y2: y(v) }));
    svg.append(svgEl("text", { x: L, y: H - 6 }, month(first.t)),
      svgEl("text", { x: W - R, y: H - 6, "text-anchor": "end" }, month(last.t)),
      svgEl("path", { class: "l", d: points.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)} ${y(p.r).toFixed(1)}`).join("") }));
    for (const [name, v] of marks) svg.append(svgEl("text", { x: L + 6, y: y(v) - 6 }, `${name} ${v.toLocaleString()}`));
    svg.append(svgEl("circle", { cx: x(last.t), cy: y(last.r), r: 5.5 }),
      svgEl("text", { class: "now", x: x(last.t) + 10, y: y(last.r) + 7 }, Math.round(last.r).toLocaleString()));

    const line = svgEl("line", { class: "ref", y1: T, y2: H - B, visibility: "hidden" });
    const dot = svgEl("circle", { r: 5.5, visibility: "hidden" });
    svg.append(line, dot);
    svg.addEventListener("pointermove", (e) => {
      const mx = e.clientX - svg.getBoundingClientRect().left;
      const p = points.reduce((a, b) => (Math.abs(x(b.t) - mx) < Math.abs(x(a.t) - mx) ? b : a));
      set(line, { x1: x(p.t), x2: x(p.t), visibility: "visible" });
      set(dot, { cx: x(p.t), cy: y(p.r), visibility: "visible" });
      tip(e, `${Math.round(p.r).toLocaleString()} after ${p.c.title}. Rank ${p.c.ranking.toLocaleString()}, ${p.c.problems_solved} of ${p.c.total_problems} solved.`);
    });
    svg.addEventListener("pointerleave", (e) => { set(line, { visibility: "hidden" }); set(dot, { visibility: "hidden" }); tip(e); });
    box.replaceChildren(svg);
  }
  let width = 0;
  new ResizeObserver(() => { if (box.clientWidth !== width) { width = box.clientWidth; draw(); } }).observe(box);
  return box;
}
