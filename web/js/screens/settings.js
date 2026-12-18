import { api } from "../api.js";
import {
  canPromptInstall, isDesktopFirefox, isInstalled, isIOS, onInstallChange, promptInstall,
} from "../install.js";
import { clearSession, getSession } from "../session.js";
import { busy, errorLine, h } from "../ui.js";

export function settingsScreen(app, _params, go) {
  const session = getSession();
  if (!session) {
    go("welcome");
    return;
  }

  const content = h("div", { class: "stack" }, h("p", { class: "muted" }, "Loading…"));
  const install = installCard();
  app.append(
    h("div", { class: "screen" },
      h("div", { class: "topbar" },
        h("div", { class: "titles" }, h("h1", null, "Settings")),
        h("button", { class: "icon", "aria-label": "Back", onclick: () => go("today") }, "←"),
      ),
      content,
    ),
  );

  function leaveButton() {
    return h("button", {
      class: "danger",
      onclick: () => {
        if (confirm("Leave this group on this phone? You can rejoin later with the code and your name.")) {
          clearSession();
          go("welcome");
        }
      },
    }, "Leave group");
  }

  function groupCard(group) {
    const g = group.geyser;
    const copy = h("button", {
      class: "secondary",
      onclick: async () => {
        try {
          await navigator.clipboard.writeText(group.groupId);
          copy.textContent = "Copied ✓";
        } catch {
          copy.textContent = "Couldn't copy, please note it down";
        }
      },
    }, "Copy code");

    return h("div", { class: "card stack" },
      h("h2", null, group.name),
      h("p", { class: "muted small" }, "Share this code so others can join:"),
      h("div", { class: "code" }, group.groupId),
      copy,
      h("p", { class: "muted small" },
        `Geyser on at ${g.switch_on} · ${g.tank_minutes} min of hot water per tank · ` +
        `${g.full_heat_minutes} min to heat fully`),
      h("p", { class: "muted small" }, group.location
        ? `🌡️ Morning forecast for ${group.location.lat}, ${group.location.lon}. Tomorrow is planned automatically at 9pm.`
        : "🌡️ Morning forecast for Delhi (no location set). Tomorrow is planned automatically at 9pm."),
    );
  }

  function peopleCard(group) {
    return h("div", { class: "card" },
      h("h2", null, `People (${group.members.length})`),
      h("ul", { class: "members" }, group.members.map((m) =>
        h("li", null,
          h("span", null, m.name, m.name === session.name && h("span", { class: "muted" }, " (you)")),
          h("span", { class: "muted small" }, `done by ${m.doneBy}`),
        ),
      )),
    );
  }

  // Manual planning: the nightly scheduler plans each morning at 9pm, but a
  // brand-new group (or a re-plan before anyone taps in) can be done here.
  // There's no "close" button: a morning finishes by itself once everyone
  // has tapped Done (or, for anyone who forgot, when the next one is planned).
  // `morning` is today's saved roster, or null if it hasn't been planned.
  function morningCard(morning) {
    const heading = h("h2", null, "Today's morning");
    const card = (...children) => h("div", { class: "card stack" }, heading, ...children);

    if (morning && morning.closed) {
      return card(h("p", { class: "muted" }, "Everyone's done for today ✓ See you tomorrow."));
    }

    const started = morning && Object.keys(morning.taps || {}).length > 0;
    if (started) {
      return card(h("p", { class: "muted" },
        "Showers are under way. The morning wraps up by itself once everyone has tapped Done."));
    }

    // Not planned yet, or planned but nobody has started: (re)plan it.
    const temp = h("input", { type: "number", value: morning ? morning.tempC : 10, min: -20, max: 45, step: 1 });
    const error = errorLine();
    const result = h("div", { class: "notice", hidden: true });
    const plan = h("button", {
      onclick: () => {
        error.clear();
        result.hidden = true;
        return busy(plan, "Planning…", async () => {
          try {
            const planned = await api.plan(session.code, Number(temp.value));
            const count = planned.roster.filter((e) => e.type === "shower").length;
            result.replaceChildren(h("p", null, `Planned ✓ ${count} people on today's roster.`));
            result.hidden = false;
          } catch (err) {
            error.show(err.message);
          }
        });
      },
    }, morning ? "Re-plan today" : "Plan today");

    return card(
      h("p", { class: "muted small" }, morning
        ? "Today is planned. You can re-plan it (say, with a different temperature) until someone taps in."
        : "Mornings are planned automatically at 9pm the night before. A brand-new group can plan today here."),
      h("label", null, "This morning's temperature (°C)", temp),
      plan,
      error,
      result,
    );
  }

  Promise.all([
    api.getGroup(session.code),
    api.roster(session.code).catch((err) => {
      if (err.status === 404) return null; // not planned yet
      throw err;
    }),
  ])
    .then(([group, morning]) => {
      content.replaceChildren(
        groupCard(group), install.card, peopleCard(group), morningCard(morning), leaveButton());
    })
    .catch((err) => {
      content.replaceChildren(h("p", { class: "error" }, err.message), leaveButton());
    });

  return install.stop; // stop listening for install events when leaving Settings
}

// "Add to home screen" card. Hidden once the app is already installed.
function installCard() {
  const card = h("div", { class: "card stack" });

  function draw() {
    if (isInstalled()) {
      card.hidden = true;
      return;
    }
    card.hidden = false;
    const heading = h("h2", null, "Get the app");
    if (canPromptInstall()) {
      const button = h("button", {
        class: "secondary",
        onclick: async () => { await promptInstall(); draw(); },
      }, "Install Geyser Roster");
      card.replaceChildren(heading,
        h("p", { class: "muted small" }, "Adds it to your home screen so it opens like a normal app."),
        button);
    } else if (isDesktopFirefox()) {
      card.replaceChildren(heading,
        h("p", { class: "muted small" },
          "Firefox on a computer can't install apps. Open this page on your phone, or in Chrome or Edge, to install it."));
    } else if (isIOS()) {
      card.replaceChildren(heading,
        h("p", { class: "muted small" },
          "On iPhone: open this page in Safari, tap the Share button, then “Add to Home Screen”."));
    } else {
      card.replaceChildren(heading,
        h("p", { class: "muted small" },
          "Use your browser's menu and choose “Install app” or “Add to Home screen”."));
    }
  }

  draw();
  return { card, stop: onInstallChange(draw) };
}
