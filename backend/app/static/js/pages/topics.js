import { el, mine, state, whoami } from "../core.js";
import { bar, capped, empty, head, note, row, rows, waiting } from "../parts.js";

const ORDERS = {
  weak: ["Weakest first", (a, b) => a.true_mastery - b.true_mastery || b.solved - a.solved],
  strong: ["Strongest first", (a, b) => b.true_mastery - a.true_mastery || b.solved - a.solved],
  most: ["Most solved first", (a, b) => b.solved - a.solved],
};

const COUNT_NAMES = { weak: "Least solved first", strong: "Most solved first" };

/** Solved counts are all we have when LeetCode hides the list of solves. */
function publicTopics(me) {
  const most = Math.max(...me.totals.topics.map((t) => t.solved), 1);
  return me.totals.topics.map((t) => ({ ...t, true_mastery: (100 * t.solved) / most, count: true }));
}

/** One topic. Pressing it opens problems for that topic, loaded the first time. */
function topicLane(t, user) {
  const drop = el("div", { class: "drop", hidden: true });
  let loaded = false;
  const button = el("button", { class: "lane", type: "button", "aria-expanded": "false" },
    el("span", { class: "nm" }, t.name), bar(t.true_mastery, t.count ? `${t.name}, compared with your most solved topic` : `${t.name} mastery`),
    el("span", { class: "fig num" }, el("b", {}, t.count ? t.solved : t.true_mastery), t.count ? " solved" : ` ${t.level}`));
  button.addEventListener("click", async () => {
    drop.hidden = !drop.hidden;
    button.setAttribute("aria-expanded", String(!drop.hidden));
    if (drop.hidden || loaded) return;
    loaded = true;
    drop.replaceChildren(waiting(60, 60));
    try {
      const r = await mine(`/recommendations/topics/${encodeURIComponent(t.slug)}?n=5`, user);
      drop.replaceChildren(el("p", { class: "quiet small" }, t.count ? "Good ones to try. You may have solved some already:" : `You have solved ${t.solved} so far. Next at your level:`),
        r.problems.length ? rows(r.problems.map((p) => row(p, t.count ? p.tags.slice(0, 3).join(", ") : p.reason))) : empty("You have solved everything we would suggest here."));
    } catch (e) {
      loaded = false;
      drop.replaceChildren(note(true, e.message));
    }
  });
  return el("div", {}, button, drop);
}

export default async function topics() {
  const user = state.user;
  const [me, scored] = await Promise.all([whoami(), mine("/topics")]);
  const all = me.hidden ? publicTopics(me) : scored.topics;
  const page = el("div", {}, head("Topics", me.hidden ? "How many problems you have solved in each topic. Choose one to get problems." : "Your score out of 100 in each topic. Choose one to get problems at your level."));
  if (!all.length) {
    page.append(empty("Solve a few problems on LeetCode, then press Sync now to see your topics."));
    return page;
  }
  if (!me.full) {
    page.append(el("div", { style: "margin-bottom:24px" },
      note(false, me.hidden ? "To get real scores instead of counts, LeetCoach needs your attempts." : "Scores are rough until your wrong attempts are included.", el("a", { href: "#/account" }, "Connect your full history"))));
  }
  const list = el("div");
  const draw = (order) => list.replaceChildren(
    capped([...all].sort(ORDERS[order][1]).map((t) => topicLane(t, user)), 12, (lanes) => el("div", {}, lanes), `Show all ${all.length} topics`));
  const start = me.hidden ? "strong" : "weak";
  draw(start);
  page.append(
    el("select", { "aria-label": "Order of topics", style: "max-width:240px;margin-bottom:16px", onchange: (e) => draw(e.target.value) },
      Object.entries(ORDERS).filter(([key]) => !me.hidden || COUNT_NAMES[key]).map(([key, [name]]) => el("option", { value: key, selected: key === start }, me.hidden ? COUNT_NAMES[key] : name))), list);
  return page;
}
