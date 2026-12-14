// IMPLANTATION-4 — L'ÉCRAN D'ÉTUDE DANS DOCS. L'Étude de faisabilité a quitté les Outils ; elle s'ouvre
// en overlay plein écran (patron BilanEcran), monté au niveau App et piloté par le drapeau `etudeIdus`.
// Depuis la suite v4, l'écran est SANS CARTE : EtudeEcran n'est plus qu'une COQUILLE d'overlay (cadre +
// fermeture + Échap + pont Bilan). Tout l'écran (en-tête ← Fermer / Réinitialiser, configuration,
// scénarios, chiffres clés, PLAN MASSE DESSINÉ, sections) est rendu par le MÊME composant M22 en mode
// `embedded`, servi par la MÊME API (POST /modules/etude). Aucun second calcul. Entrées : 9e carte Docs,
// tuile fiche, pont Assemblage, et les anciens liens #m=programme (redirigés ici par App.tsx).
import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useApp } from '../../store/useApp'
import { EtudeV6 } from './EtudeV6'
import { getVoirieMarquage } from '../../lib/api'
import type { EtudeIn } from '../../lib/api'
import type { EtudeProgramme } from './M22Programme'
import { BilanEcran } from '../fiche/BilanEcran'

// ETUDE-V6 — l'overlay Docs monte le parcours en 3 étapes (EtudeV6). M22 reste pour son mode outil et
// ses tests. Lot B : le pont « Bilan de ce scénario » est recâblé depuis le RÉSULTAT (la variante
// affichée transmet son programme au Bilan existant — pas de refonte du Bilan).
export function EtudeEcran() {
  const etudeIdus = useApp((s) => s.etudeIdus)
  const etudeRouvrir = useApp((s) => s.etudeRouvrir)
  const fermerEtude = useApp((s) => s.fermerEtude)
  const [bilanProg, setBilanProg] = useState<EtudeProgramme | null>(null)
  // COCORICO-4 (lot M, temps 2) — parcelle marquée voirie/espace commun : l'étude n'est PAS calculée
  // d'emblée ; on affiche un message + « Calculer quand même ». `force` lève la garde (et retombe à
  // chaque changement d'assiette). La garde ne s'applique qu'à une assiette d'UNE parcelle.
  const [force, setForce] = useState(false)
  useEffect(() => { setForce(false) }, [etudeIdus])
  const soloIdu = etudeIdus && etudeIdus.length === 1 ? etudeIdus[0] : null
  const voirie = useQuery({
    queryKey: ['voirie', soloIdu], queryFn: () => getVoirieMarquage(soloIdu!),
    enabled: !!soloIdu && !force,
  })

  // Échap ferme. Le hook est inconditionnel ; il ne fait rien quand l'overlay est fermé.
  useEffect(() => {
    if (etudeIdus == null) return
    const h = (e: KeyboardEvent) => { if (e.key === 'Escape') fermerEtude() }
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [etudeIdus, fermerEtude])

  if (etudeIdus == null) return null

  const marquee = !force && voirie.data?.marquee === true

  return (
    <div data-etude-ecran className="fixed inset-0 z-50 overflow-auto bg-bg" onClick={fermerEtude}>
      <div className="mx-auto my-6 flex min-h-[calc(100vh-3rem)] max-w-[1400px] flex-col overflow-hidden rounded-lg border border-line bg-surface-1"
        onClick={(e) => e.stopPropagation()}>
        {marquee ? (
          /* COCORICO-4 (lot M, temps 2) — message « pas de calcul » + lien « Calculer quand même ». */
          <div data-etude-voirie className="flex flex-1 flex-col items-center justify-center gap-4 p-10 text-center">
            <button className="self-start text-sm text-txt-dim hover:text-txt" onClick={fermerEtude}>← Fermer</button>
            <div className="flex flex-col items-center gap-3">
              <svg viewBox="0 0 24 24" width="30" height="30" fill="none" stroke="#f59e0b" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M4 19 10 5M14 5l6 14M9 10h6M8 14h8" /></svg>
              <div style={{ fontSize: 18, fontWeight: 700 }}>{voirie.data?.motif ?? 'Parcelle de voirie ou d’espace commun'}</div>
              <div className="max-w-md text-sm text-txt-dim">{voirie.data?.phrase_potentiel ?? "Cette parcelle porte une voie ou un espace commun : aucun potentiel n'est chiffré."}</div>
              <button data-etude-forcer className="mt-2 rounded-md border border-mint px-4 py-2 text-sm font-semibold text-mint hover:bg-mint/10" onClick={() => setForce(true)}>
                Calculer quand même
              </button>
            </div>
          </div>
        ) : (
        /* clé = l'assiette : rouvrir sur une autre parcelle REMONTE le wizard (état neuf). */
        <EtudeV6 key={etudeIdus.join(',')} initialIdus={etudeIdus} rouvrir={(etudeRouvrir ?? undefined) as EtudeIn | undefined} onClose={fermerEtude} onBilan={setBilanProg} />
        )}
      </div>

      {/* Bilan de ce scénario — par-dessus l'Étude (son propre overlay). Le Bilan porte sur la 1ʳᵉ parcelle.
          OUTIL-ASSEMBLAGE-FIX-9 (LOT 7A) — assiette multi-parcelles : on passe le nombre pour que le Bilan
          DISE en tête qu'il porte sur la seule 1ʳᵉ parcelle, pas sur l'union des N. */}
      {bilanProg && etudeIdus[0] && (
        <div onClick={(e) => e.stopPropagation()}>
          <BilanEcran idu={etudeIdus[0]} depuisEtude={bilanProg} assembleDe={etudeIdus.length} onClose={() => setBilanProg(null)} />
        </div>
      )}
    </div>
  )
}
