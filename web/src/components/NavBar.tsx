import { Link } from 'react-router-dom'

interface NavBarProps {
  active?: 'home' | 'itinerary'
  onNewPlan?: () => void
}

export function NavBar({ active = 'home', onNewPlan }: NavBarProps) {
  return (
    <header className="bg-surface/80 backdrop-blur-md sticky top-0 z-50 border-b border-outline-variant/10">
      <div className="flex justify-between items-center w-full px-margin-mobile md:px-margin-desktop py-unit max-w-container-max mx-auto h-16">
        <Link to="/" className="font-display text-headline-md tracking-tighter text-primary">
          TravelAgent
        </Link>
        <nav className="hidden md:flex items-center gap-gutter">
          <Link
            to="/"
            className={`font-body text-label-caps uppercase tracking-[0.1em] transition-colors ${
              active === 'home'
                ? 'text-primary border-b border-primary pb-1'
                : 'text-on-surface-variant hover:text-primary'
            }`}
          >
            Plan
          </Link>
          <span
            className={`font-body text-label-caps uppercase tracking-[0.1em] ${
              active === 'itinerary'
                ? 'text-primary border-b border-primary pb-1'
                : 'text-on-surface-variant'
            }`}
          >
            Itinerary
          </span>
        </nav>
        {onNewPlan ? (
          <button
            type="button"
            onClick={onNewPlan}
            className="font-body text-label-caps uppercase tracking-[0.1em] border border-primary px-4 py-2 hover:bg-primary hover:text-white transition-all"
          >
            New plan
          </button>
        ) : (
          <Link
            to="/#planner"
            className="font-body text-label-caps uppercase tracking-[0.1em] border border-primary px-4 py-2 hover:bg-primary hover:text-white transition-all"
          >
            Plan trip
          </Link>
        )}
      </div>
    </header>
  )
}

export function Footer() {
  return (
    <footer className="bg-primary text-on-primary font-body text-label-caps uppercase tracking-[0.1em]">
      <div className="flex flex-col md:flex-row justify-between items-center w-full px-margin-mobile md:px-margin-desktop py-gutter max-w-container-max mx-auto min-h-[120px]">
        <div className="flex flex-col items-center md:items-start mb-8 md:mb-0">
          <div className="font-display text-headline-sm text-on-primary mb-2 normal-case tracking-tighter">
            TravelAgent
          </div>
          <span className="opacity-60">Curated precision · Multi-agent planning</span>
        </div>
        <div className="flex flex-wrap justify-center gap-gutter">
          <Link to="/" className="text-on-primary-container hover:text-secondary-fixed-dim opacity-80 hover:opacity-100">
            New plan
          </Link>
        </div>
      </div>
    </footer>
  )
}
