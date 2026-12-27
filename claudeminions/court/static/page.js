"use strict";
// Shared by all parts of the page: making elements, asking the server, and drawing again without losing what somebody is typing.
const page = (() => {
  const h = (tag, props = {}, ...inner) => { const el = document.createElement(tag); for (const [k, v] of Object.entries(props)) k in el ? (el[k] = v) : el.setAttribute(k, v); el.append(...inner.filter((x) => x !== null && x !== undefined)); return el; };
  const el = (id) => document.getElementById(id);
  // every tab is one player: the key stays in the tab, and in the part of the address that is never sent
  let key = new URLSearchParams(location.hash.slice(1)).get("seat") || sessionStorage.getItem("seat") || "";
  function sit(value) { key = value; if (value) { sessionStorage.setItem("seat", value); history.replaceState(null, "", `#seat=${value}`); } else { sessionStorage.removeItem("seat"); history.replaceState(null, "", location.pathname); } }

  async function ask(what, data = {}) {
    const r = await fetch(`/api/${what}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Seat": key }, body: JSON.stringify(data) });
    const out = await r.json();
    if (!r.ok) throw Object.assign(new Error(out.error || "That did not work."), { code: r.status });
    return out;
  }
  let after = () => {};
  async function act(op, data = {}) {
    try { await ask("do", { op, ...data }); notice(""); await after(); return true; } catch (e) { notice(e.message); return false; }
  }
  function notice(text) { el("notice").textContent = text; el("notice").hidden = !text; }

  const field = (root, name) => [...root.querySelectorAll("[data-keep]")].find((x) => x.dataset.keep === name);
  function draw(root, ...nodes) {
    const kept = [...root.querySelectorAll("[data-keep]")].map((x) => [x.dataset.keep, x.value]), on = root.contains(document.activeElement) ? document.activeElement : null, name = on?.dataset.keep, spot = on?.selectionStart;
    const open = [...root.querySelectorAll("details[open]")].map((d) => d.id), top = root.scrollTop;
    root.replaceChildren(...nodes.filter(Boolean));
    for (const [k, v] of kept) { const x = field(root, k); if (x && (x.tagName !== "SELECT" || [...x.options].some((o) => o.value === v))) x.value = v; }
    for (const id of open) if (id && el(id)) el(id).open = true;
    root.scrollTop = top;
    const x = name && field(root, name);
    if (x) { x.focus(); if (x.tagName === "INPUT" && x.type === "text") x.setSelectionRange(spot, spot); }
  }
  const pick = (keep, label, rows) => { const s = h("select", { "aria-label": label }, ...rows.map(([value, text]) => h("option", { value, textContent: text }))); s.dataset.keep = keep; return s; };
  const line = (keep, label, hint, max = 400) => { const i = h("input", { type: "text", maxLength: max, placeholder: hint, "aria-label": label }); i.dataset.keep = keep; return i; };
  const button = (text, run, props = {}) => h("button", { type: "button", textContent: text, onclick: run, ...props });
  return { h, el, ask, act, notice, draw, pick, line, button, sit, seated: () => key, onchange: (f) => { after = f; } };
})();
