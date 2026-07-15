import type { Activity, ItineraryDay, RunDetailResponse } from '../api/types'
import { BudgetPanel } from './BudgetPanel'
import { LogisticsPanel } from './LogisticsPanel'
import { SourcesBadge } from './SourcesBadge'

function formatActivities(items: Activity[]): string {
  if (!items.length) return '—'
  return items
    .map((a) => (a.description ? `${a.name} — ${a.description}` : a.name))
    .join('; ')
}

function DayBlock({ day }: { day: ItineraryDay }) {
  const sources = [
    ...day.morning,
    ...day.afternoon,
    ...day.evening,
    ...(day.hidden_gem ? [day.hidden_gem] : []),
  ]
    .map((a) => a.source_chunk_id)
    .filter((id): id is string => Boolean(id))

  return (
    <div className="grid grid-cols-1 md:grid-cols-12 gap-gutter">
      <div className="md:col-span-2">
        <div className="sticky top-24">
          <h3 className="font-display text-display-lg-mobile text-primary leading-none">
            {String(day.day_number).padStart(2, '0')}
          </h3>
          <p className="font-body text-label-caps uppercase tracking-[0.1em] text-on-surface-variant mt-2">
            Day {day.day_number}
          </p>
          <p className="text-xs text-secondary mt-1">{day.city}</p>
        </div>
      </div>
      <div className="md:col-span-10">
        <div className="bg-surface-container border-l-4 border-primary p-gutter rounded-r-lg">
          <div className="flex flex-wrap items-center gap-3 mb-6">
            <h4 className="font-display text-headline-sm text-primary">
              {day.city}
            </h4>
            {sources.length > 0 && <SourcesBadge chunkIds={sources} />}
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            <div>
              <span className="font-body text-[10px] uppercase tracking-widest text-on-surface-variant block mb-2">
                Morning
              </span>
              <p className="text-sm text-on-surface">{formatActivities(day.morning)}</p>
            </div>
            <div>
              <span className="font-body text-[10px] uppercase tracking-widest text-on-surface-variant block mb-2">
                Afternoon
              </span>
              <p className="text-sm text-on-surface">{formatActivities(day.afternoon)}</p>
            </div>
            <div>
              <span className="font-body text-[10px] uppercase tracking-widest text-on-surface-variant block mb-2">
                Evening
              </span>
              <p className="text-sm text-on-surface">{formatActivities(day.evening)}</p>
            </div>
          </div>
          {day.meals?.length ? (
            <div className="mt-6 pt-4 border-t border-outline-variant/20">
              <span className="font-body text-[10px] uppercase tracking-widest text-on-surface-variant block mb-2">
                Meals
              </span>
              <p className="text-sm text-on-surface">
                {day.meals.map((m) => `${m.name} (${m.area})`).join(' · ')}
              </p>
            </div>
          ) : null}
          {day.hidden_gem ? (
            <div className="mt-4">
              <span className="font-body text-[10px] uppercase tracking-widest text-secondary block mb-2">
                Hidden gem
              </span>
              <p className="text-sm italic text-on-surface">
                {day.hidden_gem.name}
                {day.hidden_gem.description ? ` — ${day.hidden_gem.description}` : ''}
              </p>
            </div>
          ) : null}
          {day.notes?.crowd_tactic ? (
            <div className="mt-4 flex gap-2 items-start text-sm text-on-surface-variant">
              <span className="material-symbols-outlined text-primary text-[16px]">
                wb_twilight
              </span>
              <span>{day.notes.crowd_tactic}</span>
            </div>
          ) : null}
          {day.notes?.transit_note ? (
            <p className="mt-2 text-xs text-on-surface-variant italic">{day.notes.transit_note}</p>
          ) : null}
        </div>
      </div>
    </div>
  )
}

interface ItineraryViewProps {
  run: RunDetailResponse
  onCopyMarkdown?: () => void
  onNewPlan?: () => void
}

export function ItineraryView({ run, onCopyMarkdown, onNewPlan }: ItineraryViewProps) {
  const itinerary = run.itinerary ?? run.draft_itinerary
  const budget = run.agent_outputs?.budget
  const logistics = run.agent_outputs?.logistics
  const constraints = run.constraints

  if (!itinerary) {
    return (
      <div className="max-w-container-max mx-auto px-margin-mobile md:px-margin-desktop py-24 text-center">
        <p className="text-on-surface-variant">No itinerary available for this run.</p>
      </div>
    )
  }

  const title = `${itinerary.total_days} Days · ${itinerary.cities.join(' + ')}`
  const prefs = [
    ...(constraints?.preferences?.must_have ?? []),
    ...(constraints?.avoidances?.map((a) => `avoid ${a}`) ?? []),
  ]
  const budgetLine =
    constraints?.budget_total != null
      ? `$${constraints.budget_total.toLocaleString()} budget`
      : null
  const subtitle = [budgetLine, prefs.length ? prefs.join(' · ') : null]
    .filter(Boolean)
    .join(' · ')

  const crowdNotes = itinerary.days
    .map((d) => d.notes?.crowd_tactic)
    .filter((n): n is string => Boolean(n))
    .slice(0, 4)

  const partially = run.partially_validated || itinerary.partially_validated
  const issues = itinerary.remaining_issues ?? []

  return (
    <main className="max-w-container-max mx-auto px-margin-mobile md:px-margin-desktop pt-16 pb-32">
      {run.degraded_persistence && (
        <div className="mb-8 w-full bg-secondary-container/20 px-4 py-2 flex justify-center items-center gap-2 border border-on-secondary-container/10">
          <span className="material-symbols-outlined text-[16px] text-secondary">cloud_off</span>
          <p className="font-body text-label-caps uppercase tracking-[0.1em] text-on-secondary-container">
            Saved locally — sync issues detected, but your plan is safe.
          </p>
        </div>
      )}

      {partially && (
        <div className="mb-8 p-4 bg-secondary-container/30 border border-secondary/20 rounded-lg">
          <p className="font-body text-label-caps uppercase tracking-[0.1em] text-on-secondary-container mb-2">
            Needs attention · partially validated
          </p>
          {issues.length > 0 ? (
            <ul className="list-disc list-inside text-sm text-on-surface-variant space-y-1">
              {issues.map((issue, i) => (
                <li key={i}>{issue}</li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-on-surface-variant">
              Review did not fully pass; showing best-effort itinerary.
            </p>
          )}
        </div>
      )}

      <header className="mb-16">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-gutter border-b border-outline-variant/20 pb-unit">
          <div>
            <div className="flex items-center gap-4 mb-2">
              <span className="px-2 py-0.5 bg-secondary-container text-on-secondary-container font-body text-[10px] rounded-sm tracking-widest flex items-center gap-1 uppercase">
                <span
                  className="material-symbols-outlined"
                  style={{ fontSize: 14, fontVariationSettings: "'FILL' 1" }}
                >
                  verified
                </span>
                {partially ? 'Partially validated' : 'Reviewed & validated'}
              </span>
              {run.rag_metadata && (
                <SourcesBadge
                  sources={run.rag_metadata.sources}
                  chunksRetrieved={run.rag_metadata.chunks_retrieved}
                />
              )}
            </div>
            <h1 className="font-display text-display-lg-mobile md:text-display-lg text-primary mb-2">
              {title}
            </h1>
            {subtitle ? (
              <p className="font-body text-body-lg text-on-surface-variant max-w-2xl">{subtitle}</p>
            ) : null}
          </div>
          <div className="flex gap-4 mb-4 flex-wrap">
            {run.markdown && onCopyMarkdown ? (
              <button
                type="button"
                onClick={onCopyMarkdown}
                className="bg-primary text-on-primary font-body text-label-caps uppercase tracking-[0.1em] px-6 py-3 rounded hover:opacity-90 transition-all flex items-center gap-2"
              >
                <span className="material-symbols-outlined text-[18px]">content_copy</span>
                Copy
              </button>
            ) : null}
            {run.markdown ? (
              <a
                href={`data:text/markdown;charset=utf-8,${encodeURIComponent(run.markdown)}`}
                download={`travelagent-${run.run_id.slice(0, 8)}.md`}
                className="bg-surface-container-high text-primary font-body text-label-caps uppercase tracking-[0.1em] px-6 py-3 rounded hover:bg-outline-variant transition-all flex items-center gap-2"
              >
                <span className="material-symbols-outlined text-[18px]">download</span>
                Export MD
              </a>
            ) : null}
            {onNewPlan ? (
              <button
                type="button"
                onClick={onNewPlan}
                className="border border-primary text-primary font-body text-label-caps uppercase tracking-[0.1em] px-6 py-3 rounded hover:bg-primary hover:text-white transition-all"
              >
                New plan
              </button>
            ) : null}
          </div>
        </div>
      </header>

      <LogisticsPanel logistics={logistics} itinerary={itinerary} />

      {crowdNotes.length > 0 && (
        <div className="mb-16 p-gutter bg-surface-container-high rounded-lg max-w-2xl">
          <h4 className="font-body text-label-caps uppercase tracking-[0.1em] text-primary mb-4">
            Crowd avoidance
          </h4>
          <ul className="space-y-3">
            {crowdNotes.map((note, i) => (
              <li key={i} className="flex gap-2 items-start text-sm">
                <span className="material-symbols-outlined text-primary text-[16px]">
                  wb_twilight
                </span>
                <span>{note}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <section className="mb-24">
        <h2 className="font-display text-headline-md text-primary mb-12 flex items-center gap-4">
          The journey
          <span className="h-px flex-1 bg-outline-variant/30" />
        </h2>
        <div className="space-y-16">
          {itinerary.days.map((day) => (
            <DayBlock key={day.day_number} day={day} />
          ))}
        </div>
      </section>

      <BudgetPanel
        budget={budget}
        currency={constraints?.currency ?? budget?.currency ?? 'USD'}
      />
    </main>
  )
}
