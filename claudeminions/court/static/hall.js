"use strict";
// The hall: what was done, what was said, and the claims that are being fought over.
const hall = (() => {
  const { h, act, draw, pick, line, button, el } = page;
  function claim(c, now) {
    const title = (id) => now.people.find((p) => p.id === id)?.title || "the crown", words = line(`claim${c.id}`, "What you say about it", "Your words"), say = (op, how) => act(op, { claim: c.id, how, text: words.value });
    const answered = { yield: " yields.", stand: " stands." }[c.answer];
    const part = now.me === c.by ? null : now.me === c.against ? h("div", { className: "row" }, words, button("Stand", () => say("answer", "stand")), button("Yield the land", () => say("answer", "yield")))
      : h("div", { className: "row" }, words, button("Speak for the claim", () => say("speak", "by")), button("Speak against it", () => say("speak", "against")));
    return h("article", { className: "claim" }, h("h3", { textContent: `${title(c.by)} ${c.way === "arms" ? "will fight" : "claims"} ${c.way === "arms" ? `${title(c.against)} for ` : ""}${now.names[c.land]}` }), h("blockquote", { textContent: c.plea }),
      answered ? h("p", { textContent: `${title(c.against)}${answered}${c.reply ? ` "${c.reply}"` : ""}` }) : c.against ? h("p", { className: "quiet", textContent: `${title(c.against)} has not answered.` }) : null,
      ...Object.entries(c.voices).map(([id, [side, text]]) => h("p", { textContent: `${title(id)} is ${side === "by" ? "for" : "against"} it${text ? `: "${text}"` : "."}` })),
      h("p", { className: "quiet", textContent: c.way === "arms" ? "Their companies fight at the end of the month." : `The court so far: ${c.count.by} for, ${c.count.against} against. It decides at the end of the month.` }), part);
  }
  function call(c, now) {
    const title = (id) => now.people.find((p) => p.id === id)?.title || "the crown", going = Object.entries(c.going), mine = now.officers.filter((o) => !(o.id in c.going) && o.can.some((x) => x.do === "move" && x.to.includes(c.land)));
    const each = {}; for (const [n, who] of going) each[who] = (each[who] || 0) + (c.soldiers[n] || 0);
    return h("article", { className: "claim" }, h("h3", { textContent: `${title(c.by)} calls you to ${now.names[c.land]}` }), h("blockquote", { textContent: c.text }),
      h("p", { textContent: going.length ? `Marching: ${Object.entries(each).map(([who, n]) => `${title(who)} with ${n}`).join(", ")}${c.host.length ? `, and the crown's host with ${c.ready}` : ""}.` : "Nobody marches yet." }),
      h("p", { className: "quiet", textContent: `${c.odds ? `Together: ${c.odds}.` : c.ready ? `The crown's host stands near with ${c.ready}. With them alone: ${c.might}.` : ""}${c.seen ? "" : " No scout has looked, so nobody can be sure."}${c.ready && !c.host.length ? " The host comes when somebody marches and it helps." : ""}` }),
      mine.length ? h("div", { className: "row" }, ...mine.map((o) => button(`Send ${o.about.name}`, () => act("order", { do: { do: "move", who: o.id, to: c.land } })))) : null);
  }
  function summon(now) {
    const lands = Object.entries(now.names).filter(([n]) => !(n in now.holders));
    if (!lands.length || now.calls.some((c) => c.by === now.me)) return null;
    const land = pick("callland", "Against which land", lands), words = line("callwords", "What you say", "Who comes with me?");
    return h("details", { id: "calling" }, h("summary", { textContent: "Call the court to arms" }), h("div", { className: "row" }, land, words, button("Call them", async () => { if (await act("summon", { land: Number(land.value), text: words.value })) words.value = ""; })));
  }
  function make(now) {
    const mine = now.people.find((p) => p.id === now.me), lands = Object.entries(now.holders).filter(([n, who]) => who !== now.me && Number(n) !== now.capital && (mine.noble || now.forts.includes(Number(n))));
    if (!lands.length || now.claims.some((c) => c.by === now.me)) return null;
    const land = pick("claimland", "Which land", lands.map(([n, who]) => [n, `${now.names[n]} (${now.people.find((p) => p.id === who)?.name || "the crown"})`])), way = pick("claimway", "How", [["court", "before the court"], ["arms", "by arms"]]), plea = line("claimplea", "Why it should be yours", "Why it should be yours");
    return h("details", { id: "claiming" }, h("summary", { textContent: mine.noble ? "Claim land" : "Claim a fort" }), h("div", { className: "row" }, land, way, plea, button("Make the claim", async () => { if (await act("claim", { land: Number(land.value), way: way.value, text: plea.value })) plea.value = ""; })));
  }
  function show(now) {
    draw(el("claims"), ...now.calls.map((c) => call(c, now)), ...now.claims.map((c) => claim(c, now)), h("div", { className: "starts" }, summon(now), make(now)));
    const name = (id) => now.people.find((p) => p.id === id)?.name || "Someone", talk = el("talk"), low = talk.scrollTop + talk.clientHeight > talk.scrollHeight - 40, months = [...new Set([...now.deeds, ...now.words].map((x) => x.month))].sort((a, b) => a - b);
    talk.replaceChildren(...months.flatMap((m) => [h("h2", { textContent: `Month ${m}` }), ...now.deeds.filter((d) => d.month === m).map((d) => h("p", { className: `deed ${d.kind.replaceAll(" ", "-")}`, textContent: d.text })),
      ...now.words.filter((w) => w.month === m).map((w) => h("p", { className: w.to ? "said private" : "said" }, h("b", { textContent: `${name(w.by)}${w.to ? `, to ${w.to === now.me ? "you alone" : name(w.to)}` : ""}` }), ` ${w.text}`))]));
    if (low) talk.scrollTop = talk.scrollHeight;
    const to = el("speech").to, was = to.value;
    to.replaceChildren(h("option", { value: "", textContent: "To everyone" }), ...now.people.filter((p) => p.id !== now.me).map((p) => h("option", { value: p.id, textContent: `To ${p.name} alone` })));
    if ([...to.options].some((o) => o.value === was)) to.value = was;
  }
  el("speech").onsubmit = async (e) => { e.preventDefault(); const f = e.target; if (f.text.value.trim() && await act("say", { to: f.to.value, text: f.text.value })) { f.text.value = ""; el("talk").scrollTop = el("talk").scrollHeight; } };
  return { show };
})();
