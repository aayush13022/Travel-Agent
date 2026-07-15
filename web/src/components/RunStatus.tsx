import type { RunStatus } from '../api/types'

const STEPS: { key: RunStatus | 'approved'; label: string; hint: string }[] = [
  { key: 'parsing', label: 'Parsing request', hint: 'Travel preferences and constraints identified.' },
  {
    key: 'delegating',
    label: 'Delegating to specialists',
    hint: 'Research, Logistics, and Budget agents assigned.',
  },
  {
    key: 'synthesizing',
    label: 'Synthesizing draft',
    hint: 'Merging specialist outputs into one coherent plan.',
  },
  {
    key: 'reviewing',
    label: 'Reviewing quality',
    hint: 'Ensuring thematic consistency and feasibility.',
  },
  { key: 'approved', label: 'Approved', hint: 'Final itinerary ready.' },
]

const ORDER: RunStatus[] = [
  'parsing',
  'delegating',
  'synthesizing',
  'reviewing',
  'needs_revision',
  'approved',
  'failed',
]

function statusIndex(status: RunStatus): number {
  if (status === 'needs_revision') return ORDER.indexOf('reviewing')
  if (status === 'failed') return -1
  const i = ORDER.indexOf(status)
  return i === -1 ? 0 : i
}

interface RunStatusProps {
  status: RunStatus
  degraded?: boolean
}

export function RunStatusView({ status, degraded }: RunStatusProps) {
  const current = statusIndex(status)
  const isFailed = status === 'failed'
  const showParallel = status === 'delegating' || status === 'synthesizing'

  return (
    <div className="max-w-4xl w-full px-margin-mobile py-24 relative z-10 mx-auto">
      <div className="text-center mb-16 space-y-4">
        <h1 className="font-display text-display-lg-mobile md:text-display-lg text-primary tracking-tight">
          {isFailed ? 'Path interrupted.' : 'Curating your journey.'}
        </h1>
        <p className="font-body text-body-lg text-on-surface-variant max-w-xl mx-auto">
          {isFailed
            ? 'Something went wrong while the agents were collaborating.'
            : 'Our specialists are collaborating to synthesize your bespoke itinerary.'}
        </p>
      </div>

      {degraded && (
        <div className="mb-8 w-full bg-secondary-container/20 px-4 py-2 flex justify-center items-center gap-2 border border-on-secondary-container/10">
          <span className="material-symbols-outlined text-[16px] text-secondary">cloud_off</span>
          <p className="font-body text-label-caps uppercase tracking-[0.1em] text-on-secondary-container">
            Working with degraded persistence — plan continues in memory.
          </p>
        </div>
      )}

      <div className="bg-surface-container-low p-8 md:p-12 rounded-lg border border-primary/5 relative">
        <div className="space-y-12 relative">
          <div className="absolute left-[11px] top-4 bottom-4 w-px bg-outline-variant" />
          {STEPS.map((step, i) => {
            const stepOrder = i // parsing=0 ... approved=4
            const done = !isFailed && current > stepOrder
            const active =
              !isFailed &&
              (current === stepOrder ||
                (step.key === 'reviewing' && status === 'needs_revision') ||
                (step.key === 'approved' && status === 'approved' && current >= 5))
            const pending = isFailed || current < stepOrder

            return (
              <div
                key={step.key}
                className={`flex items-start gap-6 ${pending && !active ? 'opacity-40' : ''}`}
              >
                <div
                  className={`relative z-10 flex-shrink-0 w-6 h-6 rounded-full flex items-center justify-center transition-all duration-500 ${
                    done
                      ? 'bg-primary'
                      : active
                        ? 'bg-surface-container border-2 border-primary animate-soft-pulse'
                        : 'bg-surface-container-high border border-outline-variant'
                  }`}
                >
                  {done ? (
                    <span className="material-symbols-outlined text-[14px] text-on-primary">
                      check
                    </span>
                  ) : active ? (
                    <div className="w-1.5 h-1.5 bg-primary rounded-full" />
                  ) : null}
                </div>
                <div className="flex-grow">
                  <h3 className="font-body text-label-caps uppercase tracking-[0.1em] text-primary mb-1">
                    {step.label}
                  </h3>
                  {active && showParallel && step.key === 'synthesizing' ? (
                    <div className="flex flex-wrap gap-4 mt-3">
                      {['Research', 'Logistics', 'Budget'].map((agent) => (
                        <div
                          key={agent}
                          className="flex items-center gap-2 px-3 py-1 bg-surface-container-high rounded-sm"
                        >
                          <span className="w-1 h-1 bg-primary rounded-full animate-ping" />
                          <span className="font-body text-[10px] uppercase tracking-wider text-on-surface-variant">
                            {agent}
                          </span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-on-surface-variant opacity-70 text-sm">{step.hint}</p>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
