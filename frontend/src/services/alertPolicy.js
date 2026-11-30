export const POLL_INTERVAL = 15 * 60_000
export const ALERT_COOLDOWN = 60 * 60_000
export const ALERT_THRESHOLDS = { Moderate: 41, High: 61, Critical: 81 }
const MAX_WEATHER_AGE = 60 * 60_000

export function hasFreshRisk(result, now = Date.now()) {
  const weather = result?.sources?.weather
  const time = Date.parse(weather?.timestamp)
  const modelTime = Date.parse(result?.weather?.model_time)
  return !result?.browserCached && Number.isFinite(result?.risk?.score) &&
    Number.isFinite(result?.risk?.factors?.rainfall) &&
    ['retrieved', 'cached'].includes(weather?.state) &&
    [time, modelTime].every((timestamp) => now - timestamp <= MAX_WEATHER_AGE && timestamp <= now + 5 * 60_000) &&
    !Object.values(result.sources).some((source) => source.state === 'stale')
}

export function evaluateAlert(previous, score, threshold, now) {
  const band = score >= 81 ? 81 : score >= 61 ? 61 : score >= 41 ? 41 : 0
  const above = score >= threshold
  let pending = above && (previous?.pending || !previous?.above || band > previous.band)
  const send = Boolean(pending && (previous?.sentAt == null || now - previous.sentAt >= ALERT_COOLDOWN))
  if (send) pending = false
  return { send, record: { above, band, pending, sentAt: send ? now : previous?.sentAt ?? null } }
}
