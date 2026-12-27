// The map viewer: a canvas that pans for ever on wrapped worlds, plus overlay layers.
// Coordinates: world x runs 0..aspect, y runs 0..1 downwards, as in claudeminions/map_maker/world/noise.py.

export const BORDER_WORDS = {
  open: "open ground", river: "river", bridge: "bridge", pass: "mountain pass", wall: "impassable cliffs", road: "road",
};
const BORDER_COLOUR = {
  open: [12, 14, 12, 150], road: [214, 168, 92, 255], river: [70, 150, 215, 255], bridge: [150, 205, 235, 255],
  pass: [196, 138, 74, 255], wall: [120, 22, 16, 255],
};

// Eight hues that stay apart for colour-blind readers, each paired with a texture.
// Hue i % 8 with texture i % 5 repeats only after 40 players, and the number is always shown too.
const HUES = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"];
const DASHES = ["none", "7 3", "2 3", "10 3 2 3", "4 2"];

export function playerColour(i) {
  const css = HUES[i % 8], n = parseInt(css.slice(1), 16), dark = "rgb(0 0 0 / .38)";
  const fill = [css, `repeating-linear-gradient(45deg, ${css} 0 3px, ${dark} 3px 5px), ${css}`,
    `repeating-linear-gradient(-45deg, ${css} 0 3px, ${dark} 3px 5px), ${css}`,
    `radial-gradient(${dark} 32%, transparent 36%) 0 0 / 6px 6px, ${css}`,
    `repeating-linear-gradient(0deg, ${css} 0 3px, ${dark} 3px 5px), ${css}`][i % 5];
  return { css, rgb: [n >> 16, (n >> 8) & 255, n & 255], fill, dash: DASHES[i % 5] };
}

// Is this pixel on the dark part of texture k?
const TEXTURE = [
  () => false, (x, y) => (x + y) % 16 < 5, (x, y) => (x - y + 65536) % 16 < 5,
  (x, y) => ((x % 14) - 7) ** 2 + ((y % 14) - 7) ** 2 < 11, (x, y) => y % 14 < 4,
];

const mod = (a, n) => ((a % n) + n) % n;

export class MapView {
  constructor(canvas, { onPick, onHover }) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d", { alpha: false });
    this.onPick = onPick;
    this.onHover = onHover;
    this.layers = { spheres: false, borders: false, names: false, marks: true };
    this.plane = null;
    this.image = null;
    this.selected = -1;
    this.hovered = -1;
    this.view = { x: 0.5, y: 0.5, k: 600 };
    this.pointers = new Map();
    this.queued = false;
    new ResizeObserver(() => this.resize()).observe(canvas);
    this.listen();
    this.resize();
  }

  // -- data ---------------------------------------------------------------
  setPlane(plane, labels, keepView = false) {
    this.plane = plane;
    this.labels = labels;
    this.selected = this.hovered = -1;
    this.war = null;
    this.outline = null;
    this.edges = new Map(plane.borders.map(([a, b, k]) => [a * 4096 + b, k]));
    this.cache = {};
    if (!keepView) this.fit();
    this.draw();
  }

  setImage(image) {
    this.image = image;
    this.draw();
  }

  setLayer(name, on) {
    this.layers[name] = on;
    this.draw();
  }

  select(i, centre = false) {
    this.selected = i;
    this.outline = i >= 0 ? this.paintOutline(i) : null;
    if (centre && i >= 0) {
      const p = this.plane.provinces[i];
      this.view.x = p.x;
      this.view.y = p.y;
      this.view.k = Math.max(this.view.k, this.fitScale() * 1.6);
      this.clamp();
    }
    this.draw();
  }

  // -- view ---------------------------------------------------------------
  resize() {
    const r = this.canvas.getBoundingClientRect();
    this.dpr = window.devicePixelRatio || 1;
    this.w = Math.max(1, r.width);
    this.h = Math.max(1, r.height);
    this.canvas.width = Math.round(this.w * this.dpr);
    this.canvas.height = Math.round(this.h * this.dpr);
    if (this.plane) this.clamp();
    this.draw();
  }

  fitScale() {
    return Math.min(this.w / this.plane.aspect, this.h);
  }

  fit() {
    this.view = { x: this.plane.aspect / 2, y: 0.5, k: this.fitScale() * 0.98 };
    this.draw();
  }

  clamp() {
    const { aspect, wrap_x, wrap_y } = this.plane, v = this.view, fit = this.fitScale();
    v.k = Math.min(Math.max(v.k, fit * 0.55), fit * 9);
    const hold = (c, half, size) => (half * 2 >= size ? size / 2 : Math.min(Math.max(c, half), size - half));
    v.x = wrap_x ? mod(v.x, aspect) : hold(v.x, this.w / 2 / v.k, aspect);
    v.y = wrap_y ? mod(v.y, 1) : hold(v.y, this.h / 2 / v.k, 1);
  }

  zoom(factor, sx = this.w / 2, sy = this.h / 2) {
    if (!this.plane) return;
    const v = this.view, wx = v.x + (sx - this.w / 2) / v.k, wy = v.y + (sy - this.h / 2) / v.k;
    const fit = this.fitScale();
    v.k = Math.min(Math.max(v.k * factor, fit * 0.55), fit * 9);
    v.x = wx - (sx - this.w / 2) / v.k;
    v.y = wy - (sy - this.h / 2) / v.k;
    this.clamp();
    this.draw();
  }

  pan(dx, dy) {
    if (!this.plane) return;
    this.view.x -= dx / this.view.k;
    this.view.y -= dy / this.view.k;
    this.clamp();
    this.draw();
  }

  provinceAt(sx, sy) {
    if (!this.plane || !this.labels) return -1;
    let x = this.view.x + (sx - this.w / 2) / this.view.k, y = this.view.y + (sy - this.h / 2) / this.view.k;
    const { aspect, wrap_x, wrap_y } = this.plane;
    if (wrap_x) x = mod(x, aspect);
    if (wrap_y) y = mod(y, 1);
    if (x < 0 || y < 0 || x >= aspect || y >= 1) return -1;
    const L = this.labels;
    return L.ids[Math.min(L.h - 1, Math.floor(y * L.h)) * L.w + Math.min(L.w - 1, Math.floor((x / aspect) * L.w))] - 1;
  }

  // -- input --------------------------------------------------------------
  listen() {
    const c = this.canvas;
    const at = (e) => {
      const r = c.getBoundingClientRect();
      return [e.clientX - r.left, e.clientY - r.top];
    };
    c.addEventListener("pointerdown", (e) => {
      if (e.button) return;
      c.setPointerCapture(e.pointerId);
      this.pointers.set(e.pointerId, at(e));
      this.moved = this.pointers.size > 1 ? 99 : 0;
    });
    c.addEventListener("pointermove", (e) => {
      const p = at(e), old = this.pointers.get(e.pointerId);
      if (!old) {
        this.hover(this.provinceAt(...p));
        return;
      }
      if (this.pointers.size === 1) {
        this.moved += Math.hypot(p[0] - old[0], p[1] - old[1]);
        if (this.moved > 4) {
          this.pan(p[0] - old[0], p[1] - old[1]);
          c.classList.add("dragging");
        }
      } else {
        const other = [...this.pointers].find(([id]) => id !== e.pointerId)[1];
        const before = Math.hypot(old[0] - other[0], old[1] - other[1]), after = Math.hypot(p[0] - other[0], p[1] - other[1]);
        if (before > 0) this.zoom(after / before, (p[0] + other[0]) / 2, (p[1] + other[1]) / 2);
      }
      this.pointers.set(e.pointerId, p);
    });
    const lift = (e) => {
      const p = this.pointers.get(e.pointerId);
      this.pointers.delete(e.pointerId);
      c.classList.remove("dragging");
      if (p && e.type === "pointerup" && this.moved <= 4) this.onPick(this.provinceAt(...p));
    };
    c.addEventListener("pointerup", lift);
    c.addEventListener("pointercancel", lift);
    c.addEventListener("pointerleave", () => this.hover(-1));
    c.addEventListener("wheel", (e) => {
      e.preventDefault();
      const step = e.deltaMode ? e.deltaY * 30 : e.deltaY;
      this.zoom(Math.exp(-Math.max(-240, Math.min(240, step)) * 0.0016), ...at(e));
    }, { passive: false });
    c.addEventListener("keydown", (e) => {
      const step = e.shiftKey ? 200 : 70;
      const act = {
        ArrowLeft: () => this.pan(step, 0), ArrowRight: () => this.pan(-step, 0),
        ArrowUp: () => this.pan(0, step), ArrowDown: () => this.pan(0, -step),
        "+": () => this.zoom(1.3), "=": () => this.zoom(1.3), "-": () => this.zoom(1 / 1.3),
        "0": () => this.plane && this.fit(), Enter: () => this.onPick(this.provinceAt(this.w / 2, this.h / 2)),
        Escape: () => this.onPick(-1),
      }[e.key];
      if (act && !e.ctrlKey && !e.metaKey) {
        e.preventDefault();
        act();
      }
    });
  }

  hover(i) {
    if (i === this.hovered) return;
    this.hovered = i;
    this.onHover(i);
  }

  // -- overlay layers, painted once at label resolution ------------------------
  paint(name, colourAt) {
    if (this.cache[name]) return this.cache[name];
    const { w, h } = this.labels, c = Object.assign(document.createElement("canvas"), { width: w, height: h });
    const cx = c.getContext("2d"), img = cx.createImageData(w, h);
    colourAt(img.data, this.labels.ids, w, h);
    cx.putImageData(img, 0, 0);
    return (this.cache[name] = c);
  }

  bordersLayer() {
    const { wrap_x, wrap_y } = this.plane, rock = this.plane.provinces.map((p) => p.wall);
    return this.paint("borders", (px, ids, w, h) => {
      const put = (at, c) => px.set(c, at * 4);
      for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++) {
          const at = y * w + x, a = ids[at];
          for (const [nx, ny] of [[x + 1, y], [x, y + 1]]) {
            if ((nx >= w && !wrap_x) || (ny >= h && !wrap_y)) continue;
            const to = (ny % h) * w + (nx % w), b = ids[to];
            if (a === b) continue;
            if (rock[a - 1] && rock[b - 1]) continue;
            const kind = rock[a - 1] || rock[b - 1] ? "open" : this.edges.get((Math.min(a, b) - 1) * 4096 + Math.max(a, b) - 1) || "open";
            put(at, BORDER_COLOUR[kind]);
            if (kind !== "open") {
              put(to, BORDER_COLOUR[kind]);
              if (x > 0) put(at - 1, BORDER_COLOUR[kind]);
              if (y > 0) put(at - w, BORDER_COLOUR[kind]);
            }
          }
        }
      }
    });
  }

  spheresLayer() {
    return this.paint("spheres", (px, ids, w) => this.tint(px, ids, w, (i) => this.plane.provinces[i].region));
  }

  // Colour every province by who holds it, with a strong line where holders meet.
  tint(px, ids, w, holder) {
    const who = this.plane.provinces.map((p, i) => (p.wall ? -1 : holder(i)));
    const look = who.map((k) => (k >= 0 ? playerColour(k).rgb : null));
    for (let at = 0; at < ids.length; at++) {
      const i = ids[at] - 1, c = look[i];
      if (!c) continue;
      const k = who[i], x = at % w, y = (at / w) | 0;
      const edge = [at + 2, at - 2, at + 2 * w, at - 2 * w].some((n) => ids[n] && who[ids[n] - 1] !== k);
      const q = at * 4, shade = !edge && TEXTURE[k % 5](x, y) ? 0.45 : 1;
      px[q] = c[0] * shade; px[q + 1] = c[1] * shade; px[q + 2] = c[2] * shade;
      px[q + 3] = edge ? 255 : 118;
    }
  }

  // -- war replay ------------------------------------------------------------
  // war = {owners: player index per province or -1, events: [{kind, province}]}, or null to leave.
  setWar(war) {
    const before = this.war?.canvas;
    this.war = war && this.labels ? war : null;
    if (this.war) {
      delete this.cache.war;
      war.canvas = this.paint("war", (px, ids, w) => this.tint(px, ids, w, (i) => war.owners[i]));
      war.before = before;
      war.since = matchMedia("(prefers-reduced-motion: reduce)").matches ? -1e9 : performance.now();
    }
    this.draw();
  }

  warLayer(blit) {
    const { canvas, before, since } = this.war, t = Math.min(1, (performance.now() - since) / 450);
    if (t < 1 && before) {
      this.ctx.globalAlpha = 1 - t;
      blit(before);
    }
    this.ctx.globalAlpha = before ? t : 1;
    blit(canvas);
    this.ctx.globalAlpha = 1;
    if (t < 1) this.draw();
  }

  // In a replay every held province shows its holder's number, so colour is never the only clue.
  warMark(g, p, i, x, y, cell) {
    const k = this.war.owners[i], happened = this.war.events.filter((e) => e.province === i);
    const r = Math.max(7, Math.min(15, cell * 0.17));
    if (happened.some((e) => e.kind === "throne")) {
      g.beginPath();
      g.arc(x, y, r * 1.9, 0, 7);
      g.lineWidth = 3;
      g.strokeStyle = "#f0b93f";
      g.stroke();
    }
    if (p.start !== null) this.shield(g, x, y, r, k >= 0 ? playerColour(k).css : "#8b9a94", k >= 0 ? String(k + 1) : "");
    else {
      if (p.throne) this.crown(g, x, y, r);
      if (k >= 0 && cell > 34) {
        g.font = `700 ${Math.max(11, r * 1.05)}px "Segoe UI", sans-serif`;
        g.textAlign = "center";
        g.textBaseline = "middle";
        g.lineWidth = 3;
        g.strokeStyle = "rgba(8, 12, 11, .85)";
        g.fillStyle = "#ffffff";
        const ty = p.throne ? y + r * 1.9 : y;
        g.strokeText(String(k + 1), x, ty);
        g.fillText(String(k + 1), x, ty);
      }
    }
    if (happened.some((e) => e.kind === "battle")) this.swords(g, x, y - r * 2.1, r * 1.1);
  }

  swords(g, x, y, r) {
    g.beginPath();
    g.arc(x, y, r * 1.25, 0, 7);
    g.fillStyle = "#7d1a0e";
    g.fill();
    g.lineWidth = 1.5;
    g.strokeStyle = "#fff4e6";
    g.stroke();
    g.beginPath();
    for (const s of [1, -1]) {
      g.moveTo(x - s * r * 0.7, y - r * 0.7);
      g.lineTo(x + s * r * 0.7, y + r * 0.7);
      g.moveTo(x + s * r * 0.15, y + r * 0.65);
      g.lineTo(x + s * r * 0.65, y + r * 0.15);
    }
    g.lineWidth = 2;
    g.stroke();
  }

  paintOutline(i) {
    delete this.cache.outline;
    const { wrap_x, wrap_y } = this.plane, want = i + 1;
    return this.paint("outline", (px, ids, w, h) => {
      for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++) {
          const at = y * w + x;
          if (ids[at] !== want) continue;
          let edge = false;
          for (const [dx, dy] of [[-2, 0], [2, 0], [0, -2], [0, 2]]) {
            let nx = x + dx, ny = y + dy;
            if (wrap_x) nx = mod(nx, w);
            if (wrap_y) ny = mod(ny, h);
            if (nx < 0 || ny < 0 || nx >= w || ny >= h || ids[ny * w + nx] !== want) edge = true;
          }
          px.set(edge ? [255, 244, 214, 255] : [255, 244, 214, 38], at * 4);
        }
      }
    });
  }

  // -- drawing ------------------------------------------------------------
  draw() {
    if (this.queued) return;
    this.queued = true;
    requestAnimationFrame(() => {
      this.queued = false;
      this.paintFrame();
    });
  }

  paintFrame() {
    const g = this.ctx;
    g.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    g.fillStyle = "#0b1312";
    g.fillRect(0, 0, this.w, this.h);
    if (!this.plane) return;
    const { aspect, wrap_x, wrap_y, provinces } = this.plane, v = this.view;
    const left = v.x - this.w / 2 / v.k, top = v.y - this.h / 2 / v.k;
    const span = (from, size, period, wrap) => {
      if (!wrap) return [0];
      const out = [];
      for (let t = Math.floor(from / period); t * period < from + size; t++) out.push(t);
      return out;
    };
    const tiles = [];
    for (const ty of span(top, this.h / v.k, 1, wrap_y)) {
      for (const tx of span(left, this.w / v.k, aspect, wrap_x)) tiles.push([(tx * aspect - left) * v.k, (ty - top) * v.k]);
    }
    const tw = aspect * v.k, th = v.k;
    const blit = (img) => {
      for (const [x, y] of tiles) {           // whole pixels, so neighbouring tiles neither gap nor overlap
        const px = (v) => Math.round(v * this.dpr) / this.dpr;
        g.drawImage(img, px(x), px(y), px(x + tw) - px(x), px(y + th) - px(y));
      }
    };
    g.imageSmoothingEnabled = true;
    g.imageSmoothingQuality = "high";
    if (this.image) blit(this.image);
    if (this.labels) {
      if (this.war) this.warLayer(blit);
      else if (this.layers.spheres) blit(this.spheresLayer());
      if (this.layers.borders) blit(this.bordersLayer());
      if (this.outline) blit(this.outline);
    }
    const cell = Math.sqrt(aspect / provinces.length) * v.k;
    for (const [ox, oy] of tiles) {
      for (const [i, p] of provinces.entries()) {
        const x = ox + p.x * v.k, y = oy + p.y * v.k;
        if (x < -60 || y < -40 || x > this.w + 60 || y > this.h + 40 || p.wall) continue;
        if (this.war) this.warMark(g, p, i, x, y, cell);
        else if (this.layers.marks) this.mark(g, p, x, y, cell);
        if (this.layers.names && cell > 64 && !this.war) this.nameTag(g, p, x, y, cell);
      }
    }
  }

  mark(g, p, x, y, cell) {
    const r = Math.max(7, Math.min(15, cell * 0.17));
    g.lineWidth = 2;
    if (p.start !== null) this.shield(g, x, y, r, playerColour(p.start).css, String(p.start + 1));
    else if (p.throne) this.crown(g, x, y, r);
    else if (p.gates.length) {
      g.beginPath();                        // a cave mouth
      g.arc(x, y, r * 0.72, Math.PI, 0);
      g.lineTo(x + r * 0.72, y + r * 0.6);
      g.lineTo(x - r * 0.72, y + r * 0.6);
      g.closePath();
      g.fillStyle = "#0d0a12";
      g.fill();
      g.strokeStyle = "#cbb8e8";
      g.stroke();
    }
  }

  shield(g, x, y, r, colour, text) {
    g.beginPath();
    g.moveTo(x - r, y - r);
    g.lineTo(x + r, y - r);
    g.lineTo(x + r, y + r * 0.2);
    g.quadraticCurveTo(x + r * 0.8, y + r, x, y + r * 1.35);
    g.quadraticCurveTo(x - r * 0.8, y + r, x - r, y + r * 0.2);
    g.closePath();
    g.fillStyle = colour;
    g.fill();
    g.lineWidth = 2;
    g.strokeStyle = "#0b1312";
    g.stroke();
    g.fillStyle = "#0b1312";
    g.font = `700 ${r * 1.35}px "Segoe UI", sans-serif`;
    g.textAlign = "center";
    g.textBaseline = "middle";
    g.fillText(text, x, y + r * 0.08);
  }

  crown(g, x, y, r) {
    g.beginPath();
    g.moveTo(x - r, y + r * 0.7);
    g.lineTo(x - r * 1.1, y - r * 0.6);
    g.lineTo(x - r * 0.45, y);
    g.lineTo(x, y - r);
    g.lineTo(x + r * 0.45, y);
    g.lineTo(x + r * 1.1, y - r * 0.6);
    g.lineTo(x + r, y + r * 0.7);
    g.closePath();
    g.fillStyle = "#f0b93f";
    g.fill();
    g.lineWidth = 2;
    g.strokeStyle = "#2a1a05";
    g.stroke();
  }

  nameTag(g, p, x, y, cell) {
    const size = Math.max(11, Math.min(18, cell * 0.13));
    const ty = y + (p.start !== null || p.throne || p.gates.length ? Math.max(20, cell * 0.3) : 0);
    g.font = `600 ${size}px "Palatino Linotype", Palatino, serif`;
    g.textAlign = "center";
    g.textBaseline = "middle";
    g.lineWidth = 3.5;
    g.lineJoin = "round";
    g.strokeStyle = "rgba(8, 12, 11, .82)";
    const lines = this.wrapName(g, p.name, cell * 1.02);
    g.fillStyle = "#f6eed8";
    lines.forEach((line, k) => {
      const ly = ty + (k - (lines.length - 1) / 2) * size * 1.05;
      g.strokeText(line, x, ly);
      g.fillText(line, x, ly);
    });
  }

  wrapName(g, name, room) {
    const words = name.split(" ");
    if (words.length < 2 || g.measureText(name).width <= room) return [name];
    let best = null;
    for (let k = 1; k < words.length; k++) {
      const pair = [words.slice(0, k).join(" "), words.slice(k).join(" ")];
      const wide = Math.max(...pair.map((s) => g.measureText(s).width));
      if (!best || wide < best.wide) best = { wide, pair };
    }
    return best.pair;
  }
}

export async function loadImage(url) {
  const img = new Image();
  try {
    // Not img.decode(): that waits while the window is hidden.
    await new Promise((done, fail) => { img.onload = done; img.onerror = fail; img.src = url; });
  } catch {
    let why = "The picture could not be painted.";
    try {
      why = (await (await fetch(url)).json()).error || why;
    } catch { /* keep the plain message */ }
    throw new Error(why);
  }
  return img;
}

export async function loadLabels(url) {
  const img = await loadImage(url), w = img.naturalWidth, h = img.naturalHeight;
  const c = Object.assign(document.createElement("canvas"), { width: w, height: h });
  const g = c.getContext("2d", { willReadFrequently: true });
  g.drawImage(img, 0, 0);
  const px = g.getImageData(0, 0, w, h).data, ids = new Uint16Array(w * h);
  for (let i = 0; i < ids.length; i++) ids[i] = px[i * 4] | (px[i * 4 + 1] << 8);
  return { w, h, ids };
}
