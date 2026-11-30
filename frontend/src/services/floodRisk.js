const STORAGE_KEY = 'floodrescue_risk_v1'
const BASE_URL = (import.meta.env.VITE_RISK_API_URL || '').replace(/\/$/, '')

function entries() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY))
    return Array.isArray(saved) ? saved : []
  } catch {
    return []
  }
}

function cachedResult(data) {
  return { ...data, browserCached: true }
}

export function lastFloodRisk() {
  const latest = entries()[0]?.data
  return latest ? cachedResult(latest) : null
}

export async function getFloodRisk({ lat, lon, radius, refreshWeather, name, persist = true }, signal) {
  const params = new URLSearchParams({ lat, lon, radius_m: radius })
  const key = params.toString()
  if (refreshWeather) params.set('refresh_weather', 'true')

  try {
    const response = await fetch(`${BASE_URL}/api/flood/analysis?${params}`, { signal })
    if (response.status === 422) return Promise.reject(new Error('Enter valid coordinates and a radius from 0.5 to 10 km.'))
    if (!response.ok) throw new Error('Risk analysis service unavailable.')
    const data = await response.json()
    if (name) data.locationName = name
    if (!data.sources || !data.impact) throw new Error('Risk analysis response is invalid.')
    const existing = entries()
    const previous = existing.find((entry) => entry.key === key)?.data
    if (Object.values(data.sources).every((source) => source.state === 'unavailable')) {
      return previous ? cachedResult(previous) : data
    }
    try {
      if (persist) localStorage.setItem(STORAGE_KEY, JSON.stringify([{ key, data }, ...existing.filter((entry) => entry.key !== key)].slice(0, 5)))
    } catch {
      // The analysis still works when browser storage is full or unavailable.
    }
    return data
  } catch (error) {
    if (signal.aborted) throw error
    const match = entries().find((entry) => entry.key === key)
    if (match) return cachedResult(match.data)
    throw new Error(navigator.onLine === false
      ? 'You are offline and this location has no saved analysis.'
      : 'Risk analysis is unavailable and this location has no saved result.')
  }
}

export async function findPlaces(query, signal) {
  const response = await fetch(`${BASE_URL}/api/flood/places?${new URLSearchParams({ q: query })}`, { signal })
  if (!response.ok) throw new Error('Location search is unavailable. You can select a point on the map or enter coordinates.')
  return response.json()
}
