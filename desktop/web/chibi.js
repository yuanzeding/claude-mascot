// Animated chibi (Q版) Claude 大小姐 for the desktop mascot. Python (pywebview)
// calls window.mascot.update(state) about once a second and window.mascot.look(dx, dy)
// ~10x a second with the cursor offset from her. She breathes, sways, leans toward
// the mouse, bobs while Claude works, hops on alerts and crossfades between stickers.
import { plan } from "./pet_logic.js";
import { POOLS, CALM, ROTATE_MS, choose, motion, motionKind, leanFromOffset, greetingKey, stateKey }
  from "./chibi_logic.js";

const $ = (id) => document.getElementById(id);
const api = () => (window.pywebview && window.pywebview.api) || null;
const size = parseInt(new URLSearchParams(location.search).get("size") || "160", 10);
document.documentElement.style.setProperty("--chibi", size + "px");

let state = null, quietBubble = false, muted = false, hops = true, calm = false;
let react = null;                         // {key, until, hopFrom}
let curKey = null, curName = null, nextRotate = 0, changedAt = -1e9;
let alertSince = 0;
let lean = 0, leanTarget = 0, lastLook = 0;
let front = $("imgA"), back = $("imgB");

// preload every sticker so crossfades never wait for the disk
const src = (n) => "../chibi/chibi_" + n + ".png";
for (const n of new Set(Object.values(POOLS).flat())) { const i = new Image(); i.src = src(n); }

function show(name) {
  if (name === curName) return;
  curName = name; changedAt = performance.now();
  const b = back;
  b.onload = () => { b.style.opacity = 1; front.style.opacity = 0; back = front; front = b; };
  b.src = src(name);
}

function effectiveKey(now) {
  if (react && now < react.until) return react.key;
  react = null;
  return state ? stateKey(state) : "offline";
}

function pickSticker(now) {
  const key = effectiveKey(now);
  if (key !== curKey || (CALM.has(key) && now >= nextRotate)) {
    curKey = key;
    show(choose(key, curName));
    nextRotate = now + ROTATE_MS * (0.8 + 0.4 * Math.random());
  }
  return key;
}

function render(s) {
  document.body.className = s.mood;
  $("l1").textContent = s.lines[0]; $("l2").textContent = s.lines[1];
  const pct = Math.round(100 * s.ctx);
  $("ctxfill").style.width = pct + "%";
  $("ctxfill").style.background = s.ctx < 0.5 ? "#4caf50" : s.ctx < 0.8 ? "#ffa000" : "#e53935";
  $("ctxtxt").textContent = "ctx " + pct + "%";
  $("badge").style.display = s.pending > 1 ? "block" : "none";
  $("badge").textContent = s.pending;
  $("bubble").classList.toggle("hidden", quietBubble && !s.alert && s.mood !== "offline");
}

function setReact(key, ms, hop = false) {
  const now = performance.now();
  react = { key, until: now + ms, hopFrom: hop ? now : null };
}

window.mascot = {
  update(s) {
    const p = plan(state, s);
    state = s;
    render(s);
    const now = performance.now();
    if (p.hop) { alertSince = now; react = null; }       // new alert: show it at once
  },
  look(dx, dy) { leanTarget = leanFromOffset(dx); lastLook = performance.now(); },
  ack() { setReact("ack", 1800, true); },
  settings(o) { quietBubble = !!o.quietBubble; muted = !!o.muted; hops = o.hops !== false; calm = !!o.calm; if (state) render(state); },
};

// --- click vs drag (pywebview drags the window from the drag regions)
let down = null;
addEventListener("pointerdown", (e) => { if (e.button === 0) down = [e.screenX, e.screenY]; });
addEventListener("pointerup", (e) => {
  if (e.button !== 0 || !down) return;
  const moved = Math.abs(e.screenX - down[0]) + Math.abs(e.screenY - down[1]);
  down = null;
  if (moved > 5 || $("menu").contains(e.target)) return;
  hideMenu();
  if (state && state.pending > 0 && api()) {
    api().click().then((s) => { if (s) { window.mascot.ack(); window.mascot.update(s); } });
  } else if ($("stage").contains(e.target)) {
    setReact("poke", 2200, true);                       // she is happy to be noticed
  } else if (api()) {
    api().details();
  }
});

// --- right-click menu
const MENU = () => [
  ["Sessions…", "details"], ["Acknowledge all", "ack_all"], ["Refresh now", "refresh"], null,
  [(muted ? "✓ " : "") + "Mute notifications", "toggle_mute"],
  [(hops ? "✓ " : "") + "Hop on alerts", "toggle_hops"],
  [(calm ? "✓ " : "") + "Calm motion", "toggle_calm"],
  [(quietBubble ? "✓ " : "") + "Hide bubble when quiet", "toggle_quiet"],
  ["Switch to Live2D", "switch_character"], ["About the art…", "about"], null, ["Quit", "quit"],
];
function hideMenu() { $("menu").style.display = "none"; }
addEventListener("contextmenu", (e) => {
  e.preventDefault();
  const m = $("menu"); m.innerHTML = "";
  for (const item of MENU()) {
    if (!item) { m.appendChild(document.createElement("hr")); continue; }
    const d = document.createElement("div"); d.textContent = item[0];
    d.onclick = () => {
      hideMenu();
      if (!api()) return;
      api()[item[1]]().then((r) => {
        if (item[1] === "toggle_mute") muted = !!r;
        if (item[1] === "toggle_hops") hops = !!r;
        if (item[1] === "toggle_calm") calm = !!r;
        if (item[1] === "toggle_quiet") { quietBubble = !!r; if (state) render(state); }
        if (item[1] === "ack_all" && r) { window.mascot.ack(); window.mascot.update(r); }
      });
    };
    m.appendChild(d);
  }
  m.style.display = "block";
  m.style.left = Math.max(2, Math.min(e.clientX, innerWidth - m.offsetWidth - 2)) + "px";
  m.style.top = Math.max(2, Math.min(e.clientY, innerHeight - m.offsetHeight - 2)) + "px";
});
addEventListener("keydown", (e) => { if (e.key === "Escape") hideMenu(); });

// fallback lean when Python cannot read the global cursor: follow it inside the window
addEventListener("pointermove", (e) => {
  if (performance.now() - lastLook < 2000) return;
  leanTarget = leanFromOffset(e.clientX - innerWidth / 2);
});

// --- per frame
const t0 = performance.now();
function frame(now) {
  const key = pickSticker(now);
  let kind = motionKind(key), age = (now - alertSince) / 1000;
  if (kind === "alert" && !hops) kind = "calm";          // hops switched off: alerts keep calm motion
  if (react && react.hopFrom !== null && now - react.hopFrom < 800) { kind = "alert"; age = (now - react.hopFrom) / 1000; }
  lean += (leanTarget - lean) * 0.06;
  const m = motion(kind, (now - t0) / 1000, age, kind === "sleepy" ? lean * 0.3 : lean, calm);
  const f = (now - changedAt) / 300, pop = !calm && f < 1 ? 1 + 0.06 * Math.sin(Math.PI * f) : 1;
  $("body").style.transform =
    `translateY(${m.y.toFixed(2)}px) rotate(${m.rot.toFixed(2)}deg) scale(${(m.sx * pop).toFixed(4)}, ${(m.sy * pop).toFixed(4)})`;
  const lift = Math.min(1, -m.y / 30);
  $("shadow").style.transform = `scale(${(1 - 0.35 * lift).toFixed(3)})`;
  $("shadow").style.opacity = (1 - 0.5 * lift).toFixed(3);
  requestAnimationFrame(frame);
}
setReact(greetingKey(new Date().getHours()), 5000);
requestAnimationFrame(frame);

const announce = () => api() && api().ready().then((o) => {
  window.mascot.settings(o.settings || {});
  if (o.state) window.mascot.update(o.state);
});
if (api()) announce(); else window.addEventListener("pywebviewready", announce);
