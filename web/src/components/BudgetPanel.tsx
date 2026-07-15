import type { BudgetSummary } from '../api/types'
import { SourcesBadge } from './SourcesBadge'

interface BudgetPanelProps {
  budget: BudgetSummary | null | undefined
  currency?: string
}

function money(n: number, currency = 'USD') {
  try {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency,
      maximumFractionDigits: 0,
    }).format(n)
  } catch {
    return `$${Math.round(n)}`
  }
}

export function BudgetPanel({ budget, currency = 'USD' }: BudgetPanelProps) {
  if (!budget) {
    return (
      <div className="p-gutter bg-surface-container-low border border-primary/5 rounded-lg">
        <h4 className="font-body text-label-caps uppercase tracking-[0.1em] text-primary mb-2">
          Budget
        </h4>
        <p className="text-on-surface-variant text-sm">No budget summary for this run.</p>
      </div>
    )
  }

  const cur = budget.currency || currency
  const rows = [
    { label: 'Stay', value: budget.breakdown.accommodation.estimated },
    { label: 'Transport', value: budget.breakdown.transport.estimated },
    { label: 'Food', value: budget.breakdown.food.estimated },
    { label: 'Activities', value: budget.breakdown.activities.estimated },
    {
      label: 'Contingency',
      value: budget.breakdown.contingency.estimated,
    },
  ]

  const over = budget.status === 'over_budget'

  return (
    <section className="space-y-6">
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <h2 className="font-display text-headline-md text-primary flex items-center gap-4">
          Budget
          <span className="h-px flex-1 bg-outline-variant/30 min-w-12" />
        </h2>
        <SourcesBadge
          sources={budget.rag_context?.sources}
          chunksRetrieved={budget.rag_context?.chunks_retrieved}
        />
      </div>

      <div
        className={`p-gutter rounded-lg border ${
          over
            ? 'bg-error-container/40 border-error/20'
            : 'bg-surface-container-low border-primary/5'
        }`}
      >
        <div className="flex justify-between items-baseline mb-6">
          <div>
            <p className="font-body text-label-caps uppercase tracking-[0.1em] text-on-surface-variant mb-1">
              Estimated total
            </p>
            <p className="font-display text-headline-sm text-primary">
              {money(budget.total_estimated, cur)}
            </p>
          </div>
          <div className="text-right">
            <p className="font-body text-label-caps uppercase tracking-[0.1em] text-on-surface-variant mb-1">
              Ceiling
            </p>
            <p className="font-body text-body-md text-primary">
              {money(budget.budget_total, cur)}
            </p>
            <span
              className={`inline-block mt-2 px-2 py-0.5 font-body text-[10px] uppercase tracking-widest rounded-sm ${
                over
                  ? 'bg-error text-on-error'
                  : 'bg-secondary-container text-on-secondary-container'
              }`}
            >
              {over ? 'Over budget' : 'Within budget'}
            </span>
          </div>
        </div>

        <ul className="space-y-3">
          {rows.map((row) => (
            <li
              key={row.label}
              className="flex justify-between border-b border-outline-variant/20 pb-2 text-sm"
            >
              <span className="font-body text-label-caps uppercase tracking-[0.08em] text-on-surface-variant">
                {row.label}
              </span>
              <span className="font-medium text-primary">{money(row.value, cur)}</span>
            </li>
          ))}
        </ul>
      </div>

      {budget.flags.length > 0 && (
        <div className="p-gutter bg-surface-container-high rounded-lg">
          <h4 className="font-body text-label-caps uppercase tracking-[0.1em] text-primary mb-4">
            Watch-outs
          </h4>
          <ul className="space-y-4">
            {budget.flags.map((flag, i) => (
              <li key={i} className="text-sm">
                <p className="font-medium text-primary">
                  {flag.category}: {flag.issue}
                </p>
                <p className="text-on-surface-variant mt-1">{flag.mitigation}</p>
              </li>
            ))}
          </ul>
        </div>
      )}

      {budget.alternatives.length > 0 && (
        <div className="p-gutter bg-surface-container-low border border-primary/5 rounded-lg">
          <h4 className="font-body text-label-caps uppercase tracking-[0.1em] text-primary mb-4">
            Cheaper alternatives
          </h4>
          <ul className="space-y-3">
            {budget.alternatives.map((alt, i) => (
              <li key={i} className="text-sm border-b border-outline-variant/15 pb-3 last:border-0">
                <p className="text-on-surface-variant">
                  <span className="text-primary font-medium">{alt.category}</span> — replace{' '}
                  <em>{alt.original}</em> with <em>{alt.alternative}</em>
                  {alt.estimated_savings != null && (
                    <span className="text-secondary">
                      {' '}
                      (save ~{money(alt.estimated_savings, cur)})
                    </span>
                  )}
                </p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
