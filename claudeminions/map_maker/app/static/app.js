import { MapView, BORDER_WORDS, loadImage, loadLabels } from "./map.js";
import { Controls } from "./controls.js";
import { Replay, badge } from "./replay.js";
import { el } from "./dom.js";

const $ = (id) => document.getElementById(id);

async function api(path, body) {
  let res;
  try {
    res = await fetch(path, body === undefined ? {} :
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch {
    throw new Error("The map maker is not answering. Its window may have been closed: start map-maker.bat again and reload this page.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `The map maker answered with an error (${res.status}).`);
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
  ["World below", "Caves, hell and the void, joined by gates", { players: 6, cave_players: 1, underworld: true, landform: "highlands", realms: ["hell", "void"] }],
];

let controls, map, replay, wars = [], warHint = "", rerolls = {}, world = null, planeIndex = 0, season = "summer", worlds = [], loading = 0;
const labelCache = new Map(), finished = new Set();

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
  return n || `Player ${i + 1}`;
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
  localStorage.setItem("claudeminions.config", JSON.stringify(config));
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

// A war runs in a corner of the map so you can keep looking around; other work covers the map.
async function follow(job) {
  const corner = job.kind === "war";
  setBusy(true, corner);
  $("stop").hidden = job.kind === "check";
  $("stop").onclick = $("war-stop").onclick = () => api(`/api/job/${job.id}/cancel`, {}).catch(() => {});
  try {
    while (job.state === "running") {
      $("ring").style.strokeDasharray = `${job.progress * 100} 100`;
      $("war-progress").value = job.progress;
      const text = `${job.message}, ${Math.round(job.seconds)} s`, line = $(corner ? "war-message" : "work-message");
      if (line.textContent !== text) line.textContent = text;
      await new Promise((r) => setTimeout(r, 250));
      job = await api(`/api/job/${job.id}`);
    }
    return job;
  } finally {
    setBusy(false);
  }
}

function setBusy(on, corner = false) {
  $("working").hidden = !on || corner;
  $("war-status").hidden = !on || !corner;
  for (const id of ["forge", "surprise"]) $(id).disabled = on;
  $("forge").textContent = on && !corner ? "Forging" : "Forge world";
  $("ring").style.strokeDasharray = "0 100";
  $("work-message").textContent = $("war-message").textContent = "";
}

// -- wars ----------------------------------------------------------------------------
const WARS = {
  simulation: ["Watch a land-grab simulation", "Twelve peaceful turns by the map maker's own rules, not the game's"],
  real: ["Play out a real AI war", "Dominions 6 plays 30 turns without its window. About two minutes"],
};

async function war(kind) {
  const id = world.id, name = world.name;
  try {
    if (!world.wars.includes(kind)) {
      const done = await follow(await api(`/api/world/${id}/war/${kind}`, {}));
      if (done.state === "cancelled") return toast("The war was called off.");
      if (done.state === "failed") throw new Error(done.error);
      if (world.id !== id) return toast(`The war for ${name} is ready. Open that world to watch it.`);
      world.wars.push(kind);
    }
    const log = await api(`/api/world/${id}/war/${kind}`);
    await sketched;                      // nobody wants a war on a blank table
    if (world.id === id) startReplay(log);
  } catch (err) {
    trouble("The war could not be played out", err);
  }
}

function startReplay(log) {
  showProvince(-1);
  document.body.classList.add("replaying");
  $("war-panel").hidden = false;
  $("verdict-body").hidden = $("history").hidden = true;
  replay.open(log, world.planes);
}

function endReplay() {
  document.body.classList.remove("replaying");
  $("war-panel").hidden = true;
  $("verdict-body").hidden = false;
  $("history").hidden = !worlds.length;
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
    replay.close();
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
  planeIndex = map.planeIndex = index;
  paintBar();
  if (!labelCache.has(key)) labelCache.set(key, loadLabels(`/api/world/${key}/labels`));
  if (labelCache.size > 8) labelCache.delete(labelCache.keys().next().value);
  try {
    const labels = await labelCache.get(key);
    if (world.id !== id || planeIndex !== index) return;
    map.image = null;
    map.setPlane(world.planes[index], labels);
    replay.paintMap();
    showProvince(select, select >= 0);
  } catch (err) {
    labelCache.delete(key);
    return trouble("The map could not be shown", err);
  }
  await paintMap();
}

let sketched = Promise.resolve();       // settles once the current map has a picture

// A quick draft first, then the finished painting swapped in when it is ready.
async function paintMap() {
  const id = world.id, plane = planeIndex, want = season, base = `/api/world/${id}/${plane}`;
  const current = () => world.id === id && planeIndex === plane && season === want;
  const status = (text) => { $("painting").textContent = text; $("painting").hidden = !text; };
  let ready;
  sketched = new Promise((r) => (ready = r));
  try {
    if (!finished.has(`${base}/${want}`)) {
      status(want === "winter" ? "Letting the snow fall" : "Sketching the map");
      const draft = await loadImage(`${base}/draft_${want}`);
      if (!current()) return;
      map.setImage(draft);
      ready();
      status("Painting the fine detail");
      await new Promise((r) => setTimeout(r, 600));       // do not start on a world that was only glanced at
      if (!current()) return;
    }
    const image = await loadImage(`${base}/${want}`);
    finished.add(`${base}/${want}`);
    if (current()) map.setImage(image);
  } catch (err) {
    if (current()) trouble("The map could not be painted", err);
  } finally {
    ready();
    if (current()) status("");
  }
}

function setSeason(next) {
  season = next;
  paintBar();
  paintMap();
}

function paintBar() {
  for (const b of document.querySelectorAll("[data-season]")) {
    b.setAttribute("aria-pressed", b.dataset.season === (world.planes[planeIndex].cave ? "" : season));
    b.disabled = world.planes[planeIndex].cave || (b.dataset.season === "winter" && !world.config.winter);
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
  box.replaceChildren(...[
    el("button", { type: "button", class: "close quiet", "aria-label": "Close province", onclick: () => { showProvince(-1); $("map").focus(); } }, "Close"),
    el("h3", {}, p.name), el("p", { class: "hint" }, `${terrainWords(p)}, province ${i + 1}`),
    traits.length ? el("p", {}, traits.join(". ") + ".") : null,
    p.wall ? el("p", {}, "Nothing can enter.") : el("dl", {},
      el("dt", {}, "Gold"), el("dd", {}, `${pct(p.gold)} of ordinary plains`),
      el("dt", {}, "Resources"), el("dd", {}, `${pct(p.resources)} of ordinary plains`),
      p.region >= 0 && el("dt", {}, "Closest to"), p.region >= 0 && el("dd", {}, playerName(p.region))),
    ...(p.guards || []).map((g) => el("p", {}, `Guarded by ${g.leader ? `${g.leader}, ` : ""}${g.kind}, with ${g.units.map(([n, kind]) => `${n} ${kind}`).join(", ")}. `,
      el("span", { class: "hint" }, `Roughly a match for ${g.power} heavy infantry, which is our estimate.`))),
    ...(p.sites || []).map((s) => el("p", {}, el("strong", {}, s.name), `: ${s.gives}.`)),
    ...p.gates.map((g) => el("button", { type: "button", onclick: () => showPlane(g.plane, g.province) },
      `Take the gate to ${world.planes[g.plane].provinces[g.province].name}`)),
    near.length ? el("h3", { style: "margin-top:10px" }, "Borders") : null,
    el("ul", {}, near.map(([j, k]) => el("li", {}, el("button", { type: "button", onclick: () => showProvince(j, true) },
      plane.provinces[j].name, el("span", {}, BORDER_WORDS[k] || k))))),
  ].filter(Boolean));
}

// -- verdict ------------------------------------------------------------------------------
const BALANCE_WORDS = { good: "The starts look even on paper.", fair: "Someone looks behind on paper.", poor: "Lopsided on paper. Consider forging again." };
const INTEREST_WORDS = { good: "Plenty to fight over.", fair: "Some variety, few surprises.", poor: "A plain battlefield." };

function score(label, value, words) {
  const g = grade(value);
  return el("div", { class: "score" }, el("h3", {}, label), el("b", { class: g }, String(Math.round(value))),
    el("div", { class: `meter ${g}` }, el("i", { style: `width:${value}%` })), el("p", {}, words[g]));
}

function paintVerdict() {
  const r = world.report, out = [el("h2", {}, world.name), world.description && el("p", { class: "lore" }, world.description),
    world.config.theme === "mingled" && world.theme && el("p", { class: "hint" }, `Theme: ${world.theme}`)];
  if (!r) out.push(el("p", { class: "callout" }, `This world has no score. ${world.report_error}`));
  else {
    out.push(el("div", { class: "scores" }, score("Balance", r.balance, BALANCE_WORDS), score("Interest", r.interest, INTEREST_WORDS)),
      el("p", { class: "hint" }, "Balance is our estimate from the map's features. Test games have not shown that it predicts who does well."));
    if (r.hard_failures.length) {
      out.push(el("div", { class: "callout bad" }, el("strong", {}, "Do not play this one as it is"),
        el("ul", {}, r.hard_failures.map((t) => el("li", {}, t)))));
    }
    if (r.worst_player) out.push(el("div", { class: "callout" }, el("strong", {}, "Weakest start on paper"), el("p", {}, r.worst_player.reason)));
  }
  out.push(actions(), arenaPanel(world.arena));
  if (r) out.push(playerTable(r), metricList(r, "balance", "Balance in detail"), metricList(r, "interest", "Interest in detail"));
  const notes = [...world.notes, ...(r?.warnings || [])];
  if (notes.length) out.push(el("details", { open: true }, el("summary", {}, "Notes from the map maker"), el("ul", {}, notes.map((n) => el("li", {}, n)))));
  $("verdict-body").replaceChildren(...out.filter(Boolean));
  $("verdict").scrollTop = 0;
}

function playerTable(r) {
  const worst = r.worst_player?.player;
  const head = ["Player", "Start", "Turn 12 lands", "Throne", "Rival"];
  const tips = ["", "Our estimate of the start from map features; 100% is this map's average", "Provinces a steady expander holds by turn 12",
    "Marches to the nearest throne", "Marches to the nearest rival capital"];
  const num = (v) => (v === null || v === undefined ? "none" : Number(v).toFixed(1).replace(/\.0$/, ""));
  return el("div", {}, el("table", {},
    el("caption", { class: "hint", style: "text-align:left;padding-bottom:4px" }, "Pick a player to see their capital."),
    el("thead", {}, el("tr", {}, head.map((h, i) => el("th", { scope: "col", title: tips[i] }, h)))),
    el("tbody", {}, r.players.map((p) => el("tr", { class: p.player === worst ? "worst" : "" },
      el("td", {}, el("button", { type: "button", onclick: () => goTo(p.plane, p.province) },
        badge(p.player), playerName(p.player))),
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
  install.onclick = busy(install, "Painting and installing, up to a minute", async () => {
    const { path: where } = await api(`${path}/install`, {});
    toast(`Installed. Look for ${where.split(/[\\/]/).pop()} when you create a game.`);
  });
  const fetchFile = async (url, fallback) => {
    const res = await fetch(url);
    if (!res.ok) throw new Error((await res.json()).error);
    download(await res.blob(), /filename="(.+)"/.exec(res.headers.get("Content-Disposition"))?.[1] || fallback);
  };
  const save = el("button", { type: "button" }, "Download as zip");
  save.onclick = busy(save, "Painting and packing, up to a minute", () => fetchFile(`${path}/download`, "map.zip"));
  const names = el("input", { type: "checkbox" });
  const poster = el("button", { type: "button" }, "Save a poster");
  poster.onclick = busy(poster, "Painting the poster", () =>
    fetchFile(`${path}/${planeIndex}/poster_${world.planes[planeIndex].cave ? "summer" : season}${names.checked ? "_names" : ""}`, "poster.png"));
  const share = el("button", { type: "button", onclick: () => copy(world.code) }, "Copy share code");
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
  const battles = wars.map((kind) => el("button", { type: "button", title: WARS[kind][1], onclick: () => war(kind) }, WARS[kind][0]));
  const { thrones, points } = world.setup;
  return el("div", { class: "actions" }, install, battles,
    warHint && el("p", { class: "hint" }, `A real AI war is not possible yet. ${warHint}`), check, save, share,
    el("div", { class: "pair" }, poster, el("label", {}, names, "with names")), reuse, rerollButtons(), el("p", { class: "hint" },
    `In the game, choose Create World, then Loaded map. Set thrones to ${thrones} and ascension points to ${points}, or the game adds extra thrones of its own. If it offers an Underground Layout, choose None, or it adds a random cave plane.`));
}

// Shown only once the generator says which parts it can roll on their own.
function rerollButtons() {
  const parts = Object.entries(rerolls);
  if (!parts.length) return null;
  return el("fieldset", { class: "rerolls" }, el("legend", {}, "Keep this world, reroll its"), parts.map(([part, label]) =>
    el("button", { type: "button", onclick: async () => {
      try {
        controls.write(await api("/api/reroll", { config: world.config, part }));
        forge();
      } catch (err) { trouble("That could not be rerolled", err); }
    } }, label)));
}

// Shown only when the computer has actually played this map against itself.
function arenaPanel(a) {
  if (!a?.rows?.length) return null;
  return el("div", { class: "arena" }, el("h3", {}, "Trial games"), el("p", {}, a.headline), el("ul", {}, a.rows.map((r) =>
    el("li", {}, `${playerName(r.player)}: ${r.wins} of ${r.games} won. ${r.note || ""}`))));
}

function showCheck(res, button) {
  const ok = res.ok, text = [res.message, ...res.warnings].join(" ");
  button.parentElement.querySelector(".callout")?.remove();
  button.after(el("div", { class: ok || res.steps.length ? "callout" : "callout bad", role: "status" }, el("strong", {}, ok ? "The game accepted it" : res.steps.length ? "One thing to do first" : "Not confirmed"), el("p", {}, text),
    res.steps.length ? el("ol", {}, res.steps.map((s) => el("li", {}, s))) : null));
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
  $("history").hidden = !worlds.length || Boolean(replay.data);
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
      el("div", { class: "versus" }, two.map((w) => el("figure", { style: "margin:0" }, el("img", { src: `/api/world/${w.id}/0/draft_summer`, alt: `Map of ${w.name}` })))),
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
  const box = $("config-text"), full = $("config-full");
  const bad = (err) => { $("config-error").textContent = err.message; $("config-error").hidden = false; };
  $("open-config").onclick = async () => {
    $("config-error").hidden = true;
    box.value = full.textContent = "";
    $("config-dialog").showModal();
    try {
      const { code, settings } = await api("/api/share", { config: controls.read() });
      box.value = code;
      full.textContent = JSON.stringify(settings, null, 2);
      box.select();
    } catch (err) { bad(err); }
  };
  $("config-use").onclick = async () => {
    try {
      controls.write(await api("/api/read", { text: box.value }));
      $("config-dialog").close();
      toast("Settings loaded. Press Forge world to build it.");
    } catch (err) { bad(err); }
  };
  $("config-copy").onclick = () => copy(box.value, box);
  $("config-save").onclick = () => download(new Blob([full.textContent], { type: "application/json" }), "dominions-world.json");
  $("config-open").onclick = () => $("config-file").click();
  $("config-file").onchange = async (e) => {
    const file = e.target.files[0];
    if (file) box.value = await file.text();
    e.target.value = "";
  };
  for (const b of document.querySelectorAll("[data-close]")) b.onclick = () => b.closest("dialog").close();
}

async function copy(text, field) {
  try {
    await navigator.clipboard.writeText(text);
    toast("Copied.");
  } catch {
    if (field) { field.focus(); field.select(); toast("Press Ctrl+C to copy."); } else toast(text);
  }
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
  replay = new Replay(map, { bar: $("war-bar"), panel: $("war-panel"), goTo, onClose: endReplay });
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
    wars = state.wars;
    warHint = state.war_hint;
    rerolls = state.rerolls;
    controls = new Controls($("controls"), schema, nations);
    try {
      const saved = JSON.parse(localStorage.getItem("claudeminions.config"));
      if (saved) controls.write((await api("/api/share", { config: saved })).settings);
    } catch { /* an old or broken save is not worth a complaint */ }
    $("presets").replaceChildren(...PRESETS.map(([name, text, set]) => el("button", {
      type: "button", onclick: () => { controls.write({ ...controls.defaults(), ...set, seed: controls.newSeed() }); forge(); },
    }, el("strong", {}, name), el("span", {}, text))));
    $("forge").disabled = $("surprise").disabled = false;
    await refreshShelf();
    if (state.job?.kind === "war") {         // reloaded mid-war: show the world, keep following
      if (worlds.length) openWorld(worlds[0].id);
      const done = await follow(state.job);
      if (done.state === "failed") throw new Error(done.error);
      if (done.state === "done" && world?.id === done.result.world) {
        if (!world.wars.includes(done.result.kind)) world.wars.push(done.result.kind);
        war(done.result.kind);
      }
    } else if (state.job) {
      const done = await follow(state.job);
      await refreshShelf();
      if (done.kind === "forge" && done.state === "done") await openWorld(done.result);
    } else if (worlds.length) await openWorld(worlds[0].id);
  } catch (err) {
    $("controls").replaceChildren(el("p", {}, "The options could not be read."));
    trouble("The map maker did not start properly", err);
  }
}

start();
