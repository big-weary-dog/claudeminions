"use strict";
// What is yours: commanders, lands, the orders you gave, and gifts.
const own = (() => {
  const { h, act, draw, pick, line, button, el } = page;
  const PLAIN = { defend: "Stay and guard", patrol: "Patrol", research: "Study magic", search: "Look for magic sites", preach: "Preach", hide: "Stay hidden", pillage: "Pillage", raid: "Raid", storm: "Storm the fort", "break siege": "Break the siege",
    "build fort": "Build a fort", "build temple": "Build a temple", "build lab": "Build a laboratory", "claim throne": "Claim the throne", "blood hunt": "Hunt for blood slaves", "attack here": "Attack here" };

  function officer(o, now) {
    const a = o.about, given = now.orders.filter((x) => x.do.who === o.id && x.do.do !== "gather").at(-1), choices = [["", given ? given.said : "Give an order"]], army = (a.army || []).map((u) => `${u.count} ${u.name}`).join(", ");
    for (const c of o.can) {
      if (c.do === "move") choices.push(...c.to.map((n) => [JSON.stringify({ do: "move", who: o.id, to: n }), `${n in now.holders ? "Go to" : "Attack"} ${now.names[n] || `province ${n}`}${o.odds[n] ? `: ${o.odds[n]}` : ""}`]));
      else if (PLAIN[c.do]) choices.push([JSON.stringify({ do: c.do, who: o.id }), PLAIN[c.do]]);
    }
    const s = pick(`order${o.id}`, `Order for ${a.name}`, choices);
    s.onchange = async () => { if (s.value) { const todo = JSON.parse(s.value); s.value = ""; await act("order", { do: todo }); } };
    return h("article", {}, h("h3", { textContent: a.name || "?" }), h("p", { className: "quiet", textContent: `${a.type}, in ${o.place}` }), h("p", { textContent: army || "No soldiers" }), s,
      o.waiting ? button(`Take ${o.waiting === 1 ? "the soldier" : `the ${o.waiting} soldiers`} waiting here`, () => act("order", { do: { do: "gather", who: o.id } })) : null,
      now.lands.some((l) => l.id === o.at) ? null : hire(`for${o.id}`, o.at, o.place, { troops: o.troops }));
  }
  function hire(keep, at, place, can) {
    const rows = [...(can.commanders || []).map((u) => ["commanders", u]), ...(can.troops || []).map((u) => ["troops", u])];
    if (!rows.length) return null;
    const what = pick(`hire${keep}`, `Whom to hire in ${place}`, rows.map(([part, u]) => [`${part} ${u.id}`, `${u.name}, ${u.gold} gold`])), many = h("input", { type: "number", min: 1, max: 50, value: 1, "aria-label": "How many" });
    many.dataset.keep = `many${keep}`;
    return h("div", { className: "row" }, what, many, button("Hire", () => { const [part, id] = what.value.split(" "); act("order", { do: { do: "hire", at, [part]: { [id]: Number(many.value) } } }); }));
  }
  function land(l) {
    return h("article", {}, h("h3", { textContent: l.name + (l.seat ? ", your seat" : "") }), h("p", { className: "quiet", textContent: `${l.income} gold a month${l.fort ? ", a fort" : ""}` }),
      hire(l.id, l.id, l.name, l.hire));
  }
  function gift(now) {
    const things = [["gold", "Gold"], ...now.lands.filter((l) => !l.seat).map((l) => [`land ${l.id}`, l.name]), ...now.officers.map((o) => [`officer ${o.id}`, o.about.name])];
    const others = now.people.filter((p) => p.id !== now.me).map((p) => [p.id, p.title]), what = pick("gift", "What to give", things), to = pick("giftto", "To whom", [...others, ["", "The crown"]]), many = h("input", { type: "number", min: 1, value: 10, "aria-label": "How much gold" });
    many.dataset.keep = "giftgold";
    return h("details", { id: "giving" }, h("summary", { textContent: "Give something away" }), h("div", { className: "row" }, what, many, to, button("Give", () => { const [kind, n] = what.value.split(" "); act("give", { to: to.value, [kind]: Number(n ?? many.value) }); })));
  }
  function show(now) {
    draw(el("own"),
      h("h2", { textContent: "Your orders this month" }), now.orders.length ? h("ul", { className: "orders" }, ...now.orders.map((o, n) => h("li", {}, h("span", { className: o.wrong ? "bad" : "", textContent: o.wrong ? `${o.said} Not any more: ${o.wrong}` : o.said }), button("Undo", () => act("cancel", { n }), { "aria-label": `Undo: ${o.said}` })))) : h("p", { className: "quiet", textContent: "None yet. If you do not say that you are ready, the crown's steward leads your company for you." }),
      h("h2", { textContent: "Your company" }), ...(now.officers.length ? now.officers.map((o) => officer(o, now)) : [h("p", { className: "quiet", textContent: "Nobody follows you now. A commander will, as soon as one is free." })]),
      h("h2", { textContent: "Your land" }), ...(now.lands.length ? now.lands.map(land) : [h("p", { className: "quiet", textContent: `None. A noble needs a fort, and forts go to captains with at least ${now.worthy} renown.` })]),
      gift(now));
  }
  return { show };
})();
