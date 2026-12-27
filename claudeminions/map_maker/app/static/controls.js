// Builds the settings form from the schema the map maker publishes, so an option added
// in Python (or by a plugin) shows up here without touching this file.

const AUTO = { water: { value: -1, from: 0, text: "auto" }, thrones: { value: 0, from: 1, text: "auto" } };
const LOCK = '<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="3" y="7" width="10" height="7"/><path class="shackle" d="M5 7V5a3 3 0 0 1 6 0v2"/></svg>';
const ERAS = { 1: "Early Age", 2: "Middle Age", 3: "Late Age", early: "Early Age", middle: "Middle Age", late: "Late Age", EA: "Early Age", MA: "Middle Age", LA: "Late Age" };
const FIRST = ["players", "landform", "theme", "style"];      // the choices people reach for, always on top
const NEVER_LOCK = new Set(["name", "nations", "options"]);

const rank = (item) => (FIRST.indexOf(item.key) + 1 || 99);

function make(tag, props = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) k in n ? (n[k] = v) : n.setAttribute(k, v);
  n.append(...kids);
  return n;
}

export class Controls {
  constructor(root, schema, nations) {
    this.schema = schema;
    this.nations = nations;
    this.fields = new Map();
    root.replaceChildren();
    root.removeAttribute("aria-busy");
    const groups = new Map(), front = make("div", { className: "front" });
    root.append(front);
    for (const item of [...schema].sort((a, b) => rank(a) - rank(b))) {
      if (FIRST.includes(item.key)) {
        front.append(this.field(item));
        continue;
      }
      const g = item.advanced ? "Advanced" : item.group || "Other";
      if (!groups.has(g)) {
        const box = make("details", {}, make("summary", {}, g));
        groups.set(g, box);
      }
      groups.get(g).append(this.field(item));
    }
    const adv = groups.get("Advanced");
    groups.delete("Advanced");
    root.append(...groups.values());
    if (nations.length) front.append(this.nationsBox());
    if (adv) root.append(adv);
    const locks = JSON.parse(localStorage.getItem("claudeminions.locks") || '["players","provinces_per_player"]');
    for (const k of locks) this.fields.get(k)?.lock?.setAttribute("aria-pressed", "true");
  }

  defaults() {
    return Object.fromEntries(this.schema.map((s) => [s.key, structuredClone(s.default)]));
  }

  newSeed() {
    return 1 + Math.floor(Math.random() * 2147483000);
  }

  field(item) {
    const id = `opt-${item.key}`, hint = make("p", { className: "hint", id: `${id}-hint` });
    const top = make("div", { className: "top" }, make("label", { className: "name", htmlFor: id }, item.label || item.key));
    const box = make("div", { className: "field" }, top);
    const f = { item };
    const describe = (n) => (n.id = id, n.setAttribute("aria-describedby", hint.id), n);
    hint.textContent = item.help || "";

    if (item.key === "nations" && this.nations.length) {
      f.read = () => this.readNations();
      f.write = (v) => this.writeNations(v);
      box.hidden = true;
    } else if (item.choices && item.type === "list") {
      // Any number of these, in the order the map maker lists them.
      const ticks = item.choices.map((c) => [c.name, make("input", { type: "checkbox", value: c.name, id: `${id}-${c.name}` })]);
      box.setAttribute("role", "group");
      box.setAttribute("aria-label", item.label);
      top.querySelector("label").removeAttribute("for");
      box.append(...item.choices.map((c, i) => make("label", { className: "tick", htmlFor: ticks[i][1].id }, ticks[i][1],
        make("span", {}, make("strong", {}, c.label), c.help ? ` ${c.help}` : ""))));
      f.read = () => ticks.filter(([, t]) => t.checked).map(([name]) => name);
      f.write = (v) => ticks.forEach(([name, t]) => (t.checked = v.includes(name)));
    } else if (item.choices) {
      const sel = describe(make("select", {}, ...item.choices.map((c) => make("option", { value: c.name }, c.label))));
      const say = () => (hint.textContent = item.choices.find((c) => c.name === sel.value)?.help || item.help || "");
      sel.onchange = say;
      box.append(sel);
      f.read = () => sel.value;
      f.write = (v) => { sel.value = v; say(); };
    } else if (item.type === "bool") {
      const check = describe(make("input", { type: "checkbox" }));
      top.append(check);
      f.read = () => check.checked;
      f.write = (v) => (check.checked = v);
    } else if (item.type === "int" || item.type === "float") this.number(item, f, top, box, describe);
    else if (item.type === "str") {
      const input = describe(make("input", { type: "text", maxLength: 60 }));
      box.append(input);
      f.read = () => input.value.trim();
      f.write = (v) => (input.value = v);
    } else {
      const area = describe(make("textarea", { rows: 3, spellcheck: false }));
      box.append(area);
      f.read = () => {
        try { return JSON.parse(area.value || (item.type === "list" ? "[]" : "{}")); } catch { throw new Error(`${item.label}: that is not valid JSON.`); }
      };
      f.write = (v) => (area.value = JSON.stringify(v));
    }
    if (!NEVER_LOCK.has(item.key)) {
      f.lock = make("button", { type: "button", className: "lock", title: "Lock: Surprise me will leave this alone" });
      f.lock.innerHTML = LOCK;
      f.lock.setAttribute("aria-label", `Lock ${item.label}`);
      f.lock.setAttribute("aria-pressed", "false");
      f.lock.onclick = () => {
        f.lock.setAttribute("aria-pressed", f.lock.getAttribute("aria-pressed") !== "true");
        localStorage.setItem("claudeminions.locks", JSON.stringify(this.locked()));
      };
      top.prepend(f.lock);
    }
    box.append(hint);
    this.fields.set(item.key, f);
    f.write(item.default);
    return box;
  }

  number(item, f, top, box, describe) {
    const auto = AUTO[item.key], min = auto ? auto.from : item.min, step = item.step || (item.type === "int" ? 1 : 0.1);
    const num = describe(make("input", { type: "number", min, max: item.max, step: item.type === "int" ? 1 : "any", required: true }));
    const ranged = item.max !== undefined && item.max - min < 1000;
    const slide = ranged ? make("input", { type: "range", min, max: item.max, step, tabIndex: -1, ariaHidden: "true" }) : null;
    let tick = null;
    if (auto) {
      tick = make("input", { type: "checkbox" });
      top.append(make("label", { className: "auto" }, tick, auto.text));
      tick.onchange = () => {
        num.disabled = slide.hidden = tick.checked;
        if (!tick.checked && num.value === "") num.value = slide.value;
      };
    }
    top.append(num);
    if (slide) {
      slide.oninput = () => (num.value = slide.value);
      num.oninput = () => (slide.value = num.value);
      box.append(slide);
    } else if (item.key === "seed") {
      num.style.width = "112px";
      const roll = make("button", { type: "button" }, "New");
      roll.setAttribute("aria-label", "New random seed");
      roll.onclick = () => (num.value = this.newSeed());
      top.append(roll);
    }
    f.read = () => {
      if (tick?.checked) return auto.value;
      const v = Number(num.value);
      if (num.value.trim() === "" || !Number.isFinite(v)) throw new Error(`${item.label}: enter a number.`);
      if (item.type === "int" && !Number.isInteger(v)) throw new Error(`${item.label}: use a whole number.`);
      return v;
    };
    f.write = (v) => {
      const isAuto = auto && v < auto.from;
      if (tick) { tick.checked = isAuto; num.disabled = slide.hidden = isAuto; }
      num.value = isAuto ? "" : item.type === "float" ? +Number(v).toFixed(3) : v;
      if (slide && !isAuto) slide.value = v;
    };
  }

  // -- nations: choose an age, then a nation for each capital ----------------------
  nationsBox() {
    const eras = [...new Set(this.nations.map((n) => n.era))];
    this.era = make("select", { id: "nation-era" }, make("option", { value: "" }, "Any nations"),
      ...eras.map((e) => make("option", { value: String(e) }, ERAS[e] || String(e))));
    this.rows = make("div");
    this.era.onchange = () => this.paintNations([]);
    this.nationField = make("div", { className: "field" },
      make("div", { className: "top" }, make("label", { className: "name", htmlFor: "nation-era" }, "Nations")), this.era,
      make("p", { className: "hint" }, "Naming the nations gives each one the home terrain it needs."), this.rows);
    queueMicrotask(() => document.getElementById("opt-players")?.closest(".field")
      .addEventListener("input", () => this.era.value && this.paintNations(this.picked())));
    return this.nationField;
  }

  picked() {
    return [...this.rows.querySelectorAll("select")].map((s) => Number(s.value));
  }

  paintNations(chosen) {
    if (!this.era.value) return this.rows.replaceChildren();
    const pool = this.nations.filter((n) => String(n.era) === this.era.value);
    let count = 0;
    try { count = Math.min(24, this.fields.get("players").read()); } catch { return; }
    const used = new Set(chosen);
    const fill = pool.filter((n) => !used.has(n.id)).sort(() => Math.random() - 0.5);
    this.rows.replaceChildren(...Array.from({ length: count }, (_, i) => {
      const value = chosen[i] ?? fill.pop()?.id ?? pool[0].id;
      const sel = make("select", { id: `nation-${i}` }, ...pool.map((n) =>
        make("option", { value: n.id, selected: n.id === value }, n.home && n.home !== "land" ? `${n.name} (${n.home})` : n.name)));
      return make("div", { className: "nation-row" }, make("label", { htmlFor: sel.id }, `Player ${i + 1}`), sel);
    }));
  }

  readNations() {
    if (!this.era?.value) return [];
    const got = this.picked();
    if (new Set(got).size !== got.length) throw new Error("Nations: two players have the same nation.");
    return got;
  }

  writeNations(ids) {
    if (!this.era) return;
    const first = this.nations.find((n) => n.id === ids[0]);
    this.era.value = first ? String(first.era) : "";
    this.paintNations(ids);
  }

  // -- whole form --------------------------------------------------------------------
  read() {
    return Object.fromEntries([...this.fields].map(([k, f]) => [k, f.read()]));
  }

  write(config) {
    for (const [k, f] of this.fields) if (k in config && k !== "nations") f.write(config[k]);
    if (config.nations) this.fields.get("nations")?.write(config.nations);
  }

  locked() {
    return [...this.fields].filter(([, f]) => f.lock?.getAttribute("aria-pressed") === "true").map(([k]) => k);
  }
}
