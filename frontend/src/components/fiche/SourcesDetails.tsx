import type { Fiche } from '../../lib/types'
import { Case, Repli, Ligne } from './formes'
import { FactNote } from './primitives'
import { referencesFiche } from './referencesFiche'

export function SourcesDetails({ f }: { f: Fiche }) {
  const references = referencesFiche(f)
  const points = [
    'Raccordements réels et accès à la parcelle à confirmer auprès des gestionnaires et sur place.',
    ...Object.values(f.couverture?.non_couvertes ?? {}).map(v => `${v} : couverture insuffisante pour conclure.`),
    f.viabilisation?.perimee ? 'Indicateur de viabilisation périmé.' : null,
    f.territoire_fiscal?.frr?.position === 'non_determine' ? 'Position dans le périmètre FRR non déterminée.' : null,
    /non vérifié/i.test(f.taxe_amenagement?.taux_communal_millesime ?? '') ? 'Maintien du taux communal d’aménagement à vérifier.' : null,
    f.surface_incertaine ? f.surface_incertaine_libelle || 'Surface de la parcelle incertaine.' : null,
  ].filter(Boolean)
  return <div className="fiche-section-stack">
    <Case titre="Points à confirmer"><ul className="section-points">{points.map((p, i) => <li key={i}>{p}</li>)}</ul></Case>
    <Repli label="Catalogue des sources des contrôles">
      {(f.data_sources ?? []).map((s, i) => <Case key={i} titre={s.nom}>
        <Ligne label="Fournisseur" valeur={s.fournisseur ?? 'Non renseigné'} />
        <Ligne label="Donnée / édition" valeur={s.millesime ?? 'Date de la donnée non établie'} />
        <Ligne label="Dernier import" valeur={s.date_import ? new Date(s.date_import).toLocaleDateString('fr-FR', { timeZone: 'Indian/Reunion' }) : 'Date d’import non enregistrée'} />
        {s.reference_url && /^https?:\/\//.test(s.reference_url) && <a className="text-mint text-sm hover:underline" href={s.reference_url} target="_blank" rel="noreferrer">Consulter la source ↗</a>}
        {s.fiabilite && <Ligne label="Suivi de la source" valeur={s.fiabilite} />}
        {s.categorie && <Ligne label="Domaine" valeur={s.categorie} />}
      </Case>)}
      {!f.data_sources?.length && <FactNote>Catalogue des sources indisponible. Consulter les références dans chaque section.</FactNote>}
    </Repli>
    {references.length > 0 && <Repli label="Références des données complémentaires">
      {references.map((r, i) => <Case key={i} titre={r.section}>
        <FactNote>{r.source}{r.millesime ? ` · ${r.millesime}` : ''}</FactNote>
      </Case>)}
    </Repli>}
    <Repli label="Comment lire la fiche">
      <p>Sourcé : information publiée dans une source identifiée. Estimé : résultat d’un calcul ou d’une détection. À confirmer : donnée indirecte, incomplète ou discordante. Non disponible : aucune conclusion possible.</p>
      <FactNote>Une absence de résultat n’est pas une preuve d’absence. Les références et les limites propres à chaque information restent accessibles dans sa section.</FactNote>
      <FactNote>La fiche suit les dernières données intégrées à LABUSE. Une actualisation de l’écran ne signifie pas qu’une nouvelle édition a été publiée ou importée par chaque fournisseur.</FactNote>
      <FactNote>La date de la donnée décrit son édition ou sa période de référence. La date d’import indique quand LABUSE l’a intégrée ; un import récent peut contenir des données anciennes. Certains imports ne portent que sur une commune ou quelques sociétés.</FactNote>
      {f.qualite_commune && <Repli label="Qualité statistique du classement">
        <FactNote>{f.qualite_commune.libelle}</FactNote>
        <Ligne label="Parcelles de l’échantillon" valeur={f.qualite_commune.echantillon.toLocaleString('fr-FR')} />
        {f.qualite_commune.taux_base_pct != null && <Ligne label="Taux de vente de référence" valeur={`${f.qualite_commune.taux_base_pct.toLocaleString('fr-FR')} %`} />}
        <FactNote>{f.qualite_commune.source}</FactNote>
      </Repli>}
    </Repli>
  </div>
}
