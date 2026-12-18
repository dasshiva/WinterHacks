// Entry point: a very small "router" that swaps between screens.
// Each screen is a function (app, params, go) that draws itself into `app`
// and may return a clean-up function (to stop timers) for when we leave it.

import { registerServiceWorker } from "./install.js";
import { getSession } from "./session.js";
import { welcomeScreen } from "./screens/welcome.js";
import { createScreen } from "./screens/create.js";
import { joinScreen } from "./screens/join.js";
import { todayScreen } from "./screens/today.js";
import { settingsScreen } from "./screens/settings.js";

const screens = {
  welcome: welcomeScreen,
  create: createScreen,
  join: joinScreen,
  today: todayScreen,
  settings: settingsScreen,
};

const app = document.getElementById("app");
let cleanup = null;

function go(name, params = {}) {
  if (cleanup) cleanup();
  cleanup = null;
  app.replaceChildren();
  window.scrollTo(0, 0);
  const result = screens[name](app, params, go);
  if (typeof result === "function") cleanup = result;
}

registerServiceWorker();
go(getSession() ? "today" : "welcome");
