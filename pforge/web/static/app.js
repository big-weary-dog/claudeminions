import { MapView, BORDER_WORDS, loadImage, loadLabels, playerColour } from "./map.js";
import { Controls } from "./controls.js";

const $ = (id) => document.getElementById(id);

// Small element builder. Text always goes in as text, never as markup.
export function el(tag, props = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k in node && k !== "list") node[k] = v;
    else node.setAttribute(k, v);
  }
  node.append(...kids.flat().filter((x) => x !== null && x !== undefined && x !== false));
  return node;
}

async function api(path, body) {
  let res;
  try {
    res = await fetch(path, body === undefined ? {} :
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch {
    throw new Error("The forge is not answering. Its window may have been closed: start forge.bat again and reload this page.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `The forge answered with an error (${res.status}).`);
  return data;
}

const TERRAIN = {
  plains: "Plains", farm: "Farmland", forest: "Forest", highland: "Highlands", mountain: "Mountains", swamp: "Swamp",
  waste: "Wasteland", sea: "Sea", deep: "Deep sea", kelp: "Kelp forest", gorge: "Sea gorge", cave: "Cave",
  cave_forest: "Fungal forest", cave_highland: "Cave highlands", cave_swamp: "Drip cave", cave_waste: "Crystal waste",
  cave_wall: "Solid rock",
};
const PRESETS = [
  ["Six-way war", "Six nations, one throne each, continents", { players: 6 }],
  ["Duel", "Two players, mirrored and quick", { players: 2, provinces_per_player: 12, symmetry: "twin", landform: "rift", layout: "two_fronts" }],
  ["Drowned war", "Eight nations, two of them underwater", { players: 8, water_players: 2, landform: "archipelago", theme: "drowned_coast" }],
  ["World below", "Surface and caves, joined by gates", { players: 6, cave_players: 1, underworld: true, landform: "highlands" }],
];

let controls, map, world = null, planeIndex = 0, season = "summer", worlds = [], loading = 0;
const labelCache = new Map();

// -- small helpers -------------------------------------------------------------
let toastTimer;
function toast(text) {
  $("toast").textContent = text;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), 5000);
}

function trouble(title, err) {
  $("trouble-title").textContent = title;
  $("trouble-text").textContent = err.message || String(err);
  $("trouble").hidden = false;
}

const grade = (v) => (v >= 70 ? "good" : v >= 45 ? "fair" : "poor");
const pct = (v) => `${Math.round(v * 100)}%`;
const playerName = (i) => {
  const n = world.players[i]?.nation;
  return n ? `${i + 1}. ${n}` : `Player ${i + 1}`;
};

// -- forging ----------------------------------------------------------------------
async function forge() {
  $("form-error").hidden = true;
  $("trouble").hidden = true;
  let config;
  try {
    config = controls.read();
  } catch (err) {
    return formError(err);
  }
  localStorage.setItem("pforge.config", JSON.stringify(config));
  try {
    const job = await api("/api/forge", { config });
    const done = await follow(job);
    if (done.state === "done") {
      await refreshShelf();
      await openWorld(done.result);
    } else if (done.state === "failed") trouble("The forging failed", new Error(done.error));
    else toast("Forging stopped.");
  } catch (err) {
    formError(err);
  }
}

function formError(err) {
  $("form-error").textContent = err.message;
  $("form-error").hidden = false;
}

async function follow(job) {
  setBusy(true);
  $("stop").hidden = job.kind === "check";
  $("stop").onclick = () => api(`/api/job/${job.id}/cancel`, {}).catch(() => {});
  try {
    while (job.state === "running") {
      $("ring").style.strokeDasharray = `${job.progress * 100} 100`;
      const text = `${job.message}, ${Math.round(job.seconds)} s`;
      if ($("work-message").textContent !== text) $("work-message").textContent = text;
      await new Promise((r) => setTimeout(r, 250));
      job = await api(`/api/job/${job.id}`);
    }
    return job;
  } finally {
    setBusy(false);
  }
}

function setBusy(on) {
  $("working").hidden = !on;
  for (const id of ["forge", "surprise"]) $(id).disabled = on;
  $("forge").textContent = on ? "Forging" : "Forge world";
  $("ring").style.strokeDasharray = "0 100";
  $("work-message").textContent = "";
}

async function surprise() {
  $("form-error").hidden = true;
  try {
    controls.write(await api("/api/surprise", { config: controls.read(), locked: controls.locked() }));
  } catch (err) {
    return formError(err);
  }
  forge();
}

// -- showing a world -----------------------------------------------------------------
async function openWorld(id) {
  const ticket = ++loading;
  try {
    const next = await api(`/api/world/${id}`);
    if (ticket !== loading) return;
    world = next;
    planeIndex = 0;
    if (!world.config.winter) season = "summer";
    $("empty").hidden = true;
    $("bar").hidden = false;
    showProvince(-1);
    paintBar();
    paintVerdict();
    paintShelf();
    await showPlane(0);
  } catch (err) {
    trouble("That world would not open", err);
  }
}

async function showPlane(index, select = -1) {
  const id = world.id, key = `${id}/${index}`;
  planeIndex = index;
  paintBar();
  if (!labelCache.has(key)) labelCache.set(key, loadLabels(`/api/world/${key}/labels`));
  if (labelCache.size > 8) labelCache.delete(labelCache.keys().next().value);
  try {
    const [labels, image] = await Promise.all([labelCache.get(key), loadImage(`/api/world/${key}/${season}`)]);
    if (world.id !== id || planeIndex !== index) return;
    map.image = image;
    map.setPlane(world.planes[index], labels);
    showProvince(select, select >= 0);
  } catch (err) {
    labelCache.delete(key);
    trouble("The map could not be shown", err);
  }
}

async function setSeason(next) {
  const id = world.id, plane = planeIndex, before = season;
  season = next;
  paintBar();
  map.canvas.style.cursor = "progress";
  try {
    const image = await loadImage(`/api/world/${id}/${plane}/${next}`);
    if (world.id === id && planeIndex === plane && season === next) map.setImage(image);
  } catch (err) {
    season = before;
    paintBar();
    trouble("That season could not be painted", err);
  } finally {
    map.canvas.style.cursor = "";
  }
}

function paintBar() {
  for (const b of document.querySelectorAll("[data-season]")) {
    b.setAttribute("aria-pressed", b.dataset.season === season);
    b.disabled = b.dataset.season === "winter" && !world.config.winter;
  }
  $("planes").replaceChildren(...(world.planes.length < 2 ? [] : world.planes.map((p, i) =>
    el("button", { type: "button", "aria-pressed": i === planeIndex, onclick: () => showPlane(i) }, p.name))));
}

// -- province card ----------------------------------------------------------------------
function terrainWords(p) {
  const size = { "-1": "small ", 1: "large " }[p.size] || "";
  const base = TERRAIN[p.terrain] || p.terrain;
  return size ? size[0].toUpperCase() + size.slice(1) + base.toLowerCase() : base;
}

function showProvince(i, centre = false) {
  const box = $("province");
  if (map.plane) map.select(i, centre);
  box.hidden = i < 0;
  if (i < 0) return;
  const plane = world.planes[planeIndex], p = plane.provinces[i];
  const traits = [
    p.start !== null && `Capital of ${playerName(p.start)}`, p.throne && "Holds a throne", p.many_sites && "Rich in magic sites",
    p.fresh && "Fresh water", p.warmer && "Warmer than its surroundings",
    p.colder && "Colder than its surroundings",
  ].filter(Boolean);
  const near = plane.borders.filter(([a, b]) => a === i || b === i).map(([a, b, k]) => [a === i ? b : a, k])
    .filter(([j]) => !plane.provinces[j].wall);
  box.replaceChildren(
    el("button", { type: "button", class: "close quiet", "aria-label": "Close province", onclick: () => { showProvince(-1); $("map").focus(); } }, "Close"),
    el("h3", {}, p.name), el("p", { class: "hint" }, `${terrainWords(p)}, province ${i + 1}`),
    traits.length ? el("p", {}, traits.join(". ") + ".") : null,
    p.wall ? el("p", {}, "Nothing can enter.") : el("dl", {},
      el("dt", {}, "Gold"), el("dd", {}, `${pct(p.gold)} of ordinary plains`),
      el("dt", {}, "Resources"), el("dd", {}, `${pct(p.resources)} of ordinary plains`),
      p.region >= 0 && el("dt", {}, "Closest to"), p.region >= 0 && el("dd", {}, playerName(p.region))),
    ...p.gates.map((g) => el("button", { type: "button", onclick: () => showPlane(g.plane, g.province) },
      `Take the gate to ${world.planes[g.plane].provinces[g.province].name}`)),
    near.length ? el("h3", { style: "margin-top:10px" }, "Borders") : null,
    el("ul", {}, near.map(([j, k]) => el("li", {}, el("button", { type: "button", onclick: () => showProvince(j, true) },
      plane.provinces[j].name, el("span", {}, BORDER_WORDS[k] || k))))),
  );
}

// -- verdict ------------------------------------------------------------------------------
const BALANCE_WORDS = { good: "Fair enough for a serious game.", fair: "Playable, but someone starts behind.", poor: "Lopsided. Forge again for a serious game." };
const INTEREST_WORDS = { good: "Plenty to fight over.", fair: "Some variety, few surprises.", poor: "A plain battlefield." };

function score(label, value, words) {
  const g = grade(value);
  return el("div", { class: "score" }, el("h3", {}, label), el("b", { class: g }, String(Math.round(value))),
    el("div", { class: `meter ${g}` }, el("i", { style: `width:${value}%` })), el("p", {}, words[g]));
}

function paintVerdict() {
  const r = world.report, out = [el("h2", {}, world.name), world.description && el("p", { class: "lore" }, world.description)];
  if (!r) out.push(el("p", { class: "callout" }, `This world has no score. ${world.report_error}`));
  else {
    out.push(el("div", { class: "scores" }, score("Balance", r.balance, BALANCE_WORDS), score("Interest", r.interest, INTEREST_WORDS)));
    if (r.hard_failures.length) {
      out.push(el("div", { class: "callout bad" }, el("strong", {}, "Do not play this one as it is"),
        el("ul", {}, r.hard_failures.map((t) => el("li", {}, t)))));
    }
    if (r.worst_player) out.push(el("div", { class: "callout" }, el("strong", {}, "Worst start"), el("p", {}, r.worst_player.reason)));
  }
  out.push(actions());
  if (r) out.push(playerTable(r), metricList(r, "balance", "Balance in detail"), metricList(r, "interest", "Interest in detail"));
  const notes = [...world.notes, ...(r?.warnings || [])];
  if (notes.length) out.push(el("details", { open: true }, el("summary", {}, "Notes from the forge"), el("ul", {}, notes.map((n) => el("li", {}, n)))));
  $("verdict-body").replaceChildren(...out.filter(Boolean));
  $("verdict").scrollTop = 0;
}

function playerTable(r) {
  const worst = r.worst_player?.player;
  const head = ["Player", "Start", "Turn 12 lands", "Throne", "Rival"];
  const tips = ["", "Overall strength of the start; 100% is this map's average", "Provinces a steady expander holds by turn 12",
    "Marches to the nearest throne", "Marches to the nearest rival capital"];
  const num = (v) => (v === null || v === undefined ? "none" : Number(v).toFixed(1).replace(/\.0$/, ""));
  return el("div", {}, el("table", {},
    el("caption", { class: "hint", style: "text-align:left;padding-bottom:4px" }, "Pick a player to see their capital."),
    el("thead", {}, el("tr", {}, head.map((h, i) => el("th", { scope: "col", title: tips[i] }, h)))),
    el("tbody", {}, r.players.map((p) => el("tr", { class: p.player === worst ? "worst" : "" },
      el("td", {}, el("button", { type: "button", onclick: () => goTo(p.plane, p.province) },
        el("span", { class: "chip", style: `background:${playerColour(p.player).css}` }), playerName(p.player))),
      el("td", {}, pct(p.standing)), el("td", {}, num(p.provinces_by_turn?.at(-1))), el("td", {}, num(p.nearest_throne)),
      el("td", {}, num(p.nearest_rival)))))));
}

function goTo(plane, province) {
  if (plane === planeIndex) showProvince(province, true);
  else showPlane(plane, province);
}

function metricList(r, axis, title) {
  const items = r.metrics.filter((m) => m.axis === axis).sort((a, b) => a.score - b.score);
  return el("details", {}, el("summary", {}, title), items.map((m) => {
    const v = m.score * 100;
    return el("div", { class: "metric" }, el("div", { class: "line" }, el("span", {}, m.label), el("b", { class: grade(v) }, `${Math.round(v)}`)),
      m.detail && el("p", {}, m.detail));
  }));
}

function actions() {
  const busy = (button, text, work) => async () => {
    const was = button.textContent;
    button.disabled = true;
    button.textContent = text;
    try {
      await work();
    } catch (err) {
      trouble("That did not work", err);
    } finally {
      button.disabled = false;
      button.textContent = was;
    }
  };
  const id = world.id, path = `/api/world/${id}`;
  const install = el("button", { type: "button", class: "main" }, "Install into Dominions 6");
  install.onclick = busy(install, "Installing", async () => {
    const { path: where } = await api(`${path}/install`, {});
    toast(`Installed. Look for ${where.split(/[\\/]/).pop()} when you create a game.`);
  });
  const save = el("button", { type: "button" }, "Download as zip");
  save.onclick = busy(save, "Packing the map", async () => {
    const res = await fetch(`${path}/download`);
    if (!res.ok) throw new Error((await res.json()).error);
    const name = /filename="(.+)"/.exec(res.headers.get("Content-Disposition"))?.[1] || "map.zip";
    download(await res.blob(), name);
  });
  const check = el("button", { type: "button" }, "Test it in the real game");
  check.onclick = async () => {
    try {
      const job = await follow(await api(`${path}/check`, {}));
      if (job.state === "failed") throw new Error(job.error);
      showCheck(job.result, check);
    } catch (err) {
      trouble("The game could not test this map", err);
    }
  };
  const reuse = el("button", { type: "button", onclick: () => { controls.write(world.config); toast("Settings copied to the left."); } }, "Use this world's settings");
  return el("div", { class: "actions" }, install, save, check, reuse);
}

function showCheck(res, button) {
  const ok = res.ok ?? res.passed ?? res.success;
  const text = res.message || res.detail || res.reason || (ok ? "Dominions 6 loaded the map." : "Dominions 6 did not finish loading the map.");
  button.parentElement.querySelector(".callout")?.remove();
  button.after(el("div", { class: ok ? "callout" : "callout bad", role: "status" }, el("strong", {}, ok ? "The game accepted it" : "Not confirmed"), el("p", {}, String(text))));
}

function download(blob, name) {
  const a = el("a", { href: URL.createObjectURL(blob), download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}

// -- history ----------------------------------------------------------------------------------
async function refreshShelf() {
  worlds = (await api("/api/worlds")).reverse();
  paintShelf();
}

function paintShelf() {
  const picked = new Set([...document.querySelectorAll("#shelf input:checked")].map((i) => i.value));
  $("history").hidden = !worlds.length;
  $("shelf").replaceChildren(...worlds.map((w) => el("li", {},
    el("button", { type: "button", class: "open", "aria-current": w.id === world?.id, title: `${w.name}, seed ${w.seed}`, onclick: () => openWorld(w.id) },
      el("img", { src: `/api/world/${w.id}/0/thumb`, alt: "" }), el("span", {}, w.name),
      el("span", { class: "nums" }, w.balance === null ? "not scored" : `Bal ${Math.round(w.balance)}, Int ${Math.round(w.interest)}`)),
    el("input", { type: "checkbox", value: w.id, checked: picked.has(w.id), "aria-label": `Compare ${w.name}`, title: "Pick for comparison", onchange: comparePicked }))));
  comparePicked();
}

function comparePicked(e) {
  const on = [...document.querySelectorAll("#shelf input:checked")];
  if (on.length > 2 && e) on.find((i) => i !== e.target).checked = false;
  $("compare").disabled = on.length < 2;
}

async function compare() {
  try {
    const ids = [...document.querySelectorAll("#shelf input:checked")].map((i) => i.value).slice(0, 2);
    const two = await Promise.all(ids.map((i) => api(`/api/world/${i}`)));
    const names = Object.fromEntries(controls.schema.map((s) => [s.key, s.label]));
    const row = (label, vals, cls = "") => el("tr", { class: cls }, el("th", { scope: "row" }, label), vals.map((v) => el("td", {}, String(v))));
    const show = (v) => (v === true ? "on" : v === false ? "off" : typeof v === "object" ? JSON.stringify(v) : v);
    const get = (w, k) => (w.report ? Math.round(w.report[k]) : "not scored");
    const weakest = (w) => (w.report?.worst_player ? `Player ${w.report.worst_player.player + 1}, ${pct(w.report.worst_player.standing)}` : "unknown");
    const diff = Object.keys(two[0].config).filter((k) => JSON.stringify(two[0].config[k]) !== JSON.stringify(two[1].config[k]));
    $("compare-body").replaceChildren(
      el("div", { class: "versus" }, two.map((w) => el("figure", { style: "margin:0" }, el("img", { src: `/api/world/${w.id}/0/summer`, alt: `Map of ${w.name}` })))),
      el("table", {}, el("tbody", {}, row("World", two.map((w) => w.name)), row("Balance", two.map((w) => get(w, "balance")), "main"),
        row("Interest", two.map((w) => get(w, "interest")), "main"), row("Weakest start", two.map(weakest)),
        diff.map((k) => row(names[k] || k, two.map((w) => show(w.config[k])))))));
    $("compare-dialog").showModal();
  } catch (err) {
    trouble("Those worlds could not be compared", err);
  }
}

// -- settings as text -------------------------------------------------------------------------------
function wireConfigDialog() {
  const box = $("config-text"), bad = (err) => { $("config-error").textContent = err.message; $("config-error").hidden = false; };
  $("open-config").onclick = () => {
    $("config-error").hidden = true;
    try { box.value = JSON.stringify(controls.read(), null, 2); } catch { box.value = ""; }
    $("config-dialog").showModal();
  };
  $("config-use").onclick = async () => {
    try {
      let data;
      try { data = JSON.parse(box.value); } catch { throw new Error("That text is not a complete set of settings. Copy all of it, from { to }."); }
      controls.write(await api("/api/validate", { config: data }));
      $("config-dialog").close();
      toast("Settings loaded. Press Forge world to build it.");
    } catch (err) { bad(err); }
  };
  $("config-copy").onclick = async () => {
    try { await navigator.clipboard.writeText(box.value); toast("Copied."); } catch { box.select(); toast("Press Ctrl+C to copy."); }
  };
  $("config-save").onclick = () => download(new Blob([box.value], { type: "application/json" }), "pantokrator-world.json");
  $("config-open").onclick = () => $("config-file").click();
  $("config-file").onchange = async (e) => {
    const file = e.target.files[0];
    if (file) box.value = await file.text();
    e.target.value = "";
  };
  for (const b of document.querySelectorAll("[data-close]")) b.onclick = () => b.closest("dialog").close();
}

// -- start ----------------------------------------------------------------------------------------------
async function start() {
  map = new MapView($("map"), {
    onPick: (i) => world && showProvince(i),
    onHover: (i) => {
      $("hover").hidden = i < 0 || !world;
      if (i < 0 || !world) return;
      const p = world.planes[planeIndex].provinces[i];
      $("hover").textContent = p.wall ? "Solid rock" : `${p.name}: ${terrainWords(p).toLowerCase()}`;
    },
  });
  $("settings").onsubmit = (e) => { e.preventDefault(); forge(); };
  $("surprise").onclick = surprise;
  $("compare").onclick = compare;
  $("trouble-close").onclick = () => ($("trouble").hidden = true);
  $("zoom-in").onclick = () => map.zoom(1.4);
  $("zoom-out").onclick = () => map.zoom(1 / 1.4);
  $("zoom-fit").onclick = () => map.plane && map.fit();
  for (const b of document.querySelectorAll("[data-season]")) b.onclick = () => setSeason(b.dataset.season);
  for (const b of document.querySelectorAll("[data-layer]")) {
    b.onclick = () => {
      const on = b.getAttribute("aria-pressed") !== "true";
      b.setAttribute("aria-pressed", on);
      map.setLayer(b.dataset.layer, on);
    };
  }
  wireConfigDialog();
  try {
    const [schema, nations, state] = await Promise.all([api("/api/schema"), api("/api/nations"), api("/api/state")]);
    controls = new Controls($("controls"), schema, nations);
    try {
      const saved = JSON.parse(localStorage.getItem("pforge.config"));
      if (saved) controls.write(await api("/api/validate", { config: saved }));
    } catch { /* an old or broken save is not worth a complaint */ }
    $("presets").replaceChildren(...PRESETS.map(([name, text, set]) => el("button", {
      type: "button", onclick: () => { controls.write({ ...controls.defaults(), ...set, seed: controls.newSeed() }); forge(); },
    }, el("strong", {}, name), el("span", {}, text))));
    $("forge").disabled = $("surprise").disabled = false;
    await refreshShelf();
    if (state.job) {
      const done = await follow(state.job);
      await refreshShelf();
      if (done.kind === "forge" && done.state === "done") await openWorld(done.result);
    } else if (worlds.length) await openWorld(worlds[0].id);
  } catch (err) {
    $("controls").replaceChildren(el("p", {}, "The options could not be read."));
    trouble("The forge did not start properly", err);
  }
}

start();
