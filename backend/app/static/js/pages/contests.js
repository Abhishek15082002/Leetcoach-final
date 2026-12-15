import { el, mine } from "../core.js";
import { ratingChart } from "../charts.js";
import { capped, empty, head } from "../parts.js";

const fig = (value, label) => el("div", {}, el("b", { class: "num" }, value), el("span", {}, label));

const line = (c) => el("tr", {},
  el("td", {}, c.title.replace("Contest ", "")),
  el("td", { class: "opt" }, new Date(c.start_time).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })),
  [c.ranking.toLocaleString(), `${c.problems_solved}/${c.total_problems}`, Math.round(c.rating).toLocaleString()].map((v) => el("td", { class: "num" }, v)));

const table = (lines) => el("table", {},
  el("thead", {}, el("tr", {}, el("th", {}, "Contest"), el("th", { class: "opt" }, "Date"), ["Rank", "Solved", "Rating"].map((h) => el("th", { class: "num" }, h)))),
  el("tbody", {}, lines));

export default async function contests() {
  const r = await mine("/contests");
  if (!r.participated) {
    return el("div", {}, head("Contests"),
      empty("No LeetCode contests yet. The weekly one has four problems in 90 minutes, which is good practice for real interviews."),
      el("a", { class: "btn", href: "https://leetcode.com/contest/", target: "_blank", rel: "noopener" }, "See the next contest"));
  }
  const i = r.info;
  const joined = i.history.filter((c) => c.ranking > 0); // LeetCode also lists contests you signed up for and skipped
  return el("div", {}, head("Contests", r.next_badge && `${r.points_to_next_badge} more points to reach ${r.next_badge}.`),
    el("div", { class: "figs" }, fig(Math.round(i.rating).toLocaleString(), "rating"), i.top_percentage != null && fig(`Top ${i.top_percentage}%`, "worldwide"),
      fig(i.attended, "contests"), i.badge && fig(i.badge, "badge")),
    ratingChart(joined),
    el("section", { class: "block" }, el("h2", {}, "Every contest"),
      capped(joined.slice().reverse().map(line), 10, table, `Show all ${joined.length}`)));
}
