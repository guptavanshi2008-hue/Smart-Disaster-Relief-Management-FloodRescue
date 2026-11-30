import { useEffect, useRef, useState } from 'react'
import { findPlaces } from '../services/floodRisk'

export default function MapLocationSearch({ onChoose }) {
  const [query, setQuery] = useState('')
  const [places, setPlaces] = useState(null)
  const [cached, setCached] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const request = useRef(null)
  useEffect(() => () => request.current?.abort(), [])

  async function search(event) {
    event.preventDefault()
    request.current?.abort()
    setPlaces(null)
    setError('')
    if (query.trim().length < 2 || navigator.onLine === false) {
      setError(navigator.onLine === false
        ? 'You are offline. You can still choose a map point or enter coordinates.'
        : 'Enter at least two characters.')
      return
    }
    const controller = new AbortController()
    request.current = controller
    setLoading(true)
    try {
      const result = await findPlaces(query.trim(), controller.signal)
      if (controller.signal.aborted) return
      setCached(result.cached)
      setPlaces(result.places)
    } catch {
      if (!controller.signal.aborted) setError('Location search is unavailable. Choose a map point, enter coordinates or try again.')
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }

  return <div className="min-w-0">
    <form className="space-y-1" onSubmit={search}>
      <label htmlFor="location-search" className="block text-sm font-semibold">Find a city or address</label>
      <div className="flex flex-wrap gap-2">
        <input id="location-search" value={query} maxLength={160} placeholder="Search city, area or location..."
          onChange={(event) => { request.current?.abort(); setLoading(false); setQuery(event.target.value); setPlaces(null); setError('') }}
          className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2" />
        <button disabled={loading} className="rounded-lg border border-brand-teal px-4 py-2 font-semibold text-brand-ocean disabled:opacity-50">Search</button>
      </div>
    </form>
    {loading && <p role="status" className="mt-2 text-sm text-slate-600">Searching places…</p>}
    {error && <p role="alert" className="mt-2 text-sm text-red-700">{error}</p>}
    {places && <div className="mt-2 text-sm" aria-live="polite">
      <p className="font-semibold">{places.length ? cached ? 'Saved place results' : 'Select a matching location' : 'No matches. Try a nearby city or a broader search.'}</p>
      <ul className="max-h-48 divide-y overflow-y-auto">
        {places.map((place) => <li key={`${place.lat}:${place.lon}:${place.name}`}>
          <button type="button" className="w-full px-2 py-2 text-left hover:bg-teal-50"
            onClick={() => { onChoose(place); setPlaces(null) }}>
            {place.name}{place.kind && <span className="ml-2 text-xs capitalize text-slate-600">{place.kind}</span>}
            {places.filter((item) => item.name === place.name).length > 1 &&
              <span className="block text-xs text-slate-600">{place.lat.toFixed(5)}, {place.lon.toFixed(5)}</span>}
          </button>
        </li>)}
      </ul>
    </div>}
    <p className="mt-1 text-xs text-slate-600">Search uses Photon and OpenStreetMap data, with Open-Meteo city search as a fallback.</p>
  </div>
}
