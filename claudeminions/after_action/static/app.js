"use strict";
// Everything around the map. The address says what is open, so that every place can be linked:
//   #month=7&land=40&card=59&show=gold&truth=1&plane=1, or #month=7&battle=2&replay=1 for the second battle before month 7
// A card is "59" for a commander, "59.0.131" for the Spire Horns in the commander's first squad, "at40.131" for those without a leader in land 40,
// "kind.131" for the type alone, "kind.418c" for the type as a commander and "fight.3" for what the fourth type did in the open battle.
const files = {}, waiting = {}, asked = {};
function keep(name, data) { files[name] = data; waiting[name]?.(); if (name === "game") begin(); }

const el = (id) => document.getElementById(id), game = () => files.game;
let at = {}, now = null, opened = false, painted = 0;

function h(tag, more, ...inside) {                                  // an element: h("b", { class: "x", onclick }, "text", another)
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(more || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) e[k] = v; else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...inside.flat(9).filter((x) => x !== null && x !== undefined && x !== false && x !== ""));
  return e;
}
const month = (n) => files[`month_${n}`];
const load = (name) => asked[name] ||= new Promise((done, fail) => {      // each file is loaded once, whoever asks
  if (name.startsWith("data/")) waiting[name.slice(5)] = done;
  document.head.append(h("script", { src: `${name}.js`, onload: name.startsWith("data/") ? null : done, onerror: () => { delete asked[name]; fail(Error(`${name}.js is missing`)); } }));
});
const need = (n) => load(`data/month_${n}`);
const go = (change) => {
  const next = Object.fromEntries(Object.entries({ ...Object.fromEntries(new URLSearchParams(location.hash.slice(1))), ...change }).filter(([, v]) => v));
  if (!next.battle) delete next.replay;
  location.hash = Object.entries(next).map(([k, v]) => `${k}=${v}`).join("&");
};
const turn = (month) => go({ month, battle: 0, card: at.card?.startsWith("fight.") ? 0 : at.card });      // a battle belongs to its month
const number = (n) => n < 0 ? `−${(-n).toLocaleString("en")}` : n.toLocaleString("en");
const big = (word) => word ? word[0].toUpperCase() + word.slice(1) : "";
const landName = (n) => game().lands[n]?.name || `Province ${n}`;
const nation = (n) => n > 4 ? game().nations[n]?.name || `Nation ${n}` : "Independents";
const card = (kind, chief) => (chief && game().cards[`${kind}c`]) || game().cards[kind] || game().cards[`${kind}c`] || { name: "Unknown", weapons: [], armour: [], marks: [], has: {} };
const men = (c) => c.squads.flatMap((s) => s.men);
const wide = () => innerWidth > 820;

// small parts

const picture = (kind, cls = "") => h("img", { src: `units/${kind}.png`, alt: "", class: cls, loading: "lazy", onerror: (e) => { e.target.style.visibility = "hidden"; } });
const gem = (path, n) => h("span", { class: "gem", title: path }, h("i", { class: path }), n);
const place = (n, text) => h("a", { class: "to", href: "#", onclick: (e) => { e.preventDefault(); e.stopPropagation(); toLand(n); } }, text || landName(n));
const toLand = (n) => { go({ land: n, show: 0, battle: 0, card: 0 }); chart.go(n, room()); };
const heading = (title, under, close) => h("header", {}, h("div", {}, h("h2", {}, title), under ? h("p", {}, under) : ""), h("button", { class: "close", "aria-label": "Close", onclick: () => go({ [close]: 0 }) }, "✕"));

function troop(kind, count, id, chief = false, cls = "") {          // a type as its picture with a number, as in the army screen
  return h("button", { class: `troop ${cls}`, title: card(kind, chief).name, onclick: () => go({ card: id || `kind.${kind}${chief ? "c" : ""}` }) }, h("span", { class: "pic" }, picture(kind)), count === null ? "" : h("b", {}, count));
}
function byKind(list) {
  const out = new Map();
  for (const m of list) out.set(m[0], [...(out.get(m[0]) || []), m]);
  return [...out].sort((a, b) => b[1].length - a[1].length);
}
const magic = (levels) => Object.entries(levels || {}).map(([p, n]) => gem(p, n));
const ordered = (c) => c.to ? [`${c.order === "sneak" ? "Sneaks to " : attacks(c) ? "Attacks " : "Marches to "}`, place(c.to)] : now.over ? "" : big(c.order);
const attacks = (c) => c.order !== "sneak" && now.lands[c.to]?.holder !== game().nation;

function table(columns, rows, first = 0) {                          // columns: [title, value to sort by, what to show]; a click on a title sorts
  let by = first, down = columns[first].number;
  const body = h("tbody"), head = h("tr");
  const draw = () => {
    head.replaceChildren(...columns.map((c, i) => h("th", { class: `${c.number ? "n" : ""} ${i === by ? down ? "down" : "up" : ""}` }, h("button", { onclick: () => { down = i === by ? !down : Boolean(c.number); by = i; draw(); } }, c.title))));
    const value = columns[by].value, sorted = [...rows].sort((a, b) => { const x = value(a), y = value(b); return (typeof x === "string" ? x.localeCompare(y) : (x ?? -1e9) - (y ?? -1e9)) * (down ? -1 : 1); });
    body.replaceChildren(...sorted.map((r) => h("tr", { onclick: r.go && (() => r.go()) }, columns.map((c) => h("td", { class: c.number ? "n" : "" }, (c.show || c.value)(r) ?? "")))));
  };
  draw();
  return h("div", { class: "scroll" }, h("table", { class: rows[0]?.go ? "rows" : "" }, h("thead", {}, head), body));
}

// the bar on top and the lists

function bar() {
  const g = now.gold, i = game().months.indexOf(now.month), last = game().months.length - 1;
  const step = (by, text, name) => h("button", { class: "step", disabled: !game().months[i + by], "aria-label": name, onclick: () => turn(game().months[i + by]) }, text);
  const pick = h("select", { "aria-label": "Month", onchange: (e) => turn(e.target.value) }, game().months.map((m) => h("option", { value: m, selected: m === now.month }, `Month ${m}`)));
  el("bar").replaceChildren(
    h("div", { class: "when" }, step(-1, "◀", "The month before"), pick, step(1, "▶", "The next month")),
    h("strong", { class: "who" }, nation(game().nation)),
    h("button", { class: "money", title: "Gold: what came in and what it was spent on", onclick: () => go({ show: at.show === "gold" ? 0 : "gold", battle: 0, card: 0 }) },
      h("i", { class: "coin" }), h("b", {}, number(g.start)), g.income ? h("span", { class: "in" }, `+${number(g.income)}`) : "", g.upkeep ? h("span", { class: "out" }, number(-g.upkeep)) : "",
      now.over ? "" : h("span", { class: "left" }, `${number(g.left)} left`)),
    h("button", { class: "study", title: "Research", onclick: () => go({ show: at.show === "research" ? 0 : "research", battle: 0, card: 0 }) }, now.research.plan[0] ? `${now.research.plan[0]} ${now.research.levels[now.research.plan[0]] + 1}` : "Research"),
    h("div", { class: "gems", title: "Magic gems" }, Object.entries(now.gems).map(([p, n]) => gem(p, n))),
    i === last && now.over ? h("em", {}, "The recording ends here") : "");
  const told = now.messages.filter((m) => m.sort !== "scouting").length;
  el("lists").replaceChildren(...[["messages", `Messages ${told}`], ["lands", "Provinces"], ["commanders", "Commanders"], ["armies", "Armies"], ["recruits", "Recruits"], ["battles", `Battles ${now.battles.length}`]].map(([key, text]) =>
    h("button", { class: at.show === key || key === "battles" && at.battle ? "on" : "", onclick: () => go({ show: at.show === key ? 0 : key, battle: 0, card: 0 }) }, text)),
    game().planes.length > 1 && h("button", { onclick: () => { chart.turn((chart.plane + 1) % game().planes.length); } }, chart.plane ? "Surface" : "Caves") || "");
}

const paint = () => {
  const holder = {}, marks = {}, marches = new Map();
  for (const n of Object.keys(game().lands)) marks[n] = { name: landName(n) };
  for (const [n, l] of Object.entries(now.lands)) {
    if (l.holder !== null) holder[n] = l.holder;
    Object.assign(marks[n] ||= {}, { fort: l.fort, lab: l.lab, temple: l.temple, throne: l.throne, building: l.building && !l.fort ? l.months || 1 : 0 });
  }
  for (const c of now.commanders.filter((c) => c.at)) {
    const m = marks[c.at];
    m.chiefs = (m.chiefs || 0) + 1;
    m.men = (m.men || 0) + men(c).length;
    if (!c.to) continue;
    const key = `${c.at}>${c.to}`, way = marches.get(key) || { from: c.at, to: c.to, men: 0, attack: attacks(c), hidden: true };
    way.men += men(c).length;
    way.hidden &&= c.order === "sneak";
    marches.set(key, way);
  }
  for (const [n, list] of Object.entries(now.loose)) if (marks[n].chiefs) marks[n].men += list.length; else Object.assign(marks[n], { chiefs: 1, men: list.length });
  for (const b of now.battles) (marks[b.land] ||= {}).battle = b.winner === game().nation ? "won" : "lost";
  chart.show({ holder, me: game().nation, marks, marches: [...marches.values()] });
};

// a province

const WORDS = { turmoil: ["Turmoil", "Order"], sloth: ["Sloth", "Productivity"], cold: ["Cold", "Heat"], death: ["Death", "Growth"], misfortune: ["Misfortune", "Luck"], drain: ["Drain", "Magic"] };
const fact = (name, value, title) => value === undefined || value === null || value === "" ? "" : h("div", { title }, h("dt", {}, name), h("dd", {}, value));

function province(n) {
  const l = now.lands[n] || {}, land = game().lands[n], own = l.holder === game().nation, r = l.raise;
  const here = now.commanders.filter((c) => c.at === n), loose = now.loose[n] || [], truth = now.truth?.[n];
  const owner = l.holder === undefined || l.holder === null ? "Nobody has told us who holds it" : n === now.home && own ? `Capital of ${nation(l.holder)}` : nation(l.holder);
  const all = here.reduce((sum, c) => sum + men(c).length, 0) + loose.length;
  return [
    heading(landName(n), `${owner} · ${big(land.ground)}`, "land"),
    now.battles.filter((b) => b.land === n).map((b) => h("section", { class: "fought" }, h("h3", {}, "Battle at the start of this month"), inShort(b))),
    h("dl", { class: "facts" },
      fact("Income", l.income, "Gold a month, before upkeep"), fact("Resources", r ? r.arms[1] : l.ground), fact("Recruitment", r && `about ${r.points[1]}`, "Recruitment points a month. Worked out, not told by the game"),
      fact("Unrest", l.unrest), fact("Population", l.population && number(l.population)), fact("Defence", l.defence),
      fact("Dominion", l.strength ? `${l.strength}${l.faith === game().nation ? "" : ` of ${nation(l.faith)}`}` : own ? "none" : undefined),
      fact("Throne", l.throne && `${l.throne} ${l.throne === 1 ? "point" : "points"}`)),
    l.scales && Object.keys(l.scales).length ? h("p", { class: "scales" }, Object.entries(l.scales).map(([k, v]) => h("span", {}, `${WORDS[k][v > 0 ? 0 : 1]} ${Math.abs(v)}`))) : "",
    h("p", { class: "built" }, [l.fort && "Fort", l.building && `Fort being built, month ${(l.months || 0) + 1}`, l.lab && "Laboratory", l.temple && "Temple"].filter(Boolean).map((x) => h("span", {}, x)),
      (l.sites || []).map((s) => h("span", { class: "site" }, s.name, " ", Object.entries(s.gems).map(([p, k]) => gem(p, k)), s.gold ? ` +${s.gold} gold` : ""))),
    here.length || loose.length ? h("section", {}, h("h3", {}, "Army", all ? h("small", {}, `${all} ${all === 1 ? "soldier" : "soldiers"}`) : ""), here.sort((a, b) => men(b).length - men(a).length).map(chief),
      loose.length ? h("div", { class: "chief" }, h("h4", {}, "Without a leader"), h("div", { class: "troops" }, byKind(loose).map(([k, m]) => troop(k, m.length, `at${n}.${k}`)))) : "") : "",
    r && r.commanders.length + r.troops.length ? h("section", {}, h("h3", {}, "Recruiting"), recruits(r)) : "",
    !own && (l.scouted || truth) ? h("section", {}, h("h3", {}, truth && at.truth ? "Who really stands there" : "What the scouts say",
      truth ? h("button", { class: "switch", onclick: () => go({ truth: at.truth ? 0 : 1 }) }, at.truth ? "Show the scouts' report" : "Show the truth") : ""),
      truth && at.truth ? [h("p", {}, `${truth.reduce((s, [, k]) => s + k, 0)} independents, leaders among them.`), h("div", { class: "troops" }, truth.map(([k, many]) => troop(k, many)))]
        : l.scouted ? [h("p", {}, l.scouted.text), h("div", { class: "troops" }, l.scouted.kinds.map((k) => troop(k, null)))] : h("p", {}, "No scout has reported on this province.")) : "",
    !own && !l.scouted && !truth && !here.length ? h("p", { class: "quiet" }, "Nothing is known of who stands there.") : ""];
}

function chief(c) {
  return h("div", { class: "chief" },
    h("div", { class: "lead" }, troop(c.kind, null, String(c.id), true), h("div", {}, h("h4", {}, c.name, " ", h("small", {}, card(c.kind, true).name)), h("p", {}, ordered(c), " ", magic(c.magic)))),
    c.squads.map((s, i) => h("div", { class: "squad" }, h("div", { class: "troops" }, byKind(s.men).map(([k, m]) => troop(k, m.length, `${c.id}.${i}.${k}`))), h("p", {}, plan(s)))));
}
const plan = (s) => `${s.order === "none" ? "No battle orders" : big(s.order)}${s.target !== "none" ? `, ${s.target}` : ""} · ${s.formation}`;

function recruits(r) {
  const some = (which) => [...r.commanders.map((x) => [...x, true]), ...r.troops.map((x) => [...x, false])].filter((x) => x[which]).map((x) => troop(x[0], x[which], "", x[3], x[3] ? "gold" : ""));
  const soon = some(1), later = some(2);
  return [soon.length ? [h("p", {}, r.sure ? "There next month" : "Should be there next month"), h("div", { class: "troops" }, soon)] : "", later.length ? [h("p", {}, "Have to wait"), h("div", { class: "troops dim" }, later)] : "",
    h("p", { class: "quiet" }, `Resources ${of(r.arms)} · recruitment points about ${of(r.points)} · commander points ${of(r.places)}${r.holy[0] ? ` · holy points ${of(r.holy)}` : ""}`)];
}
const of = ([asked, have]) => `${number(Math.min(asked, have))} of ${number(have)}`;

// a battle

const SIDES = ["attacker", "defender"];
const enemies = (b) => b.sides.attacker.nation === game().nation ? SIDES : [...SIDES].reverse();       // our side first
const sideName = (b, side) => nation(b.sides[side].nation);
const add = (list, value) => list.reduce((n, x) => n + (value(x) || 0), 0);
const beside = (t) => t.rider_of !== null;                           // a mount or crew, which goes with its rider
const typeName = (t) => t.commander || t.name;
const typeNote = (t) => t.commander ? t.name : t.guard ? `${t.guard < t.start ? `${t.guard} of them ` : ""}province defence` : beside(t) ? "mount or crew" : t.start ? "" : "came in the battle, or a leader without a name in the log";
const face = (t, act) => t.kind ? h("button", { class: "troop tiny", title: t.name, onclick: act }, h("span", { class: "pic" }, picture(t.kind))) : "";
const outcome = (b) => b.winner === null ? "Nobody won" : `${nation(b.winner)} won`;
const battleLand = (b) => b.land ? place(b.land) : "A place the log does not name";
const HOW = { missiles: "arrows and other missiles", "": "not known how" };
const byWhom = (b, d) => d.by !== null ? `${typeName(b.types[d.by])}${b.types[d.by].side === b.types[d.to].side ? " (own side)" : ""}` : HOW[d.how] ?? d.how;
const sum = (rows, key) => rows.some((d) => d[key] !== null) || !rows.length ? add(rows, (d) => d[key]) : null;       // nothing when nobody knows
const column = (b, title, key, value = (x) => x[key]) => ({ title: b.sure[key] ? title : `${title}, about`, number: 1, value, show: (x) => value(x) === null ? "?" : h("span", { class: value(x) ? "" : "none" }, number(value(x))) });
const measured = (b) => b.deeds.some((d) => d.damage !== null);

function numbers(b, side) {                                         // of one army: went in, died, fled, killed. Riders count once
  const own = b.types.filter((t) => t.side === side), men = own.filter((t) => !beside(t)), ids = new Set(own.map((t) => t.id));
  const foes = new Set(b.types.filter((t) => t.side !== side && !beside(t)).map((t) => t.id));
  return { start: add(men, (t) => t.start), died: add(men, (t) => t.died), fled: add(men, (t) => t.fled), kills: add(b.deeds.filter((d) => ids.has(d.by) && foes.has(d.to)), (d) => d.kills) };
}
function score(b) {
  const cell = (n, word) => h("div", {}, h("b", {}, number(n)), h("span", {}, word));
  return h("div", { class: "score" }, enemies(b).map((side) => { const n = numbers(b, side); return h("div", { class: b.sides[side].nation === game().nation ? "ours" : "" }, h("h4", {}, sideName(b, side), " ", h("small", {}, side)),
    h("div", { class: "counts" }, cell(n.start, "went in"), cell(n.died, "died"), cell(n.fled, "fled"), cell(n.kills, "killed"))); }));
}
const inShort = (b) => h("div", {}, h("p", {}, h("b", {}, outcome(b)), ` after ${b.rounds} rounds`), score(b), h("button", { class: "open", onclick: () => go({ battle: now.battles.indexOf(b) + 1, show: 0, card: 0 }) }, "See the battle"));

function most(b, rows, few = 2) {                                  // "Militia 8, Archer 3": the first few with the most kills
  const by = new Map();
  for (const d of rows) if (d.kills) by.set(byWhom(b, d), (by.get(byWhom(b, d)) || 0) + d.kills);
  const all = [...by].sort((x, y) => y[1] - x[1]);
  return all.slice(0, few).map(([name, n]) => `${name} ${n}`).join(", ") + (all.length > few ? ` and ${all.length - few} more` : "");
}
const orders = (s) => `${s.order === "none" ? "No orders" : big(s.order)}${s.target !== "none" ? `, ${s.target}` : ""}`;

function army(b, side) {
  const rows = b.types.filter((t) => t.side === side && (t.start || t.died || b.deeds.some((d) => d.by === t.id && d.kills))).map((t) => ({ t, k: t.kind ? card(t.kind, Boolean(t.commander)) : {}, did: b.deeds.filter((d) => d.by === t.id),
    by: b.deeds.filter((d) => d.to === t.id), told: [...new Set(b.squads.filter((s) => s.chief === t.id || s.men.some(([id]) => id === t.id)).map((s) => orders(s)))], go: () => go({ card: `fight.${t.id}` }) }));
  rows.sort((x, y) => Boolean(x.t.commander) - Boolean(y.t.commander) || beside(x.t) - beside(y.t) || y.t.start - x.t.start);
  const stat = (title, key) => ({ title, number: 1, value: (x) => x.k[key] });
  return h("section", { class: "army" }, h("h3", {}, h("span", {}, sideName(b, side), " ", h("small", {}, side))), table([
    { title: "Who", value: (x) => rows.indexOf(x), show: (x) => h("span", { class: "who-is" }, face(x.t), h("span", {}, typeName(x.t), typeNote(x.t) && h("small", {}, typeNote(x.t)))) },
    { title: "Went in", number: 1, value: (x) => x.t.start, show: (x) => x.t.start || "" }, { title: "Died", number: 1, value: (x) => x.t.died, show: (x) => h("span", { class: x.t.died ? "out" : "none" }, x.t.died) },
    { title: "Fled", number: 1, value: (x) => x.t.fled, show: (x) => h("span", { class: x.t.fled ? "" : "none" }, x.t.fled) }, column(b, "Killed", "kills", (x) => sum(x.did, "kills")),
    measured(b) && column(b, "Damage", "damage", (x) => sum(x.did, "damage")), measured(b) && column(b, "Suffered", "damage", (x) => sum(x.by, "damage")), { title: "Died to", value: (x) => most(b, x.by), show: (x) => h("div", { class: "killers" }, most(b, x.by)) }, stat("Health", "health"), stat("Prot.", "protection"), stat("Att.", "attack"), stat("Def.", "defence"),
    { title: "Weapons", value: (x) => (x.k.weapons || []).map((w) => w.name).join(", ") }, { title: "Orders", value: (x) => x.told.join("; "), show: (x) => x.told.map((o) => h("div", {}, o)) }].filter(Boolean), rows));
}
function against(b, side) {                                         // type against type: the damage, and how many it killed
  const what = measured(b) ? "damage" : "kills", hurt = b.deeds.filter((d) => d.by !== null && b.types[d.by].side === side && (d[what] || d.kills)), own = (d) => b.types[d.to].side === side;
  const order = (key, hurt) => [...new Set(hurt.map((d) => d[key]))].map((id) => ({ t: b.types[id], n: sum(hurt.filter((d) => d[key] === id), what) })).sort((x, y) => y.n - x.n).map((x) => x.t);
  const chief = (d) => !own(d) && b.types[d.to].commander;
  const foes = [...new Set(order("to", hurt.filter((d) => !own(d) && !chief(d))).map((f) => f.name))].map((title) => ({ title, it: (d) => !own(d) && !chief(d) && b.types[d.to].name === title }))
    .concat(hurt.some(chief) ? { title: "Leaders", it: chief } : [], hurt.some(own) ? { title: "Own side", it: own } : []);
  const dead = b.sides[side].nation === game().nation ? "in" : "out";
  if (!hurt.length) return "";
  return h("section", { class: "army" }, h("h4", {}, `What ${sideName(b, side)} did`), table([{ title: "Who", value: (x) => typeName(x.t), show: (x) => h("span", { class: "who-is" }, face(x.t), typeName(x.t)) },
    ...foes.map((f) => { const to = (x, key) => sum(x.did.filter(f.it), key);
      return { title: f.title, number: 1, value: (x) => to(x, what), show: (x) => { const n = to(x, what), killed = to(x, "kills"); return !n && !killed ? "" : what === "kills" ? n : [number(n), killed ? h("small", { class: f.it === own ? "out" : dead }, ` ${killed} killed`) : ""]; } }; })],
    order("by", hurt).map((t) => ({ t, did: hurt.filter((d) => d.by === t.id), go: () => go({ card: `fight.${t.id}` }) })), 1));
}
function spells(b, casts, who = true) {                             // each spell of each caster, and what it did
  const by = new Map();
  for (const c of casts) by.set(`${c.by} ${c.spell}`, [...(by.get(`${c.by} ${c.spell}`) || []), c]);
  const rows = [...by.values()].map((all) => ({ all, t: b.types[all[0].by], hit: all.some((c) => c.targets?.length) || all[0].effect === "damage", go: who ? () => go({ card: `fight.${all[0].by}` }) : undefined }));
  const told = casts.some((c) => c.targets), all = (x, key) => x.hit ? add(x.all, (c) => add(c.targets || [], (t) => t[key])) : -1;
  const did = (title, key) => ({ title, number: 1, value: (x) => all(x, key), show: (x) => x.hit ? number(all(x, key)) : "" });
  return table([who && { title: "Who", value: (x) => typeName(x.t), show: (x) => h("span", { class: "who-is" }, face(x.t), h("span", {}, typeName(x.t), h("small", {}, sideName(b, x.t.side)))) },
    { title: "Spell", value: (x) => x.all[0].spell, show: (x) => h("span", { class: "who-is" }, h("span", {}, x.all[0].spell, h("small", {}, x.all[0].effect))) }, { title: "Cast", number: 1, value: (x) => x.all.length },
    who && { title: "In rounds", value: (x) => [...new Set(x.all.map((c) => c.round))].join(", ") }, ...(told ? [did("Hits", "count"), did("Resisted", "resisted"), did("Damage", "damage"), did("Killed", "kills")] : [])].filter(Boolean), rows, who ? 2 : 1);
}

function field(b) {                                                 // the field from above, as both armies were told to stand
  const spots = [], TILE = [9.6, 12.5];                             // one tile on the field, in parts of its width and height
  for (const s of [...b.squads].filter((s) => s.men.length).sort((x, y) => add(y.men, (m) => m[1]) - add(x.men, (m) => m[1]))) {
    const x = s.x, want = s.y * 2, free = (y) => y > 7 && y < 93 && !spots.some((p) => Math.abs(p.x - x) < TILE[0] && Math.abs(p.y - y) < TILE[1]);
    let y = Math.max(8, Math.min(92, want));
    for (let k = 0; k < 40 && !free(y); k++) y = want + (k % 2 ? -1 : 1) * Math.ceil((k + 1) / 2) * 3;       // those told to stand on one spot stand side by side
    spots.push({ s, x, y });
  }
  return h("div", { class: "field", "aria-label": "The field from above" }, h("span", { class: "left-side" }, `${sideName(b, "attacker")} ▸`), h("span", { class: "right-side" }, `◂ ${sideName(b, "defender")}`),
    spots.map(({ s, x, y }) => { const many = add(s.men, (m) => m[1]), t = b.types[s.men[0][0]];
      return h("button", { class: `${b.sides[s.side].nation === game().nation ? "ours" : "foes"}`, style: `left:${x}%;top:${y}%`, title: `${s.men.map(([id, n]) => `${n} ${b.types[id].name}`).join(", ")}\n${orders(s)}${s.formation === "none" ? "" : ` · ${s.formation}`}`, onclick: () => go({ card: `fight.${t.id}` }) }, t.kind ? picture(t.kind) : "", h("b", {}, many)); }));
}
function lineup(b, side) {
  const all = b.squads.filter((s) => s.side === side), chiefs = all.filter((s) => s.chief !== null), loose = all.filter((s) => s.chief === null && s.under === null);
  const squad = (s) => h("div", { class: "squad" }, h("div", { class: "troops" }, s.men.map(([id, n]) => b.types[id].kind ? troop(b.types[id].kind, n, `fight.${id}`, false, "small") : h("span", {}, `${n} ${b.types[id].name}`))), h("p", {}, orders(s), s.formation === "none" ? "" : ` · ${s.formation}`));
  return h("div", {}, h("h4", {}, sideName(b, side)), chiefs.map((c) => { const t = b.types[c.chief]; return h("div", { class: "chief" }, h("div", { class: "lead" }, troop(t.kind, null, `fight.${t.id}`, true, "small"), h("div", {}, h("b", {}, t.commander), " ", h("small", {}, t.name), h("p", {}, orders(c)))), all.filter((s) => s.under === c.chief).map(squad)); }),
    loose.length ? h("div", { class: "chief" }, h("b", {}, side === "defender" ? "Province defence, or without a leader" : "Without a leader"), loose.map(squad)) : "");
}
function rounds(b) {
  const names = (list, side) => list.filter(([id]) => b.types[id].side === side).map(([id, n]) => `${n} ${typeName(b.types[id])}`).join(", "), sides = enemies(b), count = (r, side) => add(r.died.filter(([id]) => b.types[id].side === side), (d) => d[1]);
  const left = (r, side) => r.health[SIDES.indexOf(side)], broke = (r) => r.broke.map(([name, n]) => `${n} ${name}`).join(", ");
  const cast = (r) => { const by = new Map(); for (const c of b.casts) if (c.round === r.round) { const what = `${typeName(b.types[c.by])}: ${c.spell}`; by.set(what, (by.get(what) || 0) + 1); } return [...by].map(([what, n]) => n > 1 ? `${what} ×${n}` : what); };
  return h("div", { class: "scroll" }, h("table", { class: "by-round" }, h("thead", {}, h("tr", {}, h("th", { class: "n" }, "Round"), sides.map((s) => [h("th", { class: "n", title: "Hit points of the whole army when the round begins" }, `${sideName(b, s)}: health`), h("th", {}, "Died")]), h("th", {}, "Spells"), h("th", { title: "Of which types a squad lost its courage" }, "Squads that broke"))),
    h("tbody", {}, b.by_round.filter((r) => r.died.length || cast(r).length || r.broke.length || r.routed.length || r.round < 2).map((r) => h("tr", {}, h("td", { class: "n" }, r.round), sides.map((s) => [h("td", { class: "n" }, left(r, s) === null ? "" : number(left(r, s))), h("td", {}, count(r, s) ? [r.died.filter(([id]) => b.types[id].side === s).length > 1 ? h("b", { class: "out" }, `${count(r, s)}: `) : "", names(r.died, s)] : "")]),
      h("td", {}, cast(r).map((c) => h("div", {}, c))), h("td", {}, broke(r), r.routed.map((s) => h("div", { class: "out" }, `${b.sides[s] ? sideName(b, s) : s} fled the field`))))))));
}
let staged = "";                                                    // the battle that stands on the stage: it keeps its place while the page is drawn again
function replay(b) {
  if (!b.replay) return h("p", { class: "quiet" }, "No replay: the log does not tell enough of this battle.");
  if (!at.replay) return h("button", { class: "open", onclick: () => go({ replay: 1 }) }, "Watch it in 3D");
  const name = `battle_${now.month}_${now.battles.indexOf(b) + 1}`, box = h("div", { class: "watch" }, h("button", { class: "open", onclick: () => go({ replay: 0 }) }, "Close the replay"), h("small", {}, " Its counts include the crews of chariots and beasts."));
  const fail = (text) => { staged = ""; box.append(h("p", { class: "quiet" }, text)); };
  Promise.all([load("theatre"), load(`data/${name}`)]).then(async () => {
    if (!box.isConnected) return;
    box.append(theatre.element);
    if (staged === name) { theatre.paint(); return; }
    staged = name;
    theatre.source = (kind, pose) => files[name].pictures[kind]?.[pose] || "";
    if (!await theatre.show(files[name].film, SIDES.map((s) => sideName(b, s)), () => {})) { theatre.element.remove(); fail("This browser cannot draw in 3D."); }
  }).catch((e) => fail(`The replay could not be shown: ${e.message}`));
  return box;
}
function fight(b) {
  return [score(b), replay(b), enemies(b).map((side) => army(b, side)), h("p", { class: "quiet" }, `Click a row to see whom they fought and with what.${measured(b) ? "" : " Nobody recorded the blows of this battle: hits and damage are not known, and who killed whom only nearly."}`),
    h("h3", {}, measured(b) ? "Damage by type" : "Kills by type"), enemies(b).map((side) => against(b, side)), b.casts.length ? [h("h3", {}, "Spells"), spells(b, b.casts)] : "",
    h("h3", {}, "How they stood"), field(b), h("div", { class: "columns lineup" }, enemies(b).map((side) => lineup(b, side))), h("h3", {}, "Round by round"), rounds(b)];
}
function deeds(b, t) {                                              // what one type did to each other, and they to it
  const all = b.deeds.filter((d) => d.blows || d.hits || d.kills), told = (key) => all.some((d) => d[key] !== null);
  const list = (rows, other) => {
    const n = (title, key) => told(key) && { ...column(b, title, key), show: (d) => d[key] ?? (d.means === "melee" || d.means === "shot" ? "?" : "") };
    return rows.length ? table([{ title: other === "to" ? "Whom" : "Who", value: (d) => d[other] === null ? "Nobody" : typeName(b.types[d[other]]), show: (d) => { const o = b.types[d[other]]; return o ? h("span", { class: "who-is" }, face(o), h("span", {}, typeName(o), o.side === t.side ? h("small", {}, "own side") : "")) : d.how ? "Nobody" : "Not known"; } },
      { title: "With", value: (d) => d.how === "" && d.by !== null ? "a weapon the game does not name" : HOW[d.how] ?? d.how }, n("Blows", "blows"), n("Hits", "hits"), n("Damage", "damage"), column(b, "Killed", "kills")].filter(Boolean), rows.map((d) => ({ ...d, go: d[other] === null ? undefined : () => go({ card: `fight.${d[other]}` }) })), 2 + (told("blows") ? 1 : 0) + (told("hits") ? 1 : 0) + (told("damage") ? 1 : 0)) : h("p", { class: "quiet" }, "Nothing.");
  };
  const did = all.filter((d) => d.by === t.id), took = all.filter((d) => d.to === t.id), cast = b.casts.filter((c) => c.by === t.id);
  return [heading(typeName(t), `${typeNote(t) ? `${big(typeNote(t))} · ` : ""}${sideName(b, t.side)}`, "card"),
    h("div", { class: "score" }, h("div", { class: "counts" }, [[t.start, "went in"], [t.died, "died"], [t.fled, "fled"], [add(did, (d) => d.kills), "killed"]].map(([n, word]) => h("div", {}, h("b", {}, n), h("span", {}, word))))),
    t.kind ? h("button", { class: "open", onclick: () => go({ card: `kind.${t.kind}${t.commander ? "c" : ""}` }) }, "Weapons, armour and abilities") : "",
    h("h3", {}, "What they did"), list(did, "to"), cast.length ? [h("h3", {}, "Their spells"), spells(b, cast, false)] : "", h("h3", {}, "What was done to them"), list(took, "by")];
}

// cards

const STATS = [["Health", "health"], ["Size", "size"], ["Protection", "protection"], ["Head", "head"], ["Strength", "strength"], ["Attack", "attack"], ["Defence", "defence"], ["Shield parry", "parry"], ["Magic resistance", "resistance"], ["Morale", "morale"],
  ["Precision", "precision"], ["Encumbrance", "encumbrance"], ["Combat speed", "speed"], ["Map move", "move"], ["Leadership", "leads"]];

function shown(id) {                                                // whom an address like "59.0.131" means this month, or nothing
  const [first, second, third] = id.split(".");
  if (first === "fight") { const t = now.battles[at.battle - 1]?.types[second]; return t && { t }; }
  if (first === "kind") return { kind: parseInt(second), chief: second.endsWith("c") };
  if (first.startsWith("at")) { const list = (now.loose[first.slice(2)] || []).filter((m) => m[0] === Number(second)); return list.length && { kind: Number(second), list, where: Number(first.slice(2)) }; }
  const c = now.commanders.find((x) => x.id === Number(first));
  if (!c || second === undefined) return c && { kind: c.kind, chief: true, c, where: c.at };
  const squad = c.squads[second], list = (squad?.men || []).filter((m) => m[0] === Number(third));
  return list.length && { kind: Number(third), list, squad, under: c, where: c.at };
}

function unit({ kind, chief: leads, c, list, squad, under, where }) {
  const k = card(kind, leads), shoots = k.weapons.some((w) => w.shots);
  const line = (w) => h("tr", {}, h("td", {}, w.name, w.notes.length ? h("small", {}, w.notes.join(", ")) : ""), h("td", { class: "n" }, w.damage), h("td", { class: "n" }, w.attack), h("td", { class: "n" }, w.shots ? "" : w.defence), h("td", { class: "n" }, w.shots ? `${w.range} far` : w.length), h("td", { class: "n" }, w.blows < 1 ? `1 in ${Math.round(1 / w.blows)}` : w.blows), shoots && h("td", { class: "n" }, w.shots || ""));
  return [
    heading(c ? c.name : k.name, [c ? k.name : list ? `${list.length} ${under ? `under ${under.name}` : "without a leader"}` : "", where ? [" · ", place(where)] : c && !where ? " · not in the world" : ""], "card"),
    h("div", { class: "top" }, h("div", { class: "portrait" }, picture(kind)), h("dl", { class: "stats" }, STATS.map(([name, key]) => key === "leads" && !k.leads || key === "parry" && !k.parry ? "" : fact(name, key === "health" && c ? `${c.health} of ${k.health}` : k[key])))),
    c ? h("section", {}, h("h3", {}, "This month"), h("p", {}, ordered(c) || "No orders: the recording ends here"), h("dl", { class: "facts" }, fact("Experience", c.xp), fact("Magic", Object.keys(c.magic).length ? h("span", {}, magic(c.magic)) : null), fact("Gems carried", Object.keys(c.gems).length ? h("span", {}, magic(c.gems)) : null), fact("Wounds", c.wounds.join(", ")), fact("Items", c.items.join(", "))),
      c.squads.length || c.script.some(Boolean) || c.stand.order !== "none" ? [h("h3", {}, "Battle orders"), h("p", {}, `${c.name}: ${plan({ ...c.stand, formation: "" }).replace(/ · $/, "")}`), c.script.some(Boolean) ? h("p", {}, "First rounds: ", c.script.map((s) => s || "free").join(", ")) : "",
        c.squads.map((s, i) => h("div", { class: "squad" }, h("div", { class: "troops" }, byKind(s.men).map(([t, m]) => troop(t, m.length, `${c.id}.${i}.${t}`))), h("p", {}, plan(s))))] : "") : "",
    squad ? h("p", { class: "orders" }, h("b", {}, "Battle orders: "), plan(squad)) : "",
    h("section", {}, h("h3", {}, "Weapons"), h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, ["", "Damage", "Attack", "Defence", "Length", "Blows", shoots && "Shots"].filter((t) => t !== false).map((t, i) => h("th", { class: i ? "n" : "" }, t)))), h("tbody", {}, k.weapons.map(line))))),
    k.armour.length ? h("section", {}, h("h3", {}, "Armour"), h("table", {}, h("thead", {}, h("tr", {}, ["", "Protection", "Defence", "Encumbrance"].map((t, i) => h("th", { class: i ? "n" : "" }, t)))), h("tbody", {}, k.armour.map((a) => h("tr", {}, h("td", {}, a.name, a.parry ? h("small", {}, `parry ${a.parry}`) : ""), h("td", { class: "n" }, a.protection), h("td", { class: "n" }, number(a.defence)), h("td", { class: "n" }, a.encumbrance)))))) : "",
    k.marks.length || Object.keys(k.has).length ? h("section", {}, h("h3", {}, "Abilities"), h("p", { class: "has" }, k.marks.map((m) => h("span", {}, m)), Object.entries(k.has).map(([m, v]) => h("span", {}, v === 1 ? m : `${m} ${v > 0 && /resist|bonus/i.test(m) ? "+" : ""}${number(v)}`)))) : "",
    k.mount || k.crew ? h("section", {}, h("h3", {}, k.mount ? "Rides" : "With them"), h("div", { class: "troops" }, k.mount ? troop(k.mount, null) : "", k.crew ? troop(k.crew, null) : "")) : "",
    h("section", {}, h("h3", {}, "Cost"), h("p", {}, `${k.gold} gold, ${k.arms} resources, ${leads ? `${k.points} commander ${k.points === 1 ? "point" : "points"}` : `about ${k.points} recruitment points`}${k.holy ? `, ${k.holy} holy` : ""}`)),
    list ? h("section", {}, h("h3", {}, "Each of them"), table([{ title: "Health", number: 1, value: (m) => m[1], show: (m) => `${m[1]} of ${k.health}` }, { title: "Experience", number: 1, value: (m) => m[2] }, { title: "Wounds", value: (m) => m[3].join(", ") }], list, 1)) : ""];
}

// the lists

const PAGES = {
  gold() {
    const g = now.gold, places = new Map();
    for (const s of g.spent) places.set(s.land, [...(places.get(s.land) || []), s]);
    const row = (what, sum, cls = "", note = "") => h("tr", { class: cls }, h("td", {}, what, note ? h("small", {}, note) : ""), h("td", { class: "n" }, sum));
    const signed = (n) => n > 0 ? `+${number(n)}` : number(n);
    const forts = Object.entries(now.lands).filter(([, l]) => l.raise).map(([n, l]) => ({ n: Number(n), l, r: l.raise, go: () => toLand(Number(n)) }));
    const points = (title, key, about) => ({ title, number: 1, value: (x) => Math.min(...x.r[key]), show: (x) => `${about && x.r[key][0] ? "~" : ""}${of(x.r[key])}` });
    return ["Gold", `Month ${now.month}`, h("div", { class: "columns" }, h("table", { class: "ledger" }, h("tbody", {},
      g.before !== undefined ? [row(`Left over from month ${now.month - 1}`, number(g.before)), g.income ? row("Income", signed(g.income)) : "", g.events.map((e) => row([e.text, " ", e.land ? place(e.land) : ""], signed(e.gold))),
        g.upkeep !== undefined ? row("Upkeep", number(-g.upkeep), "", ["Worked out: what is missing from the sum.", g.taxes.length ? [" What events did to the taxes is in it: ", g.taxes.map((e) => [e.text, " ", place(e.land)])] : ""]) : ""] : "",
      row("Gold at the start of the month", number(g.start), "sum"),
      [...places].map(([n, list]) => [h("tr", { class: "where" }, h("td", { colspan: 2 }, n ? place(n) : "The realm")), list.sort((a, b) => b.gold - a.gold).map((s) => row(s.kind ? [troop(s.kind, null, "", s.what === "commanders", "tiny"), `${s.count} ${card(s.kind, s.what === "commanders").name}`] : s.text.replace(/, (for )?\d+ gold( paid)?\.$/, ""), number(-s.gold)))]),
      now.over ? "" : row("Left", number(g.left), "sum"))),
    h("div", {}, h("h3", {}, "What each province can raise"), table([{ title: "Province", value: (x) => landName(x.n) }, points("Resources", "arms"), points("Recruitment", "points", true), points("Commander", "places"), points("Holy", "holy")], forts, 1), h("p", { class: "quiet" }, "Used, of how many there are. Recruitment points of soldiers are worked out, so they can be a little off.")))];
  },
  research() {
    const r = now.research;
    return ["Research", r.plan.length ? `Studying ${r.plan.join(", then ")}` : "Nothing is studied", h("table", {}, h("tbody", {}, Object.entries(r.levels).map(([s, n]) => h("tr", {}, h("td", {}, s), h("td", { class: "n" }, n))))), now.treasury.length ? [h("h3", {}, "Items in the laboratories"), h("p", {}, now.treasury.join(", "))] : ""];
  },
  messages() {
    const told = now.messages.filter((m) => m.sort !== "scouting"), seen = now.messages.filter((m) => m.sort === "scouting");
    const one = (m) => h("li", { class: `${m.sort.replace(" ", "-")} ${m.land ? "leads" : ""}`, onclick: m.land && (() => { const here = (list) => list.filter((x) => x.land === m.land), b = here(now.battles)[Math.max(0, here(told.filter((x) => x.sort === "battle")).indexOf(m))]; if (m.sort === "battle" && b) go({ battle: now.battles.indexOf(b) + 1, show: 0 }); else toLand(m.land); }) }, h("b", {}, m.from ? `${nation(m.from)}: ` : "", m.title), m.text ? h("p", {}, m.text) : "", (m.effects || []).map((e) => h("span", { class: "effect" }, e)));
    return ["Messages", `Month ${now.month}`, h("ul", { class: "messages" }, told.map(one)), seen.length ? h("details", {}, h("summary", {}, `Reports of the scouts (${seen.length})`), h("ul", { class: "messages" }, seen.map((m) => one({ ...m, title: landName(m.land), text: m.title })))) : ""];
  },
  lands() {
    const row = ([n, l]) => ({ n: Number(n), l, men: now.commanders.filter((c) => c.at === Number(n)).reduce((s, c) => s + men(c).length, (now.loose[n] || []).length), go: () => toLand(Number(n)) });
    const all = Object.entries(now.lands), own = all.filter(([, l]) => l.holder === game().nation).map(row), others = all.filter(([, l]) => l.holder !== game().nation && l.scouted).map(row);
    const built = (l) => [l.fort && "Fort", l.lab && "Laboratory", l.temple && "Temple", l.throne && "Throne", l.building && "Building a fort"].filter(Boolean).join(", ");
    return ["Provinces", `${own.length} of ours`, table([{ title: "Province", value: (x) => landName(x.n) }, { title: "Income", number: 1, value: (x) => x.l.income }, { title: "Resources", number: 1, value: (x) => x.l.raise.arms[1] }, { title: "Soldiers", number: 1, value: (x) => x.men },
      { title: "Defence", number: 1, value: (x) => x.l.defence }, { title: "Unrest", number: 1, value: (x) => x.l.unrest }, { title: "Population", number: 1, value: (x) => x.l.population, show: (x) => number(x.l.population || 0) }, { title: "Dominion", number: 1, value: (x) => x.l.strength }, { title: "Buildings", value: (x) => built(x.l) }], own, 1),
    others.length ? [h("h3", {}, "Seen by scouts"), table([{ title: "Province", value: (x) => landName(x.n) }, { title: "Holder", value: (x) => nation(x.l.holder) }, { title: "Units, about", number: 1, value: (x) => x.l.scouted.units }, { title: "Mostly", value: (x) => x.l.scouted.kinds.map((k) => card(k).name).join(", ") }], others)] : ""];
  },
  commanders() {
    const rows = now.commanders.map((c) => ({ c, go: () => { go({ land: c.at, card: c.id, show: 0 }); if (c.at) chart.go(c.at, room()); } }));
    return ["Commanders", String(rows.length), table([{ title: "Name", value: (x) => x.c.name, show: (x) => [troop(x.c.kind, null, String(x.c.id), true, "tiny"), x.c.name] }, { title: "Type", value: (x) => card(x.c.kind, true).name }, { title: "Province", value: (x) => x.c.at ? landName(x.c.at) : "Not in the world" }, { title: "Soldiers", number: 1, value: (x) => men(x.c).length },
      { title: "Orders", value: (x) => x.c.order + landName(x.c.to || 0), show: (x) => x.c.at ? ordered(x.c) : "" }, { title: "Magic", value: (x) => Object.values(x.c.magic).reduce((a, b) => a + b, 0), show: (x) => magic(x.c.magic) }, { title: "Health", number: 1, value: (x) => x.c.health }, { title: "Experience", number: 1, value: (x) => x.c.xp }], rows, 3)];
  },
  armies() {
    const places = new Map();
    for (const c of now.commanders) if (c.at && c.squads.length) places.set(c.at, [...(places.get(c.at) || []), c]);
    const rows = [...places].map(([n, chiefs]) => ({ n, chiefs, all: chiefs.flatMap(men), go: () => toLand(n) }));
    return ["Armies", `${rows.reduce((s, r) => s + r.all.length, 0)} soldiers under commanders, ${Object.values(now.loose).flat().length} without`, table([{ title: "Province", value: (x) => landName(x.n) }, { title: "Soldiers", number: 1, value: (x) => x.all.length }, { title: "Who", value: (x) => x.chiefs.map((c) => c.name).join(", ") },
      { title: "Orders", value: (x) => x.chiefs[0].order, show: (x) => x.chiefs.filter((c, i, l) => l.findIndex((d) => d.to === c.to && d.order === c.order) === i).map((c) => h("div", {}, ordered(c))) }, { title: "Soldiers by type", value: (x) => byKind(x.all).length, show: (x) => h("div", { class: "troops" }, byKind(x.all).map(([k, m]) => troop(k, m.length, "", false, "small"))) }], rows, 1)];
  },
  battles() {
    const rows = game().battles.map((b) => ({ ...b, ours: b.sides.attacker.nation === game().nation ? "attacker" : "defender", go: () => go({ month: b.month, battle: b.battle, show: 0, card: 0 }) })).map((b) => ({ ...b, we: b.sides[b.ours], they: b.sides[SIDES.find((s) => s !== b.ours)] }));
    const n = (title, value) => ({ title, number: 1, value });
    return ["Battles", `${rows.length} in the whole game`, rows.length ? table([{ title: "Month", number: 1, value: (b) => b.month }, { title: "Where", value: (b) => b.land ? landName(b.land) : "Not told" }, { title: "Against", value: (b) => nation(b.they.nation) }, { title: "", value: (b) => b.ours === "attacker" ? "We attacked" : "We defended" },
      { title: "Won by", value: (b) => b.winner === null ? "nobody" : nation(b.winner), show: (b) => h("span", { class: b.winner === game().nation ? "in" : "out" }, b.winner === null ? "nobody" : nation(b.winner)) }, n("Our soldiers", (b) => b.we.men), n("Died", (b) => b.we.died), n("Their soldiers", (b) => b.they.men), n("Died", (b) => b.they.died)], rows) : h("p", { class: "quiet" }, "There was no battle.")];
  },
  recruits() {                                                      // everybody bought up to this month, by type, and who of them still lives
    const i = game().months.indexOf(now.month), past = game().months.slice(0, i), since = (r) => i - r.since, here = game().recruits.filter((r) => r.since <= i), types = new Map();
    for (const r of here.filter((r) => r.from !== "joined")) { const key = `${r.kind}${r.chief ? "c" : ""}`; types.set(key, [...(types.get(key) || []), r]); }
    const sum = (list) => ({ count: add(list, (r) => r.count), alive: add(list, (r) => r.alive[since(r)]), fell: add(list, (r) => r.fallen[since(r)]), gold: add(list, (r) => r.count * r.gold) });
    const all = [...types.values()].map((list) => ({ list, chief: list[0].chief, kind: list[0].kind, ...sum(list.filter((r) => r.from === "bought")) }));
    const cell = (list) => { const n = sum(list); return h("td", { class: "n" }, n.count ? [h("b", {}, n.count), h("small", { class: n.alive ? "" : "out" }, n.alive === n.count ? "all alive" : n.alive ? `${n.alive} alive` : "none left")] : ""); };
    const row = (name, x, list) => h("tr", {}, h("td", {}, name), h("td", { class: "n" }, x.count || ""), h("td", { class: "n in" }, x.count ? x.alive : ""), h("td", { class: "n out" }, x.fell || ""), h("td", { class: "n" }, x.count - x.alive - x.fell || ""), h("td", { class: "n" }, x.gold ? number(x.gold) : ""),
      cell(list.filter((r) => r.from === "start")), past.map((m) => cell(list.filter((r) => r.from === "bought" && r.month === m))));
    const block = (title, rows) => rows.length ? [h("tr", { class: "where" }, h("td", { colspan: 7 + past.length }, title)), rows.sort((a, b) => b.count - a.count || a.kind - b.kind).map((x) => row(h("span", { class: "who-is" }, troop(x.kind, null, "", x.chief, "tiny"), h("span", {}, card(x.kind, x.chief).name, rows.some((o) => o !== x && card(o.kind).name === card(x.kind).name) && h("small", {}, card(x.kind).weapons.map((w) => w.name).join(", ")))), x, x.list)),
      row(`All ${title.toLowerCase()}`, sum(rows.flatMap((x) => x.list).filter((r) => r.from === "bought")), rows.flatMap((x) => x.list))] : "";
    const others = here.filter((r) => r.from === "joined");
    return ["Recruits", `Bought before month ${now.month}, and who of them is alive as it begins`,
      h("div", { class: "scroll" }, h("table", { class: "raised" }, h("thead", {}, h("tr", {}, h("th", {}, ""), ["Bought", "Alive", "Fell in battle", "Otherwise lost", "Gold", "At the start", ...past.map((m) => `Month ${m}`)].map((t) => h("th", { class: "n" }, t)))),
        h("tbody", {}, block("Soldiers", all.filter((x) => !x.chief)), block("Commanders", all.filter((x) => x.chief))))),
      others.length ? [h("h3", {}, "Came without being bought"), h("p", { class: "quiet" }, "Summoned or joined us: they were in no queue."), h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, ["", "In month", "Came", "Alive"].map((t, k) => h("th", { class: k ? "n" : "" }, t)))), h("tbody", {}, others.map((r) => h("tr", {}, h("td", {}, troop(r.kind, null, "", r.chief, "tiny"), card(r.kind, r.chief).name), h("td", { class: "n" }, r.month), h("td", { class: "n" }, r.count), h("td", { class: "n" }, r.alive[since(r)])))))) ] : ""];
  },
};

// putting it on the page

const part = (id) => String((id === "window" ? at.battle && `battle ${at.month} ${at.battle}` || at.show : at[id]) || "");
function fill(id, inside) {
  const pane = el(id), was = pane.scrollTop, same = pane.dataset.of === (part(id));
  pane.hidden = !inside;
  pane.replaceChildren(...(inside ? h("div", {}, inside).childNodes : []));
  pane.dataset.of = part(id);
  pane.scrollTop = same ? was : 0;
}
const room = () => wide() ? [0, 90, innerWidth - 460, innerHeight] : [0, 90, innerWidth, innerHeight * .42];      // what the panes leave free of the map

async function show() {
  const asks = location.hash, wants = Object.fromEntries(new URLSearchParams(asks.slice(1))), months = game().months;
  const wanted = months.includes(Number(wants.month)) ? Number(wants.month) : months[0];
  try { await need(months.indexOf(wanted) + 1); } catch (e) { fault(e); return; }
  if (location.hash !== asks) return;                               // something else was asked for meanwhile, and shows itself
  at = { ...wants, month: String(wanted) };
  now = month(months.indexOf(wanted) + 1);
  if (painted !== wanted) paint();
  painted = wanted;
  const land = game().lands[at.land] ? Number(at.land) : 0, battle = now.battles[at.battle - 1], who = at.card && shown(at.card);
  if (staged && !(battle && at.replay)) theatre.pause();
  const page = battle ? ["Battle", "", fight(battle)] : PAGES[at.show]?.(), title = battle && [battleLand(battle), " · before month ", now.month, " · ", outcome(battle), ` after ${battle.rounds} rounds`];
  fill("land", land ? province(land) : null);
  fill("window", page ? [heading(page[0], title || page[1], battle ? "battle" : "show"), page.slice(2)] : null);
  fill("card", at.card ? who ? who.t ? deeds(battle, who.t) : unit(who) : [heading("No longer there", `Month ${now.month}`, "card"), h("p", { class: "quiet" }, "This month nobody of them stands there.")] : null);
  document.body.className = ["land", "window", "card"].filter((id) => !el(id).hidden).concat(at.show === "recruits" && !battle ? "broad" : []).join(" ");
  chart.point(land);
  if (!opened) chart.go(land || now.home, land ? room() : [0, 0, innerWidth, innerHeight], true);
  opened = true;
  bar();
  document.title = `${nation(game().nation)}, month ${now.month}`;
  const next = months.indexOf(wanted) + 2;
  if (months[next - 1]) need(next).catch(() => {});                 // the next month, so that turning the page is quick
}
function fault(e) { el("fault").hidden = false; el("fault").textContent = `The page could not be shown: ${e.message}`; }

async function begin() {
  try {
    await chart.open(game().planes, game().round);
    chart.pick = (n) => go({ land: n, card: 0, show: 0, battle: 0 });
    chart.tell = () => bar();
    chart.say = (n) => n && game().lands[n] ? `${landName(n)}\n${now?.lands[n]?.holder === undefined || now.lands[n].holder === null ? big(game().lands[n].ground) : nation(now.lands[n].holder)}` : "";
    await show();
    addEventListener("hashchange", () => show().catch(fault));
  } catch (e) { fault(e); }
}

addEventListener("keydown", (e) => {
  if (e.defaultPrevented || e.target.matches("select, input") || e.ctrlKey || e.metaKey || e.altKey || !now) return;
  const by = { ArrowLeft: -1, ArrowRight: 1 }[e.key], next = by && game().months[game().months.indexOf(now.month) + by];
  if (next) { e.preventDefault(); turn(next); }
  if (e.key === "Escape") { const top = ["card", "battle", "show", "land"].find((k) => at[k]); if (top) go({ [top]: 0 }); }
});
