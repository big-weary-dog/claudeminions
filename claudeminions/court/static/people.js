"use strict";
// Who is at court.
const people = (() => {
  const { h, el, draw } = page;
  const count = (n, one, many) => `${n} ${n === 1 ? one : many}`;
  function show(now) {
    draw(el("people"), h("h2", { textContent: "At court" }), ...[...now.people].sort((a, b) => b.noble - a.noble || b.renown - a.renown).map((p) => h("article", { className: p.id === now.me ? "me" : "" },
      h("h3", { textContent: p.title }), h("p", { className: "quiet", textContent: `"${p.motto}"` }),
      h("p", { textContent: [`${p.renown} renown`, count(p.officers, "commander", "commanders"), p.lands.length ? count(p.lands.length, "land", "lands") : "", p.ready ? "ready" : ""].filter(Boolean).join(" · ") }))));
  }
  return { show };
})();
