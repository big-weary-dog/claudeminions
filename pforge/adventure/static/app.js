"use strict";
const $ = (id) => document.getElementById(id);
const story = $("story"), words = $("words"), ask = $("ask"), list = $("choices");
const still = matchMedia("(prefers-reduced-motion: reduce)");
const typed = [];
let at = 0, busy = false, hurry = false, waiting = 0;

const pause = (ms) => new Promise((done) => setTimeout(done, ms));

function line(text, kind) {
  const p = document.createElement("p");
  p.textContent = text;
  if (kind) p.className = kind;
  story.append(p);
  while (story.childElementCount > 1500) story.firstChild.remove();
  story.scrollTop = story.scrollHeight;
  return p;
}

function status(s) {
  document.title = s ? `Month ${s.month}, ${s.nation}` : "Dominions, Text Adventure Edition";
  $("tabs").hidden = !s;
  $("status").replaceChildren(...(s ? [["", s.nation], ["month", s.month], ["gold", s.gold], ["gems", s.gems], ["provinces", s.provinces], ["soldiers", s.soldiers]] : [["", "a terminal, flickering"]]).map(([name, value]) => {
    const span = document.createElement("span"), b = document.createElement("b");
    b.textContent = value;
    span.append(name ? name + " " : "", b);
    return span;
  }));
}

function choices(labels) {
  list.replaceChildren(...labels.map((label, i) => {
    const li = document.createElement("li"), button = document.createElement("button"), b = document.createElement("b");
    button.type = "button";
    b.textContent = `${i + 1}  `;
    button.append(b, label);
    button.onclick = () => say(String(i + 1), label);
    li.append(button);
    return li;
  }));
}

async function send(path, data) {
  const answer = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
  const page = await answer.json();
  if (!answer.ok) throw new Error(page.error || "Something went wrong.");
  return page;
}

function hold(on) {
  busy = on;
  ask.classList.toggle("busy", on);
  clearInterval(waiting);
  document.querySelector("#story .waiting")?.remove();
  if (!on) return;
  let n = 0;
  waiting = setInterval(() => {                       // only a slow answer, such as a month passing, gets a sign
    if (++n < 2) return;
    const dots = document.querySelector("#story .waiting") || line("", "quiet waiting");
    dots.textContent = "Time passes" + ".".repeat(n % 4);
  }, 400);
}

async function run(path, data) {
  hold(true);
  try {
    const page = await send(path, data);
    clearInterval(waiting);
    document.querySelector("#story .waiting")?.remove();
    hurry = still.matches || page.lines.length > 40;
    for (const { text, kind } of page.lines) {
      line(text, kind);
      if (!hurry && text) await pause(45);
    }
    choices(page.choices);
    status(page.status);
    desk.clear();
    if (!page.status) desk.show("story"); else desk.refresh();
    chart.show(page.map);
  } catch (problem) {
    line(problem instanceof TypeError ? "The storyteller is gone. Start it again and reload this page." : problem.message, "bad");
  }
  hold(false);
  story.scrollTop = story.scrollHeight;
  if (matchMedia("(pointer: fine)").matches) words.focus();
}

function say(text, label) {
  if (busy) return;
  line("> " + (label || text), "said");
  run("/api/say", { words: text });
}

ask.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = words.value.trim();
  if (busy || !text) return;
  words.value = "";
  typed.push(text);
  at = typed.length;
  say(text, /^\d+$/.test(text) ? list.children[text - 1]?.innerText.replace(/^\d+\s+/, "") : "");
});
words.addEventListener("keydown", (e) => {
  if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
  e.preventDefault();
  at = Math.max(0, Math.min(typed.length, at + (e.key === "ArrowUp" ? -1 : 1)));
  words.value = typed[at] || "";
});
chart.onpick = (text) => { if (!busy) { desk.show("story"); words.value = text; words.focus(); } };
addEventListener("keydown", () => { if (busy) hurry = true; });
addEventListener("pointerdown", () => { if (busy) hurry = true; });
