interface SourcesBadgeProps {
  sources?: { chunk_id: string }[] | null
  chunksRetrieved?: number | null
  chunkIds?: string[] | null
  label?: string
}

export function SourcesBadge({
  sources,
  chunksRetrieved,
  chunkIds,
  label = 'Grounded',
}: SourcesBadgeProps) {
  const ids =
    chunkIds?.filter(Boolean) ??
    sources?.map((s) => s.chunk_id).filter(Boolean) ??
    []
  const count = chunksRetrieved ?? ids.length
  if (!count && ids.length === 0) {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 bg-surface-container-high text-on-surface-variant font-body text-[10px] uppercase tracking-widest rounded-sm">
        Parametric
      </span>
    )
  }

  return (
    <span
      className="inline-flex items-center gap-1 px-2 py-0.5 bg-primary/5 text-primary font-body text-[10px] uppercase tracking-widest rounded-sm"
      title={ids.length ? ids.join(', ') : undefined}
    >
      <span className="material-symbols-outlined text-[12px]">menu_book</span>
      {label}
      {count > 0 ? ` · ${count}` : ''}
      {ids.length > 0 && ids.length <= 3 ? (
        <span className="normal-case tracking-normal opacity-60 ml-1">
          {ids.map((id) => id.slice(0, 8)).join(' · ')}
        </span>
      ) : null}
    </span>
  )
}
