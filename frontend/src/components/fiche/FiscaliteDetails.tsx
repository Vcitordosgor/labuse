import type { Fiche } from '../../lib/types'
import { useApp } from '../../store/useApp'
import { Case, Ligne, Repli, AllerPlusLoin } from './formes'
import { FactNote } from './primitives'
import { TaxeAmenagementBlock } from './constructibilite'

export function FiscaliteDetails({ f, idu }: { f: Fiche; idu: string }) {
  const fiscal = f.fiscalite, ter = f.territoire_fiscal, ta = f.taxe_amenagement
  const taux = (n: number | null | undefined) => n == null ? 'Non renseigné' : `${n.toLocaleString('fr-FR', { maximumFractionDigits: 4 })} %`
  return <div className="fiche-section-stack">
    <Case titre="Taxes foncières">
      <Ligne label="Non bâti · commune" valeur={taux(fiscal?.tfpnb_commune_pct)} />
      <Ligne label="Non bâti · intercommunalité" valeur={taux(fiscal?.tfpnb_epci_pct)} />
      <Ligne label="Bâti · commune" valeur={taux(fiscal?.tfpb_commune_pct)} />
      <Ligne label="TEOM" valeur={taux(fiscal?.teom_pct)} />
      <FactNote>{fiscal?.millesime} · Taux de référence, pas un montant à payer. L’assiette et les exonérations dépendent du bien.</FactNote>
      {fiscal?.perime && <p className="section-reserve">Référence fiscale ancienne : taux à confirmer.</p>}
    </Case>
    {ta ? <Case titre="Taxe d’aménagement">
      <Ligne label="Part communale publiée" valeur={taux(ta.taux_communal_pct)} />
      <Ligne label="Part départementale fournie" valeur={taux(ta.taux_departemental_pct)} />
      <Ligne label="Montant du projet" valeur={ta.total_eur == null ? 'Non calculé' : `${ta.total_eur.toLocaleString('fr-FR', { maximumFractionDigits: 2 })} €`} />
      {(ta.taux_communal_perime || ta.taux_communal_manquant || /non vérifié/i.test(ta.taux_communal_millesime ?? '')) && <p className="section-reserve">Taux communal à confirmer. {ta.taux_communal_millesime}</p>}
      <Repli label="Calcul, assiette et exonérations"><TaxeAmenagementBlock t={ta} /></Repli>
    </Case> : <FactNote>Taxe d’aménagement non renseignée.</FactNote>}
    <Repli label="Zonages, périmètres et dispositifs">
      {ter ? <div className="fiche-section-stack" data-territoire-fiscal>
        {ter.perimetres?.map((p, i) => <Case key={i} titre={p.libelle}>
          {p.derive && <FactNote>Périmètre estimé</FactNote>}<p>{p.detail}</p><FactNote>{p.source}</FactNote>
        </Case>)}
        {([['ZFANG', ter.zfang], ['FRR', ter.frr]] as const).map(([label, d]) => d && <Case key={label} titre={label}>
          <p>{d.libelle}</p><FactNote>{d.source_ref} · <a href={d.lien} target="_blank" rel="noreferrer">Lire le texte ↗</a></FactNote>
        </Case>)}
        {ter.dispositifs_dom?.map((d, i) => <Case key={i} titre={d.libelle}><p>{d.detail}</p><FactNote>{d.source}</FactNote></Case>)}
        <FactNote>Un dispositif territorial n’établit pas à lui seul l’éligibilité de ce bien ou de son acquéreur.</FactNote>
      </div> : <FactNote>Dispositifs non renseignés.</FactNote>}
    </Repli>
    <Repli label="Autres taux, sources et conditions">
      <Ligne label="Taxe foncière bâti · EPCI" valeur={taux(fiscal?.tfpb_epci_pct)} />
      {fiscal?.lignes?.map((l, i) => <p key={i} data-tf-ligne>{l.ligne}</p>)}
      {fiscal && <FactNote>{fiscal.source} · {fiscal.millesime}{fiscal.maj_at ? ` · mise à jour ${fiscal.maj_at}` : ''}</FactNote>}
      {ter?.avertissement && <FactNote>{ter.avertissement}</FactNote>}
    </Repli>
    {ta && <AllerPlusLoin outils={[{ titre: 'Simuler la taxe d’aménagement', sous: 'Calculer le montant pour un projet', data: 'taxe-amenagement-outil', onClick: () => { const s = useApp.getState(); s.setParcelPrefill(idu); s.setModule('taxe-amenagement') } }]} />}
  </div>
}
