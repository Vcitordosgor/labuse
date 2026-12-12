"""Dates producteur vérifiées, sans modifier les dates d'import. Preuves dans artifacts."""
import json
from pathlib import Path
from labuse.db import session_factory
from sqlalchemy import text
p=Path('artifacts/verification-sources-20261205')
updates=[
('Géorisques — ICPE','Base ICPE au 03/12/2026 (dates par établissement)','2026-12-03','https://www.georisques.gouv.fr/risques/installations/donnees'),
('ABF / Monuments historiques','Export POP/Mérimée du 03/12/2026 (dates par notice)','2026-12-03','https://www.data.gouv.fr/datasets/5af120e5b595087cfabcde81/'),
('data.regionreunion.com — Potentiel foncier','Potentiel foncier Région — données du 03/07/2023','2023-07-03','https://data.regionreunion.com/api/explore/v2.1/catalog/datasets/potentiel-foncier'),
('Cartofriches (Cerema)','Export du 07/10/2026 ; API non datée (dates par site)',None,'https://www.data.gouv.fr/datasets/sites-references-dans-cartofriches'),
('SUP — assiettes GPU (API Carto)','Publications GPU 974 : 17/11/2017–01/09/2026 (actes variables)',None,'https://www.geoportail-urbanisme.gouv.fr/'),
('INPI RNE (dirigeants)','Registre continu — date de mise à jour par entreprise',None,'https://www.inpi.fr/ressources/formalites-dentreprises/acces-lapi-formalite-rne'),
('Géorisques — mouvements de terrain','Dates de mise à jour par événement (base évolutive)',None,'https://www.georisques.gouv.fr/risques/mouvements-de-terrain/donnees')]
with session_factory()() as s:
 old=[dict(r) for r in s.execute(text('select name,source_millesime,source_horizon_at,last_sync_at,documentation_url from data_sources where name=any(:n)'),{'n':[x[0] for x in updates]}).mappings()]
 (p/'catalogue-avant.json').write_text(json.dumps(old,ensure_ascii=False,indent=2,default=str))
 for name,mill,hor,url in updates:
  assert len(mill)<=64
  assert s.execute(text('update data_sources set source_millesime=:m,source_horizon_at=cast(:h as date),documentation_url=:u,updated_at=now() where name=:n'),{'n':name,'m':mill,'h':hor,'u':url}).rowcount==1
 new=[dict(r) for r in s.execute(text('select name,source_millesime,source_horizon_at,last_sync_at,documentation_url from data_sources where name=any(:n)'),{'n':[x[0] for x in updates]}).mappings()]
 assert {r['name']:r['last_sync_at'] for r in new}=={r['name']:r['last_sync_at'] for r in old}
 s.commit();(p/'catalogue-apres.json').write_text(json.dumps(new,ensure_ascii=False,indent=2,default=str))
print('7 références documentées ; dates d’import conservées séparément')
