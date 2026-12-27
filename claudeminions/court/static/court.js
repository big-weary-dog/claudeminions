"use strict";
// The front door, and the clock: asks for news and hands it to the parts of the page.
(() => {
  const { h, el, ask, act, sit, seated, button, draw } = page;
  let version = 0, busy = false;
  async function look() {
    if (!seated() || busy) return;
    busy = true;
    try {
      const now = await ask("look", { since: version });
      if (now.same) return;
      version = now.version;
      el("door").hidden = true; el("court").hidden = false;
      const me = now.people.find((p) => p.id === now.me), waiting = now.people.filter((p) => !p.ready).map((p) => (p === me ? "you" : p.name));
      document.title = `${me.name}, month ${now.month}`;
      draw(el("self"), h("b", { textContent: me.title }), h("span", { textContent: `${now.gold} gold` }), h("span", { textContent: `${me.renown} renown` }));
      draw(el("month"), h("span", { textContent: `${now.nation}, month ${now.month}` }),
        ...(now.ended ? [h("b", { textContent: now.ended })] : now.closing ? [h("b", { textContent: "The month is passing" })]
          : [h("span", { className: "quiet", textContent: waiting.length ? `Waiting for ${waiting.join(", ")}` : "" }), button(me.ready ? "Not ready after all" : "I am ready", () => act("ready", { yes: !me.ready }), { className: me.ready ? "" : "main" }),
            now.may_call && me.ready ? button("End the month without them", () => act("call")) : null]));
      el("court").classList.toggle("closing", now.closing);
      own.show(now); hall.show(now); people.show(now); chart.show(now.map);
    } catch (e) {
      if (e.code === 403) { sit(""); version = 0; door(); } else page.notice("The court does not answer. Trying again.");
    } finally { busy = false; }
  }
  function door() { el("court").hidden = true; el("door").hidden = false; }
  el("oath").onsubmit = async (e) => {
    e.preventDefault();
    const f = e.target.elements;
    try { sit((await ask("join", { name: f.name.value, house: f.house.value, motto: f.motto.value, style: f.style.value })).key); await look(); } catch (err) { el("refusal").textContent = err.message; }
  };
  page.onchange(look);
  if (seated()) look(); else door();
  setInterval(look, 2000);
})();
