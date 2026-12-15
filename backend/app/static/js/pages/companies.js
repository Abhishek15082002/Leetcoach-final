import { TZ, day, el, isoDay, mine, plural, state, store, whoami } from "../core.js";
import { back, bar, block, capped, connectPanel, empty, head, note, row, rows, sheetProblems, waiting } from "../parts.js";

export async function companies() {
  const [me, lists] = await Promise.all([whoami(), mine("/sheets")]);
  const all = lists.filter((s) => s.kind === "company").sort((a, b) => b.total - a.total || a.name.localeCompare(b.name));
  const link = (s) => el("a", { href: `#/companies/${s.slug}` }, el("b", {}, s.name), el("span", { class: "num" }, me.hidden ? s.total : `${s.solved} of ${s.total}`));
  const list = el("div");
  const draw = (text) => {
    const q = text.trim().toLowerCase();
    const hits = q ? all.filter((s) => s.name.toLowerCase().includes(q)) : all;
    list.replaceChildren(hits.length
      ? capped(hits.map(link), 30, (links) => el("div", { class: "co-grid" }, links), `Show all ${hits.length} companies`)
      : empty("No company with that name. Try a shorter spelling."));
  };
  draw("");
  return el("div", {},
    head("Companies", me.hidden ? "Choose a company to see what they ask and build a plan up to your interview. The numbers show how many known questions each one has."
      : "See how ready you are and build a plan up to your interview. The numbers show how many of each company’s known questions you have solved."),
    el("input", { class: "search", type: "search", id: "companySearch", placeholder: "Search companies", "aria-label": "Search companies",
      autocomplete: "off", oninput: (e) => draw(e.target.value) }), list);
}

function inDays(n) {
  const d = new Date();
  d.setDate(d.getDate() + n);
  return isoDay(d);
}

function planner(slug, name, user) {
  const key = `lc-date-${slug}`, saved = store.get(key), min = inDays(1), max = inDays(90);
  const date = el("input", { type: "date", id: "planDate", min, max, required: true, value: saved >= min && saved <= max ? saved : inDays(30) });
  const perDay = el("select", { id: "planPer" }, [1, 2, 3, 4, 5, 6, 8, 10].map((n) => el("option", { value: n, selected: n === 3 }, n)));
  const button = el("button", { class: "btn" }, "Build my plan");
  const result = el("div");

  const dayBox = (d) => el("div", { class: "day" },
    el("h3", {}, `Day ${d.day}`, el("span", {}, day(d.date, { weekday: "short", day: "numeric", month: "short" }))),
    rows(d.items.map((i) => row(i.problem, i.reason))));

  async function build(e) {
    e.preventDefault();
    store.set(key, date.value);
    // From today up to the day before the interview.
    const days = Math.round((Date.parse(date.value) - Date.parse(isoDay(new Date()))) / 864e5);
    button.disabled = true;
    result.replaceChildren(waiting(120, 120));
    try {
      const r = await mine(`/plan?${new URLSearchParams({ days, per_day: perDay.value, tz: TZ, company: slug })}`, user);
      const filled = r.plan.filter((d) => d.items.length);
      const total = filled.reduce((n, d) => n + d.items.length, 0);
      result.replaceChildren(
        el("p", {}, `${plural(total, "problem")} over ${plural(filled.length, "day")}. Build it again after a sync and the problems you solved drop out.`),
        capped(filled.map(dayBox), 6, (boxes) => el("div", { class: "days" }, boxes), `Show all ${filled.length} days`));
    } catch (err) { result.replaceChildren(note(true, err.message)); }
    button.disabled = false;
  }
  return block(`Plan for your ${name} interview`, null,
    el("form", { class: "form", onsubmit: build }, el("label", {}, "Interview date", date), el("label", {}, "Problems per day", perDay), button), result);
}

export async function company(slug) {
  const user = state.user;
  const [me, r, detail] = await Promise.all([whoami(), mine(`/readiness/${encodeURIComponent(slug)}`), mine(`/sheets/${encodeURIComponent(slug)}`)]);
  const left = r.remaining_for_target;
  const topic = (t) => el("div", { class: "lane" }, el("span", { class: "nm" }, t.name), bar(t.mastery, `${t.name} mastery`),
    el("span", { class: "fig num" }, el("b", {}, t.mastery), ` ${t.verdict}`));

  const share = (t) => el("div", { class: "lane" }, el("span", { class: "nm" }, t.name), bar(t.share * 100, `${t.name} share`),
    el("span", { class: "fig num" }, el("b", {}, `${Math.round(t.share * 100)}%`)));

  return el("div", {}, back("#/companies", "All companies"), head(r.company),
    me.hidden ? el("div", { class: "score hidden" }, el("div", {}, connectPanel(me, `See how ready you are for ${r.company}`))) :
    el("div", { class: "score" }, el("p", { class: "n num" }, r.score, el("small", {}, "%")),
      el("div", {}, el("p", { class: "say" }, `ready. You have solved ${r.solved_top} of their ${r.top_count} most-asked problems.`),
        el("p", {}, left ? `Solve ${left} more to cover 70% of what they ask${r.ready_by ? `. At your pace, that is around ${day(r.ready_by)}` : ""}.`
          : "You have covered 70% of what they ask."),
        el("p", { class: "small" }, r.note))),
    el("div", { class: "cols" },
      block(me.hidden ? "Their most-asked" : "Solve these first", me.hidden ? "You may have solved some" : null, r.next_problems.length
        ? rows(r.next_problems.slice(0, 5).map((p) => row(p, p.tags.slice(0, 3).join(", ")))) : empty("You have solved all the top ones.")),
      block("Topics they ask most", me.hidden ? "Share of their questions" : "Your score out of 100", r.topics.slice(0, 6).map(me.hidden ? share : topic))),
    planner(slug, r.company, user),
    el("section", { class: "block" }, el("details", {}, el("summary", {}, `See all ${plural(detail.progress.total, "known question")}`), sheetProblems(detail))));
}
