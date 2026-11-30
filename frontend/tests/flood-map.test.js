import assert from 'node:assert/strict'
import test from 'node:test'
import { ALERT_COOLDOWN, evaluateAlert, hasFreshRisk } from '../src/services/alertPolicy.js'
import { preferenceKey, readPreference, savePreference } from '../src/services/localPreferences.js'

test('alerts only on a threshold crossing or escalation, with persisted cooldown', () => {
  const initial = evaluateAlert(null, 55, 61, 0)
  assert.equal(initial.send, false)
  const warning = evaluateAlert(initial.record, 63, 61, 1)
  assert.equal(warning.send, true)
  const duplicate = evaluateAlert(warning.record, 64, 61, ALERT_COOLDOWN + 2)
  assert.equal(duplicate.send, false)
  const early = evaluateAlert(warning.record, 85, 61, 2)
  assert.equal(early.send, false)
  assert.equal(early.record.pending, true)
  const critical = evaluateAlert(early.record, 85, 61, ALERT_COOLDOWN + 1)
  assert.equal(critical.send, true)
  const cleared = evaluateAlert(critical.record, 40, 61, ALERT_COOLDOWN + 2)
  assert.equal(cleared.record.pending, false)
  assert.equal(evaluateAlert(cleared.record, 63, 61, ALERT_COOLDOWN * 2 + 2).send, true)
})

test('saved, stale, old-model and unavailable weather never trigger alerts', () => {
  const now = Date.parse('2026-11-30T12:00:00Z')
  const when = new Date(now).toISOString()
  const data = {
    sources: { weather: { state: 'cached', timestamp: when }, geography: { state: 'snapshot' } },
    weather: { model_time: when },
    risk: { score: 83, factors: { rainfall: 95 } },
  }
  assert.equal(hasFreshRisk(data, now), true)
  assert.equal(hasFreshRisk({ ...data, browserCached: true }, now), false)
  assert.equal(hasFreshRisk(data, now + 61 * 60_000), false)
  assert.equal(hasFreshRisk({ ...data, weather: {} }, now), false)
  for (const state of ['stale', 'unavailable']) {
    assert.equal(hasFreshRisk({ ...data, sources: { weather: { state, timestamp: when } } }, now), false)
  }
  assert.equal(hasFreshRisk({ ...data, sources: { ...data.sources, geography: { state: 'stale' } } }, now), false)
})


test('account-local checklist storage and reset survive reloads without throwing', () => {
  const records = new Map()
  globalThis.localStorage = { getItem: (key) => records.get(key), setItem: (key, value) => records.set(key, value) }
  const key = preferenceKey('preparedness', 'Example@example.test')
  assert.equal(savePreference(key, ['water']), true)
  assert.deepEqual(readPreference(preferenceKey('preparedness', 'example@example.test'), []), ['water'])
  assert.deepEqual(readPreference(preferenceKey('preparedness', 'other@example.test'), []), [])
  savePreference(key, [])
  assert.deepEqual(readPreference(key, ['fallback']), [])
  records.set(key, '{invalid')
  assert.deepEqual(readPreference(key, []), [])
  globalThis.localStorage.setItem = () => { throw new Error('Full') }
  assert.equal(savePreference(key, ['water']), false)
})

test('labels distinguish timeouts, missing features and measured distances', async () => {
  const { dataValue, riverDistance, sourceLabel } = await import('../src/services/riskDataLabels.js')
  const unavailable = { state: 'unavailable', code: 'rate_limited', reason: 'Provider rate limit reached (HTTP 429).' }
  assert.match(sourceLabel(unavailable), /429/)
  assert.equal(dataValue(0, ' mm', { state: 'retrieved' }), '0 mm')
  const result = {
    radius_m: 3000,
    sources: { geography: { state: 'snapshot' } },
    rivers: { nearest_river_m: null, search_radius_m: 15000 },
  }
  assert.equal(riverDistance(result), 'No mapped river within 15 km')
  Object.assign(result.rivers, { nearest_river_m: 4200, nearest_river_name: 'Named River', outside_radius: true })
  assert.equal(riverDistance(result), 'Named River · 4200 m · outside the 3 km analysis radius')
})
