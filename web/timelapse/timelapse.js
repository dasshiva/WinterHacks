// Timelapse player for 10 simulated mornings. The data comes from the real
// Geyser Roster code (tests/export_timelapse.py writes data.js); this file
// only draws it.

import { DATA } from "./data.js";

const DAYS = DATA.days;
const N = DAYS.length;
const PEOPLE = DATA.people;
const WARMUP = DATA.warmupDays;

// How long each day stays on screen. The warm-up week goes by quickly; the
// days where the model predicts get time to be read.
const MS_FIRST = 3500;      // day 1: set the scene
const MS_WARMUP = 1800;     // days 2 to 6
const MS_LAST_WARMUP = 3500; // day 7: "tomorrow the model takes over"
const MS_MODEL = 11000;     // days 8 to 10

const COLORS = { Priya: "#6ec1ff", Neha: "#c792ea", Rahul: "#ffcb6b", Aman: "#f78c6c", Kabir: "#b5e48c" };
const EXTRA = ["#89ddff", "#ff9cac", "#c3e88d", "#f2c94c"];
const color = (name) => COLORS[name] || EXTRA[PEOPLE.indexOf(name) % EXTRA.length];

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------

const $ = (id) => document.getElementById(id);

function el(tag, props, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (k === "class") node.className = v;
    else if (k === "style") node.setAttribute("style", v);
    else node.setAttribute(k, v);
  }
  for (const c of children.flat()) if (c != null && c !== false) node.append(c instanceof Node ? c : String(c));
  return node;
}

const SVG = "http://www.w3.org/2000/svg";
function s(tag, attrs, ...children) {
  const node = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, v);
  for (const c of children.flat()) if (c != null && c !== false) node.append(c instanceof Node ? c : String(c));
  return node;
}

const hhmm = (m) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
const toMin = (t) => { const [h, m] = t.split(":").map(Number); return h * 60 + m; };
const signed = (v) => (Math.abs(v) < 0.05 ? "0.0" : `${v > 0 ? "+" : "-"}${Math.abs(v).toFixed(1)}`);
const showers = (day) => day.roster.filter((e) => e.type === "shower" && e.start != null);
const order = (day) => showers(day).map((e) => e.name);
const slotOf = (day, name) => day.allotted[name].minutes;
const WEEKDAY = { Mon: "Monday", Tue: "Tuesday", Wed: "Wednesday", Thu: "Thursday", Fri: "Friday", Sat: "Saturday", Sun: "Sunday" };

// The same time range on every day, so the roster doesn't jump around.
const T0 = toMin(DATA.geyser.switch_on);
const T1 = Math.max(...DAYS.flatMap((d) => showers(d).map((e) => Math.max(e.end, e.start + d.actual[e.name])))) + 5;

// ---------------------------------------------------------------------------
// Header: day, phase, progress and the one-line story
// ---------------------------------------------------------------------------

function renderHeader(idx) {
  const day = DAYS[idx];
  $("day-number").textContent = `Day ${day.day} of ${N}`;
  $("day-meta").textContent = `${day.label} · ${day.tempC}°C at 7am`;
  const phase = $("phase");
  phase.className = `phase ${day.phase}`;
  phase.textContent = day.phase === "warmup"
    ? `Warm-up: 15 min each (day ${day.day} of ${WARMUP})`
    : "Model active: slots predicted per person";

  $("progress").replaceChildren(...DAYS.map((d, i) =>
    el("div", { class: `${d.phase}${i <= idx ? " done" : ""}${i === idx ? " current" : ""}` })));

  const story = $("story");
  story.style.opacity = 0;
  setTimeout(() => { story.textContent = storyFor(idx); story.style.opacity = 1; }, 150);
}

function biggestMove(idx) {
  const day = DAYS[idx];
  const prev = DAYS[idx - 1];
  let best = null;
  order(day).forEach((name, rank) => {
    const delta = order(prev).indexOf(name) - rank;
    if (delta !== 0 && (!best || Math.abs(delta) > Math.abs(best.delta))) best = { name, delta };
  });
  return best;
}

function storyFor(idx) {
  const day = DAYS[idx];
  const prev = DAYS[idx - 1];
  if (idx === 0) return "Day 1. Nobody's habits are known yet, so everyone gets the default 15 minutes.";

  if (day.phase === "warmup") {
    const move = biggestMove(idx);
    let line = "Still learning. Every shower is recorded during the warm-up week.";
    if (move) {
      const diff = slotOf(prev, move.name) - prev.actual[move.name];
      line = move.delta > 0
        ? `${move.name} finished ${diff} min early yesterday and moves up the queue.`
        : `${move.name} ran ${-diff} min over yesterday and drops down the queue.`;
    }
    if (idx === WARMUP - 1) line += " Last day of the warm-up: tomorrow the model takes over.";
    return line;
  }

  if (idx === WARMUP) {
    return `Day ${day.day}. Seven mornings recorded. A small regression model now predicts a slot for each person.`;
  }

  // Model days: tell the most interesting part of today's predictions.
  const ex = day.explain;
  const weekend = PEOPLE.filter((p) => ex[p].weekend > 3).sort((a, b) => ex[b].weekend - ex[a].weekend)[0];
  if (weekend) {
    return `It's ${WEEKDAY[day.weekday]}. The model has learned that ${weekend} takes longer at weekends ` +
      `and gives ${weekend} ${ex[weekend].minutes} minutes instead of ${slotOf(DAYS[idx - 1], weekend)}.`;
  }
  const quicker = PEOPLE.filter((p) => ex[p].trend < -1.5).sort((a, b) => ex[a].trend - ex[b].trend)[0];
  if (quicker) {
    return `${quicker} has been getting quicker every day, so the model trims ` +
      `${Math.abs(ex[quicker].trend).toFixed(1)} min from ${quicker}'s slot.`;
  }
  const cold = PEOPLE.filter((p) => ex[p].temperature > 0.8).sort((a, b) => ex[b].temperature - ex[a].temperature)[0];
  if (cold) {
    return `It's ${day.tempC}°C. ${cold} takes longer on cold mornings, so the model adds ` +
      `${ex[cold].temperature.toFixed(1)} min.`;
  }
  return "The model is retrained every morning and the slots keep tracking each person's habits.";
}

// ---------------------------------------------------------------------------
// This morning's roster (a timeline)
// ---------------------------------------------------------------------------

function renderGantt(idx) {
  const day = DAYS[idx];
  const W = 1000, L = 92, R = 200, rowH = 34, top = 26;
  const names = order(day);
  const H = top + (names.length + 1) * rowH + 6;
  const x = (m) => L + ((m - T0) / (T1 - T0)) * (W - L - R);
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}` });

  for (let t = Math.ceil(T0 / 15) * 15; t <= T1; t += 15) {
    svg.append(
      s("line", { x1: x(t), x2: x(t), y1: top - 4, y2: H - 4, stroke: "#2a4166", "stroke-width": 1 }),
      s("text", { x: x(t), y: top - 9, "text-anchor": "middle" }, hhmm(t)),
    );
  }

  // Geyser row: when it's heating, and when it's in use.
  const gy = top + 6;
  svg.append(s("text", { x: 8, y: gy + 17, class: "name" }, "Geyser"));
  for (const e of day.roster) {
    if (e.type === "heat") {
      svg.append(s("rect", { x: x(e.start), y: gy, width: x(e.start + e.minutes) - x(e.start),
        height: rowH - 12, rx: 4, fill: "#ff8a3d", opacity: 0.55 }));
      if (e.minutes >= 6) {
        svg.append(s("text", { x: (x(e.start) + x(e.start + e.minutes)) / 2, y: gy + 16,
          "text-anchor": "middle", style: "fill:#1b1108;font-weight:600" }, "heating"));
      }
    } else if (e.start != null) {
      svg.append(s("rect", { x: x(e.start), y: gy, width: x(e.end) - x(e.start),
        height: rowH - 12, rx: 4, fill: color(e.name), opacity: 0.35 }));
    }
  }

  // One row per person, in today's queue order.
  names.forEach((name, i) => {
    const e = showers(day).find((v) => v.name === name);
    const y = top + (i + 1) * rowH + 6;
    const h = rowH - 12;
    const took = day.actual[name];
    const actualEnd = e.start + took;
    svg.append(s("text", { x: 8, y: y + 17, class: "name", style: `fill:${color(name)}` }, name));
    // The slot, outlined.
    svg.append(s("rect", { x: x(e.start), y, width: x(e.end) - x(e.start), height: h, rx: 4,
      fill: "none", stroke: color(name), "stroke-width": 2 }));
    // The actual shower, filled; any overrun in red.
    svg.append(s("rect", { x: x(e.start), y: y + 4, width: x(Math.min(actualEnd, e.end)) - x(e.start),
      height: h - 8, rx: 3, fill: color(name), opacity: 0.9 }));
    if (actualEnd > e.end) {
      svg.append(s("rect", { x: x(e.end), y: y + 4, width: x(actualEnd) - x(e.end), height: h - 8,
        rx: 3, fill: "#ff6b6b" }));
    }
    const diff = e.need - took;
    const note = diff > 0 ? `${diff} min early` : diff < 0 ? `${-diff} min over` : "on time";
    svg.append(s("text", { x: x(Math.max(e.end, actualEnd)) + 8, y: y + 17, class: "value",
      style: `fill:${diff < 0 ? "#ff6b6b" : diff > 0 ? "#5fd38d" : "#e8eef7"}` },
    `${took} of ${e.need} min, ${note}`));
  });

  $("gantt").replaceChildren(svg);
}

// ---------------------------------------------------------------------------
// Slot given vs time taken, building up day by day
// ---------------------------------------------------------------------------

function renderChart(idx) {
  const W = 1000, L = 92, R = 24, stripH = 42, gap = 8, top = 46;
  const H = top + PEOPLE.length * (stripH + gap) + 18;
  const xd = (d) => L + ((d - 1) / (N - 1)) * (W - L - R);
  const LOW = 4, HIGH = 24; // the range people actually take, so gaps are easy to see
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}` });

  // Warm-up and model regions.
  const split = xd(WARMUP + 0.5);
  svg.append(
    s("rect", { x: L - 14, y: top - 6, width: split - (L - 14), height: H - top + 2, fill: "#ffd27a", opacity: 0.06 }),
    s("rect", { x: split, y: top - 6, width: W - R + 14 - split, height: H - top + 2, fill: "#5fd38d", opacity: 0.07 }),
    s("line", { x1: split, x2: split, y1: top - 6, y2: H - 4, stroke: "#5fd38d", "stroke-dasharray": "5 4" }),
    s("text", { x: L - 10, y: 15, style: "fill:#ffd27a;font-weight:600" }, "Warm-up: everyone gets 15 min"),
    s("text", { x: split + 6, y: 15, style: "fill:#5fd38d;font-weight:600" }, "Model predicts each slot"),
  );
  for (let d = 1; d <= N; d++) {
    if (d - 1 === idx) {
      svg.append(s("rect", { x: xd(d) - 14, y: top - 6, width: 28, height: H - top + 2, fill: "#ffffff", opacity: 0.07, rx: 6 }));
    }
    svg.append(s("text", { x: xd(d), y: top - 12, "text-anchor": "middle" }, `Day ${d}`));
  }

  PEOPLE.forEach((name, i) => {
    const yb = top + i * (stripH + gap);
    const y = (m) => yb + stripH - ((Math.max(LOW, Math.min(m, HIGH)) - LOW) / (HIGH - LOW)) * stripH;
    svg.append(
      s("text", { x: 8, y: yb + stripH / 2 + 5, class: "name", style: `fill:${color(name)}` }, name),
      s("line", { x1: L - 14, x2: W - R + 14, y1: y(15), y2: y(15), stroke: "#94a7c2", opacity: 0.25, "stroke-dasharray": "2 4" }),
    );
    const shown = DAYS.slice(0, idx + 1);
    // Misses: a thin line between the slot and what they actually took.
    shown.forEach((d, k) => {
      const slot = slotOf(d, name), took = d.actual[name];
      if (slot !== took) {
        svg.append(s("line", { x1: xd(k + 1), x2: xd(k + 1), y1: y(slot), y2: y(took),
          stroke: took > slot ? "#ff6b6b" : "#5fd38d", "stroke-width": 4, opacity: 0.75 }));
      }
    });
    // The slot given (line) and the time taken (dots).
    svg.append(s("polyline", {
      points: shown.map((d, k) => `${xd(k + 1)},${y(slotOf(d, name))}`).join(" "),
      fill: "none", stroke: color(name), "stroke-width": 3.5, "stroke-linejoin": "round",
    }));
    shown.forEach((d, k) => {
      svg.append(s("circle", { cx: xd(k + 1), cy: y(d.actual[name]), r: 4.5, fill: "#ffffff" }));
    });
  });

  const ly = H - 6;
  svg.append(
    s("circle", { cx: W - 360, cy: ly - 5, r: 5, fill: "#ffffff" }),
    s("text", { x: W - 348, y: ly }, "time taken"),
    s("line", { x1: W - 250, x2: W - 222, y1: ly - 5, y2: ly - 5, stroke: "#94a7c2", "stroke-width": 3.5 }),
    s("text", { x: W - 214, y: ly }, "slot given"),
    s("line", { x1: W - 110, x2: W - 110, y1: ly - 14, y2: ly + 2, stroke: "#ff6b6b", "stroke-width": 4 }),
    s("text", { x: W - 100, y: ly }, "miss"),
  );

  $("chart").replaceChildren(svg);
}

// ---------------------------------------------------------------------------
// Queue order, with people sliding to their new place
// ---------------------------------------------------------------------------

const queueRows = new Map();

function renderQueue(idx) {
  const day = DAYS[idx];
  const prev = DAYS[idx - 1];
  const list = $("queue");
  const before = new Map([...queueRows].map(([n, li]) => [n, li.getBoundingClientRect().top]));

  order(day).forEach((name, rank) => {
    let li = queueRows.get(name);
    if (!li) { li = el("li"); queueRows.set(name, li); }

    let why = `must be done by ${day.doneBy[name]}`;
    let move = el("span", { class: "move same" }, idx === 0 ? "" : "same");
    if (prev) {
      const diff = slotOf(prev, name) - prev.actual[name];
      why = diff > 0 ? `yesterday: ${diff} min early` : diff < 0 ? `yesterday: ${-diff} min over` : "yesterday: on time";
      const delta = order(prev).indexOf(name) - rank;
      if (delta > 0) move = el("span", { class: "move up" }, `↑ ${delta}`);
      if (delta < 0) move = el("span", { class: "move down" }, `↓ ${-delta}`);
    }
    const a = day.allotted[name];
    li.replaceChildren(
      el("span", { class: "rank" }, `#${rank + 1}`),
      el("span", { class: "dot", style: `background:${color(name)}` }),
      el("span", { class: "who" }, name, el("small", null, why)),
      el("span", { class: "slot" }, `${a.minutes} min`, el("small", null, a.source === "model" ? "predicted" : "default")),
      move,
    );
    list.append(li); // re-appending puts it in the new order
  });

  // Slide each row from where it was to where it is now.
  for (const [name, li] of queueRows) {
    const from = before.get(name);
    const dy = from == null ? 0 : from - li.getBoundingClientRect().top;
    if (dy) li.animate([{ transform: `translateY(${dy}px)` }, { transform: "none" }], { duration: 700, easing: "ease-in-out" });
  }
}

// ---------------------------------------------------------------------------
// How each slot was decided
// ---------------------------------------------------------------------------

function renderExplain(idx) {
  const day = DAYS[idx];
  const box = $("explain");

  if (day.phase === "warmup") {
    $("explain-title").textContent = "Learning everyone's habits";
    box.replaceChildren(
      el("p", { class: "learning" },
        `Day ${day.day} of ${WARMUP}. Everyone gets the default 15 minutes while the app records how long each person really takes.`),
      el("div", { class: "meter" }, el("div", { style: `width:${((idx + 1) / WARMUP) * 100}%` })),
      el("p", { class: "caption" },
        `${(idx + 1) * PEOPLE.length} showers recorded. From day ${WARMUP + 1}, a regression model predicts each slot.`),
    );
    return;
  }

  $("explain-title").textContent = "How each slot was predicted";
  const effects = ["weekend", "temperature", "trend"];
  let star = null;
  for (const p of PEOPLE) {
    for (const k of effects) {
      const v = Math.abs(day.explain[p][k]);
      if (v > 1.5 && (!star || v > star.v)) star = { p, k, v };
    }
  }
  const cell = (p, k) => {
    const v = day.explain[p][k];
    const cls = Math.abs(v) < 0.05 ? "zero" : v > 0 ? "pos" : "neg";
    return el("td", { class: `${cls}${star && star.p === p && star.k === k ? " star" : ""}` }, signed(v));
  };
  const rows = order(day).map((p) => {
    const e = day.explain[p];
    return el("tr", null,
      el("td", { class: "who", style: `color:${color(p)}` }, p),
      el("td", null, e.usual.toFixed(1)),
      cell(p, "weekend"), cell(p, "temperature"), cell(p, "trend"),
      el("td", { class: "slot" }, `${e.minutes} min`),
    );
  });
  const limited = PEOPLE.some((p) => day.explain[p].limited);
  box.replaceChildren(
    el("table", { class: "explain" },
      el("thead", null, el("tr", null,
        el("th", null, "Person"), el("th", null, "Usual"), el("th", null, "Weekend"),
        el("th", null, "Weather"), el("th", null, "Trend"), el("th", null, "Slot"))),
      el("tbody", null, rows)),
    el("p", { class: "caption" },
      "Slot = usual time + weekend + weather + trend, rounded up to a whole minute. " +
      "The model is retrained every morning on each person's full history." +
      (limited ? " Some values were kept within a sensible range." : "")),
  );
}

// ---------------------------------------------------------------------------
// Accuracy and nudges
// ---------------------------------------------------------------------------

function renderStats(idx) {
  const miss = (phase) => {
    const errs = DAYS.slice(0, idx + 1).filter((d) => d.phase === phase)
      .flatMap((d) => PEOPLE.map((p) => Math.abs(slotOf(d, p) - d.actual[p])));
    return errs.length ? `${(errs.reduce((a, b) => a + b, 0) / errs.length).toFixed(1)} min` : "not yet";
  };
  $("miss-warmup").textContent = miss("warmup");
  $("miss-model").textContent = miss("model");
}

const KIND = { impact: "impact", tip: "winter tip", praise: "well done" };

function renderNudges(idx) {
  const day = DAYS[idx];
  const items = [];
  for (const [name, messages] of Object.entries(day.nudges)) {
    for (const m of messages.filter((msg) => msg.kind !== "tip")) {
      items.push(el("li", null, el("b", { style: `color:${color(name)}` }, name),
        el("span", { class: "kind" }, KIND[m.kind] || m.kind), el("div", null, m.text)));
    }
  }
  if (!items.length) {
    items.push(el("li", { class: "muted" }, day.phase === "warmup"
      ? "Nudges start once the model knows each person's habits."
      : "None today."));
  }
  $("nudges").replaceChildren(...items);
}

// ---------------------------------------------------------------------------
// Playback
// ---------------------------------------------------------------------------

let idx = 0;
let playing = false;
let timer = null;

function show(i) {
  idx = Math.max(0, Math.min(N - 1, i));
  renderHeader(idx);
  renderGantt(idx);
  renderChart(idx);
  renderQueue(idx);
  renderExplain(idx);
  renderStats(idx);
  renderNudges(idx);
}

function durationOf(i) {
  if (i === 0) return MS_FIRST;
  if (DAYS[i].phase === "model") return MS_MODEL;
  if (i === WARMUP - 1) return MS_LAST_WARMUP;
  return MS_WARMUP;
}

function schedule() {
  clearTimeout(timer);
  if (!playing) return;
  if (idx >= N - 1) { setPlaying(false); return; }
  timer = setTimeout(() => { show(idx + 1); schedule(); }, durationOf(idx));
}

function setPlaying(on) {
  playing = on;
  $("play").textContent = on ? "Pause" : "Play";
  schedule();
}

$("play").onclick = () => {
  if (!playing && idx >= N - 1) show(0);
  setPlaying(!playing);
};
$("next").onclick = () => { show(idx + 1); schedule(); };
$("prev").onclick = () => { show(idx - 1); schedule(); };
$("restart").onclick = () => { show(0); schedule(); };

document.addEventListener("keydown", (e) => {
  if (e.key === " ") { e.preventDefault(); $("play").click(); }
  else if (e.key === "ArrowRight") $("next").click();
  else if (e.key === "ArrowLeft") $("prev").click();
  else if (e.key === "r" || e.key === "R") $("restart").click();
  else if (e.key === "h" || e.key === "H") $("controls").classList.toggle("hidden");
});

show(0);
if (new URLSearchParams(location.search).has("autoplay")) setTimeout(() => setPlaying(true), 1200);
