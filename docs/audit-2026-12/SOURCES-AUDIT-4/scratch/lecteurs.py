"""Carte grep des LECTEURS : pour chaque table/kind de réservoir, où le code la cite (fichier:ligne), par consommateur."""
import sys, os, re, json, subprocess, collections
ROOT = os.path.expanduser('~/Desktop/labuse-main')
sys.path.insert(0, ROOT + '/src')
from labuse.registre.tables import RESERVOIR_TABLES
tables = sorted({t for rt in RESERVOIR_TABLES.values() for t in rt.tables if t != 'spatial_layers'})
kinds = sorted({k for rt in RESERVOIR_TABLES.values() for k in rt.couches})
extra_kinds = ['ppr_etat', 'pylone', 'poste_transformation', 'tva_primo', 'zad', 'ens_preemption', 'safer_preemption', 'cdl_intervention', 'plu_lineaire_commercial', 'plu_repere_er', 'tri_zone', 'alea_inondation', 'alea_mvt']
kinds = sorted(set(kinds) | set(extra_kinds))
CATS = [
 ('tests', re.compile(r'^(tests/|frontend/src/.*\.test\.tsx?$|frontend/src/test/)')),
 ('ingestion', re.compile(r'^(src/labuse/ingestion/|src/labuse/connectors/|scripts/|src/labuse/cli\.py|src/labuse/jobs_impl\.py|src/labuse/jobs\.py|src/labuse/garde|src/labuse/bascule|src/labuse/injection)')),
 ('registre', re.compile(r'^src/labuse/(registre/|circuit_|sources_catalog|etats_sources|millesime_source|couverture\.py|fraicheur_caches|controle_millesime|deps_servies|manifeste|coherence|verite|chasse|golden)')),
 ('fiche_commune', re.compile(r'^(src/labuse/api/fiche_commune\.py|src/labuse/api/comparateur\.py|src/labuse/api/exposition_commune\.py|src/labuse/communes\.py|src/labuse/marche_dvf_commune\.py|src/labuse/registre/moteurs/commune\.py|frontend/src/components/outils/Communes|frontend/src/components/compare/|frontend/src/components/contexte/)')),
 ('couches_carte', re.compile(r'^(src/labuse/api/couches_tuyau\.py|src/labuse/api/tiles\.py|src/labuse/api/ortho|src/labuse/couche_intersection\.py|src/labuse/echeances_couches\.py|frontend/src/components/map/)')),
 ('filtres', re.compile(r'^(src/labuse/filtres/|frontend/src/components/panel/|src/labuse/api/recherche\.py|src/labuse/api/nl_)')),
 ('exports', re.compile(r'^(src/labuse/exports/|src/labuse/api/dossier\.py|src/labuse/api/export|src/labuse/api/pdf_premium\.py|src/labuse/api/pre_dossier\.py|src/labuse/flash/|src/labuse/api/blocs_documents\.py|src/labuse/api/documents|src/labuse/bilan/|frontend/src/components/documents/)')),
 ('copilote', re.compile(r'^(src/labuse/copilote_v2/|src/labuse/api/copilote_v2\.py|src/labuse/api/fiche_ask\.py|src/labuse/api/assistant\.py|src/labuse/ai/|src/labuse/api/ia\.py|src/labuse/api/traducteur\.py|frontend/src/components/copilote/)')),
 ('radar_veille', re.compile(r'^(src/labuse/pige/|src/labuse/alertes|src/labuse/api/events\.py|src/labuse/veille|src/labuse/john/|src/labuse/api/veille_promoteurs\.py|frontend/src/components/radar/|src/labuse/candidat_nuit|src/labuse/plu/veille|src/labuse/api/john\.py)')),
 ('scoring', re.compile(r'^(src/labuse/scoring/|src/labuse/ml/|src/labuse/cascade/)')),
 ('faisabilite', re.compile(r'^(src/labuse/faisabilite/|src/labuse/implantation/|src/labuse/capacite_max\.py|src/labuse/amenagement\.py|src/labuse/plu/)')),
 ('outils', re.compile(r'^(src/labuse/api/modules\.py|src/labuse/api/moteurs\.py|src/labuse/gabarit/|src/labuse/assemblage\.py|src/labuse/taxe_amenagement\.py|src/labuse/blocs\.py|src/labuse/api/division_review\.py|src/labuse/api/vefa\.py|src/labuse/api/mon_secteur\.py|src/labuse/api/rarete\.py|src/labuse/api/relief\.py|src/labuse/api/plan_situation\.py|src/labuse/courrier|src/labuse/estimation_prix\.py|src/labuse/api/gabarit\.py|src/labuse/api/promo\.py|src/labuse/api/projets\.py|src/labuse/api/carnet\.py|src/labuse/piscines|src/labuse/solaire|src/labuse/territoire_fiscal|src/labuse/loyers\.py|src/labuse/dvf_|src/labuse/marche_service\.py|src/labuse/anc_service\.py|frontend/src/components/outils/|frontend/src/components/analyse/|frontend/src/components/projets/|frontend/src/components/crm/)')),
 ('dashboard_admin', re.compile(r'^(src/labuse/api/dashboard\.py|src/labuse/api/ops\.py|src/labuse/api/sante\.py|src/labuse/api/accueil\.py|src/labuse/ops|src/labuse/cockpit|frontend/src/components/admin/|frontend/src/components/sources/)')),
 ('fiche_parcelle', re.compile(r'^(src/labuse/api/app\.py|src/labuse/bati\.py|src/labuse/faits_parcelle\.py|src/labuse/api/fiche_blocs3\.py|src/labuse/api/servitudes\.py|src/labuse/api/risques_arbitrage\.py|src/labuse/api/voisinage\.py|src/labuse/api/site_voisinage\.py|src/labuse/api/marche_bloc\.py|src/labuse/api/scoreur\.py|src/labuse/api/enrichment\.py|src/labuse/api/served_cascade\.py|src/labuse/api/anti_fiche\.py|src/labuse/registre/moteurs/parcelle\.py|frontend/src/components/fiche/|src/labuse/cadastre_disparue\.py|src/labuse/api/resume\.py)')),
]
def cat(path):
    for c, rx in CATS:
        if rx.search(path): return c
    return 'autre'
def grep(pattern, fixed=False):
    cmd = ['grep', '-rn', '-I', '--exclude-dir=__pycache__', '--exclude-dir=node_modules', '--exclude-dir=.git', '--include=*.py', '--include=*.ts', '--include=*.tsx', '--include=*.sql', '--include=*.yaml', '--include=*.yml', '--include=*.json', '-E', pattern, 'src', 'frontend/src', 'scripts', 'config', 'tests']
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    out = []
    for line in r.stdout.splitlines():
        m = re.match(r'^([^:]+):(\d+):(.*)$', line)
        if m: out.append((m.group(1), int(m.group(2)), m.group(3).strip()[:140]))
    return out
res = {}
for t in tables:
    hits = grep(r'\b' + re.escape(t) + r'\b')
    bycat = collections.defaultdict(list)
    for f, n, s in hits: bycat[cat(f)].append((f, n, s))
    res['table:' + t] = {c: v for c, v in bycat.items()}
for k in kinds:
    hits = grep(r"(['\"]" + re.escape(k) + r"['\"]|kind\s*=\s*'" + re.escape(k) + r"'|couche_" + re.escape(k) + r"\b)")
    bycat = collections.defaultdict(list)
    for f, n, s in hits: bycat[cat(f)].append((f, n, s))
    res['kind:' + k] = {c: v for c, v in bycat.items()}
json.dump(res, open('lecteurs.json', 'w'), ensure_ascii=False)
with open('lecteurs.txt', 'w') as w:
    for tok, bycat in res.items():
        w.write(f"=== {tok}  total={sum(len(v) for v in bycat.values())}  " + " ".join(f"{c}={len(v)}" for c, v in sorted(bycat.items())) + "\n")
        for c, v in sorted(bycat.items()):
            if c in ('tests',): continue
            for f, n, s in v[:3]:
                w.write(f"    [{c}] {f}:{n}  {s}\n")
print(len(res))
