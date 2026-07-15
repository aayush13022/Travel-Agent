import { useState, type FormEvent } from 'react'

const DEFAULT_REQUEST =
  'Plan a 5-day trip to Japan. Tokyo + Kyoto. $3,000 budget. Love food and temples, hate crowds.'

interface RequestFormProps {
  onSubmit: (request: string) => void
  disabled?: boolean
}

/** Build the NL request; optional fields only augment the free-text prompt. */
export function buildRequest(
  vision: string,
  cities: string,
  days: string,
  budget: string,
): string {
  let text = vision.trim()
  const extras: string[] = []
  if (cities.trim()) extras.push(`Cities: ${cities.trim()}.`)
  if (days.trim()) extras.push(`Duration: ${days.trim()}.`)
  if (budget.trim()) extras.push(`Budget: ${budget.trim()}.`)
  if (extras.length) {
    text = `${text}\n\n${extras.join(' ')}`
  }
  return text
}

export function RequestForm({ onSubmit, disabled }: RequestFormProps) {
  const [vision, setVision] = useState(DEFAULT_REQUEST)
  const [cities, setCities] = useState('Tokyo, Kyoto')
  const [days, setDays] = useState('5')
  const [budget, setBudget] = useState('$3,000')

  function handleSubmit(e: FormEvent) {
    e.preventDefault()
    const request = buildRequest(vision, cities, days, budget)
    if (!request.trim()) return
    onSubmit(request)
  }

  return (
    <form
      id="planner"
      onSubmit={handleSubmit}
      className="bg-surface-container-low p-gutter md:p-12 relative border border-primary/5"
    >
      <div className="mb-12">
        <label className="font-body text-label-caps uppercase tracking-[0.1em] text-primary/60 block mb-4">
          Your vision
        </label>
        <textarea
          value={vision}
          onChange={(e) => setVision(e.target.value)}
          disabled={disabled}
          className="w-full bg-transparent border-0 border-b border-outline-variant focus:border-primary p-0 py-4 font-display text-headline-sm resize-none h-48 disabled:opacity-60"
          placeholder={DEFAULT_REQUEST}
        />
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-gutter mb-12">
        <div>
          <label className="font-body text-label-caps uppercase tracking-[0.1em] text-primary/60 block mb-2">
            Cities
          </label>
          <input
            value={cities}
            onChange={(e) => setCities(e.target.value)}
            disabled={disabled}
            className="w-full bg-transparent border-0 border-b border-outline-variant focus:border-primary p-0 py-2 font-body text-body-md disabled:opacity-60"
            placeholder="e.g. Tokyo, Kyoto"
            type="text"
          />
        </div>
        <div>
          <label className="font-body text-label-caps uppercase tracking-[0.1em] text-primary/60 block mb-2">
            Days
          </label>
          <input
            value={days}
            onChange={(e) => setDays(e.target.value)}
            disabled={disabled}
            className="w-full bg-transparent border-0 border-b border-outline-variant focus:border-primary p-0 py-2 font-body text-body-md disabled:opacity-60"
            placeholder="e.g. 5"
            type="text"
          />
        </div>
        <div>
          <label className="font-body text-label-caps uppercase tracking-[0.1em] text-primary/60 block mb-2">
            Budget
          </label>
          <input
            value={budget}
            onChange={(e) => setBudget(e.target.value)}
            disabled={disabled}
            className="w-full bg-transparent border-0 border-b border-outline-variant focus:border-primary p-0 py-2 font-body text-body-md disabled:opacity-60"
            placeholder="e.g. $3,000"
            type="text"
          />
        </div>
      </div>
      <div className="flex justify-end">
        <button
          type="submit"
          disabled={disabled || !vision.trim()}
          className="group bg-primary text-white font-body text-label-caps uppercase tracking-[0.1em] px-10 py-5 flex items-center gap-4 hover:bg-secondary transition-all disabled:opacity-50"
        >
          Generate itinerary
          <span className="material-symbols-outlined text-[18px]">auto_awesome</span>
        </button>
      </div>
    </form>
  )
}
