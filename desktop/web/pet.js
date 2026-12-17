// Live2D desktop mascot page: hosts Claude 大小姐 (PSD2Live player, model from the
// original release, downloaded by mascot_pet.py into ../live2d/) and shows the
// Claude Code status bubble. Python (pywebview) calls window.mascot.update(state)
// about once a second and window.mascot.look(dx, dy) ~10x a second with the cursor
// offset from her head, so her eyes follow the mouse anywhere on the screen.
import { P2LPlayer } from "../live2d/p2l.js";
import { plan, gazeFromOffset } from "./pet_logic.js";

const $ = (id) => document.getElementById(id);
const api = () => (window.pywebview && window.pywebview.api) || null;

let player = null, reactions = [];
let state = null, quietBubble = false, muted = false, hops = true, calm = false;
let speakUntil = 0, idleTimer = 0, reactUntil = 0, lastNudge = 0, restoreTimer = 0;
let gazeTarget = [0, 0], gaze = [0, 0], gazeMode = "mouse", lastLook = 0;

function showError(msg) { $("error").textContent = msg; $("error").style.display = "block"; }

const clip = (n) => (player ? player.clips.find((c) => c.toLowerCase() === n) ?? null : null);
function playOnce(n, ms = 1600) {
  const id = clip(n); if (!id) return;
  player.play(id); clearTimeout(idleTimer);
  idleTimer = setTimeout(() => player.play(clip("idle")), ms);
}
function setExpression(e) { if (player) player.expression(e && player.expressions.includes(e) ? e : null); }
function stateExpression() { return state ? plan(null, state).expression : null; }
function talk(ms) { speakUntil = performance.now() + ms; }
function hop() { const s = $("stage"); s.classList.remove("hop"); void s.offsetWidth; s.classList.add("hop"); }

function render(s) {
  document.body.className = s.mood;
  if (performance.now() < reactUntil) return;            // a click reaction is on screen
  $("bubble").classList.remove("say");
  $("l1").textContent = s.lines[0]; $("l2").textContent = s.lines[1];
  const pct = Math.round(100 * s.ctx);
  $("ctxfill").style.width = pct + "%";
  $("ctxfill").style.background = s.ctx < 0.5 ? "#4caf50" : s.ctx < 0.8 ? "#ffa000" : "#e53935";
  $("ctxtxt").textContent = "ctx " + pct + "%";
  $("badge").style.display = s.pending > 1 ? "block" : "none";
  $("badge").textContent = s.pending;
  $("bubble").classList.toggle("hidden", quietBubble && !s.alert && s.mood !== "offline");
}

window.mascot = {
  update(s) {
    const p = plan(state, s);
    state = s;
    render(s);
    gazeMode = p.gaze;
    if (!player) return;
    if (performance.now() >= reactUntil && (p.changed || p.clip)) setExpression(p.expression);
    if (p.clip) playOnce(p.clip);
    if (p.talk) talk(p.talk);
    if (p.hop) { if (hops && !calm) hop(); lastNudge = performance.now(); }
    if (s.alert && performance.now() - lastNudge > 20000) {   // gentle reminder while unanswered
      lastNudge = performance.now(); playOnce("nod"); if (hops && !calm) hop();
    }
  },
  look(dx, dy) { gazeTarget = gazeFromOffset(dx, dy); lastLook = performance.now(); },
  ack() {
    reactUntil = 0; setExpression("smile"); playOnce("nod");
    clearTimeout(restoreTimer); restoreTimer = setTimeout(() => setExpression(stateExpression()), 1500);
  },
  settings(o) { quietBubble = !!o.quietBubble; muted = !!o.muted; hops = o.hops !== false; calm = !!o.calm; if (state) render(state); },
};

// --- a line from reactions.json when she is clicked with no alert pending
function say(line) {
  const ms = Math.max(2600, [...line.ja].length * 140);
  reactUntil = performance.now() + ms;
  $("bubble").classList.remove("hidden");
  $("bubble").classList.add("say");
  $("l1").textContent = line.ja; $("l2").textContent = line.zh || "";
  const e = line.expression === "angry" ? null : line.expression;   // angry breaks easily on this model
  setExpression(e || null);
  if (line.motion) playOnce(line.motion);
  talk(ms * 0.8);
  clearTimeout(restoreTimer);
  restoreTimer = setTimeout(() => { reactUntil = 0; setExpression(stateExpression()); if (state) render(state); }, ms);
}

function reactAt(e) {
  if (!player || !reactions.length) return;
  const r = $("canvas").getBoundingClientRect();
  const nx = (e.clientX - r.left) / r.width, ny = (e.clientY - r.top) / r.height;
  const hit = player.hitTest(e.clientX, e.clientY);
  const g = reactions.find((g) => nx >= g.box[0] && ny >= g.box[1] && nx <= g.box[2] && ny <= g.box[3]
                                  && (g.needs_hit === false || hit));
  if (g) say(g.lines[Math.floor(Math.random() * g.lines.length)]);
}

// --- click vs drag (the window is dragged natively by pywebview's drag regions)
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
    reactAt(e);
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
  ["Switch to chibi", "switch_character"], ["About the character…", "about"], null, ["Quit", "quit"],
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
  m.style.left = Math.min(e.clientX, innerWidth - m.offsetWidth - 4) + "px";
  m.style.top = Math.min(e.clientY, innerHeight - m.offsetHeight - 4) + "px";
});
addEventListener("keydown", (e) => { if (e.key === "Escape") hideMenu(); });

// fallback gaze when Python cannot read the global cursor: follow it inside the window
addEventListener("pointermove", (e) => {
  if (performance.now() - lastLook < 2000) return;
  const r = $("canvas").getBoundingClientRect();
  gazeTarget = gazeFromOffset(e.clientX - (r.left + r.width / 2), e.clientY - (r.top + r.height * 0.17));
});

// --- per-frame: gaze smoothing and lip sync
const SHAPES = [0.42, 0.22, 0.42, 0, 0.22, 0.42, 0.22, 0];
let mouth = 0, mouthTarget = 0, nextShape = 0, step = 0;
function frame(now) {
  if (player) {
    let t = gazeTarget;
    if (gazeMode === "down") t = [-0.12 + 0.06 * Math.sin(now / 1700), -0.22];
    else if (gazeMode === "rest") t = [0, -0.06];
    gaze = [gaze[0] + (t[0] - gaze[0]) * 0.08, gaze[1] + (t[1] - gaze[1]) * 0.08];
    player.lookAt(gaze[0], gaze[1]);
    if (now >= nextShape) { nextShape = now + 130; mouthTarget = now < speakUntil ? SHAPES[step++ % SHAPES.length] : 0; }
    mouth += (mouthTarget - mouth) * 0.45;
    player.lipSync(mouth < 0.01 ? 0 : mouth);
  }
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);

// --- start
(async () => {
  try {
    player = await P2LPlayer.create($("canvas"), "../live2d/p2l_runtime.wasm", "../live2d/claude.p2lrt");
    player.play(clip("idle"));
    try { reactions = (await (await fetch("../live2d/reactions.json")).json()).regions || []; } catch (e) { reactions = []; }
    setExpression("smile"); playOnce("nod"); talk(1200);          // hello
    clearTimeout(restoreTimer); restoreTimer = setTimeout(() => setExpression(stateExpression()), 1800);
  } catch (e) {
    showError("Character did not load: " + e);
  }
  document.addEventListener("visibilitychange", () => player && (document.hidden ? player.stop() : player.start()));
})();

const announce = () => api() && api().ready().then((o) => {
  window.mascot.settings(o.settings || {});
  if (o.state) window.mascot.update(o.state);
});
if (api()) announce(); else window.addEventListener("pywebviewready", announce);
