interface ErrorStateProps {
  message?: string
  onRetry: () => void
}

export function ErrorState({ message, onRetry }: ErrorStateProps) {
  return (
    <section className="relative z-10 w-full max-w-2xl px-margin-mobile text-center py-20 mx-auto">
      <div className="mb-12 flex justify-center">
        <div className="relative w-48 h-48 border border-primary/10 rounded-full flex items-center justify-center overflow-hidden bg-surface-container-low">
          <div
            className="absolute inset-0 opacity-10"
            style={{
              backgroundImage:
                'radial-gradient(circle at 2px 2px, #030513 1px, transparent 0)',
              backgroundSize: '24px 24px',
            }}
          />
          <span className="material-symbols-outlined text-[48px] text-primary relative z-10">
            route
          </span>
          <div className="absolute w-24 h-px bg-error rotate-45 top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 opacity-40" />
        </div>
      </div>
      <h1 className="font-display text-display-lg-mobile md:text-display-lg text-primary mb-6">
        No path found
      </h1>
      <div className="max-w-md mx-auto mb-10">
        <p className="font-body text-body-lg text-on-surface-variant leading-relaxed">
          {message ||
            "The agents couldn't complete a plan that meets all your constraints. Try adjusting the request and run again."}
        </p>
      </div>
      <button
        type="button"
        onClick={onRetry}
        className="bg-primary text-on-primary px-8 py-4 rounded-lg font-body text-label-caps uppercase tracking-[0.1em] hover:bg-primary/90 transition-all flex items-center gap-2 mx-auto"
      >
        Adjust request
        <span className="material-symbols-outlined text-[18px]">tune</span>
      </button>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-gutter mt-16 text-left">
        {[
          {
            icon: 'event',
            title: 'Broaden scope',
            body: 'Fewer hard constraints often unlock better city splits and stay areas.',
          },
          {
            icon: 'commute',
            title: 'Fewer cities',
            body: 'Packing many cities into a short trip stresses logistics and budget.',
          },
          {
            icon: 'payments',
            title: 'Flex budget',
            body: 'Surface overages as trade-offs rather than forcing an impossible ceiling.',
          },
        ].map((hint) => (
          <div
            key={hint.title}
            className="bg-surface-container-low p-gutter rounded-lg border border-primary/5"
          >
            <span className="material-symbols-outlined text-primary mb-4 block">{hint.icon}</span>
            <h3 className="font-display text-headline-sm text-primary mb-2">{hint.title}</h3>
            <p className="font-body text-body-md text-on-surface-variant">{hint.body}</p>
          </div>
        ))}
      </div>
    </section>
  )
}
