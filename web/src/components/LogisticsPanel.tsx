import type { Itinerary, LogisticsOutput } from '../api/types'
import { SourcesBadge } from './SourcesBadge'

interface LogisticsPanelProps {
  logistics?: LogisticsOutput | null
  itinerary?: Itinerary | null
}

export function LogisticsPanel({ logistics, itinerary }: LogisticsPanelProps) {
  const stayAreas =
    logistics?.stay_areas?.length
      ? logistics.stay_areas.map((s) => ({
          city: s.city,
          title: s.neighborhood,
          rationale: s.rationale || s.commute_notes || '',
        }))
      : (itinerary?.stay_areas_summary ?? []).map((line) => {
          const [a, b] = line.split(',').map((x) => x.trim())
          return {
            city: b || 'Stay',
            title: a || line,
            rationale: '',
          }
        })

  const legs =
    logistics?.intercity_transport?.length
      ? logistics.intercity_transport
      : (itinerary?.intercity_notes ?? []).map((note) => ({
          from_city: '',
          to_city: '',
          mode: note,
          duration_hours: null as number | null,
          duration_note: null as string | null,
        }))

  return (
    <section className="grid grid-cols-1 md:grid-cols-12 gap-gutter mb-24">
      <div className="md:col-span-8 grid grid-cols-1 md:grid-cols-2 gap-gutter">
        {stayAreas.length === 0 ? (
          <div className="md:col-span-2 p-gutter bg-surface-container-low border border-primary/5 rounded-lg">
            <p className="text-on-surface-variant text-sm">No stay areas listed yet.</p>
          </div>
        ) : (
          stayAreas.map((area, i) => (
            <div
              key={`${area.city}-${area.title}-${i}`}
              className="p-gutter bg-surface-container-low border border-primary/5 rounded-lg"
            >
              <p className="font-body text-label-caps uppercase tracking-[0.1em] text-on-surface-variant mb-1">
                Stay area: {area.city}
              </p>
              <h3 className="font-display text-headline-sm text-primary mb-3">{area.title}</h3>
              {area.rationale ? (
                <p className="text-on-surface-variant italic text-sm">{area.rationale}</p>
              ) : null}
            </div>
          ))
        )}
      </div>

      <div className="md:col-span-4 flex flex-col gap-gutter">
        <div className="p-gutter bg-primary text-on-primary rounded-lg flex-1">
          <div className="flex items-center justify-between mb-6">
            <h4 className="font-body text-label-caps uppercase tracking-[0.1em] text-secondary-fixed">
              Logistics
            </h4>
            <SourcesBadge
              sources={logistics?.rag_context?.sources}
              chunksRetrieved={logistics?.rag_context?.chunks_retrieved}
            />
          </div>
          {legs.length === 0 ? (
            <p className="text-on-primary-container text-sm">No inter-city legs.</p>
          ) : (
            <div className="space-y-6">
              {legs.map((leg, i) => (
                <div key={i} className="flex items-start gap-4">
                  <div className="w-10 h-10 rounded bg-on-primary/10 flex items-center justify-center shrink-0">
                    <span className="material-symbols-outlined text-primary-fixed">train</span>
                  </div>
                  <div>
                    <p className="font-semibold">
                      {leg.from_city && leg.to_city
                        ? `${leg.mode}`
                        : leg.mode}
                    </p>
                    {leg.from_city && leg.to_city ? (
                      <p className="text-on-primary-container text-sm">
                        {leg.from_city} → {leg.to_city}
                        {leg.duration_hours != null ? ` · ${leg.duration_hours}h` : ''}
                      </p>
                    ) : null}
                    {leg.duration_note ? (
                      <p className="text-secondary-fixed-dim text-xs mt-1 italic">
                        {leg.duration_note}
                      </p>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          )}
          {logistics?.buffer_notes?.length ? (
            <ul className="mt-6 space-y-2 border-t border-on-primary/10 pt-4">
              {logistics.buffer_notes.map((n, i) => (
                <li key={i} className="text-on-primary-container text-xs italic">
                  {n}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      </div>
    </section>
  )
}
