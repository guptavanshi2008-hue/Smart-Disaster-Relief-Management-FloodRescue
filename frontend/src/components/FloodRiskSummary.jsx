import { Link } from 'react-router-dom'
import { dataValue, DRAINAGE_NOT_MAPPED, drainDistance, geographyValue, riverDistance, sourceLabel } from '../services/riskDataLabels'

export const measurement = (value, unit = '') => value == null ? 'Data unavailable' : `${value}${unit}`
const date = (value) => value ? new Date(value).toLocaleString() : 'Data unavailable'

const weatherFields = [
  ['Current total precipitation', 'current_precipitation_mm'],
  ['Current rain', 'current_rain_mm'],
  ['Past 24 hours', 'past_24h_mm'],
  ['Past 3 days', 'past_72h_mm'],
  ['Next 24 hours', 'next_24h_mm'],
  ['Next 48 hours', 'next_48h_mm'],
  ['Next 72 hours', 'next_72h_mm'],
  ['Peak available hourly rain', 'peak_hour_mm'],
]

function Details({ rows }) {
  return <dl className="space-y-2 text-sm">
    {rows.map(([label, value]) => <div className="flex justify-between gap-4" key={label}>
      <dt className="text-slate-600">{label}</dt>
      <dd className="text-right font-medium text-slate-900">{value}</dd>
    </div>)}
  </dl>
}

export function HistoricalFloodHazard({ hazard }) {
  if (!hazard) return null
  return <section className="space-y-2 rounded-xl border border-slate-200 bg-white/70 p-4 text-sm">
    <h3 className="font-bold text-brand-ocean">Historical flood susceptibility</h3>
    <p>Modelled river inundation in the 100-year scenario. This is a long-term hazard baseline, separate from the current screening score.</p>
    {hazard.status === 'sampled' ? <>
      <p><strong>Selected point</strong> · {hazard.point_depth_class || 'No usable raster value at this point'}</p>
      <p><strong>Nearby grid samples</strong> · {hazard.inundated_samples} inundated of {hazard.valid_samples} usable ({hazard.total_samples} sampled). Masked cells are unknown.</p>
    </> : <p>{hazard.status === 'outside_coverage' ? 'Outside the available JRC extract coverage.' : 'The raster returned NoData here.'}</p>}
    <p className="text-xs text-slate-600">Contains modified Copernicus Emergency Management Service information (2026). <a className="underline" href="https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/CEMS-GLOFAS/flood_hazard/" target="_blank" rel="noreferrer">JRC source data</a></p>
  </section>
}

export default function FloodRiskSummary({ result, detection, onMap = false, onRetry, loading = false }) {
  const weather = result?.weather
  const factors = result?.risk.factors
  const hasData = result && Object.values(result.sources).some((source) => source.state !== 'unavailable')
  const interpretation = detection
    ? detection.prediction?.toLowerCase() === 'flood' ? 'Flood detected in latest image' : 'Latest image classified as non-flood'
    : 'No image analysis recorded'

  return <section className="glass-card space-y-5 p-5">
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div>
        <h2 className="text-xl font-bold text-brand-ocean">Flood Risk &amp; Impact Analysis</h2>
        <p className="mt-1 text-sm text-slate-600">{interpretation}{detection?.timestamp && ` · ${date(detection.timestamp)}`}</p>
        <p className="text-sm text-slate-600">Flood extent confirmation unavailable</p>
      </div>
      {!onMap && <Link className="font-semibold text-brand-ocean underline" to="/flood-map">Open flood map</Link>}
    </div>
    {!onMap && <HistoricalFloodHazard hazard={result?.historical_hazard} />}
    {!result ? <p className="text-sm text-slate-600">{onMap ? 'Run an analysis for the selected location to see data sources and limitations.' : 'Select a location on the flood map to estimate risk.'}</p> : !hasData ?
      <div role="status" className="rounded-lg bg-amber-50 p-4 text-sm text-amber-900">
        <p className="font-semibold">No data was retrieved for {result.location.join(', ')}.</p>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          {Object.entries(result.sources).map(([name, source]) =>
            <li key={name}><span className="capitalize">{name}</span> · {source.reason || 'Provider unavailable'}</li>)}
        </ul>
        {onRetry && <button type="button" disabled={loading} onClick={onRetry}
          className="mt-3 rounded-lg border border-amber-600 px-3 py-2 font-semibold disabled:opacity-50">Retry data sources</button>}
      </div> : <>
      {result.browserCached && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
        Saved browser result · Data is not live · {date(result.generated_at)}
      </p>}
      {result.sources.geography.state === 'snapshot' && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
        Waterways and drainage from a local OpenStreetMap extract · {date(result.sources.geography.timestamp)}
      </p>}
      <div className="grid gap-4 rounded-xl bg-teal-50 p-4 sm:grid-cols-3">
        <div>
          <div className="text-sm text-slate-700">Current flood screening score</div>
          <strong className="text-2xl text-brand-ocean">{measurement(result.risk.score, '/100')}</strong>
          <div>{result.risk.level}</div>
        </div>
        <div>
          <div className="text-sm text-slate-700">Prediction confidence</div>
          <strong className="text-xl text-brand-ocean">{result.confidence}{result.browserCached ? ' at analysis time' : ''}</strong>
          <div className="text-sm">{Math.round(result.risk.coverage * 100)}% of configured factor weight available</div>
        </div>
        <div>
          <div className="text-sm text-slate-700">Analysis location</div>
          <strong className="text-brand-ocean">{result.location.map((n) => n.toFixed(5)).join(', ')}</strong>
          <div className="text-sm">{result.radius_m / 1000} km radius</div>
          {result.drainage.status === 'not_mapped' && <p className="text-sm text-amber-900">{DRAINAGE_NOT_MAPPED}</p>}
        </div>
      </div>
      <div className="grid gap-6 md:grid-cols-2">
        <div>
          <h3 className="mb-2 font-semibold text-brand-ocean">Rainfall · Open-Meteo</h3>
          <Details rows={[
            ...weatherFields.map(([label, key]) => [
              key === 'current_rain_mm' && weather?.current_interval_minutes
                ? `Current rain (${weather.current_interval_minutes} min)` : label,
              dataValue(weather?.[key], ' mm', result.sources.weather, 'Measurement or time window not provided'),
            ]),
            ['Current conditions', [95, 96, 99].includes(weather?.weather_code) ? 'Thunderstorm' : measurement(weather?.weather_code == null ? null : 'WMO ' + weather.weather_code)],
            ['Rainfall score', factors.rainfall == null ? 'Rainfall inputs missing' : `${factors.rainfall}/100 · ${['Very Low', 'Low', 'Moderate', 'High', 'Critical'][Math.max(0, Math.ceil(factors.rainfall / 20) - 1)]}`],
            ['Weather model time', date(weather?.model_time)],
          ]} />
        </div>
        <div className="space-y-4">
          <div>
            <h3 className="mb-2 font-semibold text-brand-ocean">Waterways · OpenStreetMap</h3>
            <Details rows={[
              ['Mapped river, stream and canal ways', geographyValue(result.rivers.count, '', result.sources.geography)],
              ['Nearest mapped river', riverDistance(result)],
              ['Nearest mapped waterway', dataValue(result.rivers.nearest_m, ' m', result.sources.geography, 'No mapped waterway found')],
              ['River proximity score', measurement(factors.river, '/100')],
              result.sources.geography.state === 'snapshot'
                ? ['OpenStreetMap extract date', date(result.sources.geography.timestamp)]
                : ['OSM data time', date(result.rivers.osm_timestamp)],
            ]} />
          </div>
          <div>
            <h3 className="mb-2 font-semibold text-brand-ocean">Drainage and terrain · OpenStreetMap / Copernicus DEM</h3>
            <Details rows={[
              ['Mapped drainage lines', dataValue(result.drainage.count, '', result.sources.geography)],
              ['Mapped stormwater points', dataValue(result.drainage.point_data_supported ? result.drainage.points?.length : null, '', result.sources.geography,
                'This extract does not include stormwater points')],
              ['Nearest mapped drain', drainDistance(result)],
              ['Mapped drainage density', dataValue(result.drainage.mapped_km_per_km2, ' km/km²', result.sources.geography, 'No drainage lines to measure')],
              ['Selected elevation', dataValue(result.risk.elevation_m, ' m', result.sources.elevation)],
              ['Terrain-based drainage score', measurement(factors.drainage, '/100')],
            ]} />
          </div>
        </div>
      </div>
      <div className="border-t border-slate-200 pt-4">
        <h3 className="mb-2 font-semibold text-brand-ocean">Preliminary flood susceptibility</h3>
        <Details rows={[
          ['High and critical area', measurement(result.impact.high_km2, ' km²')],
          ['Moderate area', measurement(result.impact.moderate_km2, ' km²')],
          ['Combined potentially affected area', measurement(result.impact.total_km2, ' km²')],
          ['Assessed grid area', measurement(result.impact.assessed_km2, ' km²')],
          ['Grid cell side length', measurement(result.impact.cell_size_m, ' m')],
        ]} />
        <h4 className="mb-1 mt-4 text-sm font-semibold">Mapped settlements in moderate or higher cells</h4>
        {result.impact.places.length
          ? <ul className="flex flex-wrap gap-2 text-sm">
            {result.impact.places.slice(0, 12).map((place) => <li key={place.id} className="rounded-lg bg-slate-100 px-2 py-1">
              {place.name} · {place.level}
            </li>)}
          </ul>
          : <p className="text-sm text-slate-600">{result.rivers.count == null || !result.impact.cells.length
            ? 'Unavailable' : 'None found in assessed cells'}</p>}
      </div>
      <details className="border-t border-slate-200 pt-4 text-sm" open>
        <summary className="cursor-pointer font-semibold text-brand-ocean">Data availability and scoring</summary>
        <ul className="mt-2 space-y-1">
          {Object.entries(result.sources).map(([name, source]) =>
            <li key={name} className="capitalize">{name} · {sourceLabel(source, result.browserCached)}{source.timestamp && ` · ${date(source.timestamp)}`}</li>)}
        </ul>
        <p className="mt-3">Available factors: {Object.entries(result.risk.factors).filter(([, value]) => value != null)
          .map(([key]) => key === 'drainage' ? 'terrain-based drainage susceptibility' : key).join(', ') || 'None'}.</p>
        <p>Missing factors: {(result.risk.missing_factors ||
          Object.keys(result.risk.factors).filter((key) => result.risk.factors[key] == null)).join(', ') || 'None'}.</p>
        <p className="mt-3">Configured weights: {Object.entries(result.weights).map(([name, weight]) => `${name} ${Math.round(weight * 100)}%`).join(', ')}.</p>
        <p className="mt-1">Applied weights: {Object.entries(result.risk.effective_weights || {}).map(([name, weight]) => `${name} ${Math.round(weight * 100)}%`).join(', ') || 'Unavailable'}. Available factors are normalized to 100%.</p>
        <ul className="mt-3 list-disc space-y-1 pl-5 text-slate-600">
          {result.warnings.map((warning) => <li key={warning}>{warning}</li>)}
        </ul>
      </details>
    </>}
  </section>
}
