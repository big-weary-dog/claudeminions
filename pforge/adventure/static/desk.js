"use strict";
// Orders, armies and battles beside the story. The server drafts the month; every change here is sent to it and drawn again.
const desk = (() => {
  const board = document.getElementById("board"), tabs = document.getElementById("tabs");
  const NAMES = { story: "Story", orders: "Orders", armies: "Armies", battles: "Battles" };
  const SORTS = [["march", "Marches and attacks"], ["build", "Building and defence"], ["hire", "Recruiting"], ["magic", "Magic and research"], ["other", "Everything else"]];
  let tab = "story", now = null, open = null, chosen = 0, fight = { month: null, i: 0, round: 0 }, book = null, playing = 0, asked = 0;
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
    if (!now && tab !== "battles") board.replaceChildren(h("p", { className: "quiet" }, "The steward is writing the month's orders..."));
    if (tab === "battles") { book = await ask("/api/battles", fight.month ? { month: fight.month } : {}); if (ticket === asked && book) { fight.month = book.month; draw(); } return; }
    const answer = await ask("/api/desk", {});
    if (!answer || ticket !== asked) return;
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
    if (name !== "story") { board.replaceChildren(); board.scrollTop = 0; refresh(); }
  }
  tabs.append(...Object.entries(NAMES).map(([key, name]) => h("button", { type: "button", role: "tab", "data-tab": key, "aria-selected": key === "story", onclick: () => show(key) }, name)));

  function draw() {
    const at = board.scrollTop, focus = document.activeElement?.dataset?.keep;
    const inner = tab === "orders" ? orders() : tab === "armies" ? armies() : battles();
    board.replaceChildren(...inner.filter(Boolean));
    board.scrollTop = at;
    if (focus) board.querySelector(`[data-keep="${CSS.escape(focus)}"]`)?.focus();
    if (tab !== "battles" && now) chart.marches(now.orders.filter((o) => !o.off && o.ok && o.to && o.at !== o.to).map((o) => ({ from: o.at, to: o.to, men: o.men || 0 })));
  }

  // orders

  function orders() {
    const listed = new Set(now.orders.filter((o) => o.who).map((o) => o.who));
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
        h("summary", {}, `Commanders without a new order (${rest.length})`),
        h("ul", { className: "rows" }, rest.map((c) => h("li", {}, who(c.id), h("span", { className: "text" }, `${c.order}, in ${place(c.at)}`), changer(c.id), editor(c.id))))),
      h("details", { className: "block", open: open?.part === "lands", ontoggle: (e) => { if (e.target.open) open = { part: "lands", land: open?.land }; } },
        h("summary", {}, `Recruit and look after ${many(now.lands.length, "province")}`), now.lands.map(land))];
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
      o.who ? who(o.who) : null,
      h("span", { className: "text" }, grouped.startsWith("to") ? `from ${place(o.at)}, ${o.men ? many(o.men, "soldier") : "alone"}` : o.text, !grouped && o.at && !o.to ? `, in ${place(o.at)}` : "", !o.ok && ` (not possible: ${o.said})`),
      o.by === "you" && h("span", { className: "tag" }, "yours"),
      o.who && !o.off ? changer(o.who) : null,
      h("button", { type: "button", "data-keep": "x" + o.key, onclick: () => change(o.off ? "restore" : "cancel", { key: o.key }) }, o.off ? "Put back" : "Cancel"),
      o.who ? editor(o.who) : null);
  }
  function who(id) {
    const c = now.commanders.find((x) => x.id === id);
    return h("button", { type: "button", className: "who", title: "Show this commander and their army", onclick: () => { chosen = id; show("armies"); } }, c.name, h("span", { className: "quiet" }, ` ${c.type}`));
  }
  const changer = (id) => h("button", { type: "button", "data-keep": "c" + id, "aria-expanded": open?.who === id, onclick: () => edit(id) }, "Change");

  async function edit(id) {
    if (open?.who === id) { open = null; return draw(); }
    const can = await ask("/api/options", { who: id });
    if (!can) return;
    const from = now.orders.some((o) => o.who === id) ? "" : "rest";
    open = { who: id, part: from, can, pick: can.can.find((x) => x.do !== "gather")?.do, more: {} };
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
      open = null;
      change("order", { do: order });
    };
    return h("div", { className: "editor" },
      pick(list.map((x) => x.do), open.pick, (v) => { open.pick = v; open.more = {}; draw(); }, "New order", (v) => v + (list.find((x) => x.do === v).gold ? ` (${list.find((x) => x.do === v).gold} gold)` : "")),
      parts, h("button", { type: "button", className: "go", onclick: give }, "Give this order"));
  }

  function land(p) {
    const facts = [p.home && "capital", p.fort, p.building && `fort being built, month ${p.building}`, p.lab && "laboratory", p.temple && "temple", p.throne && "throne",
      `${num(p.population)} people`, p.unrest && `unrest ${p.unrest}`, `defence ${p.defence}`].filter(Boolean).join(", ");
    const queued = [...Object.values(p.queue.commanders), ...Object.values(p.queue.troops)].reduce((a, b) => a + b, 0);
    return h("details", { className: "land", open: open?.land === p.id, ontoggle: (e) => { if (e.target.open) { open = { part: "lands", land: p.id }; chart.point(p.id); } } },
      h("summary", {}, h("b", {}, p.name), h("span", { className: "quiet" }, ` ${facts}`), queued ? ` ${queued} called up` : ""),
      p.left && h("p", { className: "quiet" }, `Still unused this month: ${num(p.left.resources)} resources, ${num(p.left.points)} recruitment points, ${p.left.sacred} sacred.`),
      p.idle.length > 0 && h("p", { className: "quiet" }, "Waiting there: " + p.idle.map((u) => `${u.count} ${now.types[u.id].name}`).join(", ")),
      h("div", { className: "wide" }, h("table", {}, h("thead", {}, h("tr", {}, ["Who", "Gold", "Resources", "Points", "Health", "Armour", "Attack", "Defence", "Morale", "This month"].map((x) => h("th", { scope: "col" }, x)))),
        h("tbody", {}, ["commanders", "troops"].flatMap((part) => p.can[part].map((u) => {
          const t = now.types[u.id], count = p.queue[part][u.id] || 0;
          return h("tr", {}, h("th", { scope: "row" }, t.name, h("span", { className: "quiet" }, part === "commanders" ? " commander" : t.sacred ? ` ${t.role}, sacred` : ` ${t.role}`)), [u.gold, u.resources, u.points, t.health, t.protection, t.attack, t.defence, t.morale].map((x) => h("td", {}, x)),
            h("td", {}, h("input", { type: "number", min: 0, max: part === "commanders" ? 5 : 150, value: count, "aria-label": `${t.name} to call up`, "data-keep": `h${p.id} ${u.id}`,
              onchange: (e) => { const n = Math.max(0, Math.floor(Number(e.target.value) || 0)), key = `hire ${p.id} ${part} ${u.id}`; if (n === count) return; if (n) change("order", { do: { do: "hire", at: p.id, [part]: { [u.id]: n } } }); else change("cancel", { key }); } })));
        }))))));
  }

  // armies

  function armies() {
    const armed = now.commanders.filter((c) => c.men && c.at > 0), all = [...armed, ...now.commanders.filter((c) => !c.men && c.at > 0)];
    const c = all.find((x) => x.id === chosen) || armed[0] || all[0];
    if (!c) return [h("p", { className: "quiet" }, "Nobody is left to lead.")];
    chosen = c.id;
    chart.point(c.at);
    const places = [...new Set(armed.map((x) => x.at))];
    return [h("div", { className: "pair" },
      h("nav", { "aria-label": "Armies" }, places.map((n) => h("div", {}, h("h3", {}, place(n), h("span", { className: "quiet" }, ` ${num(armed.filter((x) => x.at === n).reduce((a, x) => a + x.men, 0))}`)),
        armed.filter((x) => x.at === n).map(chip))),
      h("details", { open: !c.men }, h("summary", {}, "Without soldiers"), all.filter((x) => !x.men).map(chip))),
      commander(c))];
  }
  const chip = (c) => h("button", { type: "button", className: "chip", "aria-current": c.id === chosen, "data-keep": "p" + c.id, onclick: () => { chosen = c.id; draw(); } }, c.name, h("span", { className: "quiet" }, ` ${c.men || c.type}`));

  function commander(c) {
    const fightplan = (action) => change("fight", { do: { ...action, who: c.id } });
    const plan = (q, more) => fightplan({ do: "battle plan", squad: q.squad, order: q.order, target: q.target, formation: q.formation, x: q.x, y: q.y, ...more });
    const stand = (more) => fightplan({ do: "battle place", ...c.stand, ...more });
    const w = now.words, order = now.orders.find((o) => o.who === c.id && !o.off);
    const kinds = c.squads.flatMap((q) => q.units.map((u) => ({ ...u, squad: q.squad })));
    const five = [0, 1, 2, 3, 4], spell = new Map(c.spells.map((x) => [x.id, x]));
    const steps = five.map((i) => c.script[i] ?? "nothing");
    return h("div", { className: "commander" },
      h("h2", {}, `${c.name}, ${c.type}`, c.yours && h("span", { className: "tag" }, "your battle plan")),
      h("p", {}, `In ${place(c.at)}. This month: `, h("b", {}, order ? order.text : c.order), ". ", changer(c.id)), editor(c.id),
      h("p", { className: "quiet" }, [`health ${c.health[0]} of ${c.health[1]}`, `leads ${c.men} of ${c.leads}`, Object.entries(c.magic).map(([p, n]) => `${p} ${n}`).join(", "), c.items.join(", "), c.wounds.join(", ")].filter(Boolean).join("; ") + "."),
      c.squads.length > 0 && [h("h3", {}, "Who is in it"),
        h("div", { className: "wide" }, h("table", {}, h("thead", {}, h("tr", {}, ["Soldiers", "Number", "Health", "Armour", "Attack", "Defence", "Morale", "Moves", "Squad"].map((x) => h("th", { scope: "col" }, x)))),
          h("tbody", {}, kinds.map((u) => { const t = now.types[u.id]; return h("tr", {}, h("th", { scope: "row" }, t.name, h("span", { className: "quiet" }, ` ${t.role}${t.sacred ? ", sacred" : ""}${t.flies ? ", flies" : ""}`)),
            [u.count, t.health, t.protection, t.attack, t.defence, t.morale, t.moves].map((x) => h("td", {}, x)),
            h("td", {}, pick(five, u.squad, (v) => fightplan({ do: "arrange", groups: Object.fromEntries(kinds.map((k) => [k.id, k === u ? Number(v) : k.squad])) }), `Squad for ${t.name}`, (n) => Number(n) + 1))); })))) ],
      h("h3", {}, "Where they stand"),
      h("p", { className: "quiet" }, "Drag a squad, or select it and use the arrow keys. The enemy comes from the right. Shapes are a sketch, not to scale."),
      field(c, plan, stand),
      c.squads.map((q) => h("div", { className: "squad" }, h("p", {}, h("b", {}, `Squad ${q.squad + 1}`), h("span", { className: "quiet" }, "  " + q.units.map((u) => `${u.count} ${now.types[u.id].name}`).join(", "))),
        h("label", {}, "Order", pick(w.order, q.order, (v) => plan(q, { order: v }), `Order for squad ${q.squad + 1}`)),
        h("label", {}, "Target", pick(w.target, q.target, (v) => plan(q, { target: v }), `Target for squad ${q.squad + 1}`)),
        h("label", {}, "Formation", pick(w.formation, q.formation, (v) => plan(q, { formation: v }), `Formation of squad ${q.squad + 1}`)))),
      h("h3", {}, `What ${c.name} does in battle`),
      h("div", { className: "squad" }, five.map((i) => h("label", {}, `Round ${i + 1}`, pick([...w.script, ...c.spells.map((x) => x.id)], steps[i], (v) => {
        const next = steps.map((x, k) => (k === i ? (/^\d+$/.test(v) ? Number(v) : v) : x));
        fightplan({ do: "battle script", steps: next });
      }, `Round ${i + 1}`, (v) => spell.has(v) ? `${spell.get(v).name}${spell.get(v).gems ? ` (${spell.get(v).gems} gems)` : ""}` : v === "cast" ? "any spell" : v)))),
      h("div", { className: "squad" }, h("label", {}, "After that", pick(w.order, c.stand.order, (v) => stand({ order: v }), "Order after the script")), h("label", {}, "Target", pick(w.target, c.stand.target, (v) => stand({ target: v }), "Target after the script"))),
      c.yours && h("button", { type: "button", onclick: () => change("fight as before", { who: c.id }) }, "Go back to the steward's battle plan"));
  }

  function field(c, plan, stand) {
    const X = (x) => 220 + x * 10, Y = (y) => 140 + y * 10, w = now.words, clamp = (v, m) => Math.max(-m, Math.min(m, Math.round(v)));
    const box = s("svg", { viewBox: "0 0 440 280", class: "field", role: "group", "aria-label": "The battlefield, our side" },
      [-15, -10, -5, 0, 5, 10, 15].map((x) => s("line", { x1: X(x), x2: X(x), y1: 12, y2: 268, class: x ? "grid" : "mid" })),
      s("text", { x: 14, y: 272 }, "back"), s("text", { x: 426, y: 272, "text-anchor": "end" }, "front, enemy →"));
    const put = (name, x, y, inner, done) => {
      const g = s("g", { tabindex: 0, role: "button", "aria-label": `${name}, ${x} forward, ${y} to the side`, "data-keep": `f${c.id} ${name}`, transform: `translate(${X(x)} ${Y(y)})`, class: "piece" }, inner);
      let from = null, to = [x, y];
      const move = () => g.setAttribute("transform", `translate(${X(to[0])} ${Y(to[1])})`);
      g.addEventListener("pointerdown", (e) => { from = [e.clientX, e.clientY]; g.setPointerCapture(e.pointerId); });
      g.addEventListener("pointermove", (e) => { if (!from) return; const k = 440 / box.getBoundingClientRect().width / 10; to = [clamp(x + (e.clientX - from[0]) * k, w.x), clamp(y + (e.clientY - from[1]) * k, w.y)]; move(); });
      g.addEventListener("pointerup", () => { if (from && (to[0] !== x || to[1] !== y)) done({ x: to[0], y: to[1] }); from = null; });
      g.addEventListener("pointercancel", () => { from = null; to = [x, y]; move(); });
      g.addEventListener("keydown", (e) => { const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key]; if (!d) return; e.preventDefault(); done({ x: clamp(x + d[0], w.x), y: clamp(y + d[1], w.y) }); });
      box.append(g);
    };
    for (const q of c.squads) {
      const men = q.units.flatMap((u) => Array(u.count).fill(now.types[u.id].role)).slice(0, 150);
      const deep = { box: Math.ceil(Math.sqrt(men.length)), line: 2, "sparse line": 2, skirmish: 5, "double line": 4 }[q.formation] || 4, step = q.formation === "skirmish" || q.formation === "sparse line" ? 6.5 : 4.6;
      const high = Math.ceil(men.length / deep), W = deep * step, H = high * step;
      put(`Squad ${q.squad + 1}`, q.x, q.y, [s("rect", { x: -W / 2 - 4, y: -H / 2 - 4, width: W + 8, height: H + 8, class: "hold" }),
        men.map((role, i) => s("circle", { cx: W / 2 - (i % deep + .5) * step, cy: -H / 2 + (Math.floor(i / deep) + .5) * step, r: 1.8, class: role })),
        s("text", { x: -W / 2 - 4, y: -H / 2 - 8 }, `${q.squad + 1}`)], (at) => plan(q, at));
    }
    put(c.name, c.stand.x, c.stand.y, [s("path", { d: "M0 -8L7 0L0 8L-7 0Z", class: "lead" }), s("text", { x: 0, y: 20, "text-anchor": "middle" }, c.name)], (at) => stand(at));
    return h("div", {}, box, h("p", { className: "key quiet" }, [["fights", "on foot"], ["shoots", "shoots"], ["rides", "rides"], ["leads", "commander"]].map(([css, name]) => h("span", {}, h("i", { className: css }), name))));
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
        const bar = h("span", { className: "bar" }), left = h("span", { className: x.css }), k = Math.min(1, after(x)), men = b.start[x.i];
        left.style.width = `${100 * k}%`;
        bar.append(left);
        return h("section", {}, h("h3", {}, h("i", { className: x.css }), x.name, h("span", { className: "quiet" }, x.key === "attacker" ? " attacked" : " defended")),
          h("p", { className: "big" }, men ? num(men) : "Local guard", h("span", { className: "quiet" }, men ? ` soldiers${b.lost[x.i] > men ? " and local guards" : ""}, ${num(b.lost[x.i])} died` : ` only, ${num(b.lost[x.i])} died`)),
          bar, h("p", { className: "quiet" }, `${Math.round(100 * k)}% of its health was left on the field`));
      })),
      h("ul", { className: "why" }, turning(b, two).map((t) => h("li", {}, t))),
      h("section", { className: "replay" }, h("h3", {}, "Round by round"), curve(b, two), rounds(b, two)),
      h("section", {}, h("h3", {}, "How the soldiers did"), h("div", { className: "versus" }, two.map((x) => troops(b, x)).filter(Boolean)),
        troops(b, { key: "", name: "Fought on both sides, or unclear", css: "both" })),
      b.tools.length > 0 && h("details", { open: fight.tools, ontoggle: (e) => { fight.tools = e.target.open; } }, h("summary", {}, "Weapons and spells"),
        h("div", { className: "wide" }, h("table", {}, h("thead", {}, h("tr", {}, ["Who", "With", "Used", "Kills"].map((t) => h("th", { scope: "col" }, t)))),
          h("tbody", {}, b.tools.slice(0, 16).map((t) => h("tr", {}, h("th", { scope: "row" }, h("i", { className: two.find((x) => x.key === t.side)?.css || "both" }), t.who), h("td", { className: "left" }, t.how), h("td", {}, num(t.used)), h("td", {}, num(t.kills)))))))),
      h("details", { open: fight.all, ontoggle: (e) => { fight.all = e.target.open; } }, h("summary", {}, "Every round in words"),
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
    const some = b.units.filter((u) => u.side === x.key).map((u) => ({ ...u, all: Math.max(u.start || 0, u.died + u.fled) })).filter((u) => u.all || u.kills).sort((p, q) => q.all - p.all || q.kills - p.kills);
    if (!some.length) return null;
    const most = Math.max(1, ...b.units.map((u) => Math.max(u.start || 0, u.died + u.fled)));
    const guards = some.some((u) => u.died + u.fled > (u.start || 0));
    return h("section", {}, h("h4", {}, h("i", { className: x.css }), x.name), h("ul", { className: "troops" }, some.map((u) => {
      const left = Math.max(0, u.all - u.died), bar = h("span", { className: "bar" }), alive = h("span", { className: x.css }), gone = h("span", { className: "gone" });
      alive.style.width = `${100 * left / most}%`;
      gone.style.width = `${100 * u.died / most}%`;
      bar.append(...[left && alive, u.died && gone].filter(Boolean));
      return h("li", {}, h("span", { className: "name" }, u.name), h("span", { className: "quiet" }, [u.all && (u.died ? `${u.died} of ${u.all} died` : `${u.all}, all survived`), u.fled && `${u.fled} fled`, u.kills && `${u.kills} killed`].filter(Boolean).join(", ")), bar);
    })), guards && h("p", { className: "quiet" }, "Local guards joined in. The game never says how many, so only their dead and fled are counted."));
  }

  function curve(b, two) {
    const n = b.rounds.length, W = 900, H = 230, L = 58, R = 16, T = 14, B = 44, top = Math.max(1, ...b.rounds.flatMap((r) => r.health));
    const X = (i) => L + (n < 2 ? 0 : i * (W - L - R) / (n - 1)), Y = (v) => T + (1 - Math.max(0, v) / top) * (H - T - B);
    const at = Math.min(fight.round, n - 1), ticks = [0, .5, 1].map((k) => Math.round(top * k)), step = Math.ceil(n / 12);
    const go = (e) => { const r = svg.getBoundingClientRect(); to(Math.max(0, Math.min(n - 1, Math.round(((e.clientX - r.left) * W / r.width - L) / ((W - L - R) / Math.max(1, n - 1)))))); };
    const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, class: "curve", role: "img", "aria-label": "Health of both sides in each round. Every round in words is further below." },
      ticks.map((v) => [s("line", { x1: L, x2: W - R, y1: Y(v), y2: Y(v), class: "grid" }), s("text", { x: L - 10, y: Y(v) + 4, "text-anchor": "end" }, num(v))]),
      b.rounds.map((r, i) => i % step === 0 && s("text", { x: X(i), y: H - 24, "text-anchor": "middle" }, r.n)),
      s("text", { x: (L + W - R) / 2, y: H - 6, "text-anchor": "middle" }, "round"),
      s("line", { x1: X(at), x2: X(at), y1: T, y2: H - B, class: "now" }),
      two.map((x) => s("polyline", { points: b.rounds.map((r, i) => `${X(i)},${Y(r.health[x.i])}`).join(" "), class: x.css })),
      two.map((x) => s("circle", { cx: X(at), cy: Y(b.rounds[at]?.health[x.i] ?? 0), r: 5, class: x.css })));
    svg.addEventListener("pointerdown", (e) => { stop(); go(e); });
    svg.addEventListener("pointermove", (e) => { if (e.buttons) go(e); });
    return h("div", {}, h("p", { className: "key" }, two.map((x) => h("span", {}, h("i", { className: x.css }), `${x.name}, health ${num(b.rounds[at]?.health[x.i] ?? 0)}`))), svg,
      h("div", { className: "scrub" }, h("button", { type: "button", className: "go", "data-keep": "play", onclick: () => (playing ? stop(true) : play(n)) }, playing ? "Pause" : "Play"),
        h("button", { type: "button", "aria-label": "Previous round", "data-keep": "back", disabled: at === 0, onclick: () => { stop(); to(at - 1); } }, "‹"),
        h("input", { type: "range", min: 0, max: n - 1, value: at, "aria-label": "Round", "data-keep": "scrub", oninput: (e) => { stop(); to(Number(e.target.value)); } }),
        h("button", { type: "button", "aria-label": "Next round", "data-keep": "on", disabled: at === n - 1, onclick: () => { stop(); to(at + 1); } }, "›")));
  }
  function to(i) { if (i !== fight.round) { fight.round = i; draw(); } }
  function stop(again) { clearInterval(playing); playing = 0; if (again === true) draw(); }
  function play(n) {
    if (fight.round >= n - 1) fight.round = 0;
    playing = setInterval(() => { if (fight.round >= n - 1) stop(true); else to(fight.round + 1); }, 700);
    draw();
  }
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
    return h("div", { className: "round", "aria-live": playing ? "off" : "polite" },
      h("p", {}, h("b", {}, `Round ${r.n}`), h("span", { className: "quiet" }, ` ${[r.strikes && many(r.strikes, "blow"), r.shots && many(r.shots, "shot")].filter(Boolean).join(", ") || "the armies move"}`)),
      some.length ? h("ul", {}, some) : h("p", { className: "quiet" }, "Nobody falls."));
  }
  return me;
})();
