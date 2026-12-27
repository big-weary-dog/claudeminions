"use strict";
// The map beside the story. It draws what the server says this player knows; the rest stays in the fog.
const chart = (() => {
  const el = (id) => document.getElementById(id);
  const canvas = el("canvas"), pen = canvas.getContext("2d", { willReadFrequently: true }), tip = el("tip");
  const MINE = [227, 181, 84], RIVALS = [[222, 82, 70], [84, 150, 235], [176, 104, 226], [64, 186, 160], [235, 130, 190], [150, 160, 60], [120, 120, 220]];
  let now = null, key = "", plane = 0, land = null, ids = null, over = 0, going = [], pointed = 0;
  const me = { onpick: null, show, marches: (rows) => { going = rows; draw(); }, point: (n) => { if (n !== pointed) { pointed = n; draw(); } } };

  const load = (src) => new Promise((done, fail) => { const i = new Image(); i.onload = () => done(i); i.onerror = fail; i.src = src; });

  async function show(data) {
    now = data;
    el("chart").hidden = !data;
    if (!data) { key = ""; return; }
    if (key !== data.key) { key = data.key; plane = 0; await open(); } else draw();
  }

  async function open() {
    const at = `/map/${key}/${plane}/`, wanted = key + plane;
    try {
      const [picture, numbers] = await Promise.all([load(at + "land"), load(at + "lands")]);
      if (!now || wanted !== key + plane) return;
      land = picture;
      canvas.width = picture.width;
      canvas.height = picture.height;
      pen.drawImage(numbers, 0, 0);
      const raw = pen.getImageData(0, 0, canvas.width, canvas.height).data;
      ids = new Uint16Array(raw.length / 4);
      for (let i = 0; i < ids.length; i++) ids[i] = raw[4 * i] + 256 * raw[4 * i + 1];
      draw();
    } catch { el("chart").hidden = true; key = ""; }
  }

  function colour(who) {
    if (who === now.me) return MINE;
    const others = Object.keys(now.names).map(Number).filter((n) => n !== now.me);
    return RIVALS[Math.max(0, others.indexOf(who)) % RIVALS.length];
  }

  function draw() {
    if (!land || !now) return;
    const w = canvas.width, h = canvas.height, lands = now.lands;
    pen.drawImage(land, 0, 0);
    const image = pen.getImageData(0, 0, w, h), d = image.data, who = new Int32Array(ids.length).fill(-1);
    for (let i = 0; i < ids.length; i++) if (ids[i] && lands[ids[i]]?.who !== undefined) who[i] = lands[ids[i]].who;
    for (let i = 0; i < ids.length; i++) {
      const at = 4 * i, x = i % w;
      const border = (x < w - 1 && ids[i + 1] !== ids[i]) || (i + w < ids.length && ids[i + w] !== ids[i]);
      const grey = (d[at] + d[at + 1] + d[at + 2]) / 3, light = (who[i] < 0 ? .36 : .82) * (border ? .55 : 1), pale = who[i] < 0 ? .3 : .45;
      for (let k = 0; k < 3; k++) d[at + k] = (d[at + k] * (1 - pale) + grey * pale) * light;     // dark where nobody has told us
      if (who[i] < 0) continue;
      if (ids[i] === over && over) { d[at] += 26; d[at + 1] += 26; d[at + 2] += 26; }
      if (who[i] < 5) continue;
      const c = colour(who[i]);
      const edge = (x > 1 && who[i - 2] !== who[i]) || (x < w - 2 && who[i + 2] !== who[i]) || (i >= 2 * w && who[i - 2 * w] !== who[i]) || (i + 2 * w < ids.length && who[i + 2 * w] !== who[i]);
      const much = edge ? .95 : border ? .3 : .48;
      for (let k = 0; k < 3; k++) d[at + k] = d[at + k] * (1 - much) + c[k] * much;
    }
    pen.putImageData(image, 0, 0);
    const middles = now.planes[plane].middles;
    arrows(middles);
    pen.textAlign = "center";
    pen.textBaseline = "middle";
    for (const [n, row] of Object.entries(lands)) {
      if (!middles[n]) continue;
      const [x, y] = middles[n];
      if (row.building) works(x, y - (row.men ? 26 : 0), row.building);
      const marks = (row.home ? "♛" : row.fort ? "♜" : "") + (row.throne ? "✦" : "");
      if (marks) label(marks, x, y - (row.men ? 13 : 0), "#fff6dc", 24);
      if (row.men) flag(String(row.men), x, y + (marks ? 13 : 0));
      if (Number(n) === now.aim) ring(x, y);
      if (Number(n) === pointed) ring(x, y, "#fff6dc", 28);
    }
    el("planes").replaceChildren(...(now.planes.length < 2 ? [] : now.planes.map((p, i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = p.title;
      b.setAttribute("aria-pressed", i === plane);
      b.onclick = () => { plane = i; open(); };
      return b;
    })));
    el("legend").replaceChildren(...[...Object.entries(now.names).sort(([a], [b]) => (Number(b) === now.me) - (Number(a) === now.me)).map(([n, name]) => [`rgb(${colour(Number(n))})`, Number(n) === now.me ? `${name} (you)` : name]), [null, "♛ capital"], [null, "♜ fort"], [null, "⚒ fort being built, with its month"], [null, "✦ throne"], [null, "boxed number: your soldiers"], [null, "dark: unknown"]].map(([c, name]) => {
      const li = document.createElement("li");
      if (c) { const i = document.createElement("i"); i.style.background = c; li.append(i); }
      li.append(name);
      return li;
    }));
  }

  function label(text, x, y, fill, size) {
    pen.font = `${size}px "Segoe UI Symbol", "Noto Sans Symbols2", serif`;
    pen.lineWidth = 5;
    pen.lineJoin = "round";
    pen.strokeStyle = "#11140f";
    pen.strokeText(text, x, y);
    pen.fillStyle = fill;
    pen.fillText(text, x, y);
  }

  function flag(text, x, y) {
    pen.font = '600 19px "Cascadia Mono", Consolas, monospace';
    const wide = pen.measureText(text).width + 12;
    pen.fillStyle = "#11140f";
    pen.fillRect(x - wide / 2, y - 13, wide, 26);
    pen.lineWidth = 2;
    pen.strokeStyle = `rgb(${MINE})`;
    pen.strokeRect(x - wide / 2, y - 13, wide, 26);
    pen.fillStyle = `rgb(${MINE})`;
    pen.fillText(text, x, y + 1);
  }

  function works(x, y, month) {                         // a fort going up: striped like a building site, so that nobody misses it
    const text = `⚒ month ${month}`;
    pen.font = '600 17px "Segoe UI Symbol", "Cascadia Mono", Consolas, monospace';
    const wide = pen.measureText(text).width + 16, left = x - wide / 2, top = y - 14;
    pen.fillStyle = "#e3b554";
    pen.fillRect(left - 4, top - 4, wide + 8, 36);
    pen.save();
    pen.beginPath();
    pen.rect(left - 4, top - 4, wide + 8, 36);
    pen.clip();
    pen.strokeStyle = "#11140f";
    pen.lineWidth = 5;
    for (let k = -40; k < wide + 40; k += 14) { pen.beginPath(); pen.moveTo(left + k, top + 40); pen.lineTo(left + k + 44, top - 8); pen.stroke(); }
    pen.restore();
    pen.fillStyle = "#11140f";
    pen.fillRect(left, top, wide, 28);
    pen.fillStyle = "#fff6dc";
    pen.fillText(text, x, y + 1);
  }

  function arrows(middles) {
    for (const { from, to } of going) {
      if (!middles[from] || !middles[to]) continue;
      const [x1, y1] = middles[from], [x2, y2] = middles[to], a = Math.atan2(y2 - y1, x2 - x1), foe = now.lands[to]?.who !== now.me;
      const ex = x2 - 16 * Math.cos(a), ey = y2 - 16 * Math.sin(a);
      for (const [colour, wide] of [["#11140f", 10], [foe ? "#ff7a5c" : "#fff6dc", 5]]) {
        pen.strokeStyle = pen.fillStyle = colour;
        pen.lineWidth = wide;
        pen.lineCap = "round";
        pen.beginPath();
        pen.moveTo(x1, y1);
        pen.lineTo(ex, ey);
        pen.stroke();
        const k = 11 + wide / 2;
        pen.beginPath();
        pen.moveTo(ex + k * Math.cos(a), ey + k * Math.sin(a));
        pen.lineTo(ex + k * Math.cos(a + 2.4), ey + k * Math.sin(a + 2.4));
        pen.lineTo(ex + k * Math.cos(a - 2.4), ey + k * Math.sin(a - 2.4));
        pen.fill();
      }
    }
  }

  function ring(x, y, colour = "#ff7a5c", size = 22) {
    pen.lineWidth = 4;
    pen.strokeStyle = colour;
    pen.beginPath();
    pen.arc(x, y, size, 0, 7);
    pen.stroke();
  }

  function under(e) {
    if (!ids) return 0;
    const box = canvas.getBoundingClientRect();
    const x = Math.floor((e.clientX - box.left) * canvas.width / box.width), y = Math.floor((e.clientY - box.top) * canvas.height / box.height);
    return x < 0 || y < 0 || x >= canvas.width || y >= canvas.height ? 0 : ids[y * canvas.width + x];
  }

  canvas.addEventListener("pointermove", (e) => {
    const n = under(e), row = now?.lands[n];
    if (n !== over) { over = n; draw(); }
    tip.hidden = !n;
    if (!n) return;
    const owner = row?.who === undefined ? "nobody has looked" : row.who === 0 ? "free tribes" : row.who === now.me ? "yours" : now.names[row.who] || "someone";
    tip.textContent = [row?.name || "Unknown land", owner, row?.men && `${row.men} of your soldiers`, row?.seen !== undefined && `about ${row.seen} defenders${row.sorts.length ? ": " + row.sorts.join(", ") : ""}`,
      row?.building && `a fort is being built, month ${row.building} of the work`, row?.fort && !row.home && "a fort",
      row?.home && "your capital", row?.throne && "a throne", row?.near && row.who !== now.me && "click to take it next"].filter(Boolean).join("\n");
    const box = canvas.getBoundingClientRect(), frame = el("frame").getBoundingClientRect(), x = e.clientX - frame.left, y = e.clientY - frame.top;
    tip.style.left = Math.max(0, x > box.width / 2 ? x - tip.offsetWidth - 14 : x + 16) + "px";
    tip.style.top = Math.max(0, y > box.height / 2 ? y - tip.offsetHeight - 14 : y + 16) + "px";
  });
  canvas.addEventListener("pointerleave", () => { tip.hidden = true; over = 0; draw(); });
  canvas.addEventListener("click", (e) => {
    const row = now?.lands[under(e)];
    if (row?.near && row.who !== now.me) me.onpick?.(`take ${row.name}`);
  });
  addEventListener("resize", () => { tip.hidden = true; });
  return me;
})();
