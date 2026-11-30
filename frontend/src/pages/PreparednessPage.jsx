import { useState } from 'react'
import { useAuth } from '../context/AuthContext'
import { preferenceKey, readPreference, savePreference } from '../services/localPreferences'

const groups = [
  { id: 'before', title: 'Before a flood', tasks: [
    ['contacts', 'Save emergency contact numbers.'],
    ['water', 'Prepare drinking water.'],
    ['medicine', 'Keep essential medicines.'],
    ['first-aid', 'Prepare an emergency first-aid kit.'],
    ['documents', 'Keep important documents in waterproof storage.'],
    ['charge', 'Charge mobile phones and power banks.'],
    ['lights', 'Prepare a flashlight and batteries.'],
    ['shelters', 'Identify nearby shelters.'],
    ['routes', 'Identify safe evacuation routes.'],
    ['monitor', 'Monitor weather and flood alerts.'],
  ] },
  { id: 'during', title: 'During a flood', tasks: [
    ['higher-ground', 'Move to higher ground when necessary.'],
    ['evacuate', 'Follow official evacuation instructions.'],
    ['avoid-water', 'Avoid walking or driving through floodwater.'],
    ['electricity', 'Stay away from electric wires and flooded electrical equipment.'],
    ['accessible-contacts', 'Keep emergency contacts accessible.'],
    ['updates', 'Follow official emergency updates.'],
  ] },
  { id: 'after', title: 'After a flood', tasks: [
    ['buildings', 'Avoid entering damaged buildings until declared safe.'],
    ['contamination', 'Avoid contaminated floodwater.'],
    ['safety-info', 'Check official safety information.'],
    ['damage', 'Report damage or request assistance if required.'],
    ['sanitation', 'Follow local health and sanitation guidance.'],
  ] },
]
const ids = new Set(groups.flatMap(({ tasks }) => tasks.map(([id]) => id)))

export default function PreparednessPage() {
  const { user } = useAuth()
  return <Checklist key={user?.email} storageKey={preferenceKey('preparedness', user?.email)} />
}

function Checklist({ storageKey }) {
  const [completed, setCompleted] = useState(() => {
    const value = readPreference(storageKey, [])
    return Array.isArray(value) ? [...new Set(value.filter((id) => ids.has(id)))] : []
  })
  const [saveFailed, setSaveFailed] = useState(false)
  const [confirmReset, setConfirmReset] = useState(false)
  const progress = Math.round(completed.length / ids.size * 100)

  function update(next) {
    setCompleted(next)
    setSaveFailed(!savePreference(storageKey, next))
  }

  return <div className="page-container space-y-6 py-10">
    <header>
      <h1 className="text-3xl font-bold text-brand-ocean">Flood Preparedness Checklist</h1>
      <p className="mt-2 text-slate-600">Track preparation and safety steps before, during and after a flood.</p>
    </header>
    <section className="glass-card space-y-3 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-brand-ocean">{progress}% complete</h2>
          <p className="text-sm text-slate-600" role="status">{completed.length} completed · {ids.size - completed.length} pending</p>
        </div>
        <button type="button" disabled={!completed.length} onClick={() => setConfirmReset(true)}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold disabled:opacity-50">Reset checklist</button>
      </div>
      <progress className="w-full accent-brand-teal" value={completed.length} max={ids.size} aria-label="Checklist completion" />
      {confirmReset && <div className="flex flex-wrap items-center gap-3 text-sm">
        <p>Clear the completed tasks for this checklist?</p>
        <button type="button" className="font-semibold text-red-700" onClick={() => { update([]); setConfirmReset(false) }}>Clear progress</button>
        <button type="button" className="underline" onClick={() => setConfirmReset(false)}>Cancel</button>
      </div>}
      <p className="text-sm text-slate-600">{saveFailed ? 'Browser storage is unavailable. Progress applies for this visit.' : 'Progress is saved in this browser for your account.'}</p>
    </section>
    <div className="grid gap-4 lg:grid-cols-3">
      {groups.map(({ id, title, tasks }) => <section className="glass-card p-5" key={id} aria-labelledby={id}>
        <h2 className="mb-3 text-lg font-bold text-brand-ocean" id={id}>{title}</h2>
        <ul className="divide-y divide-slate-200">
          {tasks.map(([taskId, task]) => <li key={taskId}>
            <label className="flex cursor-pointer items-start gap-3 py-3 text-sm">
              <input type="checkbox" className="mt-0.5 h-4 w-4 shrink-0 accent-brand-teal" checked={completed.includes(taskId)}
                onChange={(event) => update(event.target.checked ? [...completed, taskId] : completed.filter((value) => value !== taskId))} />
              {task}
            </label>
          </li>)}
        </ul>
      </section>)}
    </div>
  </div>
}
