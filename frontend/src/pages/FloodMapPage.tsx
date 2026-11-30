import { useEffect, useRef, useState } from 'react'
import { MapContainer, TileLayer } from 'react-leaflet'
import { FloodAlertBanner, FloodAlertSettings } from '../components/FloodAlerts'
import FloodMapLayers, { FloodMapLegend, mapLayers, riskColors } from '../components/FloodMapLayers'
import MapLocationSearch from '../components/MapLocationSearch'
import FloodRiskDebug from '../components/FloodRiskDebug'
import FloodRiskSummary, { HistoricalFloodHazard, measurement } from '../components/FloodRiskSummary'
import { getFloodRisk, lastFloodRisk } from '../services/floodRisk'
import { getHistory } from '../services/history'
import { dataValue, DRAINAGE_NOT_MAPPED, drainDistance, GEOGRAPHY_MISSING, GEOGRAPHY_OUTAGE, geographyValue, riverDistance, sourceLabel } from '../services/riskDataLabels'

type Place = { lat: number; lon: number; name: string }
const defaultLocation = { lat: 22.5726, lon: 88.3639, name: 'Kolkata, India' }
const roundPoint = ({ lat, lon, name }: Place) => ({
  lat: Number(lat.toFixed(5)),
  lon: Number((((lon + 180) % 360 + 360) % 360 - 180).toFixed(5)),
  name,
})
const inputClass = 'mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2'
const secondary = 'rounded-lg border border-brand-teal px-3 py-2 text-sm font-semibold text-brand-ocean disabled:opacity-50'
const primary = 'rounded-lg bg-brand-ocean px-4 py-2 text-sm font-semibold text-white disabled:opacity-50'

function MapInformation({ selected, radius, result, loading, onRetry }) {
  const weather = result?.sources?.weather
  const geography = result?.sources?.geography
  const notMapped = result?.drainage.status === 'not_mapped'
  const rows = [
    ['Latitude', selected.lat.toFixed(5)],
    ['Longitude', selected.lon.toFixed(5)],
    ['Current screening score', measurement(result?.risk.score, '/100')],
    ['Current screening category', result?.risk.score == null ? 'Data unavailable' : result.risk.level],
    ['Rain next 24 hours', dataValue(result?.weather?.next_24h_mm, ' mm', weather, 'Forecast hours incomplete')],
    ['Mapped waterways within radius', geographyValue(result?.rivers.count, '', geography)],
    ['Mapped rivers within radius', geographyValue(result?.rivers.river_count, '', geography, 'Run analysis to update')],
    ['Nearest mapped river', riverDistance(result)],
    ['Waterway used for score', result?.risk.trace?.nearest_scored_waterway
      ? `${result.risk.trace.nearest_scored_waterway.name || result.risk.trace.nearest_scored_waterway.kind} · ${result.risk.river_distance_m} m`
      : measurement(result?.risk.river_distance_m, ' m')],
    ['Mapped drainage infrastructure', notMapped ? DRAINAGE_NOT_MAPPED : geographyValue(result?.drainage.feature_count ?? (result?.drainage.count == null ? null :
      result.drainage.count + (result.drainage.points?.length || 0)), ' mapped features', geography)],
    ['Nearest mapped drain', drainDistance(result)],
    ['Elevation', dataValue(result?.risk.elevation_m, ' m', result?.sources.elevation)],
    ['Analysis radius', `${radius / 1000} km`],
    ['Estimated moderate-or-higher area', measurement(result?.impact.total_km2, ' km²')],
    ['Analysis last updated', result?.generated_at ? new Date(result.generated_at).toLocaleString() : 'Data unavailable'],
    ['Data availability', result ? `${Math.round(result.risk.coverage * 100)}% of risk factors by weight` : 'Awaiting analysis'],
    ['Prediction confidence', result?.confidence || 'Awaiting analysis'],
  ]
  return <aside className="min-w-0 rounded-xl border border-slate-200 bg-white/70 p-4" aria-labelledby="location-panel">
    <h2 id="location-panel" className="text-sm font-bold text-brand-ocean">Selected location</h2>
    <p className="mb-3 break-words text-xl font-bold">{selected.name}</p>
    {loading && <p role="status" className="mb-3 text-sm text-slate-600">Checking flood risk…</p>}
    {result?.browserCached && <p className="mb-3 text-sm text-amber-900">Saved analysis from this browser.</p>}
    {geography && (geography.live_failed || ['unavailable', 'snapshot', 'stale'].includes(geography.state)) &&
      <div className="mb-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-950" role="status">
        <p>{GEOGRAPHY_OUTAGE}</p>
        {geography.state === 'unavailable' && <>
          <p className="mt-1 font-semibold">{GEOGRAPHY_MISSING}</p>
          <button className="mt-2 rounded-lg border border-amber-600 px-3 py-1.5 font-semibold disabled:opacity-50"
            type="button" disabled={loading} onClick={onRetry}>Retry geographic data</button>
        </>}
      </div>}
    {geography?.status && <p className="mb-3 text-xs text-slate-600">
      Geographic lookup status: {geography.status.replaceAll('_', ' ')}
      {geography.provider_host && ` · ${geography.provider_host}`}
    </p>}
    {geography?.timestamp && <p className="mb-3 text-xs text-slate-600">
      {geography.state === 'snapshot' ? 'Map extract dated' : 'Geography retrieved'} {new Date(geography.timestamp).toLocaleString()}
    </p>}
    <dl className="divide-y divide-slate-100 text-sm">
      {rows.map(([label, value]) => <div key={label} className="flex items-start justify-between gap-3 py-2">
        <dt className="text-slate-600">{label}</dt>
        <dd className="text-right font-semibold" style={label === 'Current screening category' && result?.risk.score != null ? { color: riskColors[value] } : undefined}>{value}</dd>
      </div>)}
    </dl>
    {result?.risk.trace && <p className="mt-3 text-xs text-slate-600">
      This estimate uses modelled rainfall and mapped or terrain proxies. River stage and drainage capacity are unmeasured.
    </p>}
    {result?.risk.missing_factors?.length > 0 && <p className="mt-2 text-xs text-amber-900">
      Missing risk inputs: {result.risk.missing_factors.join(', ')}.
    </p>}
    {result && <ul className="mt-3 space-y-1 border-t border-slate-200 pt-3 text-xs text-slate-700">
      {Object.entries(result.sources).map(([name, source]: [string, any]) => <li key={name}><span className="capitalize">{name}</span> · {sourceLabel(source, result.browserCached)}</li>)}
    </ul>}
  </aside>
}

export default function FloodMapPage() {
  const [result, setResult] = useState(lastFloodRisk)
  const [selected, setSelected] = useState<Place>(() => result?.location ? {
    lat: result.location[0], lon: result.location[1], name: result.locationName && !['My current location', 'Last analyzed device location'].includes(result.locationName)
      ? result.locationName : 'Saved analysis location',
  } : defaultLocation)
  const [radius, setRadius] = useState(result?.radius_m || 3000)
  const [lat, setLat] = useState(String(selected.lat))
  const [lon, setLon] = useState(String(selected.lon))
  const [radiusKm, setRadiusKm] = useState(String(radius / 1000))
  const [layers, setLayers] = useState({ cells: true, rivers: true, drainage: true, facilities: true })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [detection] = useState(() => getHistory()[0])
  const request = useRef<AbortController | null>(null)
  const pendingAnalysis = useRef<string | null>(null)

  useEffect(() => () => request.current?.abort(), [])

  function select(place: Place) {
    setSelected(place)
    setLat(String(place.lat))
    setLon(String(place.lon))
  }

  async function runAnalysis(place: Place, refreshWeather = false) {
    const distance = Math.round(Number(radiusKm) * 1000)
    if (!Number.isFinite(place.lat) || !Number.isFinite(place.lon) || Math.abs(place.lat) > 85 ||
        Math.abs(place.lon) > 180 || !Number.isFinite(distance) || distance < 500 || distance > 10_000) {
      setError('Enter latitude from −85 to 85, longitude from −180 to 180, and a radius from 0.5 to 10 km.')
      return
    }
    const point = roundPoint(place)
    const key = JSON.stringify([point.lat, point.lon, distance, refreshWeather])
    if (pendingAnalysis.current === key) return
    pendingAnalysis.current = key
    select(point)
    setRadius(distance)
    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    setLoading(true)
    setError('')
    try {
      const next = await getFloodRisk({ ...point, radius: distance, refreshWeather }, controller.signal)
      if (!controller.signal.aborted) setResult(next)
    } catch (err) {
      if (!controller.signal.aborted) setError(err.message)
    } finally {
      if (!controller.signal.aborted) { pendingAnalysis.current = null; setLoading(false) }
    }
  }

  function pickMapPoint(latitude, longitude) {
    request.current?.abort()
    pendingAnalysis.current = null
    setLoading(false)
    setError('')
    select(roundPoint({ lat: latitude, lon: longitude, name: 'Selected map point' }))
  }

  const matching = result?.location[0] === selected.lat && result.location[1] === selected.lon &&
    result.radius_m === radius ? result : null

  return <div className="page-container space-y-5 py-10">
    <header>
      <h1 className="text-3xl font-bold text-brand-ocean">Flood Map</h1>
      <p className="mt-2 text-slate-600">Choose a location to see estimated flood susceptibility and the data behind it.</p>
    </header>
    <FloodAlertBanner />
    <section className="glass-card space-y-5 p-4 sm:p-5">
      <div className="max-w-2xl space-y-2">
        <MapLocationSearch onChoose={runAnalysis} />
        <p className="text-sm text-slate-600">You can also click the map and then select Analyze location.</p>
      </div>
      <form className="flex flex-wrap items-end gap-3" onSubmit={(event) => {
        event.preventDefault()
        runAnalysis({ lat: Number(lat), lon: Number(lon), name: Number(lat) === selected.lat && Number(lon) === selected.lon ? selected.name : 'Manually entered location' })
      }}>
        <label className="w-28 text-sm font-medium">Latitude<input className={inputClass} type="number" required min="-85" max="85" step="any" value={lat} onChange={(event) => setLat(event.target.value)} /></label>
        <label className="w-28 text-sm font-medium">Longitude<input className={inputClass} type="number" required min="-180" max="180" step="any" value={lon} onChange={(event) => setLon(event.target.value)} /></label>
        <label className="w-32 text-sm font-medium">Radius (km)<input className={inputClass} type="number" required min="0.5" max="10" step="any" value={radiusKm} onChange={(event) => setRadiusKm(event.target.value)} /></label>
        <button className={primary} disabled={loading}>Analyze location</button>
        <button type="button" className={secondary} disabled={loading} onClick={() => runAnalysis(selected, true)}>Refresh weather</button>
      </form>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(280px,1fr)]">
        <div className="min-w-0 space-y-3">
          <fieldset className="flex flex-wrap gap-x-4 gap-y-2 text-sm">
            <legend className="mb-2 font-semibold text-brand-ocean">Map layers</legend>
            {Object.entries(mapLayers).map(([key, label]) => <label key={key} className="flex items-center gap-2">
              <input type="checkbox" checked={layers[key]} onChange={(event) => setLayers({ ...layers, [key]: event.target.checked })} />{label}
            </label>)}
          </fieldset>
          <MapContainer center={[selected.lat, selected.lon]} zoom={11} className="isolate z-0 h-[380px] rounded-xl sm:h-[500px]" aria-label="Flood risk map">
            <TileLayer attribution='&copy; OpenStreetMap contributors' url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
            <FloodMapLayers selected={selected} result={matching} radius={radius} layers={layers} onSelect={pickMapPoint} />
          </MapContainer>
        </div>
        <MapInformation selected={selected} radius={radius} result={matching} loading={loading} onRetry={() => runAnalysis(selected)} />
      </div>
      <FloodMapLegend />
    </section>
    {matching && <HistoricalFloodHazard hazard={matching.historical_hazard} />}
    {import.meta.env.DEV && matching && <FloodRiskDebug result={matching} />}
    <FloodAlertSettings selected={{ ...selected, radius }} />
    <details className="glass-card p-4">
      <summary className="cursor-pointer font-bold text-brand-ocean">Detailed risk analysis and data sources</summary>
      <div className="mt-3"><FloodRiskSummary result={matching} detection={detection} onMap loading={loading} onRetry={() => runAnalysis(selected, true)} /></div>
    </details>
  </div>
}
