// COCORICO-1 (reprise, pt 2) — bouton « Exporter en Excel » des listes (Liste brute / Analyse LABUSE).
// Au-delà du plafond serveur (EXPORT_CAP = 3 000 lignes), l'export n'est JAMAIS tronqué en silence :
// le bouton dit « Exporter les 3 000 premières » et une ligne dessous explique comment tout exporter.
// Sous le plafond, rien ne change (« Exporter en Excel »). Le fichier est nommé par le serveur.
import { EXPORT_CAP, telechargerFichier } from '../../lib/api'

const nfFr = (n: number) => n.toLocaleString('fr-FR')

export function ExportExcelButton({ href, total }: { href: string; total: number | null | undefined }) {
  const depasse = total != null && total > EXPORT_CAP
  return (
    <div className="flex shrink-0 flex-col items-end gap-0.5">
      <button data-export-liste data-export-tronque={depasse ? 'true' : undefined}
        onClick={() => telechargerFichier(href)}
        title="Télécharger la liste en Excel (.xlsx)"
        className="inline-flex items-center gap-1 rounded-ctl border border-mint/40 px-2 py-0.5 text-[10.5px] font-medium text-mint hover:bg-mint/10">
        {depasse ? `Exporter les ${nfFr(EXPORT_CAP)} premières` : 'Exporter en Excel'}
      </button>
      {depasse && (
        <span data-export-plafond className="max-w-[220px] text-right text-[9.5px] leading-snug text-txt-dim">
          La liste dépasse {nfFr(EXPORT_CAP)} parcelles : affinez les filtres pour tout exporter.
        </span>
      )}
    </div>
  )
}
