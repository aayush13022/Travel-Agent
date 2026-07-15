import { useCallback, useEffect, useRef, useState } from 'react'
import { getRun, getRunStatus, startPlan } from './api/client'
import type { RunDetailResponse, RunStatus } from './api/types'
import { ErrorState } from './components/ErrorState'
import { ItineraryView } from './components/ItineraryView'
import { Footer, NavBar } from './components/NavBar'
import { RequestForm } from './components/RequestForm'
import { RunStatusView } from './components/RunStatus'

type View = 'compose' | 'progress' | 'result' | 'error'

const HERO_IMAGE =
  'https://lh3.googleusercontent.com/aida-public/AB6AXuB-MeY6kf-cY_eS25qoBAuCjXhEd9ni5kO0DpsY-8r-WbkXUGvFYkavdt-UKly4L90-fIAci-Urn10gjUFtRQk7lOThSXmvcRT2zb33ibb9VNbj1IIaJ4rJts6W5cUBXNkmVWl61EP0Ie1ApVADNAme_H_tFJ72Et1omuHzB32UjVLL2H41NLBK3v_b9YhBh_3DYRUjbDxCtgeFc191oIkD5bwZ8jYqhfFGFREaEFJy6ei4pnpTM0D4bA'

const DESK_IMAGE =
  'https://lh3.googleusercontent.com/aida-public/AB6AXuCEqbxrLZD8h3bBzsdsXWOw5THB9xK_U5RhRGkQteZUHsOGC-XXxitHYrRYMcC9WkgdJ-fTI-YbmaWXHANXfA2I19-UPfRyUx3m4cbHI5siPzU-41PT6dKmgjIDytKMUsfy3F9GtB-bsTMyHIOeYnvEDU6Gx4puzR3Aqr9-LezqENI7yNo8uKXyCYlu_Obwt9VRFKhzDbNCuYyXqP_9x9pLamu99E1p-gR2odhN-dIup9fIA6gtxpqw_A'

const TERMINAL: RunStatus[] = ['approved', 'failed']

export default function App() {
  const [view, setView] = useState<View>('compose')
  const [status, setStatus] = useState<RunStatus>('parsing')
  const [run, setRun] = useState<RunDetailResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [degraded, setDegraded] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const pollRef = useRef<number | null>(null)

  const stopPolling = useCallback(() => {
    if (pollRef.current != null) {
      window.clearInterval(pollRef.current)
      pollRef.current = null
    }
  }, [])

  useEffect(() => () => stopPolling(), [stopPolling])

  const reset = () => {
    stopPolling()
    setView('compose')
    setStatus('parsing')
    setRun(null)
    setError(null)
    setDegraded(false)
    setSubmitting(false)
  }

  async function handleSubmit(request: string) {
    setSubmitting(true)
    setError(null)
    setRun(null)
    setView('progress')
    setStatus('parsing')
    try {
      const started = await startPlan(request)
      setStatus(started.status)
      setDegraded(started.degraded_persistence)

      stopPolling()
      pollRef.current = window.setInterval(async () => {
        try {
          const s = await getRunStatus(started.run_id)
          setStatus(s.status)
          setDegraded(s.degraded_persistence)
          if (TERMINAL.includes(s.status) || s.status === 'needs_revision') {
            // Keep polling through needs_revision until approved/failed
          }
          if (s.status === 'approved' || s.status === 'failed') {
            stopPolling()
            const detail = await getRun(started.run_id)
            setRun(detail)
            setDegraded(detail.degraded_persistence)
            if (s.status === 'failed' || detail.error) {
              setError(detail.error || s.error || 'Planning failed')
              setView('error')
            } else {
              setView('result')
            }
          }
        } catch (err) {
          stopPolling()
          setError(err instanceof Error ? err.message : 'Failed to poll run status')
          setView('error')
        }
      }, 1200)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start planning')
      setView('error')
    } finally {
      setSubmitting(false)
    }
  }

  function copyMarkdown() {
    if (run?.markdown) {
      void navigator.clipboard.writeText(run.markdown)
    }
  }

  return (
    <div className="min-h-screen flex flex-col bg-surface text-on-surface font-body">
      <NavBar
        active={view === 'result' ? 'itinerary' : 'home'}
        onNewPlan={view !== 'compose' ? reset : undefined}
      />

      {view === 'compose' && (
        <>
          <section className="relative h-screen w-full flex flex-col justify-end overflow-hidden">
            <div className="absolute inset-0 z-0">
              <div
                className="absolute inset-0 bg-cover bg-center"
                style={{ backgroundImage: `url('${HERO_IMAGE}')` }}
              />
              <div className="absolute inset-0 dusk-gradient" />
              <div className="absolute inset-0 grain-overlay" />
            </div>
            <div className="relative z-10 w-full max-w-container-max mx-auto px-margin-mobile md:px-margin-desktop pb-24 md:pb-32">
              <div className="max-w-3xl">
                <h1 className="font-display text-display-lg-mobile md:text-display-lg text-white mb-6">
                  From a single wish to a validated journey.
                </h1>
                <p className="font-body text-body-lg text-white/80 mb-10 max-w-xl">
                  Specialized agents collaborate to build grounded, budget-aware itineraries
                  tailored to your rhythm.
                </p>
                <a
                  href="#planner"
                  className="inline-flex items-center gap-4 bg-primary text-white font-body text-label-caps uppercase tracking-[0.1em] px-8 py-5 hover:bg-secondary transition-all duration-500 group"
                >
                  Plan my trip
                  <span className="material-symbols-outlined group-hover:translate-x-1 transition-transform">
                    arrow_downward
                  </span>
                </a>
              </div>
            </div>
          </section>

          <section className="py-32 bg-surface">
            <div className="max-w-container-max mx-auto px-margin-mobile md:px-margin-desktop">
              <div className="grid grid-cols-1 md:grid-cols-12 gap-gutter">
                <div className="md:col-span-4 mb-12 md:mb-0">
                  <span className="font-body text-label-caps uppercase tracking-[0.1em] text-secondary block mb-4">
                    The canvas
                  </span>
                  <h2 className="font-display text-headline-md text-primary mb-6">
                    Tell us where your mind is wandering.
                  </h2>
                  <p className="text-on-surface-variant font-body text-body-md max-w-xs">
                    Be as specific or as vague as you like. Our system transforms prose into
                    precision.
                  </p>
                </div>
                <div className="md:col-span-8">
                  <RequestForm onSubmit={handleSubmit} disabled={submitting} />
                </div>
              </div>
            </div>
          </section>

          <section className="pb-32 bg-surface">
            <div className="max-w-container-max mx-auto px-margin-mobile md:px-margin-desktop">
              <div className="w-full h-[50vh] overflow-hidden relative mb-16">
                <div
                  className="absolute inset-0 bg-cover bg-center"
                  style={{ backgroundImage: `url('${DESK_IMAGE}')` }}
                />
              </div>
              <div className="flex flex-col md:flex-row justify-between gap-gutter">
                <div className="max-w-lg">
                  <h3 className="font-display text-headline-sm text-primary mb-6 italic">
                    “Travel is not a checklist, but a dialogue between the traveler and the
                    destination.”
                  </h3>
                </div>
                <div className="max-w-md">
                  <p className="text-on-surface-variant font-body text-body-md mb-6 leading-relaxed">
                    We prioritize the in-between moments—the quiet alley in Higashiyama, the
                    local breakfast on a Tsukiji side-street—grounded in curated knowledge and
                    checked by a review agent before it reaches you.
                  </p>
                </div>
              </div>
            </div>
          </section>
          <Footer />
        </>
      )}

      {view === 'progress' && (
        <main className="min-h-[calc(100vh-160px)] flex items-center justify-center relative overflow-hidden dusk-bg flex-grow">
          <div className="absolute inset-0 grain-overlay" />
          <RunStatusView status={status} degraded={degraded} />
        </main>
      )}

      {view === 'result' && run && (
        <>
          <ItineraryView run={run} onCopyMarkdown={copyMarkdown} onNewPlan={reset} />
          <Footer />
        </>
      )}

      {view === 'error' && (
        <main className="flex-grow flex flex-col items-center justify-center relative overflow-hidden py-16">
          <ErrorState message={error ?? undefined} onRetry={reset} />
        </main>
      )}
    </div>
  )
}
