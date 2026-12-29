"use strict";
// A battle in three dimensions: every soldier with the game's own picture, played from the film that the server made of the battle's log.
const theatre = (() => {
  const h = (tag, props = {}, ...inner) => { const el = Object.assign(document.createElement(tag), props); el.append(...inner); return el; };
  const canvas = h("canvas", { tabIndex: 0 }), labels = h("div", { className: "labels" }), tip = h("p", { className: "tip", hidden: true }), feed = h("ul", { className: "feed" }), count = h("div", { className: "standing" });
  canvas.setAttribute("aria-label", "The battle in 3D. Space plays, arrow keys step, drag to turn, wheel to come closer.");
  const stage = h("div", { className: "stage" }, canvas, labels, count, feed, tip);
  const button = (text, title, act) => { const b = h("button", { type: "button", textContent: text, title, onclick: act }); return b; };
  const playing = button("Play", "Play or pause (space)", () => (running ? pause() : play()));
  playing.className = "go";
  const slide = h("input", { type: "range", min: 0, step: "any", oninput: () => { pause(); at = Number(slide.value); changed(); } });
  slide.setAttribute("aria-label", "Moment of the battle");
  const when = h("span", { className: "when" }), pace = h("select", { title: "Speed" }, ...[["0.5", "½×"], ["1", "1×"], ["2", "2×"], ["4", "4×"]].map(([v, t]) => h("option", { value: v, textContent: t, selected: v === "1" })));
  pace.setAttribute("aria-label", "Speed");
  const named = h("input", { type: "checkbox", checked: true, onchange: () => { asked_names = named.checked; paint(); } });
  let asked_names = null;
  const about = h("p", { className: "quiet" });
  const element = h("div", { className: "theatre" }, stage, h("div", { className: "scrub" }, playing, slide, when, pace),
    h("div", { className: "scrub views" }, button("Overview", "See the whole field", () => look("all")), button("Attacker", "Stand behind the attacker", () => look("attacker")), button("Defender", "Stand behind the defender", () => look("defender")),
      button("Follow the fight", "Keep the fighting in the middle", () => look("fight")), h("label", { className: "check" }, named, "Names"), button("Full screen", "Fill the screen", () => (document.fullscreenElement ? document.exitFullscreen() : element.requestFullscreen()))), about);

  const SIDE = { attacker: 0, defender: 1 }, PER_SECOND = 4, SCALE = .06;
  let gl = null, tools = null, film = null, men = [], squads = [], last = 0, at = 0, running = false, before = 0, frame = 0, heard = -1, said = null, colours = [[.89, .71, .33], [.37, .62, .94]], names = ["", ""];
  const cam = { yaw: 0, pitch: .62, far: 62, x: 50, y: 25, follow: false };
  const dice = (a, b = 0) => { let x = Math.imul(a + 1, 374761393) ^ Math.imul(b + 7, 668265263); x = Math.imul(x ^ x >>> 13, 1274126177); return ((x ^ x >>> 16) >>> 0) / 4294967296; };
  const mix = (a, b, k) => a + (b - a) * k, clamp = (v, a, b) => Math.max(a, Math.min(b, v)), smooth = (k) => { k = clamp(k, 0, 1); return k * k * (3 - 2 * k); };

  // drawing

  const BILL = `#version 300 es
  in vec2 corner; in vec3 spot; in vec4 cut; in vec2 size; in vec3 how; uniform mat4 view; uniform vec3 right, up; out vec2 uv; out float dark;
  void main() { float turn = how.x * 1.45 * how.y, c = cos(turn), s = sin(turn); vec2 p = vec2(corner.x * size.x, corner.y * size.y); p = vec2(p.x * c - p.y * s, p.x * s + p.y * c); p.y *= mix(1., .55, how.x);
    gl_Position = view * vec4(spot + right * p.x + up * max(p.y, -.1), 1.); uv = vec2(mix(cut.x, cut.z, corner.x + .5), mix(cut.w, cut.y, corner.y)); dark = how.z; }`;
  const BILL_IN = `#version 300 es
  precision mediump float; in vec2 uv; in float dark; uniform sampler2D sheet; out vec4 o; void main() { vec4 c = texture(sheet, uv); if (c.a < .5) discard; o = vec4(c.rgb / c.a * dark, 1.); }`;
  const RING = `#version 300 es
  in vec2 corner; in vec4 ring; in vec4 tint; uniform mat4 view; out vec2 p; out vec4 t; void main() { p = vec2(corner.x * 2., corner.y * 2. - 1.); t = tint; gl_Position = view * vec4(ring.x + p.x * ring.w, ring.y, ring.z + p.y * ring.w * .7, 1.); }`;
  const RING_IN = `#version 300 es
  precision mediump float; in vec2 p; in vec4 t; out vec4 o; void main() { float d = length(p); if (d > 1.) discard; o = vec4(t.rgb, t.a * mix(.55, 1., smoothstep(.62, .78, d))); }`;
  const LAND = `#version 300 es
  in vec2 corner; uniform mat4 view; out vec2 w; void main() { w = vec2(corner.x * 190. + 50., corner.y * 140. - 45.); gl_Position = view * vec4(w.x, 0., w.y, 1.); }`;
  const LAND_IN = `#version 300 es
  precision highp float; in vec2 w; out vec4 o; float r(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5); }
  float n(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(r(i), r(i + vec2(1, 0)), f.x), mix(r(i + vec2(0, 1)), r(i + vec2(1, 1)), f.x), f.y); }
  void main() { float g = n(w * .09) * .5 + n(w * .37) * .3 + n(w * 2.3) * .2; vec3 c = mix(vec3(.19, .24, .13), vec3(.31, .35, .19), g); c = mix(c, vec3(.30, .26, .17), smoothstep(.62, .8, n(w * .15 + 9.)) * .5);
    vec2 e = max(max(-w, w - vec2(100., 50.)), 0.); float out_ = length(e); c = mix(c, vec3(.067, .078, .059), smoothstep(0., 26., out_)); float line = min(abs(w.x - 50.), 1.); if (out_ == 0.) c *= mix(.93, 1., smoothstep(.0, .12, line)); o = vec4(c, 1.); }`;
  const LINE = `#version 300 es
  in vec3 spot; in vec4 tint; uniform mat4 view; out vec4 t; void main() { t = tint; gl_Position = view * vec4(spot, 1.); }`;
  const LINE_IN = `#version 300 es
  precision mediump float; in vec4 t; out vec4 o; void main() { o = t; }`;

  function program(a, b) {
    const p = gl.createProgram();
    for (const [kind, text] of [[gl.VERTEX_SHADER, a], [gl.FRAGMENT_SHADER, b]]) { const s = gl.createShader(kind); gl.shaderSource(s, text); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); gl.attachShader(p, s); }
    gl.linkProgram(p);
    return p;
  }
  function layout(p, corner, data, parts, each) {       // one array with everything about each thing that is drawn
    const vao = gl.createVertexArray(), stride = 4 * parts.reduce((n, [, k]) => n + k, 0);
    gl.bindVertexArray(vao);
    if (corner) { gl.bindBuffer(gl.ARRAY_BUFFER, corner); const a = gl.getAttribLocation(p, "corner"); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0); }
    if (data) { gl.bindBuffer(gl.ARRAY_BUFFER, data); let off = 0; for (const [name, k] of parts) { const a = gl.getAttribLocation(p, name); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, k, gl.FLOAT, false, stride, off); if (each) gl.vertexAttribDivisor(a, 1); off += 4 * k; } }
    return vao;
  }
  function open_stage() {
    if (gl && !gl.isContextLost()) return true;
    gl = canvas.getContext("webgl2", { antialias: true, alpha: false });
    if (!gl) return false;
    const corner = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, corner);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-.5, 0, .5, 0, -.5, 1, .5, 1]), gl.STATIC_DRAW);
    const bill = program(BILL, BILL_IN), ring = program(RING, RING_IN), land = program(LAND, LAND_IN), line = program(LINE, LINE_IN), b = gl.createBuffer(), r = gl.createBuffer(), l = gl.createBuffer();
    tools = { bill, ring, land, line, b, r, l, sheet: gl.createTexture(), bills: layout(bill, corner, b, [["spot", 3], ["cut", 4], ["size", 2], ["how", 3]], true), rings: layout(ring, corner, r, [["ring", 4], ["tint", 4]], true),
      lands: layout(land, corner, null, []), lines: layout(line, null, l, [["spot", 3], ["tint", 4]], false), at: (p, n) => gl.getUniformLocation(p, n) };
    return true;
  }

  // all pictures of one battle on one sheet; pages without our server set theatre.source to say where theirs come from
  let source = (kind, pose) => `/unit/${kind}/${pose}.png`;
  const picture = (kind, pose) => new Promise((done) => { if (!kind) return done(null); const i = new Image(); i.onload = () => done(i); i.onerror = () => done(null); i.src = source(kind, pose); });
  async function sheet(types) {
    const all = await Promise.all(types.flatMap((t) => [picture(t.kind, 0), picture(t.kind, 1)]));
    const SIZE = 2048, c = h("canvas", { width: SIZE, height: SIZE }), g = c.getContext("2d");
    let x = 2, y = 2, row = 0;
    const cuts = all.map((i) => {
      const W = i?.width || 20, H = i?.height || 34;
      if (x + W + 2 > SIZE) { x = 2; y += row + 2; row = 0; }
      if (y + H + 2 > SIZE) return null;
      if (i) g.drawImage(i, x, y); else { g.fillStyle = "#b9bda8"; g.beginPath(); g.arc(x + 10, y + 7, 6, 0, 7); g.fill(); g.fillRect(x + 4, y + 13, 12, 20); }
      const cut = { cut: [x / SIZE, y / SIZE, (x + W) / SIZE, (y + H) / SIZE], w: W * SCALE, h: H * SCALE };
      x += W + 2; row = Math.max(row, H);
      return cut;
    });
    gl.bindTexture(gl.TEXTURE_2D, tools.sheet);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, c);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    return types.map((_, i) => [cuts[2 * i] || cuts[0], cuts[2 * i + 1] || cuts[2 * i] || cuts[0]]);
  }

  // the film

  async function show(data, who, tell) {
    pause();
    if (!open_stage()) return false;
    film = null;
    const poses = await sheet(data.types), old = data.feet ? await unpack(data.feet, data.men.length) : null, ways = data.walk ? steps_of(await numbers(data.walk), data.men.length) : null, hits = data.hits ? await numbers(data.hits) : [], arrows = data.arrows ? await numbers(data.arrows) : [];
    feet = old;
    said = tell; names = who; at = 0; heard = -1; last = data.moments.length - 1;
    const n = data.squads.length;
    squads = data.squads.map((q, i) => ({ ...q, side: SIDE[q.side], men: [], broke: Infinity, heat: new Float32Array(last + 1), foe: new Int16Array(last + 1).fill(-1), shoots: new Float32Array(last + 1) }));
    men = data.men.map(([squad, type], i) => ({ squad, type, i, dead: Infinity, born: 0, way: ways?.[i], blows: [], fires: [], slot: squads[squad].men.push(i) - 1, pose: poses[type], ...data.types[type] }));
    if (ways) for (const m of men) { m.born = m.way[0].from; m.room = Math.max(1, Math.floor(10 / Math.min(10, m.size))); }
    for (let i = 0; i < hits.length; i += 3) men[hits[i + 1]].blows.push([hits[i] / 100, hits[i + 2]]);
    for (let i = 0; i < arrows.length; i += 4) { const m = men[arrows[i + 1]], t = arrows[i] / 100; m.fires.push([t, arrows[i + 2], arrows[i + 3]]); squads[m.squad].shoots[clamp(Math.floor(t), 0, last)]++; }
    for (const [k, t] of data.falls || []) men[k].dead = t / 100;
    data.moments.forEach((m, t) => {
      for (const [a, b, k] of m.blows || []) { squads[a].heat[t] += k; squads[a].foe[t] = b; squads[b].heat[t] += .001; if (squads[b].foe[t] < 0) squads[b].foe[t] = a; }
      for (const [a, , , k] of m.shots || []) squads[a].shoots[t] += k;
      if (!data.falls) for (const i of m.dead || []) men[i].dead = Math.min(men[i].dead, t + dice(i, 3) * .8);
      for (const i of m.broke || []) squads[i].broke = Math.min(squads[i].broke, t);
      for (const s of m.routed || []) for (const q of squads) if (q.side === SIDE[s]) q.broke = Math.min(q.broke, t);
    });
    for (const q of squads) {                           // in contact: a little before the first blow, until a little after the last
      q.close = new Float32Array(last + 1);
      for (let t = 0; t <= last; t++) { let best = 0; for (let k = -4; k <= 4; k++) if (q.foe[t + k] >= 0) best = Math.max(best, 1 - Math.abs(k) / 5); q.close[t] = best; }
      let foe = -1;
      for (let t = 0; t <= last; t++) { if (q.foe[t] >= 0) foe = q.foe[t]; else q.foe[t] = foe; }
      for (let t = last; t >= 0; t--) if (q.foe[t] >= 0) foe = q.foe[t]; else q.foe[t] = foe;
      const wide = Math.max(...q.men.map((i) => men[i].size), 1), step = .5 + .19 * wide, deep = Math.max(1, Math.ceil(Math.sqrt(q.men.length / 2.8)));
      q.men.sort((a, b) => men[a].shoots - men[b].shoots || men[b].size - men[a].size).forEach((i, k) => { const m = men[i], across = Math.ceil(q.men.length / deep); m.ox = -(Math.floor(k / across) - (deep - 1) / 2) * step * 1.25 + (dice(i, 8) - .5) * .25; m.oy = (k % across - (across - 1) / 2) * step + (dice(i, 9) - .5) * .25; });
      q.half = deep * step / 2;
    }
    const soft = (row, far) => row.map((_, t) => { let sum = 0, n = 0; for (let k = Math.max(0, t - far); k <= Math.min(last, t + far); k++) { sum += row[k]; n++; } return sum / n; });
    squads.forEach((q, i) => {                          // the ranks lean towards whom they fight, and turn to another foe bit by bit
      q.lean = [new Float32Array(last + 1), new Float32Array(last + 1)];
      for (let t = 0; t <= last; t++) if (q.close[t] > 0 && q.foe[t] >= 0) {
        const p = data.moments[t].at[i], f = data.moments[t].at[q.foe[t]], dx = f[0] - p[0], dy = f[1] - p[1], k = q.close[t] * Math.min(1, 6 / Math.max(.1, Math.hypot(dx, dy)));
        q.lean[0][t] = dx * k; q.lean[1][t] = dy * k;
      }
      q.lean = q.lean.map((row) => soft(row, 5));
      q.close = soft(q.close, 4);
    });
    const c = data.clues, count_of = (n, one, many) => `${n.toLocaleString("en")} ${n === 1 ? one : many}`;
    const missed = Object.entries(c?.missed || {}).reduce((n, [k, v]) => n + (k.startsWith("blow") ? v : 0), 0);
    about.textContent = data.recorded ? `This is a recording. Every step, blow, shot and death was read from the game while it worked this battle out.${missed ? ` ${count_of(missed, "blow", "blows")} of ${c.blows.toLocaleString("en")} in the log could not be tied to a soldier, so you do not see ${missed === 1 ? "it" : "them"}.` : ""}`
      : data.walk ? `This battle was not recorded, so its movement is a guess and partly wrong: soldiers who throw or shoot can walk into melee, for one. Who fought, fled and died, and when, is from the game's log.${missed ? ` ${count_of(missed, "blow", "blows")} of ${c.blows.toLocaleString("en")} in the log could not be placed, so you do not see ${missed === 1 ? "it" : "them"}.` : ""}`
      : "This is an older replay with estimated movement. Its units can slide or jump around.";
    slide.max = last;
    film = data;
    named.checked = asked_names ?? n <= 14;
    labels.replaceChildren(...squads.map((q) => h("span", { className: q.side ? "s1" : "s0", textContent: q.chief ? q.chief.split(" the ")[0] : q.title })));
    look("all");
    changed();
    return true;
  }

  const between = (i, t) => { const a = Math.floor(t), b = Math.min(last, a + 1), k = t - a, p = film.moments[a].at[i], q = film.moments[b].at[i]; return [mix(p[0], q[0], k), mix(p[1], q[1], k)]; };
  let feet = null;                                      // where every soldier is at every moment, two numbers each
  async function numbers(text) {
    const raw = Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
    return new Int32Array(await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream("deflate"))).arrayBuffer());
  }
  function steps_of(n, many) {                          // everyone's steps: when each begins and ends, and the square and place it leads to
    const out = [];
    for (let i = 0, k = 0; k < many; k++) {
      let t = n[i], x = n[i + 1], y = n[i + 2]; const way = [{ from: t / 100, to: t / 100, x, y, place: n[i + 3], dx: 0 }], end = i + 5 + n[i + 4] * 5;
      for (i += 5; i < end; i += 5) { t += n[i]; x += n[i + 1]; y += n[i + 2]; way.push({ from: t / 100, to: (t + n[i + 4]) / 100, x, y, place: n[i + 3], dx: n[i + 1], far: Math.max(Math.abs(n[i + 1]), Math.abs(n[i + 2])) }); }
      out.push(way);
    }
    return out;
  }
  const stand = (m, s) => { if (m.room < 2) return [s.x + .5, s.y + .5]; const a = (s.place / m.room + (m.room === 2 ? .125 : 0)) * 2 * Math.PI, far = m.room > 4 ? .33 : .26; return [s.x + .5 + far * Math.cos(a), s.y + .5 + far * Math.sin(a)]; };
  function step(m, t) {                                 // the step they are on, or the last one they took
    let lo = 0, hi = m.way.length - 1;
    while (lo < hi) { const k = (lo + hi + 1) >> 1; if (m.way[k].from <= t) lo = k; else hi = k - 1; }
    return lo;
  }
  async function unpack(text, many) {
    const raw = Uint8Array.from(atob(text), (c) => c.charCodeAt(0)), steps = new Int16Array(await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream("deflate"))).arrayBuffer());
    const out = new Float32Array(steps.length), wide = many * 2;
    for (let i = 0; i < steps.length; i++) out[i] = steps[i] / 20 + (i < wide ? 0 : out[i - wide]);
    return out;
  }
  function where(m, t) {                                // the same moment always looks the same, so it can be wound back
    if (m.way) {
      const k = step(m, t), s = m.way[k], [x, y] = stand(m, s);
      if (!k || t >= s.to) return [x, y];
      const [u, v] = stand(m, m.way[k - 1]), p = (t - s.from) / (s.to - s.from);
      return [mix(u, x, p), mix(v, y, p)];
    }
    if (feet) {
      const a = Math.min(last, Math.floor(t)), k = t - a, i = (a * men.length + m.i) * 2, j = a < last ? i + men.length * 2 : i;
      return [mix(feet[i], feet[j], k), mix(feet[i + 1], feet[j + 1], k)];
    }
    const q = squads[m.squad], a = Math.floor(t), forward = q.side ? -1 : 1, [x, y] = between(m.squad, t), close = mix(q.close[a], q.close[Math.min(last, a + 1)], t - a), ran = clamp((t - q.broke) / 6, 0, 1);
    let ox = m.ox * forward, oy = m.oy;
    const loose = Math.max(close * .8, ran * 2.2);
    ox += (dice(m.i, 1) - .5) * loose * 1.6;
    oy += (dice(m.i, 2) - .5) * loose * 1.6;
    const b = Math.min(last, a + 1), press = (1 - ran) * .45;      // the ranks press towards the foe and around it
    ox += mix(q.lean[0][a], q.lean[0][b], t - a) * press * (.5 + .5 * dice(m.i, 4));
    oy = oy * (1 - .25 * close * press) + mix(q.lean[1][a], q.lean[1][b], t - a) * press * .6;
    return [x + ox - forward * ran * dice(m.i, 5) * 2, y + oy];
  }

  function look(how) {
    cam.follow = how === "fight";
    Object.assign(cam, { all: { yaw: 0, pitch: .62, far: Math.max(squads.length > 20 ? 72 : 58, 112 / clamp(stage.clientWidth / (stage.clientHeight || 1), .8, 1.9)), x: 50, y: 27 }, attacker: { yaw: Math.PI / 2, pitch: .42, far: 36, x: 40, y: 25 }, defender: { yaw: -Math.PI / 2, pitch: .42, far: 36, x: 60, y: 25 }, fight: { yaw: .3, pitch: .42, far: 22 } }[how]);
    if (cam.follow) { const c = centre(); cam.x = c[0]; cam.y = c[1]; }
    paint();
  }
  function centre() {
    if (!film) return [50, 25];
    const t = Math.floor(at); let x = 0, y = 0, n = 0;
    for (let k = Math.max(0, t - 3); k <= Math.min(last, t + 3); k++) squads.forEach((q, i) => { if (q.heat[k] + q.shoots[k] > .5) { const w = q.heat[k] * 3 + q.shoots[k], p = film.moments[k].at[i]; x += p[0] * w; y += p[1] * w; n += w; } });
    if (n) return [x / n, y / n];
    const live = squads.map((q, i) => film.moments[t].at[i]).filter((p) => p[0] > 0 && p[0] < 100);
    return live.length ? [live.reduce((a, p) => a + p[0], 0) / live.length, live.reduce((a, p) => a + p[1], 0) / live.length] : [cam.x, cam.y];
  }

  let sight = null;                                     // the last camera, for names and the pointer
  function camera(w, hi) {
    const e = [cam.x - Math.sin(cam.yaw) * Math.cos(cam.pitch) * cam.far, Math.sin(cam.pitch) * cam.far, cam.y + Math.cos(cam.yaw) * Math.cos(cam.pitch) * cam.far];
    const f = [cam.x - e[0], -e[1], cam.y - e[2]].map((v) => v / cam.far), r = [Math.cos(cam.yaw), 0, Math.sin(cam.yaw)], u = [r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0]];
    const d = (a) => -(a[0] * e[0] + a[1] * e[1] + a[2] * e[2]), k = 1 / Math.tan(.36), wide = w / hi, sx = k / Math.max(wide, .01) * Math.max(1, wide / 1.9), sy = k * Math.max(1, wide / 1.9), near = .5, far = 260, a = (far + near) / (near - far), b = 2 * far * near / (near - far);
    const m = [r[0] * sx, u[0] * sy, -f[0] * a, f[0], r[1] * sx, u[1] * sy, -f[1] * a, f[1], r[2] * sx, u[2] * sy, -f[2] * a, f[2], d(r) * sx, d(u) * sy, -d(f) * a + b, d(f)];
    return { m, r, u, w, h: hi, to: (x, y, z) => { const q = m[3] * x + m[7] * y + m[11] * z + m[15]; return q <= 0 ? null : [(1 + (m[0] * x + m[4] * y + m[8] * z + m[12]) / q) * w / 2, (1 - (m[1] * x + m[5] * y + m[9] * z + m[13]) / q) * hi / 2, q]; } };
  }

  let seen = [];
  function draw() {
    const dpr = Math.min(2, devicePixelRatio || 1), W = stage.clientWidth, H = stage.clientHeight;
    if (!film || !W || !H) return;
    if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) { canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr); }
    const c = sight = camera(W, H), t = clamp(at, 0, last), a = Math.floor(t), part = t - a, now = film.moments[a];
    const bills = [], rings = [], lines = [], standing = [0, 0];
    seen = [];
    for (const m of men) {
      if (t < m.born) continue;
      const q = squads[m.squad], dead = t >= m.dead, moment = dead ? m.dead : t, [x, y] = where(m, moment), on = m.way ? m.way[step(m, moment)] : null, gone = !dead && (on ? (on.x < 0 || on.x > 99) && moment >= on.to : moment > q.broke && (x < -1 || x > 101));
      if (gone) continue;
      if (!dead) standing[q.side]++;
      for (const [from, ex, ey] of m.fires) {              // in the air for up to two moments, from the hand to where it came down
        const life = (t - from) / 1.7;
        if (life < 0 || life > 1) continue;
        const [sx, sy] = where(m, from), high = 1.5 + Math.hypot(ex + .5 - sx, ey + .5 - sy) * .16, p = (v) => [mix(sx, ex + .5, v), 1 + high * 4 * v * (1 - v) - v * .9, mix(sy, ey + .5, v)];
        lines.push(...p(Math.max(0, life - .035)), 1, .95, .8, .25, ...p(life), 1, .95, .8, 1);
      }
      const forward = q.side ? -1 : 1, blow = on && !dead ? m.blows.find((b) => t >= b[0] - .15 && t < b[0] + .85) : null, foe = blow ? where(men[blow[1]], Math.min(blow[0], men[blow[1]].dead)) : null, aim = foe ? Math.hypot(foe[0] - x, foe[1] - y) || 1 : 1;
      const fire = on && !dead && !blow ? m.fires.find((b) => t >= b[0] - .15 && t < b[0] + .85) : null;
      const ran = !dead && t > q.broke + (on ? 0 : 1) && (!on || on.dx * forward < 0), face = (ran ? -forward : fire && Math.abs(fire[1] + .5 - x) > .3 ? Math.sign(fire[1] + .5 - x) : foe && Math.abs(foe[0] - x) > .3 ? Math.sign(foe[0] - x) : forward) * c.r[0], alive = Math.max(1, q.men.length);
      const strikes = on ? !!blow : !dead && q.heat[a] >= 1 && dice(m.i, a) < q.heat[a] / alive * 2.2, shoots = film.recorded ? !!fire : !dead && !strikes && q.shoots[a] > 0 && m.shoots && dice(m.i, a + 99) < q.shoots[a] / alive * 1.4, hit = blow ? Math.sin(Math.PI * clamp(t - blow[0] + .15, 0, 1)) : strikes || shoots ? Math.sin(Math.PI * part) : 0;
      const pose = m.pose[strikes || shoots ? 1 : 0], fall = dead ? smooth((t - m.dead) / 1.6) : 0, moving = on ? !dead && t < on.to : !dead && (a < last) && (feet ? Math.hypot(...[0, 1].map((k) => feet[((a + 1) * men.length + m.i) * 2 + k] - feet[(a * men.length + m.i) * 2 + k])) > .25 : Math.abs(film.moments[a].at[m.squad][0] - film.moments[a + 1].at[m.squad][0]) > .12);
      const up = m.flies && !dead ? 1.1 + .25 * Math.sin(t * 2 + m.i) + (on && moving && on.far > 1 ? Math.sin(Math.PI * (t - on.from) / (on.to - on.from)) * Math.min(4, on.far / 6) : 0) : moving ? Math.abs(Math.sin(t * 2.4 + m.i * 1.7)) * .1 : 0, px = x + (foe ? (foe[0] - x) / aim * hit * .4 : strikes ? forward * hit * .45 : 0), py = y + (foe ? (foe[1] - y) / aim * hit * .4 : 0);
      if (m.born && t < m.born + 3) rings.push(x, .05, y, .4 + .5 * (t - m.born), .72, .5, 1, .8 * (1 - (t - m.born) / 3));
      const [u0, v0, u1, v1] = pose.cut;
      bills.push(px, up, py, ...(face > 0 ? [u1, v0, u0, v1] : [u0, v0, u1, v1]), pose.w, pose.h, fall, face > 0 ? 1 : -1, dead ? mix(1, .5, fall) : ran ? .82 : 1);
      const tint = colours[q.side];
      if (!dead) rings.push(px, .03, py, .2 + .075 * m.size + (q.chief ? .3 : 0), ...tint, ran ? .3 : .75);
      seen.push([px, up + pose.h * .5, py, m, dead]);
    }
    for (let k = Math.max(0, a - 2); k <= a; k++) for (const [from, x, y, n] of film.moments[k].shots || []) {   // arrows in the air: two moments from the bow to the ground
      const archers = squads[from].men.filter((i) => men[i].dead > k);
      if (!archers.length) continue;
      for (let j = 0; j < Math.min(n, 6); j++) {
        const life = (t - k - dice(j, k * 31 + x) * .8) / 1.7;
        if (life < 0 || life > 1) continue;
        const [sx, sy] = where(men[archers[Math.floor(dice(j + x * 7, k * 13 + y) * archers.length)]], k), ex = x + dice(j, k + x) - .5, ey = y + dice(j, k + y + 50) - .5, high = 1.5 + Math.hypot(ex - sx, ey - sy) * .16, p = (v) => [mix(sx, ex, v), 1 + high * 4 * v * (1 - v) - v * .9, mix(sy, ey, v)];
        lines.push(...p(Math.max(0, life - .035)), 1, .95, .8, .25, ...p(life), 1, .95, .8, 1);
      }
    }
    for (let k = Math.max(0, a - 4); k <= a; k++) for (const s of film.moments[k].spells || []) {
      const age = (t - k) / 5, spot = s.at || (s.by === null ? null : between(s.by, k));
      if (spot && age < 1) rings.push(spot[0], .06, spot[1], .8 + 3.4 * age, .72, .5, 1, .85 * (1 - age));
      if (s.by !== null && s.at && age < .5) { const [x, y] = between(s.by, k); lines.push(x, 1.6, y, .72, .5, 1, .9 * (1 - 2 * age), s.at[0], .6, s.at[1], .8, .65, 1, .9 * (1 - 2 * age)); }
    }

    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clearColor(.067, .078, .059, 1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    const { at: u } = tools, start = (p) => { gl.useProgram(p); gl.uniformMatrix4fv(u(p, "view"), false, c.m); };
    start(tools.land); gl.bindVertexArray(tools.lands); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false);
    const fill = (buffer, data) => { gl.bindBuffer(gl.ARRAY_BUFFER, buffer); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.DYNAMIC_DRAW); };
    if (rings.length) { start(tools.ring); fill(tools.r, rings); gl.bindVertexArray(tools.rings); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, rings.length / 8); }
    gl.depthMask(true); gl.disable(gl.BLEND);
    if (bills.length) {
      start(tools.bill); fill(tools.b, bills);
      const up = [c.u[0] * .45, .55 + c.u[1] * .45, c.u[2] * .45], n = Math.hypot(...up);
      gl.uniform3f(u(tools.bill, "right"), ...c.r); gl.uniform3f(u(tools.bill, "up"), ...up.map((v) => v / n));
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, tools.sheet); gl.uniform1i(u(tools.bill, "sheet"), 0);
      gl.bindVertexArray(tools.bills); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, bills.length / 12);
    }
    if (lines.length) { gl.enable(gl.BLEND); start(tools.line); fill(tools.l, lines); gl.bindVertexArray(tools.lines); gl.drawArrays(gl.LINES, 0, lines.length / 7); gl.disable(gl.BLEND); }
    gl.bindVertexArray(null);

    const taken = [];                                   // a name that would cover another one waits until there is room
    squads.forEach((q, i) => {
      const el = labels.children[i], alive = named.checked && q.men.some((k) => men[k].dead > t), [x, y] = alive ? between(i, t) : [0, 0], p = alive && x > -1 && x < 101 && c.to(x, q.chief ? 3 : 2.6, y - (q.chief ? 0 : 1));
      el.hidden = !p || p[0] < 0 || p[0] > W || p[1] < 0 || p[1] > H;
      if (!el.hidden) { const wide = 7.2 * Math.min(30, el.textContent.length) / 2 + 6; el.hidden = taken.some((k) => Math.abs(k[0] - p[0]) < k[2] + wide && Math.abs(k[1] - p[1]) < 19); if (!el.hidden) taken.push([p[0], p[1], wide]); }
      if (!el.hidden) el.style.transform = `translate(${Math.round(p[0])}px, ${Math.round(p[1])}px) translate(-50%, -100%)`;
      el.classList.toggle("ran", t > q.broke);
    });
    count.replaceChildren(...[0, 1].map((k) => h("span", { className: `s${k}` }, h("b", { textContent: standing[k] }), ` ${names[k]}`)));
    when.textContent = `Round ${now.round}`;
    if (a !== heard) { heard = a; news(a); said?.(now.round); }
  }
  function news(a) {                                    // what happened in the last few moments, in words
    const out = [];
    for (let k = Math.max(0, a - 9); k <= a; k++) {
      const m = film.moments[k];
      for (const s of m.spells || []) out.push([`${s.who.split(" the ")[0]} casts ${s.what}`, "magic"]);
      for (const i of m.broke || []) out.push([`${squads[i].title} break and run`, `s${squads[i].side}`]);
      for (const s of m.routed || []) out.push([`${names[SIDE[s]]} flees the field`, `s${SIDE[s]}`]);
      for (const i of m.dead || []) if (squads[men[i].squad].chief) out.push([`${squads[men[i].squad].chief} is slain`, `s${squads[men[i].squad].side}`]);
    }
    feed.replaceChildren(...[...new Map(out.map((x) => [x[0], x])).values()].slice(-4).map(([text, css]) => h("li", { className: css, textContent: text })));
  }

  // time

  function paint() { if (!frame) frame = requestAnimationFrame(tick); }
  function tick(time) {
    frame = 0;
    if (!element.isConnected) { running = false; return; }
    if (running) {
      at += Math.min(.1, (time - before) / 1000) * PER_SECOND * Number(pace.value);
      before = time;
      if (at >= last) { at = last; pause(); }
      slide.value = at;
      if (cam.follow) { const c = centre(); cam.x = mix(cam.x, c[0], .04); cam.y = mix(cam.y, c[1], .04); }
    }
    draw();
    if (running) paint();
  }
  function changed() { slide.value = at; paint(); }
  function play() { if (!film) return; if (at >= last) at = 0; running = true; before = performance.now(); playing.textContent = "Pause"; paint(); }
  function pause() { running = false; playing.textContent = "Play"; }
  function round(n) { if (!film) return; const t = film.moments.findIndex((m) => m.round >= n); at = t < 0 ? last : t; changed(); }

  // the hand

  const fingers = new Map();
  let pinch = 0;
  canvas.addEventListener("pointerdown", (e) => { fingers.set(e.pointerId, e); canvas.setPointerCapture(e.pointerId); canvas.focus({ preventScroll: true }); tip.hidden = true; });
  const lift = (e) => { fingers.delete(e.pointerId); pinch = 0; };
  canvas.addEventListener("pointerup", lift);
  canvas.addEventListener("pointercancel", lift);
  canvas.addEventListener("contextmenu", (e) => e.preventDefault());
  canvas.addEventListener("pointerleave", () => { tip.hidden = true; });
  canvas.addEventListener("pointermove", (e) => {
    const was = fingers.get(e.pointerId);
    if (!was) return hover(e);
    const dx = e.clientX - was.clientX, dy = e.clientY - was.clientY;
    fingers.set(e.pointerId, e);
    if (fingers.size === 2) { const [p, q] = [...fingers.values()], d = Math.hypot(p.clientX - q.clientX, p.clientY - q.clientY); if (pinch) cam.far = clamp(cam.far * pinch / d, 7, 110); pinch = d; }
    else if (e.buttons === 2 || e.shiftKey) {
      const k = cam.far / stage.clientHeight * .8;
      cam.follow = false;
      cam.x = clamp(cam.x - (dx * Math.cos(cam.yaw) - dy * Math.sin(cam.yaw)) * k, -5, 105);
      cam.y = clamp(cam.y - (dx * Math.sin(cam.yaw) + dy * Math.cos(cam.yaw)) * k, -5, 55);
    } else { cam.yaw += dx * .006; cam.pitch = clamp(cam.pitch + dy * .005, .12, 1.5); }
    paint();
  });
  canvas.addEventListener("wheel", (e) => { if (!e.ctrlKey && !e.metaKey && document.activeElement !== canvas && !document.fullscreenElement) return; e.preventDefault(); cam.far = clamp(cam.far * Math.exp(e.deltaY * .001), 7, 110); paint(); }, { passive: false });
  canvas.addEventListener("keydown", (e) => {
    const act = { " ": () => (running ? pause() : play()), ArrowRight: () => { pause(); at = Math.min(last, Math.floor(at) + 1); changed(); }, ArrowLeft: () => { pause(); at = Math.max(0, Math.ceil(at) - 1); changed(); },
      "+": () => { cam.far = clamp(cam.far * .85, 7, 110); paint(); }, "-": () => { cam.far = clamp(cam.far / .85, 7, 110); paint(); } }[e.key];
    if (act) { e.preventDefault(); act(); }
  });
  function hover(e) {
    const r = canvas.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    let best = null, near = 20;
    for (const [px, py, pz, m, dead] of seen) { const p = sight?.to(px, py, pz); if (!p) continue; const d = Math.hypot(p[0] - x, p[1] - y); if (d < near) { near = d; best = [m, dead]; } }
    tip.hidden = !best;
    if (!best) return;
    const [m, dead] = best, q = squads[m.squad], left = q.men.filter((i) => men[i].dead > at).length;
    tip.textContent = `${q.chief || m.name}${dead ? ", dead" : ""}\n${names[q.side]}${q.guard ? ", province defence" : ""}${q.chief ? "" : `\nSquad: ${left} of ${q.men.length} alive`}${at > q.broke ? "\nRunning away" : ""}`;
    tip.style.transform = `translate(${Math.min(x + 14, r.width - 230)}px, ${Math.max(4, y - 60)}px)`;
  }
  new ResizeObserver(paint).observe(stage);
  document.addEventListener("fullscreenchange", paint);
  const spots = (t) => men.map((m) => (t >= m.dead ? null : where(m, t)));      // for checking that nobody jumps
  return { element, show, play, pause, round, paint, spots, set source(from) { source = from; } };
})();
