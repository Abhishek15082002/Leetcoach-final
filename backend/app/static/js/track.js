// The running-track drawings: the landing picture and the lines behind "Today".
import { svgEl } from "./core.js";

// Example progress, only for the landing picture.
const LANES = [["Arrays", 0.9], ["Two pointers", 0.7], ["Binary search", 0.56], ["Trees", 0.82], ["Graphs", 0.48], ["Dynamic programming", 0.64]];
const START = Math.PI, END = Math.PI * 1.5;

const at = (cx, cy, r, t) => [(cx + r * Math.cos(t)).toFixed(1), (cy + r * Math.sin(t)).toFixed(1)];
const arc = (cx, cy, r, a, b) => `M${at(cx, cy, r, a).join(" ")}A${r} ${r} 0 0 1 ${at(cx, cy, r, b).join(" ")}`;

/** Six lanes sweeping round a bend. The pale part of a lane is the distance covered. */
export function drawTrack(svg) {
  const cx = 900, cy = 780, inner = 250, w = 68;
  const defs = svgEl("defs"), covered = svgEl("g", { fill: "none", stroke: "#ffd9cd", "stroke-width": w });
  const lines = svgEl("g", { fill: "none", stroke: "#fff", "stroke-width": 3.5 });
  const words = svgEl("g"), runners = svgEl("g");

  LANES.forEach(([name, done], i) => {
    const r = inner + w * (i + 0.5), front = START + (END - START) * done;
    covered.append(svgEl("path", { d: arc(cx, cy, r, START - 0.1, front) }));
    defs.append(svgEl("path", { id: `lane${i}`, d: arc(cx, cy, r - 8, START + 0.09, END) }));
    const text = svgEl("text");
    text.append(svgEl("textPath", { href: `#lane${i}` }, name));
    words.append(text);
    const [x, y] = at(cx, cy, r, front).map(Number);
    runners.append(svgEl("circle", { cx: x + 5, cy: y + 7, r: 20, fill: "#7c1e0c", opacity: 0.4 }),
      svgEl("circle", { cx: x, cy: y, r: 20, fill: "#1f1210" }), svgEl("circle", { cx: x - 6, cy: y - 7, r: 5, fill: "#fff" }));
  });
  for (let i = 0; i <= LANES.length; i++) lines.append(svgEl("path", { d: arc(cx, cy, inner + w * i, START - 0.1, END) }));

  svg.append(defs, covered, lines,
    svgEl("circle", { cx, cy, r: inner, fill: "#0d4a3e", stroke: "#fff", "stroke-width": 3.5 }),
    svgEl("circle", { cx, cy, r: inner - 70, fill: "#12604f" }), svgEl("circle", { cx, cy, r: inner - 140, fill: "#0d4a3e" }),
    words, runners);
}

export function laneLines() {
  const svg = svgEl("svg", { class: "lanes", viewBox: "0 0 1000 320", preserveAspectRatio: "xMaxYMax slice", "aria-hidden": "true" });
  for (let i = 0; i < 7; i++) {
    svg.append(svgEl("path", { d: arc(1010, 520, 250 + i * 54, START, END), fill: "none", stroke: "#fff", "stroke-width": 2.5, opacity: 0.2 }));
  }
  return svg;
}
