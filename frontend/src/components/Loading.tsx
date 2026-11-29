import { useEffect, useState } from 'react'
import { BATTEMENT_IMAGES, plie } from '../lib/oiseau'

// CHARGEMENT-1 — L'UNIQUE indicateur de chargement de l'app. RETOUCHES-1129 (Vic) : c'est désormais
// l'OISEAU LABUSE qui bat des ailes sur place (même tracé et même pli d'aile que l'ouverture,
// lib/oiseau.ts), en menthe — il remplace les trois points. Deux variantes et RIEN d'autre :
//   • `inline`  — dans un bouton, une case, une ligne de texte (flux horizontal, hauteur de ligne).
//   • `bloc`    — centré dans un panneau vide le temps que la donnée arrive.
// Il ne s'affiche QUE si l'attente dépasse un court délai (300 ms par défaut) : les actions rapides
// ne clignotent pas. Il remplace tous les anciens indicateurs (spinners, « Chargement… » texte,
// squelettes gris) — un seul langage visuel. `Loading`/`Skeleton`/`Squelette` ne sont plus que des
// adaptateurs de compatibilité qui rendent CE composant (voir bas de fichier).

// Délai avant d'AFFICHER : le composant est monté quand l'attente commence et démonté quand elle
// finit. S'il est démonté avant `ms`, rien ne s'est jamais affiché (pas de clignotement). `ms=0`
// affiche tout de suite (cas rares où l'on veut un retour immédiat).
export function useDelai(ms = 300): boolean {
  const [pret, setPret] = useState(ms <= 0)
  useEffect(() => {
    if (ms <= 0) return
    const t = window.setTimeout(() => setPret(true), ms)
    return () => window.clearTimeout(t)
  }, [ms])
  return pret
}

export function Chargement({
  variant = 'bloc',
  label,
  className = '',
  accent = 'mint',
  delai = 300,
}: {
  variant?: 'inline' | 'bloc'
  label?: string
  className?: string
  // Les points sont menthe (le vert de marque) partout — SAUF le Copilote, dont l'attente prend le
  // mauve de marque (`ia`, = le bouton Envoyer, cp-ia) : sa surface EST mauve (COPILOTE-5, capture Vic).
  // 'courant' = la couleur du texte courant (points visibles DANS un bouton plein menthe/mauve).
  accent?: 'mint' | 'courant' | 'ia'
  delai?: number
}) {
  const pret = useDelai(delai)
  if (!pret) return null

  const tone = accent === 'courant' ? 'text-current' : accent === 'ia' ? 'text-cp-ia' : 'text-mint'
  const dots = <OiseauBat className={`${variant === 'inline' ? 'h-[11px]' : 'h-[18px]'} w-auto shrink-0 ${tone}`} />

  if (variant === 'inline') {
    // MINI-CORRECTIONS-2 (pt 12) — `accent='courant'` = chargement DANS un bouton plein (ex. « Calcul
    // de la zone… » sur le vert) : les points (bg-current) ET le label doivent prendre la COULEUR DU
    // TEXTE DU BOUTON (encre sombre), lisibles. Avant, le wrapper forçait `text-txt-mut` (gris) → gris
    // sur vert = illisible (bug Vic). On n'impose le gris que pour les autres accents (chargement
    // inline dans du texte neutre). L'état de chargement du Bouton (prop `loading`) passe par ici.
    const wrapTone = accent === 'courant' ? '' : 'text-txt-mut'
    return (
      <span className={`inline-flex items-center gap-2 align-middle ${wrapTone} ${className}`}
        role="status" aria-live="polite" aria-busy="true">
        {dots}
        {label && <span className="text-xs">{label}</span>}
      </span>
    )
  }

  return (
    <div className={`flex min-h-[48px] w-full flex-col items-center justify-center gap-2 py-3 text-txt-mut ${className}`}
      role="status" aria-live="polite" aria-busy="true">
      {dots}
      {label && <span className="text-xs">{label}</span>}
    </div>
  )
}

// RETOUCHES-1129 — l'oiseau qui bat des ailes sur place. Le cycle d'aile est joué par SMIL
// (<animate> sur `d`), supporté par tous les navigateurs ; « animations réduites » → oiseau immobile
// (la règle CSS .labuse-bat le fait respirer doucement à la place, cf. index.css).
function reduit(): boolean {
  return typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
}
export function OiseauBat({ className = 'h-[18px] w-auto' }: { className?: string }) {
  const fixe = reduit()
  return (
    <svg viewBox="0 -34 240 116" className={`labuse-bat ${className}`} fill="currentColor" aria-hidden data-oiseau-chargement="">
      <path d={plie(0)}>
        {!fixe && <animate attributeName="d" dur="0.42s" repeatCount="indefinite" values={BATTEMENT_IMAGES.join(';')} />}
      </path>
    </svg>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// Adaptateurs de compatibilité — tous les anciens points d'appel (≈ 90) continuent
// d'importer `Loading`/`Skeleton`/`Squelette`, mais rendent désormais le MÊME composant.
// Le nouveau code doit utiliser `Chargement`. `lignes`/`bloc`/`big` sont tolérés et ignorés
// (le dessin ne dépend plus du nombre de lignes : l'oiseau, point final).

export function Loading({ label, className = '' }:
  { label?: string; className?: string; big?: boolean }) {
  return <Chargement variant="inline" label={label} className={className} />
}

export function Skeleton({ className = '' }: { className?: string }) {
  return <Chargement variant="bloc" className={className} />
}

export function Squelette({ bloc: _bloc, className = '', label }:
  { lignes?: number; bloc?: boolean; className?: string; label?: string }) {
  return <Chargement variant="bloc" label={label} className={className} />
}
