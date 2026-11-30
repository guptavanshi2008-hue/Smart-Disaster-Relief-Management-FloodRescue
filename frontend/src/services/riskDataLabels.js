export const DRAINAGE_NOT_MAPPED = 'Drainage infrastructure data is not mapped for this location.'

export function sourceLabel(source, browserCached = false) {
  if (!source) return 'Run an analysis to check availability.'
  if (browserCached && source.state !== 'unavailable') return 'Saved browser data'
  if (source.state === 'retrieved') return 'Retrieved'
  if (source.state === 'cached') return 'Recent cache'
  if (source.state === 'snapshot') return source.reason || 'Dated OpenStreetMap extract'
  if (source.state === 'stale') return `Older cached data. ${source.reason || 'Live refresh failed.'}`
  return source.reason || 'Provider unavailable'
}

export function dataValue(value, unit, source, absent = 'Not provided by this data source') {
  if (value != null) return `${value}${unit}`
  return source?.state === 'unavailable' || !source ? sourceLabel(source) : absent
}

export function riverDistance(result) {
  if (!result) return sourceLabel()
  const river = result.rivers
  if (river.nearest_river_m != null) {
    const label = river.nearest_river_name ? `${river.nearest_river_name} · ` : ''
    const scope = river.outside_radius ? ` · outside the ${result.radius_m / 1000} km analysis radius` : ''
    return `${label}${river.nearest_river_m} m${scope}`
  }
  return geographyValue(null, ' m', result.sources.geography, river.search_radius_m
    ? `No mapped river within ${river.search_radius_m / 1000} km` : 'No mapped river found')
}

export const GEOGRAPHY_OUTAGE = 'OpenStreetMap geographic data provider is temporarily unavailable. Previously cached geographic data may be displayed if available.'
export const GEOGRAPHY_MISSING = 'River and drainage data could not be retrieved for this location.'

export function geographyValue(value, unit, source, absent) {
  return source?.state === 'unavailable' ? 'Unavailable · see provider status' : dataValue(value, unit, source, absent)
}

export function drainDistance(result) {
  if (!result) return sourceLabel()
  const drain = result.drainage
  return geographyValue(drain.nearest_m, ' m', result.sources.geography, 'No mapped drain in the search area') +
    (drain.nearest_m != null && (drain.nearest_name || drain.nearest_kind) ? ` · ${drain.nearest_name || drain.nearest_kind}` : '')
}
