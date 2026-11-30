import { Link } from 'react-router-dom'
import { useFloodAlerts } from '../context/FloodAlertsContext'
import { ALERT_THRESHOLDS } from '../services/alertPolicy'

export function FloodAlertBanner() {
  const { settings, status } = useFloodAlerts()
  if (!settings.enabled || !settings.location || !status || status.state === 'ok') return null
  if (status.state === 'unavailable') return <p role="status" className="rounded-xl bg-slate-100 p-4 text-sm text-slate-700">
    Fresh risk data is unavailable for {settings.location.name}. Monitoring will retry while the app is open.
  </p>
  return <div role="status" className={status.score >= 61 ? 'rounded-xl border border-red-200 bg-red-50 p-4 text-red-900' : 'rounded-xl border border-amber-200 bg-amber-50 p-4 text-amber-950'}>
    <p className="font-bold">Flood alert · {status.level} susceptibility near {settings.location.name} · {status.score}/100</p>
    <p className="mt-1 text-sm">Follow official weather and safety instructions. Weather retrieved {new Date(status.weatherTime).toLocaleString()}.
      {status.snapshot && ' Map data comes from a dated extract.'}
      {status.coverage < 1 && ' Some risk inputs are unavailable.'}
    </p>
    <Link className="mt-2 inline-block text-sm font-semibold underline" to="/flood-map">Open Flood Map</Link>
  </div>
}

export function FloodAlertSettings({ selected }) {
  const { settings, status, update, toggleSound, toggleNotifications, sound, message } = useFloodAlerts()
  return <section className="glass-card space-y-3 p-5" aria-labelledby="alerts-heading">
    <h2 id="alerts-heading" className="text-lg font-bold text-brand-ocean">Flood alerts</h2>
    <p className="text-sm text-slate-600">Choose a location to check every 15 minutes while the app is open. An alarm plays only for critical alerts after you enable sound in this tab.</p>
    <p className="text-sm font-medium">{settings.location
      ? `Monitoring location: ${settings.location.name} (${settings.location.radius / 1000} km)`
      : 'No monitoring location selected'}{status?.state === 'ok' ? ` · ${status.level} · ${status.score}/100` : ''}</p>
    <div className="flex flex-wrap items-center gap-x-5 gap-y-3 text-sm">
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={settings.enabled} onChange={(event) => update({ enabled: event.target.checked })} />Enable flood alerts
      </label>
      <label className="flex items-center gap-2">Alert threshold
        <select className="rounded-lg border border-slate-300 bg-white px-2 py-1" value={settings.threshold}
          onChange={(event) => update({ threshold: event.target.value })}>
          {Object.entries(ALERT_THRESHOLDS).map(([level, score]) => <option key={level} value={level}>{level} ({score}+)</option>)}
        </select>
      </label>
    </div>
    <div className="flex flex-wrap gap-2 text-sm">
      {selected && <button type="button" className="rounded-lg border border-brand-teal px-3 py-2 font-semibold text-brand-ocean"
        onClick={() => update({ location: selected })}>Monitor selected location</button>}
      {settings.location && <button type="button" className="rounded-lg border border-slate-300 px-3 py-2"
        onClick={() => update({ location: null })}>Clear monitored location</button>}
      <button type="button" className="rounded-lg border border-slate-300 px-3 py-2" onClick={toggleNotifications}>
        {settings.notifications ? 'Disable browser notifications' : 'Enable browser notifications'}
      </button>
      <button type="button" className="rounded-lg border border-slate-300 px-3 py-2" onClick={toggleSound}>
        {sound ? 'Disable alarm sound' : 'Enable alarm sound'}
      </button>
    </div>
    {message && <p role="status" className="text-sm text-slate-700">{message}</p>}
  </section>
}
