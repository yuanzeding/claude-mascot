// Pure logic for the sticker characters (no DOM, testable in node): which pool a
// state shows, which sticker of it, and how her body moves.

export const ACTIVITIES = new Set(["working", "thinking", "reading", "writing", "running", "web",
  "delegating", "compacting", "error", "asking"]);
export const ALERTS = new Set(["finished", "needs_input", "job_done", "job_failed", "handoff"]);
// Pictures change within a state too: a long activity every ~18 s, a calm state every
// ~40 s; an alert keeps its picture until answered. A picture shown in the last
// RECENT changes is not picked again while the pool has others.
export const CALM = new Set(["idle", "night", "strained", "offline", "jobs"]);   // jobs: Claude rests, a watched job runs
export const RECENT = 4;
export function rotateMs(key) {
  if (ACTIVITIES.has(key)) return 18000;
  if (CALM.has(key)) return 40000;
  return Infinity;
}
export const MIN_SHOW_MS = 2500;   // a working sticker stays at least this long (tools change fast)

// The pool key for a state from Python: {mood, alert, activity, strained, night, jobs}.
export function spriteKey(s, pools) {
  if (!s) return "offline";
  if (s.alert) return pools[s.alert.kind] ? s.alert.kind : "finished";
  if (s.mood === "offline") return "offline";
  // while Claude works, show what it does; the tired look only replaces the idle ones
  if (s.mood === "working") return s.activity && pools[s.activity] ? s.activity : "working";
  if (s.jobs && (pools.jobs || pools.running)) return "jobs";
  if (s.strained && pools.strained) return "strained";
  if (s.night && pools.night) return "night";
  return "idle";
}

// The pool for a key on a date (festival outfits and seasonal pictures join the idle pool).
export function poolFor(set, key, date = new Date()) {
  let pool = set.pools[key] || (key === "jobs" && set.pools.running) || set.pools.idle;
  if (key === "idle" && set.seasonal) pool = [...pool, ...set.seasonal(date)];
  if (key === "idle" && set.festival) {
    const f = set.festival(date);
    if (f) return [f, f, ...pool];
  }
  return pool;
}

// Pick a sticker of a pool, avoiding the recently shown ones (`recent`: newest last;
// a string is taken as just the current one) while the pool has others.
export function choose(pool, recent = [], rand = Math.random) {
  const seen = typeof recent === "string" ? [recent] : recent;
  const uniq = [...new Set(pool)];
  let options = pool.filter((n) => !seen.slice(-Math.min(RECENT, uniq.length - 1)).includes(n));
  if (!options.length) options = pool.filter((n) => n !== seen[seen.length - 1]);
  if (!options.length) options = pool;
  return options[Math.floor(rand() * options.length) % options.length];
}

// May the sticker switch from key `from` (shown since `shownMs` ago) to key `to` now?
export function maySwitch(from, to, shownMs) {
  if (from === to) return false;
  if (ACTIVITIES.has(from) && ACTIVITIES.has(to)) return shownMs >= MIN_SHOW_MS;
  return true;
}

export function motionKind(key) {
  if (ACTIVITIES.has(key)) return "working";
  if (key === "offline" || key === "night") return "sleepy";
  if (ALERTS.has(key)) return "alert";
  return "calm";
}

// Body motion for a moment: offsets in px and degrees, scales; origin = feet.
//   kind: "calm" | "working" | "sleepy" | "alert";  t, alertAge in seconds;  lean in degrees
//   still: the "calm motion" setting, soft breathing only
export function motion(kind, t, alertAge, lean, still = false) {
  const TAU = 2 * Math.PI;
  const b = Math.sin(TAU * t / 3.2);                     // breathing
  if (still) return { y: 0, rot: 0, sx: 1 - 0.004 * b, sy: 1 + 0.008 * b };
  let y = 0, rot = 1.2 * Math.sin(TAU * t / 5.5) + lean, sx = 1 - 0.006 * b, sy = 1 + 0.012 * b;
  if (kind === "working") {
    y = -3 * Math.abs(Math.sin(TAU * t / 0.8));
    rot += 0.8 * Math.sin(TAU * t / 1.6);
  } else if (kind === "sleepy") {
    rot = 2.0 * Math.sin(TAU * t / 7) + lean * 0.3;       // slow, drowsy sway
    sy = 0.985 + 0.01 * b;
  } else if (kind === "alert") {
    const fast = alertAge < 20;
    const period = fast ? 0.8 : 4.0;
    const ph = fast ? (alertAge % period) / period : (alertAge % period) / 0.8;  // slow: one hop every 4 s
    const H = fast ? 22 : 12;
    if (ph < 0.7) {                                       // in the air: stretched
      const q = ph / 0.7;
      y = -H * 4 * q * (1 - q); sy *= 1.04; sx *= 0.97;
    } else if (ph < 1) {                                  // landing: squash
      const s = Math.sin(Math.PI * (ph - 0.7) / 0.3);
      sy *= 1 - 0.08 * s; sx *= 1 + 0.05 * s;
    }
  }
  return { y, rot, sx, sy };
}

// Lean toward the cursor: degrees from a horizontal offset in px.
export function leanFromOffset(dx) {
  return Math.max(-4, Math.min(4, dx / 150));
}
