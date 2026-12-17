import { api } from "../api.js";
import { saveSession } from "../session.js";
import { busy, errorLine, h } from "../ui.js";

export function joinScreen(app, params, go) {
  const code = h("input", {
    required: true, placeholder: "GEY-XXXX", autocapitalize: "characters",
    autocomplete: "off", value: params.code || "",
  });
  const name = h("input", { required: true, maxlength: 30, placeholder: "Your name" });
  const doneBy = h("input", { type: "time", required: true, value: "08:30" });
  const error = errorLine();
  const submit = h("button", { type: "submit" }, "Join");

  // If the name is taken, it's probably you on a second phone.
  const itsMe = h("button", { type: "button", class: "secondary", hidden: true, onclick: continueAsMe },
    "That's me, continue");

  const cleanCode = () => code.value.trim().toUpperCase();

  async function continueAsMe() {
    await busy(itsMe, "Checking…", async () => {
      try {
        const group = await api.getGroup(cleanCode());
        if (!group.members.some((m) => m.name === name.value.trim())) {
          throw new Error("Couldn't find that name in the group.");
        }
        saveSession(cleanCode(), name.value.trim());
        go("today");
      } catch (err) {
        error.show(err.message);
      }
    });
  }

  const form = h("form", {
    onsubmit: async (e) => {
      e.preventDefault();
      error.clear();
      itsMe.hidden = true;
      await busy(submit, "Joining…", async () => {
        try {
          await api.join(cleanCode(), name.value.trim(), doneBy.value);
          saveSession(cleanCode(), name.value.trim());
          go("today");
        } catch (err) {
          error.show(err.message);
          if (err.status === 409) itsMe.hidden = false;
        }
      });
    },
  },
    h("label", null, "Group code", code),
    h("label", null, "Your name", name),
    h("label", null, "I need to be done showering by", doneBy),
    error,
    submit,
    itsMe,
  );

  app.append(
    h("div", { class: "screen" },
      h("div", { class: "topbar" },
        h("div", { class: "titles" }, h("h1", null, "Join a geyser")),
        h("button", { class: "icon", type: "button", onclick: () => go("welcome") }, "✕"),
      ),
      params.created && h("div", { class: "notice" },
        h("p", null, "Group created! Share this code with everyone who uses the geyser:"),
        h("div", { class: "code" }, params.code),
        h("p", { class: "muted small" }, "Now add yourself below."),
      ),
      h("div", { class: "card" }, form),
    ),
  );
  (params.code ? name : code).focus();
}
