"use strict";
// The painted map that fills the page: drag it, zoom with the wheel or two fingers, click a land. It draws what it is given and knows no rules.
//   chart.open(planes, round)     the pictures, and whether the map goes on over its side and its top edge
//   chart.show({ holder, me, seen, marks, marches })     one month
//   chart.pick = (land) => ...
const chart = (() => {
  const canvas = document.getElementById("map"), pen = canvas.getContext("2d"), tip = document.getElementById("tip");
  const MINE = [240, 196, 92], RIVALS = [[222, 82, 70], [84, 150, 235], [176, 104, 226], [64, 186, 160], [235, 130, 190], [150, 160, 60], [120, 120, 220]];
  const INK = "#14110b", BONE = "#f4ead0", BLOOD = "#ff6a4a";
  const SHAPES = {
    fort: new Path2D("M3 21V7h3v3h2.5V7h2v3h3V7h2v3H18V7h3v14h-6.5v-4.5a2.5 2.5 0 0 0-5 0V21z"),
    temple: new Path2D("M12 2 2.5 8.5h19zM4.5 10h3v8h-3zM10.5 10h3v8h-3zM16.5 10h3v8h-3zM2.5 19.5h19v2.5h-19z"),
    lab: new Path2D("M8.5 2h7v2.5H14.3V9.5L20 19.3A1.8 1.8 0 0 1 18.4 22H5.6A1.8 1.8 0 0 1 4 19.3L9.7 9.5V4.5H8.5z"),
    throne: new Path2D("M6 2h3l3 2 3-2h3v11h2.5v9h-3.5v-4H7v4H3.5v-9H6z"),
  };
  const SWORDS = new Path2D("M4 3 17 17M13.5 19.5 19.5 13.5M17 17l4 4M20 3 7 17M10.5 19.5 4.5 13.5M7 17l-4 4");
  const me = { pick: null, tell: null, open, show, point, go, plane: 0, turn, count: () => planes.length };
  let planes = [], round = [false, false], now = null, chosen = 0, over = 0, zoom = 1, mid = [0, 0], tint = null, glow = null, asked = 0;

  const load = (src) => new Promise((done, fail) => { const i = new Image(); i.onload = () => done(i); i.onerror = () => fail(Error(`${src} could not be loaded`)); i.src = src; });
  const colour = (who) => who === now.me ? MINE : RIVALS[who % RIVALS.length];
  const shown = () => planes[me.plane];
  const planeOf = (n) => planes.findIndex((p) => p.middles[n]);

  async function open(list, goesRound) {
    round = goesRound;
    planes = await Promise.all(list.map(async (p) => {
      const [picture, numbers] = await Promise.all([load(p.picture), load(p.lands)]), [w, h] = p.size;
      const aside = Object.assign(document.createElement("canvas"), { width: w, height: h }), ink = aside.getContext("2d", { willReadFrequently: true });
      ink.drawImage(numbers, 0, 0);
      const raw = ink.getImageData(0, 0, w, h).data, ids = new Uint16Array(w * h), boxes = {};
      for (let i = 0; i < ids.length; i++) {
        const n = ids[i] = raw[4 * i] + 256 * raw[4 * i + 1];
        if (!n) continue;
        const x = i % w, y = (i - x) / w, b = boxes[n] ||= [x, y, x, y];
        if (x < b[0]) b[0] = x; if (x > b[2]) b[2] = x; if (y > b[3]) b[3] = y;
      }
      return { ...p, picture, ids, boxes, w, h };
    }));
    size();
  }

  function size() {
    const ratio = devicePixelRatio || 1;
    canvas.width = Math.round(innerWidth * ratio);
    canvas.height = Math.round(innerHeight * ratio);
    canvas.style.width = innerWidth + "px";
    canvas.style.height = innerHeight + "px";
    if (planes.length) { hold(); later(); }
  }

  function show(month) { now = month; paint(); later(); }

  function turn(to) {
    if (to === me.plane || !planes[to]) return;
    const old = shown(), kept = [mid[0] / old.w, mid[1] / old.h];
    me.plane = to;
    mid = [kept[0] * shown().w, kept[1] * shown().h];
    hold(); paint(); outline(); later(); me.tell?.();
  }

  // the colours of the owners, laid over the painting: strong along a border, thin inside
  function paint() {
    const p = shown(), { ids, w, h } = p, image = new ImageData(w, h), out = new Uint32Array(image.data.buffer), most = Math.max(...Object.keys(p.middles).map(Number)) + 1;
    const who = new Int32Array(most + 1).fill(-1), inside = new Uint32Array(most + 1), edge = new Uint32Array(most + 1), rgba = ([r, g, b], a) => ((a * 255) << 24 | b << 16 | g << 8 | r) >>> 0;
    for (const n of Object.keys(p.middles).map(Number)) {
      const holder = now.holder[n];
      if (holder > 4) { who[n] = holder; inside[n] = rgba(colour(holder), .2); edge[n] = rgba(colour(holder), .95); }
      else inside[n] = holder === undefined ? rgba([8, 9, 12], .38) : 0;
    }
    const thin = rgba([18, 15, 10], .6), at = (x, y) => ids[((y + h) % h) * w + (x + w) % w], thick = Math.max(2, Math.round(w / 450));
    for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i++) {
      const n = ids[i];
      if (!n) continue;
      if (at(x + 1, y) !== n || at(x, y + 1) !== n) { out[i] = thin; continue; }
      const mine = who[n];
      out[i] = mine > 4 && (who[at(x + thick, y)] !== mine || who[at(x - thick, y)] !== mine || who[at(x, y + thick)] !== mine || who[at(x, y - thick)] !== mine) ? edge[n] : inside[n];
    }
    tint = Object.assign(document.createElement("canvas"), { width: w, height: h });
    tint.getContext("2d").putImageData(image, 0, 0);
  }

  function outline() {                                              // a bright line around the land that was clicked
    const p = shown(), box = p?.boxes[chosen];
    glow = null;
    if (!box) return;
    const w = box[2] - box[0] + 1, h = box[3] - box[1] + 1, image = new ImageData(w, h), out = new Uint32Array(image.data.buffer), k = Math.max(2, Math.round(p.w / 500));
    const its = (x, y) => p.ids[((y + p.h) % p.h) * p.w + (x + p.w) % p.w] === chosen;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const a = box[0] + x, b = box[1] + y;
      if (its(a, b)) out[y * w + x] = its(a - k, b) && its(a + k, b) && its(a, b - k) && its(a, b + k) ? 0x26ffffff : 0xffffffff;
    }
    const aside = Object.assign(document.createElement("canvas"), { width: w, height: h });
    aside.getContext("2d").putImageData(image, 0, 0);
    glow = { at: [box[0], box[1]], picture: aside };
  }

  function point(n) { chosen = n; outline(); later(); }

  // brings a land into the part of the page that no pane covers
  function go(n, room = [0, 0, innerWidth, innerHeight], closer = false) {
    const plane = planeOf(n);
    if (plane < 0) return;
    if (plane !== me.plane) { me.plane = plane; paint(); outline(); me.tell?.(); }
    const [x, y] = shown().middles[n], [sx, sy] = spot(x, y), away = sx < room[0] + 60 || sx > room[2] - 60 || sy < room[1] + 60 || sy > room[3] - 60;
    if (closer) zoom = Math.max(smallest(), Math.min(1.1, Math.max(innerWidth / shown().w, .75)));
    if (closer || away) mid = [x - ((room[0] + room[2]) / 2 - innerWidth / 2) / zoom, y - ((room[1] + room[3]) / 2 - innerHeight / 2) / zoom];
    hold(); later();
  }

  const smallest = () => { const p = shown(), wide = innerWidth / p.w, high = innerHeight / p.h; return round[0] && round[1] ? Math.min(.35, wide, high) : Math.max(round[0] ? 0 : wide, round[1] ? 0 : high); };
  function hold() {                                                 // no empty page beside a map that ends
    const p = shown(), all = [p.w, p.h], page = [innerWidth, innerHeight];
    zoom = Math.max(smallest(), Math.min(4, zoom));
    mid = mid.map((v, i) => round[i] ? (v % all[i] + all[i]) % all[i] : Math.max(page[i] / 2 / zoom, Math.min(all[i] - page[i] / 2 / zoom, v)));
  }
  function spot(x, y) {                                             // where a point of the map is on the page: the copy nearest to the middle
    const p = shown(), near = (v, m, all, goes) => goes ? v - Math.round((v - m) / all) * all : v;
    return [(near(x, mid[0], p.w, round[0]) - mid[0]) * zoom + innerWidth / 2, (near(y, mid[1], p.h, round[1]) - mid[1]) * zoom + innerHeight / 2];
  }

  function later() { asked ||= requestAnimationFrame(draw); }

  function draw() {
    asked = 0;
    const p = shown();
    if (!p || !now) return;
    const ratio = devicePixelRatio || 1, left = innerWidth / 2 - mid[0] * zoom, top = innerHeight / 2 - mid[1] * zoom, w = p.w * zoom, h = p.h * zoom;
    pen.setTransform(ratio, 0, 0, ratio, 0, 0);
    pen.fillStyle = "#0d0c0a";
    pen.fillRect(0, 0, innerWidth, innerHeight);
    const copies = [];
    for (let i = round[0] ? Math.floor(-left / w) : 0; i <= (round[0] ? Math.floor((innerWidth - left) / w) : 0); i++)
      for (let j = round[1] ? Math.floor(-top / h) : 0; j <= (round[1] ? Math.floor((innerHeight - top) / h) : 0); j++) copies.push([left + i * w, top + j * h]);
    for (const [x, y] of copies) {
      pen.drawImage(p.picture, x, y, w, h);
      pen.drawImage(tint, x, y, w, h);
      if (glow) pen.drawImage(glow.picture, x + glow.at[0] * zoom, y + glow.at[1] * zoom, glow.picture.width * zoom, glow.picture.height * zoom);
    }
    for (const [x, y] of copies) for (const m of now.marches) march(p, m, x, y);
    for (const [x, y] of copies) for (const [n, [a, b]] of Object.entries(p.middles)) {
      const sx = x + a * zoom, sy = y + b * zoom;
      if (sx > -90 && sy > -70 && sx < innerWidth + 90 && sy < innerHeight + 70) marks(Number(n), sx, sy);
    }
  }

  function march(p, m, left, top) {
    const from = p.middles[m.from], to = p.middles[m.to];
    if (!from || !to) return;
    const short = (d, all, goes) => goes && Math.abs(d) > all / 2 ? d - Math.sign(d) * all : d;
    const x1 = left + from[0] * zoom, y1 = top + from[1] * zoom, x2 = x1 + short(to[0] - from[0], p.w, round[0]) * zoom, y2 = y1 + short(to[1] - from[1], p.h, round[1]) * zoom;
    const angle = Math.atan2(y2 - y1, x2 - x1), long = Math.hypot(x2 - x1, y2 - y1), far = Math.max(8, long - 16), ex = x1 + far * Math.cos(angle), ey = y1 + far * Math.sin(angle);
    const bend = long * .12, cx = (x1 + ex) / 2 + bend * Math.sin(angle), cy = (y1 + ey) / 2 - bend * Math.cos(angle), end = Math.atan2(ey - cy, ex - cx), slim = m.men ? 1 : .55;
    for (const [paint, wide] of [[INK, 8], [m.attack ? BLOOD : BONE, 4.5]]) {
      pen.strokeStyle = pen.fillStyle = paint;
      pen.lineWidth = wide * slim;
      pen.lineCap = "round";
      pen.setLineDash(m.hidden ? [1, 9] : []);
      pen.beginPath(); pen.moveTo(x1, y1); pen.quadraticCurveTo(cx, cy, ex, ey); pen.stroke();
      pen.setLineDash([]);
      const k = (11 + wide / 2) * (m.men ? 1 : .75);
      pen.beginPath(); pen.moveTo(ex + k * Math.cos(end), ey + k * Math.sin(end));
      pen.lineTo(ex + k * Math.cos(end + 2.4), ey + k * Math.sin(end + 2.4)); pen.lineTo(ex + k * Math.cos(end - 2.4), ey + k * Math.sin(end - 2.4)); pen.fill();
    }
  }

  function icon(shape, x, y, big, fill) {
    pen.save();
    pen.translate(x - big / 2, y - big / 2);
    pen.scale(big / 24, big / 24);
    pen.lineJoin = "round";
    if (shape === SWORDS) {
      pen.lineCap = "round";
      for (const [paint, wide] of [[INK, 6.5], [fill, 2.8]]) { pen.strokeStyle = paint; pen.lineWidth = wide; pen.stroke(shape); }
    } else {
      pen.strokeStyle = INK; pen.lineWidth = 4; pen.stroke(shape);
      pen.fillStyle = fill; pen.fill(shape);
    }
    pen.restore();
  }

  function words(text, x, y, font, fill) {
    pen.font = font;
    pen.lineWidth = 3.5;
    pen.lineJoin = "round";
    pen.strokeStyle = "rgba(16,13,8,.85)";
    pen.strokeText(text, x, y);
    pen.fillStyle = fill;
    pen.fillText(text, x, y);
  }

  function marks(n, x, y) {
    const row = now.marks[n] || {}, size = zoom < .45 ? 15 : 20, holder = now.holder[n], own = holder > 4 ? `rgb(${colour(holder)})` : BONE;
    pen.textAlign = "center";
    pen.textBaseline = "middle";
    const stand = ["fort", "throne", "temple", "lab"].filter((k) => row[k]);
    if (row.building) stand.unshift("building");
    stand.forEach((k, i) => {
      const at = x + (i - (stand.length - 1) / 2) * (size + 3);
      if (k === "building") { pen.globalAlpha = .6; icon(SHAPES.fort, at, y - 15, size, "#c9b48a"); pen.globalAlpha = 1; }
      else icon(SHAPES[k], at, y - 15, size, k === "throne" ? "#ffd25e" : own);
    });
    if (row.chiefs) flag(x, y + 6, row.men, own);
    if (row.battle) icon(SWORDS, x + (row.chiefs ? 30 : 0), y + (row.chiefs ? 4 : 8), size + 4, row.battle === "lost" ? BLOOD : BONE);
    if (zoom > .62 && row.name) words(row.name, x, y + (row.chiefs || row.battle ? 32 : 12), `italic ${holder === now.me ? 600 : 400} 13px Georgia, "Palatino Linotype", serif`, BONE);
  }

  function flag(x, y, men, fill) {                                  // the banner of whoever stands there, with the number of their soldiers
    pen.font = "700 13px Georgia, serif";
    const text = men ? String(men) : "", wide = Math.max(14, pen.measureText(text).width + 10), left = x - wide / 2;
    pen.beginPath();
    pen.moveTo(left, y - 5); pen.lineTo(left + wide, y - 5); pen.lineTo(left + wide, y + 12); pen.lineTo(x, y + 17); pen.lineTo(left, y + 12); pen.closePath();
    pen.fillStyle = fill; pen.strokeStyle = INK; pen.lineWidth = 2.5; pen.stroke(); pen.fill();
    pen.fillStyle = INK;
    pen.fillText(text, x, y + 4.5);
  }

  // hands on the map
  const held = new Map();
  let moved = 0, gap = 0;
  function under(x, y) {
    const p = shown();
    if (!p) return 0;
    const [a, b] = [mid[0] + (x - innerWidth / 2) / zoom, mid[1] + (y - innerHeight / 2) / zoom].map((v, i) => Math.floor(round[i] ? (v % [p.w, p.h][i] + [p.w, p.h][i]) % [p.w, p.h][i] : v));
    return a < 0 || b < 0 || a >= p.w || b >= p.h ? 0 : p.ids[b * p.w + a];
  }
  function closer(by, x, y) {
    const before = zoom, dx = x - innerWidth / 2, dy = y - innerHeight / 2;
    zoom = Math.max(smallest(), Math.min(4, zoom * by));
    mid = [mid[0] + dx / before - dx / zoom, mid[1] + dy / before - dy / zoom];
    hold(); later();
  }
  canvas.addEventListener("pointerdown", (e) => { if (!held.size) moved = 0; held.set(e.pointerId, [e.clientX, e.clientY]); canvas.setPointerCapture(e.pointerId); gap = 0; });
  canvas.addEventListener("pointermove", (e) => {
    const last = held.get(e.pointerId);
    if (!last) { hover(e); return; }
    held.set(e.pointerId, [e.clientX, e.clientY]);
    if (held.size === 2) {
      const [a, b] = [...held.values()], wide = Math.hypot(a[0] - b[0], a[1] - b[1]);
      if (gap) closer(wide / gap, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
      gap = wide; moved = 99;
      return;
    }
    moved += Math.abs(e.clientX - last[0]) + Math.abs(e.clientY - last[1]);
    if (moved < 6) return;
    tip.hidden = true;
    mid = [mid[0] - (e.clientX - last[0]) / zoom, mid[1] - (e.clientY - last[1]) / zoom];
    hold(); later();
  });
  const drop = (e) => { const was = held.delete(e.pointerId); gap = 0; if (was && !held.size && moved < 6 && e.type === "pointerup") { const n = under(e.clientX, e.clientY); if (shown()?.middles[n]) me.pick?.(n); } };
  canvas.addEventListener("pointerup", drop);
  canvas.addEventListener("pointercancel", drop);
  canvas.addEventListener("pointerleave", () => { tip.hidden = true; over = 0; });
  canvas.addEventListener("wheel", (e) => { e.preventDefault(); closer(Math.exp(-e.deltaY * (e.deltaMode ? .04 : .0014)), e.clientX, e.clientY); }, { passive: false });
  function hover(e) {
    const n = under(e.clientX, e.clientY);
    if (n !== over) { over = n; tip.textContent = me.say?.(n) || ""; }
    tip.hidden = !tip.textContent || e.pointerType === "touch";
    tip.style.left = Math.min(innerWidth - tip.offsetWidth - 8, e.clientX + 16) + "px";
    tip.style.top = Math.min(innerHeight - tip.offsetHeight - 8, e.clientY + 18) + "px";
  }
  addEventListener("resize", size);
  return me;
})();
