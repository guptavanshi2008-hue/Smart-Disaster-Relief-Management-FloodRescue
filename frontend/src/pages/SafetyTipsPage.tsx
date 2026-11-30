const tips = [
  'Keep emergency kits with water, medicine, and flashlights ready.',
  'Store important documents in waterproof bags.',
  'Avoid walking or driving through floodwaters.',
  'Follow official evacuation routes immediately.',
]

const emergencyContacts = [
  {
    name: 'National Emergency Response',
    number: '112',
    phone: '112',
    description: 'Police, fire, medical and rescue assistance for immediate danger.',
    source: 'https://www.mha.gov.in/emergency-response-support-system-erss',
  },
  {
    name: 'National Disaster Response Force',
    number: '+91 97110 77372',
    phone: '+919711077372',
    description: 'NDRF disaster response helpline.',
    source: 'https://ndrf.mha.gov.in/',
  },
  {
    name: 'National Emergency Response Centre',
    number: '011 2343 8252',
    phone: '+911123438252',
    description: 'Ministry of Home Affairs disaster management control room.',
    source: 'https://ndmindia.mha.gov.in/ndmi/contact-us',
  },
]

export default function SafetyTipsPage() {
  return (
    <div className="page-container space-y-6 py-10">
      <h1 className="text-3xl font-bold text-brand-ocean">Flood Safety Tips</h1>
      <section className="glass-card p-5 sm:p-6" aria-labelledby="emergency-contacts">
        <h2 id="emergency-contacts" className="text-xl font-semibold text-brand-ocean">Emergency Contacts in India</h2>
        <p className="mt-2 text-slate-700">If someone is in immediate danger, call 112.</p>
        <ul className="mt-4 grid gap-3 lg:grid-cols-3">
          {emergencyContacts.map((contact) => (
            <li key={contact.phone} className="flex flex-col items-start rounded-xl border border-slate-200 bg-white/70 p-4">
              <h3 className="font-semibold text-brand-ocean">{contact.name}</h3>
              <p className="mt-1 flex-1 text-sm text-slate-600">{contact.description}</p>
              <a href={`tel:${contact.phone}`} className="mt-3 rounded-lg bg-brand-ocean px-3 py-2 text-sm font-semibold text-white"
                aria-label={`Call ${contact.name} at ${contact.number}`}>
                Call {contact.number}
              </a>
              <a href={contact.source} className="mt-2 text-xs text-brand-ocean underline">Official source</a>
            </li>
          ))}
        </ul>
      </section>
      <img className="h-72 w-full rounded-2xl object-cover" src="https://images.unsplash.com/photo-1527489377706-5bf97e608852?auto=format&fit=crop&w=1400&q=80" alt="Emergency response" />
      <div className="grid gap-4 md:grid-cols-2">
        {tips.map((tip) => (
          <div key={tip} className="glass-card p-5">{tip}</div>
        ))}
      </div>
    </div>
  )
}
