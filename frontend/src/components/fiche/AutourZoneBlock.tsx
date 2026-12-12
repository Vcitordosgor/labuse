/**
 * fiche/AutourZoneBlock.tsx — RETIRÉ (fiches v9).
 *
 * Ce bloc déclenchait l'outil « Étude de zone » PAR RAYON (appel `etudeZone` à chaque changement de
 * rayon) directement depuis la fiche parcelle. La maquette v9 (planche Quartier) SUPPRIME ce bloc : la
 * fiche ne doit PLUS déclencher ce calcul. Seul subsiste le lien « Aller plus loin → Étude de zone »
 * dans la section Quartier (autour.tsx), qui ouvre l'outil sans rien calculer.
 *
 * Le composant est conservé comme coquille inerte (ne rend rien, n'appelle aucune API) afin de ne pas
 * casser un éventuel import résiduel. Il n'est plus monté par aucune section.
 */
export function AutourZoneBlock(_props: { idu: string }): null {
  return null
}
