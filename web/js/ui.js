// A tiny helper for building page elements without a framework.
//
//   h("button", { class: "secondary", onclick: () => ... }, "Click me")
//
// Text is always added as text (never as HTML), so names typed by other
// people can't inject anything into the page.

export function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (key.startsWith("on") && typeof value === "function") {
      el.addEventListener(key.slice(2), value);
    } else if (key === "class") {
      el.className = value;
    } else if (value === true) {
      el.setAttribute(key, "");
    } else if (value !== false && value != null) {
      el.setAttribute(key, value);
    }
  }
  for (const child of children.flat()) {
    if (child == null || child === false) continue;
    el.append(child instanceof Node ? child : String(child));
  }
  return el;
}

/** An error line that can be shown or hidden. */
export function errorLine() {
  const el = h("p", { class: "error", hidden: true });
  el.show = (message) => { el.textContent = message; el.hidden = false; };
  el.clear = () => { el.textContent = ""; el.hidden = true; };
  return el;
}

/** Disable a button while an async action runs, then restore it. */
export async function busy(button, label, action) {
  const original = button.textContent;
  button.disabled = true;
  button.textContent = label;
  try {
    return await action();
  } finally {
    button.disabled = false;
    button.textContent = original;
  }
}
