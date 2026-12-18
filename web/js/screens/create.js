import { api } from "../api.js";
import { busy, errorLine, h } from "../ui.js";

// People know their geyser by its size in litres, not "tank minutes", so we
// offer presets. Rough figures: minutes of hot water a full tank gives, and
// minutes to heat it from cold. Adjustable under "Fine-tune".
const PRESETS = [
  { label: "15 L", tank: 10, heat: 20 },
  { label: "25 L", tank: 15, heat: 30 },
  { label: "35 L", tank: 22, heat: 40 },
];

export function createScreen(app, _params, go) {
  const name = h("input", { required: true, maxlength: 40, placeholder: "e.g. Hostel B, Floor 3" });
  const switchOn = h("input", { type: "time", required: true, value: "06:00" });
  const tank = h("input", { type: "number", required: true, min: 1, max: 120 });
  const heat = h("input", { type: "number", required: true, min: 1, max: 240 });
  const error = errorLine();
  const submit = h("button", { type: "submit" }, "Create group");

  const chips = PRESETS.map((p) =>
    h("button", {
      type: "button", class: "chip",
      onclick: () => choose(p),
    }, p.label, h("small", null, `${p.tank} min hot`)),
  );

  function choose(preset) {
    chips.forEach((c, i) => c.classList.toggle("selected", PRESETS[i] === preset));
    tank.value = preset.tank;
    heat.value = preset.heat;
  }
  choose(PRESETS[1]);

  // Optional location, only for the nightly weather forecast. Rounded to
  // about 1 km before it leaves the phone; without it the forecast is Delhi's.
  let location = null;
  const locationText = h("p", { class: "muted small" },
    "Used only for the morning temperature forecast. Without it, we use Delhi's.");
  const locationError = errorLine();
  const locationButton = h("button", { type: "button", class: "secondary", onclick: useMyLocation },
    "📍 Use my location");
  const clearLocation = h("button", {
    type: "button", class: "link", hidden: true,
    onclick: () => {
      location = null;
      locationText.textContent = "Used only for the morning temperature forecast. Without it, we use Delhi's.";
      locationButton.hidden = false;
      clearLocation.hidden = true;
    },
  }, "Remove location");

  function useMyLocation() {
    locationError.clear();
    if (!("geolocation" in navigator)) {
      locationError.show("This browser can't share a location. The forecast will use Delhi.");
      return;
    }
    locationButton.disabled = true;
    locationButton.textContent = "Finding you…";
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const round = (n) => Math.round(n * 100) / 100;
        location = { lat: round(pos.coords.latitude), lon: round(pos.coords.longitude) };
        locationText.textContent = `📍 Forecast for ${location.lat}, ${location.lon} (rounded to about 1 km).`;
        locationButton.hidden = true;
        locationButton.disabled = false;
        locationButton.textContent = "📍 Use my location";
        clearLocation.hidden = false;
      },
      (err) => {
        locationButton.disabled = false;
        locationButton.textContent = "📍 Use my location";
        locationError.show(err.code === err.PERMISSION_DENIED
          ? "Location permission was refused. That's fine: the forecast will use Delhi."
          : "Couldn't get your location. The forecast will use Delhi.");
      },
      { enableHighAccuracy: false, timeout: 10_000, maximumAge: 600_000 },
    );
  }

  const form = h("form", {
    onsubmit: async (e) => {
      e.preventDefault();
      error.clear();
      await busy(submit, "Creating…", async () => {
        try {
          const { groupId } = await api.createGroup({
            name: name.value.trim(),
            switchOn: switchOn.value,
            tankMinutes: Number(tank.value),
            fullHeatMinutes: Number(heat.value),
            ...(location ? { location } : {}),
          });
          go("join", { code: groupId, created: true });
        } catch (err) {
          error.show(err.message);
        }
      });
    },
  },
    h("label", null, "Group name", name),
    h("div", null,
      h("p", { class: "muted small" }, "Geyser size"),
      h("div", { class: "chips" }, chips),
    ),
    h("label", null, "Geyser switches on at", switchOn),
    h("div", { class: "stack" },
      h("p", { class: "muted small" }, "Where is the geyser? (optional)"),
      locationText, locationButton, clearLocation, locationError,
    ),
    h("details", null,
      h("summary", null, "Fine-tune"),
      h("div", { class: "stack" },
        h("label", null, "Minutes of hot water in a full tank", tank),
        h("label", null, "Minutes to heat a cold tank fully", heat),
      ),
    ),
    error,
    submit,
  );

  app.append(
    h("div", { class: "screen" },
      h("div", { class: "topbar" },
        h("div", { class: "titles" }, h("h1", null, "New geyser")),
        h("button", { class: "icon", type: "button", onclick: () => go("welcome") }, "✕"),
      ),
      h("div", { class: "card" }, form),
    ),
  );
  name.focus();
}
