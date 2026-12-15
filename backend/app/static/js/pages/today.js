import { TZ, el, mine, plural, whoami } from "../core.js";
import { heatmap } from "../charts.js";
import { block, capped, connectPanel, empty, level, note, row, rows } from "../parts.js";
import { laneLines } from "../track.js";

/** The race bib: who you are and how many problems you have solved. */
function bib(s) {
  const d = s.solved_by_difficulty;
  return el("div", { class: "bib" },
    el("p", { class: `n num${s.solved > 999 ? " long" : ""}` }, s.solved.toLocaleString()),
    el("p", {}, "problems solved"),
    el("p", { class: "who" }, s.username),
    el("p", { class: "of" }, `${d.Easy} easy, ${d.Medium} medium, ${d.Hard} hard`));
}

function firstProblem(p) {
  if (!p) return [el("h1", {}, "Nothing new today"), el("p", { class: "why" }, "Solve a few problems on LeetCode, then press Sync now.")];
  return [
    el("p", {}, "Start with"), el("h1", {}, p.title), el("p", { class: "why" }, p.reason), el("p", { class: "tags" }, level(p.difficulty)),
    el("a", { class: "btn light", href: p.url, target: "_blank", rel: "noopener" }, "Solve on LeetCode"),
  ];
}

export default async function today() {
  const tz = encodeURIComponent(TZ);
  const [me, plan, revision, activity] = await Promise.all([
    whoami(), mine("/recommendations/today?n=5"), mine(`/revision?n=10&tz=${tz}`), mine(`/activity?days=365&tz=${tz}`),
  ]);
  // With a hidden history every problem stays in the list: none of them deserves the top spot.
  const [first, ...rest] = me.hidden ? [null, ...plan.problems] : plan.problems;
  const { current, longest } = activity.streaks;
  const due = revision.items.map((r) => row(r.problem, r.reason, `round ${r.stage + 1} of 4`));

  return el("div", {},
    el("section", { class: "first" }, laneLines(), el("div", {}, me.hidden ? connectPanel(me) : firstProblem(first)), bib(me)),
    el("div", { class: "cols" },
      block(me.hidden ? "Good problems meanwhile" : "Then these", me.hidden ? "You may have solved some" : null,
        rest.length ? rows(rest.map((p) => row(p, me.hidden ? p.tags.slice(0, 3).join(", ") : p.reason, p.classic && "Classic"))) : empty("That’s the whole list for today.")),
      block("Revise before you forget", revision.due_total ? `${revision.due_total} due` : null,
        due.length ? capped(due, 4, rows, `Show ${due.length - 4} more`) : empty(me.hidden ? "Starts after you connect. LeetCoach needs to know what you solved, and when." : "Nothing is due. Problems return here three days after you solve them."))),
    !me.hidden && block("Your year", `${current ? `${plural(current, "day")} in a row` : "No streak right now"}, best ${plural(longest, "day")}`, heatmap(activity.heatmap)),
    !me.full && !me.hidden && el("div", { style: "margin-top:40px" },
      note(false, "Your plan uses only your last 20 or so solves.", el("a", { href: "#/account" }, "Connect your full history"))));
}
