export const preferenceKey = (feature, email) =>
  `floodrescue:${feature}:v1:${encodeURIComponent(email?.toLowerCase() || 'guest')}`

export function readPreference(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback
  } catch {
    return fallback
  }
}

export function savePreference(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value))
    return true
  } catch {
    return false
  }
}
