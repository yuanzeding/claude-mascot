// mascot-quota: writes the plan's rate-limit windows (5-hour, weekly, or a
// gateway's spend limit) to ~/.claude/mascot/state/quota.json, where the mascot's
// mascot_status.py picks them up. Figures come from Claude Code itself
// ($.session.usage() / session.measure); no credentials are read.
import type { Register } from 'claude-code'

type Limit = { kind: string; percentUsed: number; resetsAt?: string }
const KINDS = new Set(['five_hour', 'seven_day', 'spend_limit'])
const FILE = '/.claude/mascot/state/quota.json'

/** The JSON to save, or undefined when no window has a reading (e.g. off a subscription). */
function quotaJson(limits: Limit[]): string | undefined {
  const shown = limits
    .filter(l => KINDS.has(l.kind))
    .map(l => ({ kind: l.kind, percentUsed: l.percentUsed, resetsAt: l.resetsAt }))
  return shown.length ? JSON.stringify({ t: Date.now() / 1000, limits: shown }) : undefined
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const started = await next(e)
    try {
      const json = quotaJson((await $.session.usage()).rateLimits)
      if (json) await $.fs.write(`${await $.env.get('HOME')}${FILE}`, json)
    } catch { /* no reading yet: session.measure brings the first one */ }
    return started
  })

  on('session.measure', async ($, e, next) => {
    if (e.changed.includes('rateLimits')) {
      try {
        const json = quotaJson(e.rateLimits)
        if (json) await $.fs.write(`${await $.env.get('HOME')}${FILE}`, json)
      } catch { /* never disturb the session */ }
    }
    return next(e)
  })
}
