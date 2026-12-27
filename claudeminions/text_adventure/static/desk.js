"use strict";
// Orders, armies and battles beside the story. The server drafts the month; every change here is sent to it and drawn again.
const desk = (() => {
  const board = document.getElementById("board"), tabs = document.getElementById("tabs");
  const NAMES = { story: "Story", orders: "Orders", armies: "Armies", battles: "Battles" };
  const SORTS = [["march", "Movement and Attacks"], ["build", "Construction and Defence"], ["hire", "Recruitment"], ["magic", "Magic and Research"], ["other", "Other Orders"]];
  let tab = "story", now = null, open = null, chosen = -1, fight = { month: null, i: 0, round: 0 }, book = null, asked = 0;
  const me = { show, refresh, clear };

  function h(tag, props = {}, ...inner) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (k.startsWith("aria-")) { el.setAttribute(k, v); continue; }
      if (v === undefined || v === false || v === null) continue;
      if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (k in el && k !== "list") el[k] = v;
      else el.setAttribute(k, v === true ? "" : v);
    }
    el.append(...inner.flat(9).filter((x) => x !== null && x !== undefined && x !== false && x !== ""));
    return el;
  }
  function s(tag, props = {}, ...inner) {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(props)) if (k.startsWith("on")) el.addEventListener(k.slice(2), v); else el.setAttribute(k, v);
    el.append(...inner.flat(9).filter((x) => x !== null && x !== undefined && x !== false));
    return el;
  }
  const num = (n) => Number(n).toLocaleString("en");
  const many = (n, one, more = one + "s") => `${num(n)} ${n === 1 ? one : more}`;
  const place = (n) => now.names[n] || `Province ${n}`;
  const pick = (values, value, change, label, text = (x) => x) => h("select", { "aria-label": label, onchange: (e) => change(e.target.value) },
    values.map((v) => h("option", { value: v, selected: String(v) === String(value) }, text(v))));

  // talking to the server

  async function ask(path, data) {
    try { return await send(path, data); }
    catch (problem) { say_so(problem instanceof TypeError ? "The storyteller is gone. Start it again and reload this page." : problem.message); return null; }
  }
  function say_so(text) {
    board.querySelector(".refused")?.remove();
    board.prepend(h("p", { className: "refused bad", role: "alert" }, text));
    board.scrollTop = 0;
  }
  async function change(op, data) {
    if (busy) return;
    board.classList.add("wait");
    await line;                                         // battle plans on their way come first
    const answer = await ask("/api/desk", { op, ...data });
    board.classList.remove("wait");
    if (!answer) return;
    now = answer.desk;
    status(answer.status);
    draw();
  }
  async function refresh() {
    const ticket = ++asked;
    if (tab === "story") return;
    if (now && tab !== "battles") draw();               // as it was last seen, until the answer is here
    if (!now && tab !== "battles") board.replaceChildren(h("p", { className: "quiet" }, "The steward is writing the month's orders..."));
    if (tab === "battles") { book = await ask("/api/battles", fight.month ? { month: fight.month } : {}); if (ticket === asked && book) { fight.month = book.month; draw(); } return; }
    const answer = await ask("/api/desk", {});
    if (!answer || ticket !== asked || unsent) return;
    if (JSON.stringify(now) === JSON.stringify(answer.desk)) return;
    now = answer.desk;
    draw();
  }
  function clear() { now = book = null; fight = { month: null, i: 0, round: 0 }; open = null; stop(); }

  function show(name) {
    tab = name;
    stop();
    chart.point(0);
    document.body.dataset.tab = name;
    for (const b of tabs.children) b.setAttribute("aria-selected", b.dataset.tab === name);
    board.hidden = name === "story";
    document.getElementById("tale").hidden = name !== "story";
    chart.marches([]);
    if (name !== "story") { if (!now || name === "battles") board.replaceChildren(); board.scrollTop = 0; refresh(); }
  }
  tabs.append(...Object.entries(NAMES).map(([key, name]) => h("button", { type: "button", role: "tab", "data-tab": key, "aria-selected": key === "story", onclick: () => show(key) }, name)));

  function draw() {
    const at = board.scrollTop, focus = document.activeElement?.dataset?.keep;
    const inner = tab === "orders" ? orders() : tab === "armies" ? armies() : battles();
    board.replaceChildren(...inner.filter(Boolean));
    board.scrollTop = at;
    const back = focus && board.querySelector(`[data-keep="${CSS.escape(focus)}"]`);
    back?.focus();
    if (back?.type === "text") back.setSelectionRange(back.value.length, back.value.length);
    if (tab !== "battles" && now) chart.marches(now.orders.filter((o) => !o.off && o.ok && o.to && o.at !== o.to).map((o) => ({ from: o.at, to: o.to, men: o.men || 0 })));
  }

  // orders

  function orders() {
    const listed = new Set(now.orders.filter((o) => o.who !== undefined).map((o) => o.who));
    const rest = now.commanders.filter((c) => !listed.has(c.id) && c.at > 0);
    const f = now.forts;
    return [
      h("div", { className: "strip" },
        h("p", {}, "Gold ", h("b", {}, num(now.gold)), " now, ", h("b", {}, num(now.left)), " left after these orders", f.saving ? ` (${num(f.saving)} is being saved up)` : "", "."),
        h("p", {}, "Forts ", h("b", {}, f.have), f.building ? `, and ${f.building} being built` : "", `. The steward wants ${f.want}: ${f.why}.`),
        h("p", { className: "quiet" }, "This is everything that will be sent. Cancel or change what you like, the steward works around it."),
        h("button", { type: "button", className: "go", onclick: () => { show("story"); say("end"); } }, "End the month with these orders")),
      ...SORTS.map(([key, title]) => section(key, title)),
      h("details", { className: "block", open: open?.part === "rest" },
        h("summary", {}, `Commanders Keeping Their Orders (${rest.length})`),
        h("ul", { className: "rows" }, rest.map((c) => h("li", {}, who(c.id), h("span", { className: "text" }, `${c.order}, in ${place(c.at)}`), changer(c.id), editor(c.id))))),
      h("details", { className: "block", open: open?.part === "lands", ontoggle: (e) => { if (e.target.open) open = { part: "lands", land: open?.land }; } },
        h("summary", {}, `Provinces and Recruitment (${now.lands.length})`), now.lands.map(land))];
  }

  function section(key, title) {
    const rows = now.orders.filter((o) => o.sort === key);
    if (!rows.length) return null;
    const groups = new Map();
    for (const o of rows) {
      const name = key === "march" && o.to ? `to ${o.to}` : key === "hire" && o.at ? `at ${o.at}` : "";
      groups.set(name, [...(groups.get(name) || []), o]);
    }
    return h("section", { className: "block" }, h("h2", {}, title), [...groups].map(([name, some]) => {
      const first = some.find((o) => o.chance) || some[0], land = Number(name.split(" ")[1]) || 0, live = some.filter((o) => !o.off);
      const men = live.reduce((n, o) => n + (o.men || 0), 0);
      return h("div", { className: "group", onmouseenter: () => chart.point(land), onmouseleave: () => chart.point(0) },
        name && h("h3", {}, name.startsWith("at") ? place(land) : `${first.text.startsWith("attacks") ? "Attack" : "March to"} ${place(land)}`,
          key === "march" && men > 0 && h("span", { className: "quiet" }, ` with ${many(men, "soldier")}`),
          first.chance && live.length > 0 && h("span", { className: first.chance.odds >= 1.25 ? "good" : first.chance.odds >= 0.9 ? "warn" : "bad" }, `, ${first.chance.words}, ${first.chance.foes ? `about ${first.chance.foes} stand there` : "nobody was seen there"}`)),
        h("ul", { className: "rows" }, some.map((o) => row(o, name))));
    }));
  }

  function row(o, grouped) {
    return h("li", { className: o.off ? "off" : o.ok ? "" : "failed" },
      o.who !== undefined ? who(o.who) : null,
      h("span", { className: "text" }, grouped.startsWith("to") ? `from ${place(o.at)}, ${o.men ? many(o.men, "soldier") : "alone"}` : o.text, !grouped && o.at && !o.to ? `, in ${place(o.at)}` : "", !o.ok && ` (not possible: ${o.said})`),
      o.by === "you" && h("span", { className: "tag" }, "yours"),
      o.who !== undefined && !o.off ? changer(o.who) : null,
      h("button", { type: "button", "data-keep": "x" + o.key, onclick: () => change(o.off ? "restore" : "cancel", { key: o.key }) }, o.off ? "Put back" : "Cancel"),
      o.who !== undefined ? editor(o.who) : null);
  }
  function who(id) {
    const c = now.commanders.find((x) => x.id === id);
    return h("button", { type: "button", className: "who", title: "Open Army", onclick: () => { chosen = id; show("armies"); } }, c.name, h("span", { className: "quiet" }, ` ${c.type}`));
  }
  const changer = (id) => h("button", { type: "button", "data-keep": "c" + id, "aria-expanded": open?.who === id, onclick: () => edit(id) }, "Change");

  async function edit(id, team = [id]) {
    if (open?.who === id) { open = null; return draw(); }
    const can = await ask("/api/options", { who: id });
    if (!can) return;
    const from = now.orders.some((o) => o.who === id) ? "" : "rest";
    open = { who: id, team, part: from, can, pick: can.can.find((x) => x.do !== "gather")?.do, more: {} };
    draw();
  }
  function editor(id) {
    if (open?.who !== id) return null;
    const list = open.can.can.filter((x) => x.do !== "gather"), row = list.find((x) => x.do === open.pick), more = open.more;
    const set = (key) => (v) => { more[key] = v; draw(); };
    const parts = [];
    if (!row) return h("p", { className: "editor quiet" }, "There is nothing else they can do this month.");
    if (Array.isArray(row.to)) {
      more.to = row.to.includes(Number(more.to)) ? Number(more.to) : row.to[0];
      parts.push(pick(row.to, more.to, set("to"), "Where to", (n) => { const p = open.can.places[n]; return `${p.name} (${p.mine ? "yours" : p.holder}${p.seen !== null && !p.mine ? `, about ${p.seen}` : ""})`; }));
    }
    if (row.spells) {
      const spell = row.spells.find((x) => x.id === Number(more.spell)) || row.spells[0];
      more.spell = spell.id;
      parts.push(pick(row.spells.map((x) => x.id), more.spell, set("spell"), "Spell", (n) => { const x = row.spells.find((y) => y.id === n); return `${x.name} (${Object.entries(x.gems).map(([p, g]) => `${g} ${p}`).join(", ")})`; }));
      if (spell.reach) {
        const all = Object.keys(now.names).map(Number).sort((a, b) => place(a).localeCompare(place(b)));
        more.at = all.includes(Number(more.at)) ? Number(more.at) : now.commanders.find((c) => c.id === id).at;
        parts.push(pick(all, more.at, set("at"), "On which province", place));
      }
    }
    if (row.items) {
      more.item = row.items.some((x) => x.id === Number(more.item)) ? Number(more.item) : row.items[0].id;
      parts.push(pick(row.items.map((x) => x.id), more.item, set("item"), "Item", (n) => { const x = row.items.find((y) => y.id === n); return `${x.name} (${Object.entries(x.gems).map(([p, g]) => `${g} ${p}`).join(", ")})`; }));
    }
    if (row.paths) {
      more.path = row.paths[more.path] ? more.path : Object.keys(row.paths)[0];
      parts.push(pick(Object.keys(row.paths), more.path, set("path"), "Path", (p) => `${p} (${row.paths[p]} gems)`));
    }
    const give = () => {
      const order = { do: row.do, who: id };
      if (Array.isArray(row.to)) order.to = more.to;
      if (row.spells) { order.spell = more.spell; if (row.spells.find((x) => x.id === more.spell).reach) order.to = more.at; }
      if (row.items) order.item = more.item;
      if (row.paths) order.path = more.path;
      const team = open.team;
      open = null;
      change("order", { do: team.map((who) => ({ ...order, who })) });
    };
    return h("div", { className: "editor" },
      pick(list.map((x) => x.do), open.pick, (v) => { open.pick = v; open.more = {}; draw(); }, "Order", (v) => v + (list.find((x) => x.do === v).gold ? ` (${list.find((x) => x.do === v).gold} gold)` : "")),
      parts, h("button", { type: "button", className: "go", onclick: give }, open.team.length > 1 ? "Give this order to the whole army" : "Give this order"));
  }

  function land(p) {
    const facts = [p.home && "capital", p.fort, p.building && `fort being built, month ${p.building}`, p.lab && "laboratory", p.temple && "temple", p.throne && "throne",
      `${num(p.population)} people`, p.unrest && `unrest ${p.unrest}`, `defence ${p.defence}`].filter(Boolean).join(", ");
    const queued = [...Object.values(p.queue.commanders), ...Object.values(p.queue.troops)].reduce((a, b) => a + b, 0);
    return h("details", { className: "land", open: open?.land === p.id, ontoggle: (e) => { if (e.target.open) { open = { part: "lands", land: p.id }; chart.point(p.id); } } },
      h("summary", {}, h("b", {}, p.name), h("span", { className: "quiet" }, ` ${facts}`), queued ? ` ${queued} being recruited` : ""),
      p.left && h("p", { className: "quiet" }, `Still unused this month: ${num(p.left.resources)} resources, ${num(p.left.points)} recruitment points, ${p.left.sacred} sacred.`),
      p.idle.length > 0 && h("p", { className: "quiet" }, "Waiting there: " + p.idle.map((u) => `${u.count} ${now.types[u.id].name}`).join(", ")),
      h("div", { className: "wide" }, h("table", {}, h("thead", {}, h("tr", {}, ["Who", "Gold", "Resources", "Points", "Health", "Armour", "Attack", "Defence", "Morale", "This month"].map((x) => h("th", { scope: "col" }, x)))),
        h("tbody", {}, ["commanders", "troops"].flatMap((part) => p.can[part].map((u) => {
          const t = now.types[u.id], count = p.queue[part][u.id] || 0;
          return h("tr", {}, h("th", { scope: "row" }, t.name, h("span", { className: "quiet" }, part === "commanders" ? " commander" : t.sacred ? ` ${t.role}, sacred` : ` ${t.role}`)), [u.gold, u.resources, u.points, t.health, t.protection, t.attack, t.defence, t.morale].map((x) => h("td", {}, x)),
            h("td", {}, h("input", { type: "number", min: 0, max: part === "commanders" ? 5 : 150, value: count, "aria-label": `${t.name}: Recruit`, "data-keep": `h${p.id} ${u.id}`,
              onchange: (e) => { const n = Math.max(0, Math.floor(Number(e.target.value) || 0)), key = `hire ${p.id} ${part} ${u.id}`; if (n === count) return; if (n) change("order", { do: { do: "hire", at: p.id, [part]: { [u.id]: n } } }); else change("cancel", { key }); } })));
        }))))));
  }

  // armies: all who stand in one place with one order fight as one, however many commanders lead them

  const icon = (kind) => h("img", { src: `/unit/${kind}/0.png`, alt: "", loading: "lazy", onerror: (e) => { e.target.style.visibility = "hidden"; } });
  const cap = (t) => t[0].toUpperCase() + t.slice(1);
  const ORDER = { none: "No order" }, TARGET = { none: "Any" }, STEP = { nothing: "No order", cast: "Cast spells", "fly and attack": "Fly and attack", "change shape": "Change shape" };
  const word = (table) => (v) => table[v] || cap(String(v));
  const goal = (c) => now.orders.find((o) => o.who === c.id && !o.off && o.sort === "march") || now.orders.find((o) => o.who === c.id && !o.off);

  function group() {
    const here = now.commanders.filter((c) => c.at > 0), all = new Map(), key = (c) => { const o = goal(c); return `${c.at} ${o?.to || "stays"}`; };
    const join = (k, c) => { if (!all.has(k)) all.set(k, { key: k, at: c.at, to: goal(c)?.to || 0, order: goal(c)?.text || c.order, heads: [] }); all.get(k).heads.push(c); };
    here.filter((c) => c.men).forEach((c) => join(key(c), c));
    const alone = [];
    for (const c of here.filter((x) => !x.men)) {
      const lead = here.find((x) => x.id === c.with), k = lead && lead.at === c.at ? key(lead) : key(c);
      if (all.has(k) && (goal(c)?.to || lead)) join(k, c); else alone.push(c);
    }
    for (const a of all.values()) { a.heads.sort((p, q) => q.men - p.men); a.men = a.heads.reduce((n, c) => n + c.men, 0); a.lead = a.heads[0]; }
    return { armies: [...all.values()].sort((p, q) => q.men - p.men), alone };
  }

  function armies() {
    const { armies: some, alone } = group();
    if (!some.length && !alone.length) return [h("p", { className: "quiet" }, "Nobody is left to lead.")];
    const single = alone.find((c) => c.id === chosen);
    const army = some.find((a) => a.heads.some((c) => c.id === chosen)) || (single || !some.length ? { key: "alone", at: (single || alone[0]).at, to: 0, heads: [single || alone[0]], men: 0, lead: single || alone[0], order: goal(single || alone[0])?.text || "" } : some[0]);
    if (!army.heads.some((c) => c.id === chosen)) chosen = army.lead.id;
    chart.point(army.to || army.at);
    return [h("div", { className: "pair" },
      h("nav", { "aria-label": "Armies" }, h("h3", {}, "Armies"), some.map((a) => chip(a.lead, a === army, `Army of ${a.lead.name}`, `${num(a.men)} in ${place(a.at)}`, a.heads.length > 1 ? many(a.heads.length, "commander") : "")),
        h("details", { open: army.key === "alone" || open?.alone, ontoggle: (e) => { if (open) open.alone = e.target.open; } }, h("summary", {}, `Other commanders (${alone.length})`), alone.map((c) => chip(c, c === single, c.name, c.type, "")))),
      whole(army, alone))];
  }
  const chip = (c, on, title, text, more) => h("button", { type: "button", className: "chip army", "aria-current": on, "data-keep": "p" + c.id, onclick: () => { chosen = c.id; slot = null; draw(); } }, icon(c.kind), h("span", {}, title, h("span", { className: "quiet" }, text), more && h("span", { className: "quiet" }, more)));

  // Battle plans show at once and are sent behind the player's back, one after the other.
  let line = Promise.resolve(), unsent = 0, slot = null;
  function fightplan(actions) {
    for (const a of actions) {
      const c = now.commanders.find((x) => x.id === a.who);
      if (a.do === "battle plan") Object.assign(c.squads.find((q) => q.squad === a.squad), { order: a.order, target: a.target, formation: a.formation, x: a.x, y: a.y });
      else if (a.do === "battle place") c.stand = { order: a.order, target: a.target, x: a.x, y: a.y };
      else if (a.do === "battle script") c.script = [...a.steps];
      c.yours = true;
    }
    draw();
    unsent++;
    line = line.then(async () => {
      const answer = await ask("/api/desk", { op: "fight", do: actions });
      unsent--;
      if (!answer) { if (!unsent) refresh(); } else if (!unsent && !(answer.desk.month !== now?.month)) { now = answer.desk; if (tab === "armies" && !board.querySelector(".dragging")) draw(); }
    });
  }
  const squadplan = (c, q, more) => ({ do: "battle plan", who: c.id, squad: q.squad, order: q.order, target: q.target, formation: q.formation, x: q.x, y: q.y, ...more });
  const standplan = (c, more) => ({ do: "battle place", who: c.id, ...c.stand, ...more });

  function whole(army, alone) {
    const { heads } = army, w = now.words, title = army.men ? `Army of ${army.lead.name}` : `${army.lead.name}, ${army.lead.type}`, squads = heads.flatMap((c) => c.squads.map((q) => ({ c, q })));
    const sum = new Map();
    for (const { q } of squads) for (const u of q.units) sum.set(u.id, (sum.get(u.id) || 0) + u.count);
    const joiners = alone.filter((c) => c.at === army.at), changed = heads.filter((c) => c.yours), shared = (get) => { const v = new Set(squads.map(get)); return v.size === 1 ? [...v][0] : ""; };
    const all = (values, key, label, text) => h("select", { "aria-label": label, "data-keep": "all" + key, onchange: (e) => { if (e.target.value) fightplan(squads.map(({ c, q }) => squadplan(c, q, { [key]: e.target.value }))); } },
      [shared(({ q }) => q[key]) ? null : h("option", { value: "" }, "Mixed"), values.map((v) => h("option", { value: v, selected: shared(({ q }) => q[key]) === v }, text(v)))].filter(Boolean));
    return h("div", { className: "commander" },
      h("h2", {}, title, changed.length > 0 && h("span", { className: "tag" }, "your battle plan")),
      h("p", {}, army.men ? `${many(army.men, "soldier")}, ${many(heads.length, "commander")}, in ${place(army.at)}. ` : `In ${place(army.at)}. `, "This month: ", h("b", {}, army.order || "no order"), ". ",
        h("button", { type: "button", "data-keep": "army order", "aria-expanded": open?.who === army.lead.id, onclick: () => edit(army.lead.id, heads.map((c) => c.id)) }, heads.length > 1 ? "Change for the whole army" : "Change")), editor(army.lead.id),
      h("h3", {}, "Commanders"),
      h("div", { className: "heads" }, heads.map((c) => h("article", { className: "head-card" }, icon(c.kind), h("div", {}, h("b", {}, c.name), h("span", { className: "quiet" }, c.type),
        h("span", { className: "quiet" }, [c.men ? `leads ${c.men} of ${c.leads}` : "", Object.entries(c.magic).map(([p, n]) => `${cap(p)} ${n}`).join(", ")].filter(Boolean).join("; ")),
        (c.health[0] < c.health[1] || c.items.length + c.wounds.length > 0) && h("span", { className: "quiet" }, [c.health[0] < c.health[1] && `health ${c.health[0]} of ${c.health[1]}`, ...c.items, ...c.wounds].filter(Boolean).join(", "))),
        c.with !== null && h("button", { type: "button", title: `${c.name}: Leave Army`, onclick: () => change("leave", { who: c.id }) }, "Leave"))),
        army.men > 0 && joiners.length > 0 && h("label", { className: "add" }, "Add to this army", pick([-1, ...joiners.map((c) => c.id)], -1, (v) => change("join", { who: Number(v), lead: army.lead.id }), "Add Commander to Army", (v) => { const c = joiners.find((x) => x.id === Number(v)); return c ? `${c.name}, ${c.type}` : "Choose a commander"; }))),
      sum.size > 0 && [h("h3", {}, "Army Composition"),
        h("div", { className: "wide" }, h("table", { className: "composition" }, h("thead", {}, h("tr", {}, ["Unit", "Number", "Health", "Armour", "Attack", "Defence", "Morale", "Map move"].map((x) => h("th", { scope: "col" }, x)))),
          h("tbody", {}, [...sum].sort((p, q) => q[1] - p[1]).map(([id, n]) => { const t = now.types[id]; return h("tr", {}, h("th", { scope: "row" }, icon(id), h("span", {}, t.name, h("span", { className: "quiet" }, ` ${t.role}${t.sacred ? ", sacred" : ""}${t.flies ? ", flies" : ""}`))), [n, t.health, t.protection, t.attack, t.defence, t.morale, t.moves].map((x) => h("td", {}, x))); }))))],
      h("h3", {}, "Placement"),
      h("p", { className: "quiet" }, "Drag a squad or a commander, or select one and use the arrow keys. The enemy comes from the right."),
      field(army),
      squads.length > 0 && [h("h3", {}, "Squad Orders"),
        h("div", { className: "wide" }, h("table", { className: "plans" }, h("thead", {}, h("tr", {}, ["Squad", "Orders", "Target", "Formation"].map((x) => h("th", { scope: "col" }, x)))), h("tbody", {},
          squads.length > 1 && h("tr", { className: "all" }, h("th", { scope: "row" }, "All squads"), h("td", {}, all(w.order, "order", "All Squads: Orders", word(ORDER))), h("td", {}, all(w.target, "target", "All Squads: Target", word(TARGET))), h("td", {}, all(w.formation, "formation", "All Squads: Formation", cap))),
          squads.map(({ c, q }, i) => { const name = `${c.name}, Squad ${q.squad + 1}`, set = (key) => (v) => fightplan([squadplan(c, q, { [key]: v })]);
            return h("tr", {}, h("th", { scope: "row" }, icon(q.units[0].id), h("span", {}, `${i + 1}. ${q.units.map((u) => `${u.count} ${now.types[u.id].name}`).join(", ")}`, h("span", { className: "quiet" }, ` ${c.name}`))),
              h("td", {}, pick(w.order, q.order, set("order"), `${name}: Orders`, word(ORDER))), h("td", {}, pick(w.target, q.target, set("target"), `${name}: Target`, word(TARGET))), h("td", {}, pick(w.formation, q.formation, set("formation"), `${name}: Formation`, cap))); })))),
        h("details", { open: open?.split, ontoggle: (e) => { if (open) open.split = e.target.open; else if (e.target.open) open = { split: true }; } }, h("summary", {}, "Divide units into squads"), heads.filter((c) => c.men).map((c) => { const kinds = c.squads.flatMap((q) => q.units.map((u) => ({ ...u, squad: q.squad })));
          return h("div", { className: "squad" }, h("p", {}, h("b", {}, c.name)), kinds.map((u) => h("label", {}, `${u.count} ${now.types[u.id].name}`, pick([0, 1, 2, 3, 4], u.squad, (v) => change("fight", { do: [{ do: "arrange", who: c.id, groups: Object.fromEntries(kinds.map((k) => [k.id, k === u ? Number(v) : k.squad])) }] }), `${c.name}, ${now.types[u.id].name}: Squad`, (n) => `Squad ${Number(n) + 1}`)))); }))],
      scripts(heads),
      changed.length > 0 && h("button", { type: "button", onclick: async () => { for (const c of changed) await change("fight as before", { who: c.id }); } }, "Give the battle plan back to the steward"));
  }

  // what every commander does in the first five rounds, and after

  function scripts(heads) {
    const w = now.words, name = (c, v) => { const x = c.spells.find((y) => y.id === v); return x ? x.name : word(STEP)(v); };
    const steps = (c) => [0, 1, 2, 3, 4].map((i) => c.script[i] ?? "nothing"), send = (some) => fightplan(some.map(([c, five]) => ({ do: "battle script", who: c.id, steps: five })));
    return [h("h3", {}, heads.length > 1 ? "Scripted Orders" : `${heads[0].name}: Scripted Orders`),
      h("p", { className: "quiet" }, "Each commander follows the script for five rounds, then the order after it. Pick a round to set it."),
      heads.map((c) => {
        const five = steps(c), at = slot?.who === c.id ? slot.i : -1;
        const set = (v) => { const next = [...five]; next[at] = v; slot = { ...slot, i: Math.min(4, at + 1), done: at === 4 }; send([[c, next]]); };
        const mages = heads.filter((x) => x !== c && x.mage), knows = (x) => five.every((v) => typeof v !== "number" || x.spells.some((y) => y.id === v));
        return h("div", { className: "script", "aria-label": `${c.name}: Scripted Orders`, role: "group" },
          h("div", { className: "script-who" }, icon(c.kind), h("span", {}, c.name, h("span", { className: "quiet" }, Object.entries(c.magic).map(([p, n]) => `${cap(p)} ${n}`).join(", ") || c.type))),
          h("div", { className: "slots" }, five.map((v, i) => h("button", { type: "button", className: `slot ${v === "nothing" ? "empty" : typeof v === "number" ? "spell" : ""}`, "aria-pressed": i === at, title: `${c.name}: Scripted Orders, Round ${i + 1}`, "data-keep": `s${c.id} ${i}`, onclick: () => { slot = i === at ? null : { who: c.id, i, find: "" }; draw(); } }, h("span", { className: "quiet" }, `Round ${i + 1}`), name(c, v)))),
          h("div", { className: "after" }, h("label", {}, "Then", pick(w.order, c.stand.order, (v) => fightplan([standplan(c, { order: v })]), `${c.name}: Orders After Script`, word(ORDER))),
            h("label", {}, "Target", pick(w.target, c.stand.target, (v) => fightplan([standplan(c, { target: v })]), `${c.name}: Target After Script`, word(TARGET)))),
          at >= 0 && h("div", { className: "palette" },
            h("p", {}, h("b", {}, `Round ${at + 1}`), h("span", { className: "quiet" }, "  choose an order or a spell")),
            h("div", { className: "choices" }, w.script.map((v) => h("button", { type: "button", "aria-pressed": five[at] === v, onclick: () => set(v) }, word(STEP)(v)))),
            c.spells.length > 0 && [h("input", { type: "text", className: "find", placeholder: `Find one of ${c.spells.length} spells`, "aria-label": `${c.name}: Find Spell`, value: slot.find, "data-keep": "find", oninput: (e) => { slot.find = e.target.value; draw(); } }),
              h("div", { className: "choices spells" }, spellbook(c.spells, slot.find).map(([path, some]) => [h("span", { className: `path ${path}` }, cap(path)), some.map((x) => h("button", { type: "button", "aria-pressed": five[at] === x.id, title: `${x.name}: ${Object.entries(x.needs).map(([p, n]) => `${cap(p)} ${n}`).join(", ")}${x.gems ? `, ${x.gems} gems` : ""}`, onclick: () => set(x.id) }, x.name, x.gems > 0 && h("span", { className: "gems" }, ` ${x.gems} gem${x.gems > 1 ? "s" : ""}`)))]))],
            h("div", { className: "choices end" }, h("button", { type: "button", onclick: () => send([[c, five.map((v, i) => (i > at ? five[at] : v))]]) }, "Repeat to round 5"), h("button", { type: "button", onclick: () => send([[c, five.map(() => "nothing")]]) }, "Clear script"),
              c.mage && mages.length > 0 && h("button", { type: "button", onclick: () => send(mages.filter(knows).map((x) => [x, five])), disabled: !mages.some(knows) }, `Copy to other mages (${mages.filter(knows).length} of ${mages.length} know these spells)`),
              h("button", { type: "button", className: "go", onclick: () => { slot = null; draw(); } }, "Done"))));
      })];
  }
  function spellbook(spells, find) {
    const out = new Map(), key = (x) => Object.entries(x.needs).sort((p, q) => q[1] - p[1])[0][0];
    for (const x of spells) if (x.name.toLowerCase().includes(find.toLowerCase())) out.set(key(x), [...(out.get(key(x)) || []), x]);
    return [...out].sort((p, q) => q[1].length - p[1].length);
  }

  function field(army) {
    const X = (x) => 220 + x * 10, Y = (y) => 140 + y * 10, w = now.words, clamp = (v, m) => Math.max(-m, Math.min(m, Math.round(v)));
    const box = s("svg", { viewBox: "0 0 440 280", class: "field", role: "group", "aria-label": "Army Placement" },
      [-15, -10, -5, 0, 5, 10, 15].map((x) => s("line", { x1: X(x), x2: X(x), y1: 12, y2: 268, class: x ? "grid" : "mid" })),
      s("text", { x: 14, y: 272 }, "back"), s("text", { x: 426, y: 272, "text-anchor": "end" }, "front, enemy →"));
    const put = (name, id, x, y, inner, done) => {
      const g = s("g", { tabindex: 0, role: "button", "aria-label": `${name}: Placement, ${x} forward, ${y} to the side`, "data-keep": id, transform: `translate(${X(x)} ${Y(y)})`, class: "piece" }, s("title", {}, `${name}: Placement`), inner);
      let from = null, to = [x, y];
      const move = () => g.setAttribute("transform", `translate(${X(to[0])} ${Y(to[1])})`);
      g.addEventListener("pointerdown", (e) => { from = [e.clientX, e.clientY]; g.classList.add("dragging"); g.setPointerCapture(e.pointerId); });
      g.addEventListener("pointermove", (e) => { if (!from) return; const k = 440 / box.getBoundingClientRect().width / 10; to = [clamp(x + (e.clientX - from[0]) * k, w.x), clamp(y + (e.clientY - from[1]) * k, w.y)]; move(); });
      g.addEventListener("pointerup", () => { g.classList.remove("dragging"); if (from && (to[0] !== x || to[1] !== y)) done({ x: to[0], y: to[1] }); from = null; });
      g.addEventListener("pointercancel", () => { g.classList.remove("dragging"); from = null; to = [x, y]; move(); });
      g.addEventListener("keydown", (e) => { const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key]; if (!d) return; e.preventDefault(); done({ x: clamp(x + d[0], w.x), y: clamp(y + d[1], w.y) }); });
      box.append(g);
    };
    let count = 0;
    for (const c of army.heads) for (const q of c.squads) {
      const men = q.units.flatMap((u) => Array(u.count).fill(now.types[u.id].role)).slice(0, 150);
      const deep = { box: Math.ceil(Math.sqrt(men.length)), line: 2, "sparse line": 2, skirmish: 5, "double line": 4 }[q.formation] || 4, step = q.formation === "skirmish" || q.formation === "sparse line" ? 6.5 : 4.6;
      const high = Math.ceil(men.length / deep), W = deep * step, H = high * step;
      put(`${++count}. ${c.name}, Squad ${q.squad + 1}`, `f${c.id} ${q.squad}`, q.x, q.y, [s("rect", { x: -W / 2 - 4, y: -H / 2 - 4, width: W + 8, height: H + 8, class: "hold" }),
        men.map((role, i) => s("circle", { cx: W / 2 - (i % deep + .5) * step, cy: -H / 2 + (Math.floor(i / deep) + .5) * step, r: 1.8, class: role })),
        s("text", { x: -W / 2 - 4, y: -H / 2 - 8 }, `${count}`)], (at) => fightplan([squadplan(c, q, at)]));
    }
    const spots = {};                                   // many can stand on one spot: their names go below each other
    for (const c of army.heads) put(c.name, `f${c.id} lead`, c.stand.x, c.stand.y, [s("path", { d: "M0 -8L7 0L0 8L-7 0Z", class: "lead" }), s("text", { x: 0, y: 20 + 11 * ((spots[`${c.stand.x} ${c.stand.y}`] = (spots[`${c.stand.x} ${c.stand.y}`] ?? -1) + 1)), "text-anchor": "middle" }, c.name)], (at) => fightplan([standplan(c, at)]));
    return h("div", {}, box, h("p", { className: "key quiet" }, [["fights", "Melee"], ["shoots", "Ranged"], ["rides", "Mounted"], ["leads", "Commander"]].map(([css, name]) => h("span", {}, h("i", { className: css }), name))));
  }

  // battles

  function battles() {
    if (!book.months.length) return [h("p", { className: "quiet" }, "No battles have been kept yet. They appear here after the month they were fought.")];
    const b = book.battles[fight.i] || book.battles[0];
    return [h("div", { className: "pair" },
      h("nav", { "aria-label": "Battles" }, h("label", {}, "Month", pick(book.months, book.month, (v) => { fight = { month: Number(v), i: 0, round: 0 }; stop(); refresh(); }, "Month")),
        book.battles.map((x, i) => h("button", { type: "button", className: "chip", "aria-current": x === b, "data-keep": "b" + i, onclick: () => { stop(); fight = { ...fight, i, round: 0 }; draw(); } },
          x.place, h("span", { className: x.won ? "good" : "bad" }, x.won ? " won" : " lost")))),
      battle(b))];
  }
  function sides(b) {
    const ours = b.mine === "defender" ? 1 : 0;
    return [{ key: ["attacker", "defender"][ours], i: ours, name: b[["attacker", "defender"][ours]], css: "us" }, { key: ["attacker", "defender"][1 - ours], i: 1 - ours, name: b[["attacker", "defender"][1 - ours]], css: "them" }];
  }
  function battle(b) {
    const two = sides(b), after = (x) => Math.max(0, b.rounds.at(-1)?.health[x.i] ?? 0) / (b.health[x.i] || 1);
    return h("article", { className: "battle" },
      h("h2", { className: b.won ? "good" : "bad" }, `${b.won ? "Victory" : "Defeat"} at ${b.place}`),
      h("div", { className: "versus" }, two.map((x) => {
        const bar = h("span", { className: "bar" }), left = h("span", { className: x.css }), men = b.start[x.i], k = men ? Math.max(0, 1 - b.lost[x.i] / men) : Math.min(1, after(x));
        left.style.width = `${100 * k}%`;
        bar.append(left);
        return h("section", {}, h("h3", {}, h("i", { className: x.css }), x.name, h("span", { className: "quiet" }, x.key === "attacker" ? " attacked" : " defended")),
          h("p", { className: "big" }, men === null ? "Unknown" : num(men), h("span", { className: "quiet" }, `${men === null ? " strength" : men === 1 ? " unit" : " units"}, ${num(b.lost[x.i])} died${b.ran?.[x.i] ? `, ${num(b.ran[x.i])} ran away` : ""}`)),
          bar, h("p", { className: "quiet" }, x.key === "defender" && b.guards ? `${num(b.guards)} of them province defence` : men && b.lost[x.i] === 0 ? "No losses" : men ? `${Math.round(100 * k)}% survived` : ""));
      })),
      h("ul", { className: "why" }, turning(b, two).map((t) => h("li", {}, t))),
      h("section", { className: "replay" }, h("h3", {}, "3D Replay"), scene(b, two)),
      h("section", { className: "by-round" }, h("h3", {}, "Round by Round"), h("div", { id: "rounds" }, curve(b, two), rounds(b, two))),
      h("section", {}, h("h3", {}, "Unit Results"), h("div", { className: "versus" }, two.map((x) => troops(b, x)).filter(Boolean)),
        troops(b, { key: "", name: "Summoned or Created in Battle", css: "both" })),
      b.tools.length > 0 && h("details", { open: fight.tools, ontoggle: (e) => { fight.tools = e.target.open; } }, h("summary", {}, "Weapons and Spells"),
        h("div", { className: "wide" }, h("table", {}, h("thead", {}, h("tr", {}, ["Who", "With", "Used", "Kills"].map((t) => h("th", { scope: "col" }, t)))),
          h("tbody", {}, b.tools.slice(0, 16).map((t) => h("tr", {}, h("th", { scope: "row" }, h("i", { className: two.find((x) => x.key === t.side)?.css || "both" }), t.who), h("td", { className: "left" }, t.how), h("td", {}, num(t.used)), h("td", {}, num(t.kills)))))))),
      h("details", { open: fight.all, ontoggle: (e) => { fight.all = e.target.open; } }, h("summary", {}, "Full Battle Log"),
        h("ol", { className: "log" }, b.rounds.map((q) => ({ q, some: told(q, two) })).filter((x) => x.some.length).map(({ q, some }) => h("li", {}, h("b", {}, `Round ${q.n}`), h("ul", {}, some))))));
  }

  function turning(b, two) {                          // the few things that decided it
    const out = [], name = (k) => two.find((x) => x.key === k)?.name;
    const best = b.units.filter((u) => u.kills).sort((p, q) => q.kills - p.kills)[0];
    const worst = b.rounds.map((r) => ({ n: r.n, dead: r.deaths.reduce((a, d) => a + d.n, 0) })).sort((p, q) => q.dead - p.dead)[0];
    const fled = b.rounds.find((r) => r.routed.length);
    if (best) out.push(`${best.name}${name(best.side) ? ` (${name(best.side)})` : ""} killed the most: ${best.kills}.`);
    if (worst?.dead > 1) out.push(`The bloodiest moment was round ${worst.n}, with ${worst.dead} dead.`);
    if (fled) out.push(`The army of ${fled.routed.join(" and ")} fled in round ${fled.n}.`);
    return out;
  }

  function troops(b, x) {
    const total = (u) => Math.max(u.start || 0, u.died + (u.ran || 0)), some = b.units.filter((u) => u.side === x.key).map((u) => ({ ...u, all: total(u) })).filter((u) => u.all || u.kills).sort((p, q) => q.all - p.all || q.kills - p.kills);
    if (!some.length) return null;
    const most = Math.max(1, ...b.units.map(total));
    return h("section", {}, h("h4", {}, h("i", { className: x.css }), x.name), h("ul", { className: "troops" }, some.map((u) => {
      const bar = h("span", { className: "bar" }), part = (n, css) => { const el = h("span", { className: css }); el.style.width = `${100 * n / most}%`; return n > 0 && el; }, ran = Math.min(u.ran || 0, u.all - u.died);
      bar.append(...[part(u.all - u.died - ran, x.css), part(ran, "fled"), part(u.died, "gone")].filter(Boolean));
      return h("li", {}, u.kind ? icon(u.kind) : h("span"), h("span", { className: "name" }, u.name, u.guard > 0 && h("span", { className: "quiet" }, u.guard === u.all ? " province defence" : ` ${u.guard} are province defence`)),
        h("span", { className: "quiet" }, [u.died ? `${u.died} of ${u.all} died` : ran ? `none of ${u.all} died` : `${u.all}, all survived`, ran && `${ran} ran away`, u.kills && `${u.kills} killed`].filter(Boolean).join(", ")), bar);
    })), h("p", { className: "key quiet" }, h("span", {}, h("i", { className: x.css }), "stood"), h("span", {}, h("i", { className: "fled" }), "ran away"), h("span", {}, h("i", { className: "gone" }), "died")));
  }

  // the 3D view keeps its place while the rest is drawn again
  let staged = "";
  function scene(b, two) {
    const key = `${book.month} ${book.battles.indexOf(b)}`;
    if (!b.film) return h("p", { className: "quiet" }, "This battle was kept before replays were recorded, so only its numbers are left.");
    if (staged !== key) {
      staged = key;
      theatre.element.classList.add("loading");
      fetch(`/api/film/${key.replace(" ", "/")}`).then((x) => x.json()).then(async (film) => {
        if (staged !== key || !film) return;
        const ok = await theatre.show(film, [b.attacker, b.defender], (n) => { const i = b.rounds.findIndex((r) => r.n === n); if (i >= 0 && i !== fight.round) { fight.round = i; again(b, two); } });
        theatre.element.classList.remove("loading");
        if (!ok) theatre.element.replaceWith(h("p", { className: "quiet" }, "This browser cannot draw in 3D."));
      }).catch(() => { staged = ""; say_so("The replay could not be loaded."); });
    } else requestAnimationFrame(theatre.paint);
    return theatre.element;
  }
  function again(b, two) { document.getElementById("rounds")?.replaceChildren(...[curve(b, two), rounds(b, two)].filter(Boolean)); }

  function curve(b, two) {
    const n = b.rounds.length, W = 900, H = 230, L = 58, R = 16, T = 14, B = 44, top = Math.max(1, ...b.rounds.flatMap((r) => r.health));
    const X = (i) => L + (n < 2 ? 0 : i * (W - L - R) / (n - 1)), Y = (v) => T + (1 - Math.max(0, v) / top) * (H - T - B);
    const at = Math.min(fight.round, n - 1), ticks = [0, .5, 1].map((k) => Math.round(top * k)), step = Math.ceil(n / 12);
    const go = (e) => { const r = svg.getBoundingClientRect(); to(Math.max(0, Math.min(n - 1, Math.round(((e.clientX - r.left) * W / r.width - L) / ((W - L - R) / Math.max(1, n - 1)))))); };
    const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, class: "curve", role: "img", "aria-label": "Strength of both sides in each round. The full battle log is further below." },
      ticks.map((v) => [s("line", { x1: L, x2: W - R, y1: Y(v), y2: Y(v), class: "grid" }), s("text", { x: L - 10, y: Y(v) + 4, "text-anchor": "end" }, num(v))]),
      b.rounds.map((r, i) => i % step === 0 && s("text", { x: X(i), y: H - 24, "text-anchor": "middle" }, r.n)),
      s("text", { x: (L + W - R) / 2, y: H - 6, "text-anchor": "middle" }, "round"),
      s("line", { x1: X(at), x2: X(at), y1: T, y2: H - B, class: "now" }),
      two.map((x) => s("polyline", { points: b.rounds.map((r, i) => `${X(i)},${Y(r.health[x.i])}`).join(" "), class: x.css })),
      two.map((x) => s("circle", { cx: X(at), cy: Y(b.rounds[at]?.health[x.i] ?? 0), r: 5, class: x.css })));
    svg.addEventListener("pointerdown", (e) => { stop(); go(e); });
    svg.addEventListener("pointermove", (e) => { if (e.buttons) go(e); });
    return h("div", {}, h("p", { className: "key" }, two.map((x) => h("span", {}, h("i", { className: x.css }), `${x.name}, strength ${num(b.rounds[at]?.health[x.i] ?? 0)}`))), svg,
      h("div", { className: "scrub" }, h("button", { type: "button", "aria-label": "Previous Round", "data-keep": "back", disabled: at === 0, onclick: () => to(at - 1) }, "‹"), h("b", {}, `Round ${b.rounds[at]?.n ?? 0} of ${b.rounds[n - 1]?.n ?? 0}`),
        h("button", { type: "button", "aria-label": "Next Round", "data-keep": "on", disabled: at === n - 1, onclick: () => to(at + 1) }, "›")));
  }
  function to(i) {
    const b = book.battles[fight.i] || book.battles[0];
    if (i === fight.round) return;
    fight.round = i;
    if (b.film) { theatre.pause(); theatre.round(b.rounds[i].n); }
    again(b, sides(b));
  }
  function stop() { theatre.pause(); }
  function told(r, two) {
    const side = (k) => two.find((x) => x.key === k)?.css || "";
    const out = r.deaths.map((d) => h("li", {}, h("i", { className: side(d.side) }), `${d.n} ${d.who} died`, d.by ? `, by ${d.by}${d.with ? ` with ${d.with}` : ""}` : ""));
    out.push(...r.spells.map((x) => h("li", {}, `${x.who} casts ${x.what}${x.n > 1 ? `, ${x.n} times` : ""}`)));
    out.push(...Object.entries(r.broke).map(([who, n]) => h("li", { className: "warn" }, `${n > 1 ? `${n} squads` : "A squad"} of ${who} breaks`)));
    out.push(...r.routed.map((who) => h("li", { className: "warn" }, `The whole army of ${who} flees`)));
    return out;
  }
  function rounds(b, two) {
    const r = b.rounds[Math.min(fight.round, b.rounds.length - 1)];
    if (!r) return null;
    const some = told(r, two);
    return h("div", { className: "round", "aria-live": "polite" },
      h("p", {}, h("b", {}, `Round ${r.n}`), h("span", { className: "quiet" }, ` ${[r.strikes && many(r.strikes, "blow"), r.shots && many(r.shots, "shot")].filter(Boolean).join(", ") || "the armies move"}`)),
      some.length ? h("ul", {}, some) : h("p", { className: "quiet" }, "Nobody falls."));
  }
  return me;
})();
