import { api } from "../api.js";
import { clearSession, getSession, isDemo } from "../session.js";
import {
  daysSince, formatDuration, fromMinutes, minutesBetween, nowMinutes, nowSeconds, todayLabel,
  tomorrowDate, toMinutes,
} from "../time.js";
import { busy, errorLine, h } from "../ui.js";

// ?demo in the link: near-instant updates, and taps use the roster's own
// (morning) times so a demo can be recorded at any hour without waiting.
const DEMO = isDemo();
const POLL_MS = DEMO ? 3_000 : 30_000;

// Demo mode: when each person's "in" was first seen here, so the shower
// timer counts real seconds from the click rather than from 06:33.
const demoTimerStart = {};

// Demo mode runs on the morning's own clock instead of the real one. It
// starts 5 minutes before the geyser switches on, then jumps to each new
// tap as people go in and finish, ticking in real seconds in between.
// So the demo looks like a normal morning whatever time it is recorded.
const DEMO_LEAD_MINUTES = 5;
let demoClock = null; // { minutes, at } where at is Date.now() when it was set

/** A clock time on the morning's own scale (past midnight stays above 24:00). */
function onMorning(hhmm, firstStart) {
  return firstStart + minutesBetween(fromMinutes(firstStart), hhmm);
}

/** Seconds since the morning's midnight: real time, or the demo clock. */
function morningSeconds(m) {
  if (!DEMO) return nowSeconds() + daysSince(m.date) * 86_400;
  const firstStart = m.roster.length ? m.roster[0].start : 0;
  let minutes = firstStart - DEMO_LEAD_MINUTES;
  for (const t of Object.values(m.taps || {})) {
    for (const hhmm of [t.in, t.done]) {
      if (hhmm) minutes = Math.max(minutes, onMorning(hhmm, firstStart));
    }
  }
  if (!demoClock || demoClock.minutes !== minutes) demoClock = { minutes, at: Date.now() };
  return minutes * 60 + Math.floor((Date.now() - demoClock.at) / 1000);
}

/** Demo mode: a believable finish, a couple of minutes either side of the slot. */
function demoFinish(inTime, slotMinutes) {
  const took = Math.max(1, slotMinutes + Math.floor(Math.random() * 5) - 2);
  return fromMinutes(toMinutes(inTime) + took);
}
const NUDGE_ICONS = { impact: "💡", tip: "❄️", praise: "🙌" };

/** 4500 seconds -> "1h 15m"; under an hour -> "14:05" */
function countdown(seconds) {
  if (seconds >= 3600) {
    const mins = Math.floor(seconds / 60);
    return `${Math.floor(mins / 60)}h ${mins % 60}m`;
  }
  return formatDuration(seconds);
}

export function todayScreen(app, _params, go) {
  const session = getSession();
  if (!session) {
    go("welcome");
    return;
  }

  const root = h("div", { class: "screen" });
  app.append(root);

  let state = { loading: true, error: null, group: null, morning: null, tomorrow: null };
  let lastSnapshot = null;
  let tickers = []; // small functions re-run every second (countdowns, timers)

  // -------------------------------------------------------------------------
  // Data
  // -------------------------------------------------------------------------

  async function load() {
    try {
      const notPlanned = (err) => {
        if (err.status === 404) return null; // not planned (yet)
        throw err;
      };
      const [group, morning, tomorrow] = await Promise.all([
        api.getGroup(session.code),
        api.roster(session.code).catch(notPlanned),
        // Planned by the nightly job at 9pm; before then this is simply null.
        api.roster(session.code, tomorrowDate()).catch(notPlanned),
      ]);
      state = { loading: false, error: null, group, morning, tomorrow };
    } catch (err) {
      state = { ...state, loading: false, error: err };
    }
    // Only redraw when something changed, so the screen doesn't flicker
    // and anything being typed isn't wiped every 30 seconds.
    const snapshot = JSON.stringify(
      [state.group, state.morning, state.tomorrow, state.error && state.error.message]);
    if (snapshot !== lastSnapshot) {
      lastSnapshot = snapshot;
      render();
    }
  }

  async function tap(button, error, action, time) {
    error.clear();
    await busy(button, "Saving…", async () => {
      try {
        await api.tap(session.code, session.name, action, time);
        await load();
      } catch (err) {
        error.show(err.message);
      }
    });
  }

  // -------------------------------------------------------------------------
  // Drawing
  // -------------------------------------------------------------------------

  function render() {
    tickers = [];
    root.replaceChildren(topbar(), ...body());
    tickers.forEach((t) => t());
  }

  function topbar() {
    return h("div", { class: "topbar" },
      h("div", { class: "titles" },
        h("h1", null, state.group ? state.group.name : "Geyser Roster"),
        h("p", { class: "muted small" }, `Hi ${session.name} · ${todayLabel()}`),
      ),
      h("button", { class: "icon", "aria-label": "Settings", onclick: () => go("settings") }, "⚙️"),
    );
  }

  function body() {
    if (state.loading) return [h("p", { class: "muted" }, "Loading…")];

    if (state.error && !state.group) {
      const gone = state.error.status === 404;
      return [
        h("div", { class: "card" }, h("p", { class: "error" }, state.error.message)),
        gone
          ? h("button", { class: "secondary", onclick: () => { clearSession(); go("welcome"); } },
              "Join a different group")
          : h("button", { class: "secondary", onclick: load }, "Try again"),
      ];
    }

    const parts = [];
    if (state.error) parts.push(h("p", { class: "error" }, `Couldn't refresh: ${state.error.message}`));
    if (!state.morning) {
      parts.push(tomorrowCard(), planCard());
      return parts.filter(Boolean);
    }
    // Once today is over, tomorrow is what matters: show it first.
    if (state.morning.closed) parts.push(tomorrowCard(), heroCard());
    else parts.push(heroCard(), tomorrowCard());
    parts.push(timelineCard(), myCard());
    return parts.filter(Boolean);
  }

  // After the 9pm nightly plan: "Tomorrow your slot is 06:33 – 06:54".
  function tomorrowCard() {
    const t = state.tomorrow;
    if (!t) return null;
    const me = t.roster.find((e) => e.type === "shower" && e.name === session.name);
    const slot = t.allotted[session.name];
    let main;
    if (!me) main = "You're not on tomorrow's roster: it was planned before you joined.";
    else if (me.status === "TOO LONG") main = "Tomorrow: your usual shower is longer than a full tank.";
    else main = `Tomorrow your slot is ${me.startTime} – ${me.endTime}`;

    return h("div", { class: "card tomorrow" },
      h("div", { class: "label" }, `🌙 Tomorrow · ${t.tempC}°C forecast`),
      h("div", { class: "headline" }, main),
      me && me.status !== "TOO LONG" && h("p", { class: "muted small" },
        `${slot.minutes} min, ${slot.source === "model" ? "predicted from your recent showers" : "the first-week default"}.` +
        (me.status === "LATE" ? ` Heads up: that runs past your ${me.deadlineTime} deadline.` : "")),
    );
  }

  // Shown when nobody has planned today yet.
  function planCard() {
    const temp = h("input", { type: "number", value: 10, min: -20, max: 45, step: 1 });
    const error = errorLine();
    const button = h("button", {
      onclick: () => busy(button, "Planning…", async () => {
        try {
          await api.plan(session.code, Number(temp.value));
          await load();
        } catch (err) {
          error.show(err.message);
        }
      }),
    }, "Plan this morning");

    return h("div", { class: "card stack" },
      h("h2", null, "No roster yet for today"),
      h("p", { class: "muted" },
        "Mornings are planned automatically at 9pm the night before. New group? Plan today now:"),
      h("label", null, "This morning's temperature (°C)", temp),
      error,
      button,
    );
  }

  // The big card at the top: your countdown, timer, and tap button.
  function heroCard() {
    const m = state.morning;
    const me = m.roster.find((e) => e.type === "shower" && e.name === session.name);
    const taps = (m.taps && m.taps[session.name]) || {};
    const error = errorLine();

    if (!me) {
      return h("div", { class: "card hero" },
        h("div", { class: "headline" }, "You're not on today's roster"),
        h("p", { class: "muted" }, "It was planned before you joined. You'll be on tomorrow's."),
      );
    }
    if (me.status === "TOO LONG") {
      return h("div", { class: "card hero" },
        h("div", { class: "headline" }, "Your usual shower is longer than a full tank"),
        h("p", { class: "muted" },
          "Even a full geyser can't cover it. Try a shorter one and you'll be back on the roster."),
      );
    }

    const allotted = m.allotted[session.name].minutes;

    // Finished
    if (taps.in && taps.done) {
      const took = minutesBetween(taps.in, taps.done);
      const diff = allotted - took;
      return h("div", { class: "card hero" },
        h("div", { class: "label" }, "Done for today"),
        h("div", { class: "big" }, `${took} min`),
        h("p", { class: "muted" }, diff > 0
          ? `${diff} min under your ${allotted}-min slot 👏`
          : diff === 0
            ? `Right on your ${allotted}-min slot 👌`
            : `${-diff} min over your ${allotted}-min slot`),
      );
    }

    if (m.closed) {
      return h("div", { class: "card hero" },
        h("div", { class: "headline" }, "This morning is over"),
        h("p", { class: "muted" }, "You didn't tap in and out today, so it counts as skipped."),
      );
    }

    // In the shower: count down the slot, then count up the overrun.
    if (taps.in) {
      const big = h("div", { class: "big" });
      const label = h("div", { class: "label" });
      const startSec = DEMO
        ? (demoTimerStart[session.name] ??= nowSeconds())
        : toMinutes(taps.in) * 60;
      tickers.push(() => {
        const elapsed = (((nowSeconds() - startSec) % 86_400) + 86_400) % 86_400;
        const left = allotted * 60 - elapsed;
        big.textContent = (left < 0 ? "+" : "") + formatDuration(left);
        big.classList.toggle("over", left < 0);
        label.textContent = left >= 0 ? `left of your ${allotted}-min slot` : `over your ${allotted}-min slot`;
      });
      const button = h("button", {
        class: "huge",
        onclick: () => {
          if (DEMO) {
            tap(button, error, "done", demoFinish(taps.in, allotted));
            return;
          }
          if (minutesBetween(taps.in, fromMinutes(nowMinutes())) === 0) {
            error.show("Give it at least a minute 🙂");
            return;
          }
          tap(button, error, "done");
        },
      }, "Done ✓");
      return h("div", { class: "card hero" },
        h("div", { class: "headline" }, "🚿 You're in"),
        big, label,
        h("div", { style: "height:14px" }),
        button, error,
      );
    }

    // Waiting for your turn
    const headline = h("div", { class: "headline" });
    const big = h("div", { class: "big" });
    const label = h("div", { class: "label" });
    tickers.push(() => {
      const seconds = morningSeconds(m);
      const now = Math.floor(seconds / 60);
      if (now < me.start) {
        headline.textContent = `Your slot: ${me.startTime} – ${me.endTime}`;
        big.textContent = countdown(me.start * 60 - seconds);
        label.textContent = "until your turn";
      } else if (now < me.end) {
        headline.textContent = "It's your turn. Water's hot 🔥";
        big.textContent = `${allotted} min`;
        label.textContent = `your slot ends at ${me.endTime}`;
      } else {
        headline.textContent = `Your slot was ${me.startTime} – ${me.endTime}`;
        big.textContent = "⏰";
        label.textContent = "Running late? Tap in when you go, it still counts.";
      }
    });
    const button = h("button", {
      class: "huge",
      onclick: () => tap(button, error, "in", DEMO ? me.startTime : undefined),
    }, "I'm in 🚿");
    return h("div", { class: "card hero" },
      headline, big, label,
      me.status === "LATE" &&
        h("p", { class: "error", style: "margin-top:8px" },
          `Heads up: there isn't enough hot water to finish by your ${me.deadlineTime} deadline.`),
      h("div", { style: "height:14px" }),
      button, error,
    );
  }

  // Everyone's slots for the morning.
  function timelineCard() {
    const m = state.morning;
    const now = Math.floor(morningSeconds(m) / 60);

    const items = m.roster.map((e) => {
      if (e.type === "heat") {
        return h("li", { class: "heat" },
          h("span", { class: "time" }, e.startTime),
          h("span", null, `🔥 heating ${e.minutes} min`),
          h("span"),
        );
      }
      if (e.status === "TOO LONG") {
        return h("li", null,
          h("span", { class: "time" }, "—"),
          h("span", { class: "who" }, e.name),
          h("span", { class: "state" }, h("span", { class: "badge late" }, "too long")),
        );
      }

      const t = (m.taps || {})[e.name] || {};
      let badge;
      if (t.in && t.done) badge = h("span", { class: "badge done" }, `✓ ${minutesBetween(t.in, t.done)} min`);
      else if (t.in) badge = h("span", { class: "badge in" }, "🚿 in now");
      else if (e.status === "LATE") badge = h("span", { class: "badge late" }, "late");
      else badge = h("span", { class: "muted small" }, `${m.allotted[e.name].minutes} min`);

      const classes = [];
      if (e.name === session.name) classes.push("me");
      if (now >= e.start && now < e.end) classes.push("now");

      return h("li", { class: classes.join(" ") },
        h("span", { class: "time" }, e.startTime),
        h("span", { class: "who" }, e.name, e.name === session.name && h("small", null, " (you)")),
        h("span", { class: "state" }, badge),
      );
    });

    return h("div", { class: "card" },
      h("h2", null, "This morning"),
      h("p", { class: "muted small" }, `${m.tempC}°C outside${m.closed ? " · everyone's done ✓" : ""}`),
      h("ol", { class: "timeline" }, items),
    );
  }

  // Your queue position, slot, and private nudges. (Karma still decides the
  // queue order behind the scenes, but isn't shown as a number.)
  function myCard() {
    const m = state.morning;
    const showers = m.roster.filter((e) => e.type === "shower");
    const position = showers.findIndex((e) => e.name === session.name);
    const allot = m.allotted[session.name];
    const nudges = (m.nudges || {})[session.name] || [];

    const stat = (value, name, cls = "") =>
      h("div", { class: "stat" }, h("div", { class: `value ${cls}` }, value), h("div", { class: "name" }, name));

    return h("div", { class: "card" },
      h("h2", null, "You"),
      h("div", { class: "stats" },
        stat(position >= 0 ? `#${position + 1}` : "—", `of ${showers.length} in queue`),
        stat(allot ? `${allot.minutes} min` : "—", "your slot"),
      ),
      allot && h("p", { class: "muted small", style: "margin-top:10px" }, allot.source === "default"
        ? "Everyone gets 15 min for the first week while the app learns your habits."
        : "Your slot is predicted from your recent showers."),
      h("p", { class: "muted small" }, "Finish within your slot and you'll move up the queue."),
      nudges.length > 0 && h("ul", { class: "nudges" },
        nudges.map((n) => h("li", null, h("span", null, NUDGE_ICONS[n.kind] || "💬"), h("span", null, n.text))),
      ),
    );
  }

  // -------------------------------------------------------------------------
  // Start, keep fresh, and clean up when leaving the screen
  // -------------------------------------------------------------------------

  render();
  load();
  const tick = setInterval(() => tickers.forEach((t) => t()), 1000);
  const poll = setInterval(load, POLL_MS);
  const onVisible = () => { if (!document.hidden) load(); };
  document.addEventListener("visibilitychange", onVisible);

  return () => {
    clearInterval(tick);
    clearInterval(poll);
    document.removeEventListener("visibilitychange", onVisible);
  };
}
