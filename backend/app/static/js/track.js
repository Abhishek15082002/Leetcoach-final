// The running-track drawings: the landing picture and the lines behind "Today".
import { svgEl } from "./core.js";

// Example progress, only for the landing picture.
const LANES = [["Arrays", 0.9], ["Two pointers", 0.7], ["Binary search", 0.56], ["Trees", 0.82], ["Graphs", 0.48], ["Dynamic programming", 0.64]];
const START = Math.PI, END = Math.PI * 1.5;

const at = (cx, cy, r, t) => [(cx + r * Math.cos(t)).toFixed(1), (cy + r * Math.sin(t)).toFixed(1)];
const arc = (cx, cy, r, a, b) => `M${at(cx, cy, r, a).join(" ")}A${r} ${r} 0 0 1 ${at(cx, cy, r, b).join(" ")}`;

/** Six lanes sweeping round a bend. The darker part of a lane is the distance covered. */
export function drawTrack(svg) {
  const cx = 900, cy = 780, inner = 250, w = 68;
  const defs = svgEl("defs"), empty = svgEl("g", { class: "lane0", fill: "none", "stroke-width": w });
  const covered = svgEl("g", { class: "covered", fill: "none", "stroke-width": w });
  const lines = svgEl("g", { class: "lines", fill: "none", "stroke-width": 3 });
  const words = svgEl("g"), runners = svgEl("g");

  LANES.forEach(([name, done], i) => {
    const r = inner + w * (i + 0.5), front = START + (END - START) * done;
    empty.append(svgEl("path", { d: arc(cx, cy, r, START - 0.1, END) }));
    covered.append(svgEl("path", { d: arc(cx, cy, r, START - 0.1, front) }));
    defs.append(svgEl("path", { id: `lane${i}`, d: arc(cx, cy, r - 8, START + 0.09, END) }));
    const text = svgEl("text");
    text.append(svgEl("textPath", { href: `#lane${i}` }, name));
    words.append(text);
    const [x, y] = at(cx, cy, r, front).map(Number);
    runners.append(svgEl("circle", { class: "runner", cx: x, cy: y, r: 17, "stroke-width": 5 }));
  });
  for (let i = 0; i <= LANES.length; i++) lines.append(svgEl("path", { d: arc(cx, cy, inner + w * i, START - 0.1, END) }));

  svg.append(defs, empty, covered, lines,
    svgEl("circle", { class: "field", cx, cy, r: inner, "stroke-width": 3 }),
    words, runners);
}

export function laneLines() {
  const svg = svgEl("svg", { class: "lanes", viewBox: "0 0 1000 320", preserveAspectRatio: "xMaxYMax slice", "aria-hidden": "true" });
  for (let i = 0; i < 7; i++) {
    svg.append(svgEl("path", { d: arc(1010, 520, 250 + i * 54, START, END), fill: "none", "stroke-width": 2 }));
  }
  return svg;
}
