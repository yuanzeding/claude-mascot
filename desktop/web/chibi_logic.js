// Pure logic for the chibi (Q版) mascot: which sticker to show and how she moves.
// Sticker art: chibi/chibi_<name>.png, Claude大小姐的日记本 (CC BY-NC-SA 4.0).
import { stateKey } from "./pet_logic.js";
export { stateKey };

export const POOLS = {
  idle: ["tea", "reading_book", "diary", "happy", "head_tilt_cute", "music_headphones"],
  night: ["good_night", "sleepy"],
  working: ["typing", "writing_quill_fast", "thinking_cloud", "magnifier", "coffee_jitter"],
  ctx_high: ["sweat", "melt", "tired_flop"],
  finished: ["cheer", "victory_flag", "peace_jump", "thumbsup", "proud_medal", "ojou_laugh", "sparkle_ojou"],
  needs_input: ["wave_hi", "pointing_viewer", "megaphone", "waiting_clock", "question", "peek"],
  job_done: ["sparkle_thanks", "clap", "gift", "ok_hand"],
  job_failed: ["panic", "shock_collapse", "cry", "facepalm"],
  offline: ["desk_sleep", "sleepy", "blank_screen"],
  ack: ["nod", "ok_hand"],
  poke: ["happy", "head_tilt_cute", "ojou_laugh", "sparkle_ojou"],
  morning: ["good_morning"],
  hello: ["wave_hi"],
};
// calm states change sticker every ROTATE_MS; alerts keep theirs until answered
export const CALM = new Set(["idle", "night", "working", "ctx_high", "offline"]);
export const ROTATE_MS = 45000;

export function greetingKey(hour) {
  return hour >= 5 && hour < 11 ? "morning" : (hour >= 22 || hour < 5 ? "night" : "hello");
}

// Pick a sticker for key, avoiding the current one when there is a choice.
export function choose(key, current, rand = Math.random) {
  const pool = POOLS[key] || POOLS.idle;
  const options = pool.length > 1 ? pool.filter((n) => n !== current) : pool;
  return options[Math.floor(rand() * options.length) % options.length];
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

export function motionKind(key) {
  if (key === "working") return "working";
  if (key === "offline" || key === "night") return "sleepy";
  if (["finished", "needs_input", "job_done", "job_failed"].includes(key)) return "alert";
  return "calm";
}

// Lean toward the cursor: degrees from a horizontal offset in px.
export function leanFromOffset(dx) {
  return Math.max(-4, Math.min(4, dx / 150));
}
