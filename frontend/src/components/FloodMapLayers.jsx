import { useEffect } from 'react'
import { latLng } from 'leaflet'
import { Circle, CircleMarker, Polygon, Polyline, Popup, useMap, useMapEvents } from 'react-leaflet'
import { measurement } from './FloodRiskSummary'

export const riskColors = {
  'Very Low': '#15803d',
  Low: '#65a30d',
  Moderate: '#b77900',
  High: '#c2410c',
  Critical: '#b91c1c',
}
const marks = {
  boundary: '#475569',
  selected: '#0f172a',
  rivers: '#0369a1',
  drainage: '#0f766e',
  facilities: '#6d28d9',
}

export const mapLayers = {
  cells: 'Estimated Flood Risk Areas',
  rivers: 'Rivers and waterways',
  drainage: 'Drains and ditches',
  facilities: 'Hospitals and shelters',
}

export function FloodMapLegend() {
  return <details open className="rounded-xl border border-slate-200 bg-white/60 p-4 text-sm">
    <summary className="cursor-pointer font-bold text-brand-ocean">Map legend</summary>
    <dl className="mt-3 grid gap-x-5 gap-y-3 sm:grid-cols-2">
      {[
        ['selected', 'Selected location', 'Center of the flood risk analysis.'],
        ['boundary', 'Flood Risk Analysis Radius', 'Dashed outline of the area checked. Flood estimates are shown by the colored cells.'],
        ['rivers', mapLayers.rivers, 'Mapped channels. A dashed blue line can show the nearest river beyond the analysis radius.'],
        ['drainage', mapLayers.drainage, 'Mapped drainage channels. Capacity and blockages are unknown.'],
        ['facilities', mapLayers.facilities, 'Mapped locations. Availability and access may change.'],
      ].map(([key, title, description]) => <div key={key}>
        <dt className="flex items-center gap-2 font-semibold text-slate-900">
          <span aria-hidden="true" className={['boundary', 'rivers', 'drainage'].includes(key)
            ? `w-5 border-t-[3px] ${key === 'boundary' ? 'border-dashed' : ''}`
            : 'h-3 w-3 rounded-full border-2'} style={{
            borderColor: marks[key], backgroundColor: key === 'facilities' ? marks[key] : undefined,
          }} />{title}
        </dt>
        <dd className="text-slate-600">{description}</dd>
      </div>)}
    </dl>
    <h3 className="mb-2 mt-4 font-semibold">Estimated flood susceptibility</h3>
    <ul className="flex flex-wrap gap-x-4 gap-y-2" aria-label="Flood risk colors">
      {Object.entries(riskColors).map(([level, color], index) => <li key={level} className="flex items-center gap-2">
        <span className="h-3 w-3 rounded-sm" style={{ background: color }} />
        {level} {index === 0 ? '0–20' : `${index * 20 + 1}–${(index + 1) * 20}`}
      </li>)}
    </ul>
  </details>
}

function MapSelection({ selected, radius, onSelect }) {
  const map = useMap()
  const { lat, lon } = selected
  useMapEvents({
    click({ latlng }) {
      const point = latlng.wrap()
      if (Math.abs(point.lat) <= 85) onSelect(point.lat, point.lng)
    },
  })
  useEffect(() => {
    const center = latLng(lat, lon)
    map.fitBounds(center.toBounds(radius * 2), { padding: [20, 20], maxZoom: 16, animate: false })
  }, [map, lat, lon, radius])
  return null
}

export default function FloodMapLayers({ selected, radius, result, layers, onSelect }) {
  const center = [selected.lat, selected.lon]
  return <>
    <MapSelection selected={selected} radius={radius} onSelect={onSelect} />
    {layers.cells && result?.impact.cells.map((cell) =>
      <Polygon bubblingMouseEvents={false} key={cell.center.join(',')} positions={cell.polygon}
        pathOptions={{ color: riskColors[cell.level], weight: 1, fillOpacity: 0.36 }}>
        <Popup>
          <strong>{cell.level} susceptibility · {cell.score}/100</strong><br />
          Cell center {cell.center.map((value) => value.toFixed(5)).join(', ')}<br />
          Rainfall score {measurement(cell.factors.rainfall, '/100')}<br />
          Next 24 hours {measurement(result.weather?.next_24h_mm, ' mm')}<br />
          Nearest waterway {measurement(cell.river_distance_m, ' m')}<br />
          Nearest mapped drain {measurement(cell.drainage_distance_m, ' m')}<br />
          Terrain-based drainage score {measurement(cell.factors.drainage, '/100')}<br />
          Terrain elevation {measurement(cell.elevation_m, ' m')}<br />
          {Object.entries(result.sources).map(([name, source]) => `${name}: ${result.browserCached && source.state !== 'unavailable' ? 'saved' : source.state}`).join(' · ')}<br />
          Preliminary estimate. River overflow, drainage capacity and flood extent are unconfirmed.
        </Popup>
      </Polygon>
    )}
    {result && ['rivers', 'drainage'].flatMap((key) => layers[key] ? result[key].lines.map((line) =>
      <Polyline bubblingMouseEvents={false} key={line.id} positions={line.coordinates} pathOptions={{ color: marks[key], weight: 3 }}>
        <Popup><strong>{line.name || mapLayers[key]}</strong><br />Mapped {line.kind}.
          {key === 'rivers' ? ' River level and overflow status are unconfirmed.' : ' Capacity and blockage status are unknown.'}
        </Popup>
      </Polyline>
    ) : [])}
    {layers.rivers && result?.rivers.outside_line && <Polyline bubblingMouseEvents={false}
      positions={result.rivers.outside_line.coordinates} pathOptions={{ color: marks.rivers, weight: 3, dashArray: '6 5' }}>
      <Popup><strong>{result.rivers.outside_line.name || 'Nearest mapped river'}</strong><br />
        {result.rivers.nearest_river_m} m from the selected point, outside the analysis radius. River level and overflow status are unconfirmed.
      </Popup>
    </Polyline>}
    {layers.drainage && result?.drainage.points?.map((point) => <CircleMarker key={point.id}
      bubblingMouseEvents={false} center={point.coordinates} radius={4} pathOptions={{ color: marks.drainage }}>
      <Popup>{point.name || 'Mapped drainage point'} · {point.kind}. Capacity is unknown.</Popup>
    </CircleMarker>)}
    {layers.facilities && result?.facilities.map((facility) =>
      <CircleMarker bubblingMouseEvents={false} key={facility.id} center={facility.coordinates} radius={5} pathOptions={{ color: marks.facilities }}>
        <Popup>{facility.name || facility.kind} · Mapped {facility.kind}. Check access and opening status locally.</Popup>
      </CircleMarker>
    )}
    <Circle center={center} radius={radius} bubblingMouseEvents={false}
      pathOptions={{ color: marks.boundary, dashArray: '7 6', weight: 2, fill: false }}>
      <Popup><strong>Flood Risk Analysis Radius</strong><br />{radius / 1000} km around {selected.name}. Colored grid cells show the estimated risk within this boundary.</Popup>
    </Circle>
    <CircleMarker bubblingMouseEvents={false} center={center} radius={7}
      pathOptions={{ color: marks.selected, fillColor: '#fff', fillOpacity: 1 }}>
      <Popup><strong>Selected location</strong><br />{selected.name}<br />{selected.lat}, {selected.lon}</Popup>
    </CircleMarker>
  </>
}
