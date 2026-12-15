import type { ParkingSecteur } from '../../../lib/api'

export function PlansStationnement({ secteur, plan, alternative }: {
  secteur: string; plan: ParkingSecteur; alternative?: string
}) {
  if (!plan.niveaux.length) return null
  return <details className="mt-2 border-t border-line pt-2 text-sm">
    <summary className="cursor-pointer text-mint">
      {secteur} · Voir les places par niveau
      {alternative && <span className="ml-3 text-xs">{alternative}</span>}
    </summary>
    <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
      {plan.niveaux.map(n => {
        const nom = n.niveau === 0 ? 'Sol' : 'R−' + Math.abs(n.niveau)
        const titre = nom + ' · ' + n.nombre + (n.nombre === 1 ? ' place' : ' places')
        return <figure key={nom}>
          <figcaption className="mb-1 font-medium">{titre}</figcaption>
          <svg role="img" aria-label={secteur + ' · ' + titre} viewBox={plan.cadre}
            className="h-56 w-full rounded bg-[#f7faf9]" fillRule="evenodd" strokeWidth={0.1}>
            <path d={plan.terrain} fill="#ffffff" stroke="#304655" strokeWidth={0.22} />
            <path d={n.dalle} fill="#e1ebe9" stroke="#637776" />
            <path d={n.allees} fill="#b5c3cb" />
            <path d={n.places} fill="#95decd" stroke="#066557" strokeWidth={0.15} />
            <path d={plan.bati} fill="none" stroke="#334359" strokeDasharray=".6 .35" strokeWidth={0.18} />
          </svg>
        </figure>
      })}
    </div>
    <p className="my-2 text-xs">Places en vert, allées en gris, bâtiment en pointillé. Accès et manœuvres à confirmer.
      {plan.niveaux.some(n => n.niveau === -2) && ' Liaison au second niveau non démontrée.'}</p>
  </details>
}
