// War replay: plays a prepared war log over the map view.
import { playerColour } from "./map.js";
import { el } from "./dom.js";

const SVG = "http://www.w3.org/2000/svg";
const svg = (tag, props = {}, ...kids) => {
  const node = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(props)) node.setAttribute(k, v);
  node.append(...kids);
  return node;
};
const BEAT = 1100;       // milliseconds a turn stays on screen at normal speed

export const badge = (i) => el("span", { class: "badge", style: `background:${playerColour(i).fill}` }, String(i + 1));

export class Replay {
  constructor(map, { bar, panel, goTo, onClose }) {
    Object.assign(this, { map, bar, panel, goTo, onClose });
    this.data = null;
    window.addEventListener("keydown", (e) => {
      if (!this.data || e.ctrlKey || e.metaKey || e.altKey || e.target.closest("input, select, textarea, button, a, summary, dialog")) return;
      const act = { " ": () => this.toggle(), ",": () => this.step(-1), ".": () => this.step(1) }[e.key];
      if (act) { e.preventDefault(); act(); }
    });
  }

  get playing() { return Boolean(this.timer); }

  open(data, planes) {
    this.close(false);
    this.data = data;
    // Full ownership at every turn, so the scrubber can jump anywhere.
    const held = planes.map((p) => new Int16Array(p.provinces.length).fill(-1));
    this.held = data.turns.map((t) => {
      for (const [plane, prov, who] of t.owners) held[plane][prov] = who;
      return held.map((h) => h.slice());
    });
    this.focus = -1;
    this.buildBar();
    this.buildPanel();
    this.show(0);
    this.play();
  }

  close(tell = true) {
    if (!this.data) return;
    this.pause();
    this.data = null;
    this.map.setWar(null);
    this.bar.hidden = true;
    this.panel.replaceChildren();
    if (tell) this.onClose();
  }

  // -- playing ---------------------------------------------------------------
  play() {
    if (this.at >= this.data.turns.length - 1) this.show(0);
    const beat = () => {
      this.timer = setTimeout(() => {
        this.show(this.at + 1);
        if (this.at >= this.data.turns.length - 1) this.pause(); else beat();
      }, BEAT / Number(this.speed.value));
    };
    clearTimeout(this.timer);
    beat();
    this.playButton.textContent = "Pause";
  }

  pause() {
    clearTimeout(this.timer);
    this.timer = null;
    if (this.playButton) this.playButton.textContent = "Play";
  }

  toggle() { if (this.playing) this.pause(); else this.play(); }

  step(by) { this.pause(); this.show(this.at + by); }

  show(at) {
    const last = this.data.turns.length - 1;
    this.at = Math.max(0, Math.min(last, at));
    const t = this.data.turns[this.at];
    this.scrub.value = this.at;
    this.scrub.setAttribute("aria-valuetext", this.turnName(t));
    this.back.disabled = this.at === 0;
    this.next.disabled = this.at === last;
    this.title.textContent = this.turnName(t);
    this.paintMap();
    this.paintTurn(t);
  }

  turnName(t) {
    const of = this.data.turns.at(-1).turn;
    return (t === this.data.turns[0] ? "The start" : `Turn ${t.turn} of ${of}`) + (t.season ? `, ${t.season}` : "");
  }

  // Called again whenever the map switches plane.
  paintMap() {
    if (!this.data) return;
    const plane = this.map.planeIndex;
    this.map.setWar({ owners: this.held[this.at][plane], events: this.data.turns[this.at].events.filter((e) => e.plane === plane) });
  }

  // -- controls ----------------------------------------------------------------
  buildBar() {
    const button = (text, label, onclick) => el("button", { type: "button", onclick, "aria-label": label }, text);
    this.back = button("Back", "Back one turn", () => this.step(-1));
    this.playButton = el("button", { type: "button", class: "play", onclick: () => this.toggle() }, "Play");
    this.next = button("Next", "Forward one turn", () => this.step(1));
    this.scrub = el("input", { type: "range", min: 0, max: this.data.turns.length - 1, value: 0, "aria-label": "Turn",
      oninput: () => { this.pause(); this.show(Number(this.scrub.value)); } });
    this.speed = el("select", { "aria-label": "Speed" }, [["0.5", "Half speed"], ["1", "Normal speed"], ["2", "Double speed"], ["4", "Four times"]]
      .map(([v, t]) => el("option", { value: v, selected: v === "1" }, t)));
    this.bar.replaceChildren(this.back, this.playButton, this.next, this.scrub, this.speed,
      el("button", { type: "button", onclick: () => this.close() }, "Leave replay"));
    this.bar.hidden = false;
  }

  buildPanel() {
    const d = this.data;
    this.title = el("h2", {});
    this.rows = d.players.map((name, i) => {
      const cells = [el("td", {}), el("td", {})];
      const row = el("tr", { onmouseenter: () => this.highlight(i), onmouseleave: () => this.highlight(-1) },
        el("td", {}, el("span", { class: "who" }, badge(i), name)), ...cells);
      return { row, cells };
    });
    this.summary = el("p", {});
    this.news = el("ul", { class: "news" });
    this.story = el("div", { class: "callout" }, el("strong", {}, d.simulated ? "How the land-grab went" : "How the war went"),
      d.story.map((s) => el("p", {}, s)));
    this.panel.replaceChildren(
      el("div", { class: "source" }, el("strong", {}, d.label), el("p", { class: "hint" }, d.note)),
      this.title, this.story, this.chart(),
      el("table", {}, el("thead", {}, el("tr", {}, ["Nation", "Provinces", "This turn"].map((h) => el("th", { scope: "col" }, h)))),
        el("tbody", {}, this.rows.map((r) => r.row))),
      el("div", {}, el("h3", {}, "This turn"), this.summary, this.news));
    this.panel.parentElement.scrollTop = 0;
  }

  paintTurn(t) {
    this.rows.forEach(({ row, cells }, i) => {
      cells[0].textContent = t.counts[i];
      const bits = [t.won[i] && `+${t.won[i]}`, t.lost[i] && `\u2212${t.lost[i]}`].filter(Boolean);
      cells[1].textContent = t === this.data.turns[0] ? "" : bits.join(" ") || "no change";
      row.classList.toggle("out", t.counts[i] === 0);
    });
    this.news.replaceChildren(...(t.events.length ? t.events.map((e) => el("li", {}, e.province === null ? e.text :
      el("button", { type: "button", onclick: () => { this.pause(); this.goTo(e.plane, e.province); } }, e.text))) :
      t.summary ? [] : [el("li", { class: "hint" }, t === this.data.turns[0] ? "Everyone holds only their capital." : "Nothing but marching.")]));
    this.summary.textContent = t.summary;
    this.summary.hidden = !t.summary;
    this.story.hidden = this.at < this.data.turns.length - 1;
    this.cursor.setAttribute("x1", this.x(this.at));
    this.cursor.setAttribute("x2", this.x(this.at));
  }

  highlight(i) {
    this.lines.forEach((g, k) => g.classList.toggle("dim", i >= 0 && k !== i));
  }

  // -- provinces over time -------------------------------------------------------
  chart() {
    const W = 284, H = 150, L = 26, R = 24, T = 8, B = 20, turns = this.data.turns, last = Math.max(1, turns.length - 1);
    const most = Math.max(1, ...turns.flatMap((t) => t.counts));
    const step = [1, 2, 5, 10, 20, 25, 50, 100, 200].find((s) => most / s <= 4) || 500, top = Math.ceil(most / step) * step;
    this.x = (i) => L + (i / last) * (W - L - R);
    const y = (v) => H - B - (v / top) * (H - T - B);
    const pic = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Line chart of provinces held by each nation, turn by turn. The table below has the numbers." });
    for (let v = 0; v <= top; v += step) {
      pic.append(svg("line", { class: "grid", x1: L, x2: W - R, y1: y(v), y2: y(v) }), svg("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end" }, v));
    }
    const every = Math.ceil(last / 5);
    for (let i = 0; i <= last && turns[i]; i += every) pic.append(svg("text", { x: this.x(i), y: H - 5, "text-anchor": "middle" }, turns[i].turn));
    this.cursor = svg("line", { class: "cursor", y1: T, y2: H - B });
    pic.append(this.cursor);
    const used = [];
    this.lines = this.data.players.map((name, p) => {
      const pts = turns.map((t, i) => `${this.x(i).toFixed(1)},${y(t.counts[p]).toFixed(1)}`).join(" ");
      const g = svg("g", { class: "series" }, svg("title", {}, name),
        svg("polyline", { points: pts, class: "hit" }), svg("polyline", { points: pts, stroke: playerColour(p).css, "stroke-dasharray": playerColour(p).dash }));
      const ey = y(turns.at(-1).counts[p]);
      if (used.every((u) => Math.abs(u - ey) >= 11)) {        // where lines end together the table does the naming
        used.push(ey);
        g.append(svg("text", { class: "end", x: W - R + 6, y: ey + 4 }, p + 1));
      }
      g.addEventListener("pointerenter", () => this.highlight(p));
      g.addEventListener("pointerleave", () => this.highlight(-1));
      return g;
    });
    pic.append(...this.lines);
    const seek = (e) => {
      const r = pic.getBoundingClientRect(), i = Math.round((((e.clientX - r.left) / r.width) * W - L) / (W - L - R) * last);
      this.pause();
      this.show(i);
    };
    pic.addEventListener("pointerdown", (e) => { pic.setPointerCapture(e.pointerId); seek(e); });
    pic.addEventListener("pointermove", (e) => { if (e.buttons) seek(e); });
    return el("figure", { class: "chart" }, el("figcaption", {}, "Provinces held, by turn"), pic);
  }
}
