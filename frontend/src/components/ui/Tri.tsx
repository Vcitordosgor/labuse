// DA-FIX-3 Lot 3 (DA-027) — LE composant de tri unique (en-tête de liste).
// Groupe de boutons de tri ; le bouton actif est en vert opaque (flèche ▲▼ portée par `suffix`).
// La logique de sens (inversion surface…) reste au caller, qui fournit `isActive` et `suffix`.
export interface TriOption { key: string; label: string; suffix?: string }

export function Tri({ options, isActive, onSelect, className = '', compact = false }: {
  options: TriOption[]
  isActive: (key: string) => boolean
  onSelect: (key: string) => void
  className?: string
  // RETOUCHES-1129 (n° 76) — variante COMPACTE (un seul tri discret en tête de liste) : 24 px, texte 10,5 px.
  compact?: boolean
}) {
  return (
    <div className={`inline-flex flex-wrap items-center gap-0.5 rounded-md border border-line-2 bg-surface-2 ${compact ? 'p-px' : 'p-0.5'} ${className}`.trim()}>
      {options.map((o) => {
        const a = isActive(o.key)
        return (
          <button key={o.key} type="button" data-sort={o.key} onClick={() => onSelect(o.key)}
            className={`${compact ? 'h-6 px-2 text-[10.5px]' : 'h-7 px-3 text-[11px]'} rounded-md leading-none transition-colors duration-quick focus-visible:outline-none ${
              a ? 'bg-mint font-semibold text-mint-on' : 'text-txt-mut hover:bg-surface-3 hover:text-txt'}`}>
            {o.label}{o.suffix ?? ''}
          </button>
        )
      })}
    </div>
  )
}

export default Tri
