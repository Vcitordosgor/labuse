import { Vigilance } from './primitives'

// RETOURS-1216 (a) — la réponse faisabilité porte des avertissements (`capacite.avertissements`) ;
// ceux qui commencent par « hauteur à vérifier » (ex. AP0762 : bande de 50 m de la liaison
// RN1E–Moulin Joli non cartographiée) n'étaient affichés nulle part sur la fiche. On les montre
// sous la capacité du bloc Potentiel, avec le filet de vigilance existant (ambre).
export const hauteursAVerifier = (avertissements?: unknown): string[] =>
  Array.isArray(avertissements)
    ? avertissements.filter((a): a is string => typeof a === 'string' && /^\s*hauteur\s+à\s+vérifier/i.test(a))
    : []

const majuscule = (t: string) => t.trim().replace(/^./, (c) => c.toUpperCase())

export function HauteurAVerifierPotentiel({ avertissements }: { avertissements?: unknown }) {
  const liste = hauteursAVerifier(avertissements)
  if (!liste.length) return null
  return (
    <div data-hauteur-a-verifier-potentiel>
      {liste.map((a) => <Vigilance key={a} title={majuscule(a)} />)}
    </div>
  )
}
