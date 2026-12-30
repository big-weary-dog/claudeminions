"use strict";
// Everything around the map. The address says what is open, so that every place can be linked:
//   #month=7&land=40&card=59&show=gold&truth=1&plane=1
// A card is "59" for a commander, "59.0.131" for the Spire Horns in the commander's first squad, "at40.131" for those without a leader in land 40,
// "kind.131" for the type alone and "kind.418c" for the type as a commander.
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
const need = (n) => asked[n] ||= new Promise((done, fail) => {      // each month is loaded once, whoever asks
  waiting[`month_${n}`] = done;
  document.head.append(h("script", { src: `data/month_${n}.js`, onerror: () => { delete asked[n]; fail(Error(`data/month_${n}.js is missing`)); } }));
});
const go = (change) => {
  const next = Object.fromEntries(Object.entries({ ...Object.fromEntries(new URLSearchParams(location.hash.slice(1))), ...change }).filter(([, v]) => v));
  location.hash = Object.entries(next).map(([k, v]) => `${k}=${v}`).join("&");
};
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
const toLand = (n) => { go({ land: n, show: 0, card: 0 }); chart.go(n, room()); };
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
  const step = (by, text, name) => h("button", { class: "step", disabled: !game().months[i + by], "aria-label": name, onclick: () => go({ month: game().months[i + by] }) }, text);
  const pick = h("select", { "aria-label": "Month", onchange: (e) => go({ month: e.target.value }) }, game().months.map((m) => h("option", { value: m, selected: m === now.month }, `Month ${m}`)));
  el("bar").replaceChildren(
    h("div", { class: "when" }, step(-1, "◀", "The month before"), pick, step(1, "▶", "The next month")),
    h("strong", { class: "who" }, nation(game().nation)),
    h("button", { class: "money", title: "Gold: what came in and what it was spent on", onclick: () => go({ show: at.show === "gold" ? 0 : "gold" }) },
      h("i", { class: "coin" }), h("b", {}, number(g.start)), g.income ? h("span", { class: "in" }, `+${number(g.income)}`) : "", g.upkeep ? h("span", { class: "out" }, number(-g.upkeep)) : "",
      now.over ? "" : h("span", { class: "left" }, `${number(g.left)} left`)),
    h("button", { class: "study", title: "Research", onclick: () => go({ show: at.show === "research" ? 0 : "research" }) }, now.research.plan[0] ? `${now.research.plan[0]} ${now.research.levels[now.research.plan[0]] + 1}` : "Research"),
    h("div", { class: "gems", title: "Magic gems" }, Object.entries(now.gems).map(([p, n]) => gem(p, n))),
    i === last && now.over ? h("em", {}, "The recording ends here") : "");
  const told = now.messages.filter((m) => m.sort !== "scouting").length;
  el("lists").replaceChildren(...[["messages", `Messages ${told}`], ["lands", "Provinces"], ["commanders", "Commanders"], ["armies", "Armies"], ["battles", `Battles ${now.battles.length}`]].map(([key, text]) =>
    h("button", { class: at.show === key ? "on" : "", onclick: () => go({ show: at.show === key ? 0 : key }) }, text)),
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
    now.battles.filter((b) => b.land === n).map((b) => h("section", {}, h("h3", {}, "Battle at the start of this month"), fight(b))),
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

function fight(b) {
  return h("div", { class: "fight" }, h("p", {}, h("b", {}, b.winner === null ? "Nobody won" : `${nation(b.winner)} won`), ` after ${b.rounds} rounds`), Object.entries(b.sides).map(([side, s]) => {
    return h("div", {}, h("h4", {}, nation(s.nation), " ", h("small", {}, side)), h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, ""), h("th", { class: "n" }, "Started"), h("th", { class: "n" }, "Died"))),
      h("tbody", {}, s.leaders.map(([name, k, died]) => h("tr", {}, h("td", {}, troop(k, null, "", true, "tiny"), name, " ", h("small", {}, card(k, true).name)), h("td", { class: "n" }, 1), h("td", { class: "n" }, died))),
        [...s.types.map((r) => [...r, ""]), ...s.beside.map((r) => [...r, "mount or crew"])].map(([k, many, died, note]) => h("tr", {}, h("td", {}, troop(k, null, "", false, "tiny"), card(k).name, " ", note && h("small", {}, note)), h("td", { class: "n" }, many), h("td", { class: "n" }, died))),
        s.guards.map(([name, many, died]) => h("tr", {}, h("td", {}, name, " ", h("small", {}, "province defence")), h("td", { class: "n" }, many), h("td", { class: "n" }, died))),
        s.others.map(([name, died]) => h("tr", {}, h("td", {}, name, " ", h("small", {}, "came during the battle")), h("td", { class: "n" }, ""), h("td", { class: "n" }, died)))))));
  }));
}

// cards

const STATS = [["Health", "health"], ["Size", "size"], ["Protection", "protection"], ["Head", "head"], ["Strength", "strength"], ["Attack", "attack"], ["Defence", "defence"], ["Shield parry", "parry"], ["Magic resistance", "resistance"], ["Morale", "morale"],
  ["Precision", "precision"], ["Encumbrance", "encumbrance"], ["Combat speed", "speed"], ["Map move", "move"], ["Leadership", "leads"]];

function shown(id) {                                                // whom an address like "59.0.131" means this month, or nothing
  const [first, second, third] = id.split(".");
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
    const one = (m) => h("li", { class: `${m.sort.replace(" ", "-")} ${m.land ? "leads" : ""}`, onclick: m.land && (() => toLand(m.land)) }, h("b", {}, m.from ? `${nation(m.from)}: ` : "", m.title), m.text ? h("p", {}, m.text) : "", (m.effects || []).map((e) => h("span", { class: "effect" }, e)));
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
    return ["Battles", "Fought at the start of this month", now.battles.length ? now.battles.map((b) => h("section", {}, h("h3", {}, place(b.land)), fight(b))) : h("p", { class: "quiet" }, "There was no battle.")];
  },
};

// putting it on the page

function fill(id, inside) {
  const pane = el(id), was = pane.scrollTop, same = pane.dataset.of === (at[id === "window" ? "show" : id] || "");
  pane.hidden = !inside;
  pane.replaceChildren(...(inside ? h("div", {}, inside).childNodes : []));
  pane.dataset.of = at[id === "window" ? "show" : id] || "";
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
  const land = game().lands[at.land] ? Number(at.land) : 0, page = PAGES[at.show]?.(), who = at.card && shown(at.card);
  fill("land", land ? province(land) : null);
  fill("window", page ? [heading(page[0], page[1], "show"), page.slice(2)] : null);
  fill("card", at.card ? who ? unit(who) : [heading("No longer there", `Month ${now.month}`, "card"), h("p", { class: "quiet" }, "This month nobody of them stands there.")] : null);
  document.body.className = ["land", "window", "card"].filter((id) => !el(id).hidden).join(" ");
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
    chart.pick = (n) => go({ land: n, card: 0, show: 0 });
    chart.tell = () => bar();
    chart.say = (n) => n && game().lands[n] ? `${landName(n)}\n${now?.lands[n]?.holder === undefined || now.lands[n].holder === null ? big(game().lands[n].ground) : nation(now.lands[n].holder)}` : "";
    await show();
    addEventListener("hashchange", () => show().catch(fault));
  } catch (e) { fault(e); }
}

addEventListener("keydown", (e) => {
  if (e.target.matches("select, input") || e.ctrlKey || e.metaKey || e.altKey || !now) return;
  const by = { ArrowLeft: -1, ArrowRight: 1 }[e.key], next = by && game().months[game().months.indexOf(now.month) + by];
  if (next) { e.preventDefault(); go({ month: next }); }
  if (e.key === "Escape") { const top = ["card", "show", "land"].find((k) => at[k]); if (top) go({ [top]: 0 }); }
});
