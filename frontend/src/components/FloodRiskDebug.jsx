import { measurement } from './FloodRiskSummary'

export default function FloodRiskDebug({ result }) {
  if (!result?.risk.trace) return null
  const { risk, weather, historical_hazard: hazard, rivers, drainage, confidence } = result
  const { trace } = risk
  return <details className="glass-card space-y-3 p-4 text-sm">
    <summary className="cursor-pointer text-base font-bold text-brand-ocean">Flood Risk Debug Panel</summary>
    <p>{result.location.map((coordinate) => coordinate.toFixed(5)).join(', ')} · {result.radius_m / 1000} km radius</p>
    <table className="w-full text-left">
      <thead><tr><th scope="col">Factor</th><th scope="col">Score</th><th scope="col">Applied weight</th><th scope="col">Weighted points</th></tr></thead>
      <tbody>{Object.entries(risk.factors).map(([key, score]) => <tr key={key} className="border-t border-slate-200">
        <th scope="row" className="py-1 capitalize">{key}</th>
        <td>{measurement(score, '/100')}</td>
        <td>{risk.effective_weights[key] == null ? 'Excluded' : `${(risk.effective_weights[key] * 100).toFixed(1)}%`}</td>
        <td>{measurement(trace.weighted_points[key])}</td>
      </tr>)}</tbody>
    </table>
    <p><strong>Overall Risk</strong> · {measurement(risk.score, '/100')} · {risk.level}</p>
    <p><strong>Data Completeness</strong> · {Math.round(risk.coverage * 100)}% of configured weight · {confidence} confidence</p>
    <p><strong>Missing Data</strong> · {risk.missing_factors.join(', ') || 'None in the scoring formula'}. River stage and drainage capacity are unmeasured.</p>
    <p><strong>Rainfall</strong> · current {measurement(weather?.current_rain_mm, ' mm')} over {measurement(weather?.current_interval_minutes, ' min')} ·
      past 24/72 h {measurement(weather?.past_24h_mm, ' mm')} / {measurement(weather?.past_72h_mm, ' mm')} ·
      next 24/72 h {measurement(weather?.next_24h_mm, ' mm')} / {measurement(weather?.next_72h_mm, ' mm')} ·
      peak hour {measurement(weather?.peak_hour_mm, ' mm')}.
    </p>
    <p><strong>Rainfall thresholds</strong> · {Object.entries(trace.rainfall_thresholds_mm).map(([name, value]) =>
      `${name.replaceAll('_', ' ')} ${value}`).join(' · ')} · current rate {trace.rainfall_rate_threshold_mm_h} mm/h.
    </p>
    <p><strong>Scored waterway</strong> · {trace.nearest_scored_waterway?.name || trace.nearest_scored_waterway?.kind || 'Data unavailable'},
      {measurement(risk.river_distance_m, ' m')}. Tagged river {rivers.nearest_river_name || 'Unnamed or unavailable'},
      {measurement(rivers.nearest_river_m, ' m')}. Proximity contribution reaches zero at {trace.river_proximity_cutoff_m} m.
    </p>
    <p><strong>Drainage and terrain</strong> · {drainage.status.replaceAll('_', ' ')} · {measurement(drainage.feature_count)} features ·
      nearest {measurement(drainage.nearest_m, ' m')} · elevation {measurement(risk.elevation_m, ' m')} ·
      local median {measurement(trace.terrain_reference_m, ' m')} · terrain proxy {measurement(trace.terrain_proxy, '/100')}.
    </p>
    <p><strong>Historical susceptibility</strong> · {hazard?.status === 'sampled'
      ? `${hazard.inundated_samples}/${hazard.valid_samples} samples show modelled inundation in the 100-year scenario.`
      : 'No usable sample.'} No calibrated /100 score is available.</p>
  </details>
}
