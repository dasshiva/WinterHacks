import { h } from "../ui.js";

export function welcomeScreen(app, _params, go) {
  app.append(
    h("div", { class: "screen welcome" },
      h("div", { class: "logo" }, "🚿"),
      h("h1", null, "Geyser Roster"),
      h("p", { class: "tagline" }, "One geyser. Cold mornings. Everyone still gets hot water."),
      h("div", { class: "stack" },
        h("button", { class: "huge", onclick: () => go("join") }, "Join with a code"),
        h("button", { class: "secondary", onclick: () => go("create") }, "Set up a new geyser"),
      ),
    ),
  );
}
