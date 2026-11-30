import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { useAuth } from './AuthContext'
import { getFloodRisk } from '../services/floodRisk'
import { ALERT_THRESHOLDS, evaluateAlert, hasFreshRisk, POLL_INTERVAL } from '../services/alertPolicy'
import { preferenceKey, readPreference, savePreference } from '../services/localPreferences'

const AlertContext = createContext(null)
const defaults = { enabled: false, notifications: false, threshold: 'High', location: null }
const pointKey = ({ lat, lon, radius }) => `${lat},${lon},${radius}`

export function FloodAlertsProvider({ children }) {
  const { user } = useAuth()
  return <FloodAlertSession key={user?.email || 'guest'} email={user?.email}>{children}</FloodAlertSession>
}

function FloodAlertSession({ email, children }) {
  const settingsKey = preferenceKey('alerts', email)
  const historyKey = preferenceKey('alert-history', email)
  const [settings, setSettings] = useState(() => {
    const saved = { ...defaults, ...readPreference(settingsKey, defaults) }
    if (!Object.hasOwn(ALERT_THRESHOLDS, saved.threshold)) saved.threshold = defaults.threshold
    return saved
  })
  const [status, setStatus] = useState(null)
  const [sound, setSound] = useState(false)
  const [message, setMessage] = useState('')
  const audio = useRef(null)
  const history = useRef({})
  const preferences = useRef(settings)
  const latestPoint = useRef({ key: null, lastAt: 0, last: null })

  function update(patch) {
    const next = { ...preferences.current, ...patch }
    preferences.current = next
    setSettings(next)
    if (!savePreference(settingsKey, next)) setMessage('Settings apply for this session. Browser storage is unavailable.')
  }

  useEffect(() => () => { audio.current?.close().catch(() => {}) }, [])

  function playSound() {
    if (audio.current?.state !== 'running') return
    const context = audio.current
    const start = context.currentTime
    for (const offset of [0, 0.25, 0.5]) {
      const tone = context.createOscillator()
      const volume = context.createGain()
      tone.frequency.value = 660
      volume.gain.setValueAtTime(0.08, start + offset)
      volume.gain.exponentialRampToValueAtTime(0.001, start + offset + 0.16)
      tone.connect(volume).connect(context.destination)
      tone.start(start + offset)
      tone.stop(start + offset + 0.17)
    }
  }

  async function toggleSound() {
    if (sound) {
      const context = audio.current
      audio.current = null
      setSound(false)
      await context?.close().catch(() => {})
      return
    }
    try {
      const Audio = window.AudioContext || window.webkitAudioContext
      if (!Audio) throw new Error('Audio unavailable')
      audio.current ||= new Audio()
      await audio.current.resume()
      if (audio.current?.state !== 'running') throw new Error('Sound blocked')
      setSound(true)
      setMessage('Alarm sound enabled for this tab. It plays on a critical alert.')
    } catch {
      setMessage('This browser could not enable alarm sound. In-app alerts are still available.')
    }
  }

  async function toggleNotifications() {
    if (preferences.current.notifications) {
      update({ notifications: false })
      return
    }
    try {
      if (!window.isSecureContext || !('Notification' in window)) throw new Error('Notifications unavailable')
      const permission = await Notification.requestPermission()
      update({ notifications: permission === 'granted' })
      setMessage(permission === 'granted' ? 'Browser notifications enabled.' :
        'Browser notifications were not granted. You can change this in your browser settings.')
    } catch {
      setMessage('Browser notifications are unavailable here. In-app alerts are still available.')
    }
  }

  const { enabled, location, threshold } = settings

  useEffect(() => {
    if (!email || !enabled || !location) return
    const controller = new AbortController()
    const key = pointKey(location)
    let checking = false

    async function check() {
      if (checking || document.visibilityState === 'hidden' || controller.signal.aborted) return
      checking = true
      try {
        const now = Date.now()
        const prior = latestPoint.current
        const reuse = prior.key === key && now - prior.lastAt < POLL_INTERVAL
        const result = reuse ? prior.last : await getFloodRisk({
          ...location, persist: false, refreshWeather: true,
        }, controller.signal)
        if (controller.signal.aborted) return
        if (!reuse) latestPoint.current = { key, lastAt: now, last: result }
        if (!hasFreshRisk(result)) {
          setStatus({ key, state: 'unavailable' })
          return
        }
        const score = result.risk.score
        const limit = ALERT_THRESHOLDS[threshold]
        setStatus({ key, state: score >= limit ? 'alert' : 'ok', score, level: result.risk.level,
          weatherTime: result.sources.weather.timestamp, snapshot: result.sources.geography.state === 'snapshot',
          coverage: result.risk.coverage })
        const commit = () => {
          if (controller.signal.aborted) return
          const records = readPreference(historyKey, history.current)
          const { send, record } = evaluateAlert(records[key], score, limit, Date.now())
          const next = { [key]: record, ...Object.fromEntries(Object.entries(records).filter(([id]) => id !== key).slice(0, 19)) }
          history.current = next
          savePreference(historyKey, next)
          if (!send) return
          if (preferences.current.notifications && window.Notification?.permission === 'granted') {
            try {
              new Notification(`Flood alert · ${result.risk.level} risk`, {
                body: `${location.name} · ${score}/100. Check the flood map and follow official safety instructions.${result.sources.geography.state === 'snapshot' ? ' Map data is from a dated extract.' : ''}${result.risk.coverage < 1 ? ' Some risk inputs are unavailable.' : ''}`,
                tag: `flood-${key}`,
              })
            } catch {
              setMessage('This browser could not deliver a notification. The in-app alert is available.')
            }
          }
          if (score >= ALERT_THRESHOLDS.Critical) playSound()
        }
        if (navigator.locks) await navigator.locks.request(historyKey, commit)
        else commit()
      } catch {
        if (!controller.signal.aborted) setStatus({ key, state: 'unavailable' })
      } finally {
        checking = false
      }
    }

    setStatus(null)
    check()
    const interval = window.setInterval(check, POLL_INTERVAL)
    document.addEventListener('visibilitychange', check)
    return () => {
      controller.abort()
      window.clearInterval(interval)
      document.removeEventListener('visibilitychange', check)
    }
  }, [email, enabled, location, threshold, historyKey])

  const activeStatus = enabled && location && status?.key === pointKey(location) ? status : null
  return <AlertContext.Provider value={{ settings, status: activeStatus, update, toggleNotifications,
    toggleSound, sound, message }}>{children}</AlertContext.Provider>
}

export function useFloodAlerts() {
  return useContext(AlertContext)
}
