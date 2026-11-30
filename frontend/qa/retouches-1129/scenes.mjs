// RETOUCHES-1129 — scènes de capture (une par écran retouché). Chaque scène reçoit `t`
// (go, mod, view, wait, shot, page). Les sélecteurs visent des attributs stables (data-*).
const PANEL = 'aside'

async function ralentir(page, motif, ms) {
  await page.route(motif, async (r) => { await new Promise((ok) => setTimeout(ok, ms)); await r.continue().catch(() => {}) })
}

export const SCENES = {
  // Chantier 1 — l'indicateur de chargement (liste des communes du PLU ralentie 8 s)
  async chargement(t) {
    await ralentir(t.page, '**/communes**', 8000)
    await t.go('')
    await t.mod('plu'); await t.wait(1200)
    await t.shot('T1-chargement-plu', PANEL)
    await t.page.unroute('**/communes**')
  },
  async listesBlocs(t) {
    await t.go('')
    await t.mod('blocs-fonciers'); await t.wait(3000)
    const trig = t.page.locator('[data-lselect]').first()
    // avant : <select> natif — sa liste système n'est pas dessinée dans la page (capture = déclencheur)
    if (await trig.count()) { await trig.click(); await t.wait(500) }
    else await t.page.locator('[data-blocs-commune]').first().click().catch(() => {})
    await t.shot('T2-liste-blocs-commune')
  },
  // Chantier 3 — « Toute l'île » (Veille promoteurs : liste Commune ; filtres de l'Analyse)
  async touteIle(t) {
    await t.go('#m=veille-promoteurs'); await t.wait(3000)
    await t.page.locator('[data-scan-porte="operations"]').first().click(); await t.wait(3500)
    await t.shot('T3-veille-commune', 'aside')
  },
  // Chantier 4 — espace Retour → titre (en-tête du PLU)
  async retour(t) {
    await t.go('')
    await t.mod('plu'); await t.wait(2500)
    await t.page.setViewportSize({ width: 1440, height: 900 })
    const h = t.page.locator('aside').first()
    const box = await h.boundingBox()
    if (box) await t.page.screenshot({ path: t.chemin('T4-retour-titre-plu'), clip: { x: box.x, y: box.y, width: box.width, height: 170 } })
    console.log('   T4-retour-titre-plu')
  },
  // PLU — n° 4 (pastille au survol), 5 (sous-textes des deux cartes), 10 (exemples cliquables)
  async plu(t) {
    await t.go('')
    await t.mod('plu'); await t.wait(3000)
    await t.page.locator('[data-plu-commune="97410"]').first().hover(); await t.wait(400)
    await t.shot('A04-plu-pastille-survol', 'aside')
    await t.page.locator('[data-plu-commune="97404"]').first().click(); await t.wait(2500)
    await t.shot('A05-plu-cartes-choix', 'aside')
    await t.page.locator('[data-plu-rechercher]').first().click(); await t.wait(1500)
    await t.shot('A10-plu-recherche-exemples', 'aside')
  },
  // Permis — n° 16 (« Non géocodés » reste sur une ligne une fois choisi)
  async permis(t) {
    await t.go('')
    await t.mod('permis'); await t.wait(3500)
    const tog = t.page.locator('[data-permis-bloc-toggle="affiner"]').first()
    if (await tog.count()) { await tog.click(); await t.wait(800) }
    await t.page.locator('[data-permis-geo="nongeo"]').first().click(); await t.wait(1500)
    await t.shot('A16-permis-non-geocodes', '[data-permis-bloc="affiner"]')
  },
  // Communes — n° 27 (tuile Changements de propriétaires) et n° 21 (Évolution du marché : une ligne)
  async communes(t) {
    await t.go('')
    await t.mod('communes'); await t.wait(2500)
    await t.shot('A27-communes-tuiles', 'aside')
    await t.page.locator('[data-communes-porte="evolution"]').first().click(); await t.wait(5000)
    const box = await t.page.locator('[data-evolution-table-panel] .floating').first().boundingBox()
    if (box) await t.page.screenshot({ path: t.chemin('A21-evolution-marche-entete'), clip: { x: box.x, y: box.y, width: box.width, height: 130 } })
    console.log('   A21-evolution-marche-entete')
  },
  // Scan patrimoine — n° 28 (texte d'exemple du champ)
  async scan(t) {
    await t.go('')
    await t.mod('patrimoine'); await t.wait(2500)
    await t.page.locator('[data-scan-porte="proprietaire"]').first().click(); await t.wait(1500)
    await t.shot('A28-scan-champ', 'aside')
  },
  // Remonter le temps — n° 54 (texte d'exemple du champ) et n° 79 (liste de la carte 2025 → 1950)
  async temps(t) {
    await t.go('')
    await t.mod('temps'); await t.wait(2500)
    await t.shot('A54-temps-champ', 'aside')
  },
  async fonds(t) {
    await t.go('')
    await t.page.locator('button[aria-label^="Fond de plan"]').first().click({ timeout: 8000 }); await t.wait(700)
    await t.shot('A79-temps-liste-carte', '.floating')
  },
  // Veille promoteurs — n° 38 (filtre à l'année), n° 43 (carte sans frise), n° 32 (bloc admin retiré)
  async veille(t) {
    await t.go('#m=veille-promoteurs'); await t.wait(3000)
    await t.page.locator('[data-scan-porte="operations"]').first().click(); await t.wait(4000)
    await t.shot('A38-veille-filtres', 'aside')
    await t.page.locator('[data-vp-promoteur-toggle]').first().click(); await t.wait(2500)
    await t.page.locator('[data-vp-patrimoine]').first().scrollIntoViewIfNeeded().catch(() => {})
    await t.wait(800)
    await t.shot('A43-veille-carte', '[data-vp-promoteur]')
  },
  async veilleStrict(t) {
    await t.go('')
    await t.mod('patrimoine'); await t.wait(2500)
    await t.page.locator('[data-scan-porte="proprietaire"]').first().click(); await t.wait(1500)
    await t.page.locator('[data-scan-exemple="nom"]').first().click(); await t.wait(6000)
    await t.page.locator('[data-scan-tab="construit"]').first().click()
    await t.wait(5000)
    await t.shot('A32-scan-construction', 'aside')
  },
  // Comparer — n° 47 (case la plus favorable teintée en entier)
  async comparer(t) {
    await t.go('')
    await t.mod('comparer'); await t.wait(1500)
    for (const idu of ['97415000CP0755', '97415000CP1357', '97415000CP2072']) {
      const inp = t.page.locator('aside input').first()
      await inp.fill(idu); await t.wait(1500); await t.page.keyboard.press('Enter'); await t.wait(2500)
    }
    const btn = t.page.locator('[data-compare-ouvrir]').first()
    if (await btn.count()) { await btn.click(); await t.wait(6000) }
    await t.shot('A47-comparer-tableau')
  },
  // Prospection solaire — n° 56/57 (tuiles), 59 (liste sans « Fiche »), 62 (titres des tuiles de chiffres)
  async solaire(t) {
    await t.go('')
    await t.mod('prospection-solaire'); await t.wait(2000)
    await t.shot('A56-solaire-entree', 'aside')
    await t.page.locator('[data-solaire-mode="piscines"]').first().click(); await t.wait(3000)
    await t.page.locator('[data-piscines-perim="Saint-Paul"]').first().click(); await t.wait(6000)
    await t.shot('A59-piscines-liste', 'aside')
  },
  async soleil(t) {
    await t.go('')
    await t.mod('prospection-solaire'); await t.wait(2000)
    await t.page.locator('[data-solaire-mode="ensoleillement"]').first().click(); await t.wait(2000)
    const inp = t.page.locator('aside input').first()
    await inp.fill('97415000AC0003'); await t.wait(1500); await t.page.keyboard.press('Enter'); await t.wait(8000)
    await t.shot('A62-soleil-tuiles', '[data-solaire-fiche]')
  },
  // Blocs fonciers — n° 69 (case publics dans les filtres) et n° 67 (une parcelle = une ligne)
  async blocs(t) {
    await t.go('')
    await t.mod('blocs-fonciers'); await t.wait(4000)
    await t.shot('A69-blocs-filtres', '[data-blocs-filtres]')
    await t.page.locator('[data-bloc-row]').first().click(); await t.wait(4000)
    await t.page.locator('[data-bloc-membre]').first().scrollIntoViewIfNeeded().catch(() => {})
    await t.wait(600)
    await t.shot('A67-blocs-parcelles', '[data-bloc-row]')
  },
  // Analyse — n° 74 (filtre « Le propriétaire » sans Dénomination ni SIREN), n° 76 (tri compact)
  async analyse(t) {
    await t.go('')
    await t.page.locator('[data-filtres-toggle]').first().click({ timeout: 8000 }); await t.wait(1500)
    await t.page.locator('[data-section-proprietaire]').getByText('Le propriétaire').first().click({ timeout: 8000 }); await t.wait(2500)
    await t.shot('A74-filtre-proprietaire', '[data-section-proprietaire]')
    await t.page.getByText('Voir la liste brute').first().click({ timeout: 8000 }); await t.wait(5000)
    await t.page.locator('[data-tri-bar]').first().waitFor({ timeout: 30000 }).catch(() => {})
    await t.page.waitForFunction(() => !document.querySelector('aside [data-oiseau-chargement]'), null, { timeout: 60000 }).catch(() => {})
    await t.wait(1000)
    await t.shot('A76-liste-brute-tri', 'aside')
  },
  // Carte — n° 81 (« 1 020 m » + « i ») et n° 82 (plus d'étiquette en double en bas)
  async altitude(t) {
    await t.go('')
    await t.page.evaluate(() => window.__labuse.setFlyTo?.({ center: [55.4785, -21.2405], zoom: 18 })); await t.wait(5000)
    await t.page.locator('button[aria-label="Altitude"]').first().click(); await t.wait(800)
    await t.page.mouse.click(1000, 450); await t.wait(5000)
    const i = t.page.locator('.alti-i').first()
    if (await i.count()) { await i.hover(); await t.wait(600) }
    await t.shot('A81-altitude-carte')
  },
  // Copilote — n° 83 (invite) et n° 84 (texte centré dans la case)
  async copilote(t) {
    await t.go('')
    await t.view('copilote'); await t.wait(2500)
    await t.shot('A83-copilote-saisie', '[data-copilote-champ]')
  },
  // CRM — n° 85 (flèche de « Déplacer » entière)
  async crm(t) {
    await t.go('')
    await t.view('crm'); await t.wait(4000)
    await t.shot('A85-crm-carte', '[data-crm-move]', )
    const carte = t.page.locator('[data-crm-move]').first()
    if (await carte.count()) {
      const box = await carte.boundingBox()
      if (box) await t.page.screenshot({ path: t.chemin('A85-crm-carte'), clip: { x: box.x - 130, y: box.y - 20, width: 330, height: 60 } })
    }
  },
  // En-tête — n° 86 (« Mail » au lieu de « Compte »)
  async compte(t) {
    await t.go('')
    await t.page.locator('header button').last().click(); await t.wait(1200)
    await t.shot('A86-entete-compte', '.floating')
  },
  // O1 — Pièges et risques, carte « Procédure PLU en cours » sans nom de tour interne (Saint-Paul)
  async pieges(t) {
    await t.go('')
    await t.mod('risques'); await t.wait(2000)
    const inp = t.page.locator('aside input').first()
    await inp.fill('97415000CP0755'); await t.wait(1500); await t.page.keyboard.press('Enter'); await t.wait(9000)
    await t.shot('O1-pieges-procedure-plu', 'aside')
  },
  // C n° 48 — Pièges et risques : les couches île entière (50 pas, ZNIEFF, ravines, zones humides, ERC)
  // ne tombent plus en « Couverture inconnue » ; elles passent dans le « i » « sans intersection détectée ».
  async couverture(t) {
    await t.go('')
    await t.mod('risques'); await t.wait(2000)
    const inp = t.page.locator('aside input').first()
    await inp.fill('97415000CP0755'); await t.wait(1500); await t.page.keyboard.press('Enter'); await t.wait(9000)
    await t.page.locator('[data-o5-non-couvert]').scrollIntoViewIfNeeded()
    await t.wait(600)
    await t.shot('C48-pieges-couverture', 'aside')
    await t.page.locator('[data-o5-non-couvert] [role="button"]').hover(); await t.wait(900)
    await t.shot('C48-pieges-couverture-i')
  },
  // F — textes décoratifs retirés : n° 24 (Radar), 30 (Scan), 58 (Piscines), 73 (« i » des filtres)
  async fDeco(t) {
    await t.go('')
    await t.mod('communes'); await t.wait(2500)
    await t.page.locator('[data-communes-porte="radar-marche"]').first().click(); await t.wait(5000)
    const box = await t.page.locator('[data-radar-table-panel] .floating').first().boundingBox()
    if (box) await t.page.screenshot({ path: t.chemin('F24-radar-marche-entete'), clip: { x: box.x, y: box.y, width: box.width, height: 110 } })
    console.log('   F24-radar-marche-entete')
    await t.go('')
    await t.mod('patrimoine'); await t.wait(2500)
    await t.page.locator('[data-scan-porte="proprietaire"]').first().click(); await t.wait(1500)
    await t.page.locator('[data-scan-exemple="nom"]').first().click(); await t.wait(6000)
    await t.page.locator('[data-scan-tab="construit"]').first().click(); await t.wait(5000)
    await t.shot('F30-scan-construction', 'aside')
    await t.go('')
    await t.mod('prospection-solaire'); await t.wait(2000)
    await t.page.locator('[data-solaire-mode="piscines"]').first().click(); await t.wait(4000)
    await t.shot('F58-piscines-perimetre', 'aside')
    await t.go('')
    await t.page.locator('[data-filtres-toggle]').first().click({ timeout: 8000 }); await t.wait(1500)
    await t.shot('F73-filtres-sections', 'aside')
  },
  // F — 18 textes de vérité (recommandations validées + réserves Vic) : un écran = une capture
  async fPlu(t) {
    await t.go('')
    await t.mod('plu'); await t.wait(3500)
    await t.shot('F13-plu-liste', 'aside')
    const i = t.page.locator('[data-plu-info="97404"] [role="button"]').first()
    if (await i.count()) { await i.hover(); await t.wait(700) } else { await t.page.locator('[data-plu-procedure="97404"]').first().hover(); await t.wait(400) }
    await t.shot('F07-plu-pastille-i')
    await t.page.mouse.move(5, 5); await t.wait(300)
    await t.page.locator('[data-plu-commune="97404"]').first().click(); await t.wait(2500)
    await t.shot('F06-plu-choix', 'aside')
    await t.page.locator('[data-plu-rechercher]').first().click(); await t.wait(2000)
    await t.shot('F09-plu-recherche', 'aside')
  },
  async fPermis(t) {
    await t.go('')
    await t.mod('permis'); await t.wait(4500)
    await t.shot('F14-permis-entete', '[data-permis-total]')
    const tog = t.page.locator('[data-permis-bloc-toggle="liste"]').first()
    if (await tog.count()) { await tog.click(); await t.wait(2500) }
    await t.shot('F17-permis-liste', 'aside')
  },
  async fScan(t) {
    await t.go('')
    await t.mod('patrimoine'); await t.wait(2500)
    await t.page.locator('[data-scan-porte="proprietaire"]').first().click(); await t.wait(1500)
    await t.page.locator('[data-scan-exemple="nom"]').first().click(); await t.wait(7000)
    await t.page.evaluate(() => document.querySelectorAll('aside details[data-m02-chiffres]').forEach((d) => { d.open = true }))
    await t.wait(800)
    const pied = t.page.locator('[data-m02-perimetre]').first()
    if (await pied.count()) await pied.scrollIntoViewIfNeeded()
    await t.wait(500)
    await t.shot('F29-scan-possession-pied', 'aside')
    await t.page.locator('[data-scan-tab="construit"]').first().click(); await t.wait(6000)
    await t.shot('F31-veille-construction', 'aside')
  },
  async fComparer(t) {
    await t.go('')
    await t.mod('comparer'); await t.wait(1500)
    for (const idu of ['97415000CP0755', '97415000CP2072']) {
      const inp = t.page.locator('aside input').first()
      await inp.fill(idu); await t.wait(1500); await t.page.keyboard.press('Enter'); await t.wait(2500)
    }
    const btn = t.page.locator('[data-compare-ouvrir]').first()
    if (await btn.count()) { await btn.click(); await t.wait(8000) }
    const b = t.page.locator('[data-prov="estime"]').first()
    if (await b.count()) { await b.hover(); await t.wait(700) }
    await t.shot('F46-comparer')
  },
  async fPieges(t) {
    await t.go('')
    await t.mod('risques'); await t.wait(2000)
    const inp = t.page.locator('aside input').first()
    await inp.fill('97415000CP0755'); await t.wait(1500); await t.page.keyboard.press('Enter'); await t.wait(9000)
    await t.page.locator('[data-o5-non-couvert]').scrollIntoViewIfNeeded(); await t.wait(600)
    await t.shot('F49-pieges-couverture', 'aside')
  },
  async fPiscines(t) {
    await t.go('')
    await t.mod('prospection-solaire'); await t.wait(2000)
    await t.page.locator('[data-solaire-mode="piscines"]').first().click(); await t.wait(3000)
    await t.page.locator('[data-piscines-perim="Saint-Paul"]').first().click(); await t.wait(7000)
    await t.page.mouse.move(5, 5); await t.wait(300)
    await t.shot('F60-piscines-liste', 'aside')
  },
  async fBlocs(t) {
    await t.go('')
    await t.mod('blocs-fonciers'); await t.wait(5000)
    await t.shot('F63-blocs-bandeau', 'aside')
    const i = t.page.locator('[data-blocs-regle]').first()
    if (await i.count()) { await i.hover(); await t.wait(700) }
    await t.shot('F64-blocs-regle-i')
  },
  async fSuccessions(t) {
    await t.go('')
    await t.mod('successions'); await t.wait(5000)
    await t.shot('F72-successions-entete', 'aside')
  },
  async fListe(t) {
    await t.go('')
    await t.page.locator('[data-filtres-toggle]').first().click({ timeout: 8000 }); await t.wait(1500)
    await t.page.getByText('Voir la liste brute').first().click({ timeout: 8000 }); await t.wait(5000)
    await t.page.waitForFunction(() => !document.querySelector('aside [data-oiseau-chargement]'), null, { timeout: 60000 }).catch(() => {})
    await t.wait(1000)
    await t.shot('F75-liste-brute', 'aside')
  },
  async fRelief(t) {
    await t.go('')
    await t.page.locator('button[aria-label="Relief 3D"]').first().click(); await t.wait(1200)
    await t.shot('F80-relief', '.floating')
  },
  // C n° 11 — recherche PLU refusée par le serveur (503 simulé) : l'écran dit pourquoi
  async pluErreur(t) {
    await t.page.route('**/modules/plu-annuaire/search**', (r) => r.fulfill({ status: 503, contentType: 'application/json',
      body: JSON.stringify({ detail: 'Service momentanément chargé, réessayez dans un instant.' }) }))
    await t.go('')
    await t.mod('plu'); await t.wait(3000)
    await t.page.locator('[data-plu-commune="97404"]').first().click(); await t.wait(2500)
    await t.page.locator('[data-plu-rechercher]').first().click(); await t.wait(1200)
    await t.page.locator('[data-plu-q]').fill('cloture'); await t.page.keyboard.press('Enter'); await t.wait(2500)
    await t.shot('C11-plu-recherche-refusee', 'aside')
    await t.page.unroute('**/modules/plu-annuaire/search**')
  },
  // C n° 15 — base SANS mesure du bâti (simulée) : avant = ce que l'ancien serveur servait (0) ;
  // après = ce que sert le nouveau (dormant inconnu + motif). Puis le cas normal (base réelle).
  async dormants(t) {
    const MOTIF = 'Mesure du bâti absente sur ce serveur : impossible de dire quels permis sont dormants (aucun bâtiment détecté ne peut être prouvé).'
    await t.page.route('**/modules/permis?*etats=true*', async (r) => {
      const rep = await r.fetch(); const j = await rep.json()
      if (t.phase === 'avant') { j.etats.dormant = 0 } else { j.etats.dormant = null; j.dormant_indisponible = MOTIF }
      await r.fulfill({ response: rep, json: j })
    })
    await t.page.route('**/modules/promesses?*count_only=true*', (r) => r.fulfill({ json: t.phase === 'avant' ? { total: 0 } : { total: null, indisponible: MOTIF } }))
    await t.go('')
    await t.mod('permis'); await t.wait(6000)
    await t.shot('C15-permis-dormants-sans-mesure', '[data-permis-bloc="etat"]')
    await t.page.unrouteAll()
    await t.go('')
    await t.mod('permis'); await t.wait(8000)
    await t.shot('C15-permis-dormants-base-reelle', '[data-permis-bloc="etat"]')
  },
  // C n° 37 — « déposées depuis » : installation dont les permis n'ont pas de date de dépôt exploitable
  // (simulée : l'API répond 0 opération + 3 237 permis impossibles à dater), puis le cas réel local.
  async veilleDepuis(t) {
    const poserDate = async () => {
      const natif = t.page.locator('input[data-vp-depuis]')
      if (await natif.count()) { await natif.fill('2020-10-12'); return }
      await t.page.locator('select[data-vp-depuis]').locator('xpath=..').locator('[data-lselect]').click()
      await t.wait(300); await t.page.locator('[data-lselect-opt="2020"]').click()
    }
    await t.page.route('**/outils/veille-promoteurs?*depuis=*', async (r) => {
      const rep = await r.fetch(); const j = await rep.json()
      j.n_total = 0; j.n_logements_total = 0; j.operations = []; j.par_promoteur = []; j.n_permis_depot_inconnu = 3237
      await r.fulfill({ response: rep, json: j })
    })
    await t.go('#m=veille-promoteurs'); await t.wait(2500)
    await t.page.locator('[data-scan-porte="operations"]').first().click(); await t.wait(5000)
    await poserDate(); await t.wait(5000)
    await t.shot('C37-veille-depuis-sans-date', 'aside')
    await t.page.unrouteAll()
    await t.go('?recharge=1#m=veille-promoteurs'); await t.wait(2500)
    await t.page.locator('[data-scan-porte="operations"]').first().click(); await t.wait(5000)
    await poserDate(); await t.wait(8000)
    await t.shot('C37-veille-depuis-base-reelle', 'aside')
  },
  // C n° 41 — Scan patrimoine : recherche, « ← Retour », « Un propriétaire » → les exemples doivent être là
  async scanRetour(t) {
    await t.go('')
    await t.mod('patrimoine'); await t.wait(2500)
    await t.page.locator('[data-scan-porte="proprietaire"]').first().click(); await t.wait(1500)
    await t.page.locator('[data-scan-exemple="nom"]').first().click(); await t.wait(6000)
    await t.page.locator('aside [data-retour]').first().click(); await t.wait(1200)
    await t.page.locator('[data-scan-porte="proprietaire"]').first().click(); await t.wait(1500)
    await t.shot('C41-scan-exemples-apres-retour', 'aside')
  },
  // C n° 66 — Blocs : un PETIT bloc (≤ 8 parcelles) — avant sans cases, après cases cochées d'office
  async blocsPetit(t) {
    await t.go('')
    await t.mod('blocs-fonciers'); await t.wait(5000)
    const carte = t.page.locator('[data-bloc-row]', { hasText: /· [2-6] parcelles/ }).first()
    await carte.locator('button').first().click(); await t.wait(4000)
    await carte.scrollIntoViewIfNeeded(); await t.wait(500)
    await t.shot('C66-blocs-petit-bloc-cases', '[data-bloc-row]:has([data-bloc-membre])')
  },
  // C n° 77 — Analyse LABUSE pendant le calcul des effectifs (requête ralentie à 8 s)
  async analyseCalcul(t) {
    await t.page.route('**/analyse/scenarios**', async (r) => { await new Promise((ok) => setTimeout(ok, 20000)); await r.continue().catch(() => {}) })
    await t.go('')
    await t.page.locator('[data-filtres-toggle]').first().click(); await t.wait(1500)
    await t.page.getByText('Analyser avec LABUSE').first().click()
    await t.page.locator('[data-ecran="analyse-scenario"]').waitFor({ timeout: 15000 }).catch(() => {}); await t.wait(800)
    await t.shot('C77-analyse-pendant-calcul', 'aside')
    await t.page.unrouteAll({ behavior: 'ignoreErrors' })
  },
  // C n° 53 — Étude de zone, structure d'âge. Cas simulé d'un recensement INCOMPLET (tranches 15-29…75+
  // vides) : avant = ce que l'ancien serveur servait (0 %), après = ce que sert le nouveau (« — » + note).
  // Puis le cas réel (base locale complète).
  async ageZone(t) {
    const zone = async () => {
      await t.mod('etude-zone'); await t.wait(1500)
      const inp = t.page.locator('aside input').first()
      await inp.fill('97415000CP0755'); await t.wait(1500); await t.page.keyboard.press('Enter'); await t.wait(2500)
      await t.page.getByText('Lire la zone').first().click()
      await t.page.locator('[data-zone-section="population"]').waitFor({ timeout: 60000 }); await t.wait(1500)
      const tog = t.page.locator('[data-zone-section-toggle="population"]')
      if ((await tog.getAttribute('aria-expanded')) !== 'true') { await tog.click(); await t.wait(800) }
      await t.page.locator('[data-zone-section="population"]').scrollIntoViewIfNeeded()
    }
    await t.page.route('**/outils/etude-zone', async (r) => {
      if (r.request().method() !== 'POST') return r.continue()
      const rep = await r.fetch(); const j = await rep.json()
      if (j.age?.tranches) {
        j.age.tranches = j.age.tranches.map((tr, i) => i === 0 ? tr
          : (t.phase === 'avant' ? { ...tr, n: 0, pct: 0 } : { ...tr, n: null, pct: null, partielle: false }))
        if (t.phase === 'apres') { j.age.complete = false; j.age.note = "Structure d'âge incomplète — 15–29 ans, 30–44 ans, 45–59 ans, 60–74 ans, 75 ans et + : non renseignées dans le recensement chargé." }
      }
      await r.fulfill({ response: rep, json: j })
    })
    await t.go(''); await zone()
    await t.shot('C53-age-recensement-incomplet', '[data-zone-section="population"]')
    await t.page.unrouteAll({ behavior: 'ignoreErrors' })
    await t.go('?recharge=1'); await zone()
    await t.shot('C53-age-base-reelle', '[data-zone-section="population"]')
  },
  // D — vérifications appliquées (ordre Vic du 30/11 : « toutes les familles jusqu'à la fin »)
  async dPieges(t) {
    for (const [idu, nom] of [['97415000CP0755', 'D51-pieges-toute-parcelle'], ['97411000AB0006', 'D51-pieges-zone-partielle']]) {
      await t.go('')
      await t.mod('risques'); await t.wait(2000)
      const inp = t.page.locator('aside input').first()
      await inp.fill(idu); await t.wait(1500); await t.page.keyboard.press('Enter'); await t.wait(10000)
      await t.shot(nom, 'aside')
    }
    await t.page.locator('[data-o5-non-couvert]').scrollIntoViewIfNeeded(); await t.wait(500)
    await t.page.locator('[data-o5-non-couvert] [role="button"]').hover(); await t.wait(900)
    await t.shot('D50-pieges-i-couverture')
  },
  async dBlocs(t) {
    await t.go('')
    await t.mod('blocs-fonciers'); await t.wait(5000)
    await t.shot('D68-blocs-puces', 'aside')
    const i = t.page.locator('[data-bloc-zones-i]').first()
    if (await i.count()) { await i.hover(); await t.wait(700); await t.shot('D68-blocs-puces-i') }
  },
  async dTaxe(t) {
    await t.go('')
    await t.mod('taxe-amenagement'); await t.wait(2000)
    const inp = t.page.locator('aside input').first()
    await inp.fill('97415000CP0755'); await t.wait(1500); await t.page.keyboard.press('Enter'); await t.wait(8000)
    await t.page.locator('[data-taxe-votes]').first().scrollIntoViewIfNeeded().catch(() => {})
    await t.shot('D55-taxe-exonerations', 'aside')
  },
  async dCommunes(t) {
    await t.go('')
    await t.mod('communes'); await t.wait(2500)
    await t.page.locator('[data-communes-porte="comparaison"]').first().click(); await t.wait(6000)
    const i = t.page.locator('[data-o6-tri="permis"]').first().locator('xpath=..').locator('[role="button"]').first()
    await i.hover(); await t.wait(900)
    await t.shot('D19-communes-permis-i')
  },
  async dRadar(t) {
    await t.go('')
    await t.mod('communes'); await t.wait(2500)
    await t.page.locator('[data-communes-porte="radar-marche"]').first().click(); await t.wait(6000)
    await t.shot('D23-radar-marche', '[data-radar-table-panel] .floating')
  },
  // E — refontes
  async e25(t) {
    await t.go('')
    await t.mod('communes'); await t.wait(2500)
    await t.page.locator('[data-communes-porte="acquisitions"]').first().click(); await t.wait(2000)
    await t.page.locator('[data-acq-commune]').first().click(); await t.wait(600)
    await t.page.locator('[data-acq-commune-opt="97422"]').first().click(); await t.wait(5000)
    await t.page.locator('[data-acq-groupe-tete]').first().click(); await t.wait(1200)
    await t.shot('E25-nouveaux-proprietaires', 'aside')
  },
  async e40(t) {
    await t.go('')
    await t.mod('patrimoine'); await t.wait(2500)
    await t.page.locator('[data-scan-porte="operations"]').first().click(); await t.wait(7000)
    await t.shot('E40-veille-filtres', 'aside')
  },
  async e35(t) {
    await t.go('')
    await t.mod('patrimoine'); await t.wait(2500)
    await t.page.locator('[data-scan-porte="proprietaire"]').first().click(); await t.wait(1500)
    const inp = t.page.locator('aside input').first()
    await inp.fill('452038805'); await t.wait(2500); await t.page.keyboard.press('Enter'); await t.wait(7000)
    await t.page.locator('[data-scan-tab="construit"]').first().click(); await t.wait(6000)
    const bloc = t.page.locator('[data-vp-programmes-publies]').first()
    if (await bloc.count()) { await bloc.scrollIntoViewIfNeeded(); await t.wait(500); await bloc.screenshot({ path: t.chemin('E35-programmes-publies') }); console.log('   E35-programmes-publies') }
    else await t.shot('E35-programmes-publies', 'aside')
  },
  async e45(t) {
    await t.go('')
    await t.mod('comparer'); await t.wait(1500)
    for (const idu of ['97415000CP0755', '97415000CP2072']) {
      const inp = t.page.locator('aside input').first()
      await inp.fill(idu); await t.wait(1500); await t.page.keyboard.press('Enter'); await t.wait(2500)
    }
    const btn = t.page.locator('[data-compare-ouvrir]').first()
    if (await btn.count()) { await btn.click(); await t.wait(9000) }
    await t.page.locator('[data-compare-section="Potentiel constructible"]').first().scrollIntoViewIfNeeded().catch(() => {})
    await t.wait(500)
    await t.shot('E45-comparateur')
  },
  async e52(t) {
    await t.go('')
    await t.mod('etude-zone'); await t.wait(1500)
    const inp = t.page.locator('aside input').first()
    await inp.fill('97415000CP0755'); await t.wait(1500); await t.page.keyboard.press('Enter'); await t.wait(2500)
    await t.page.getByText('Lire la zone').first().click()
    await t.page.locator('[data-zone-section="population"]').waitFor({ timeout: 60000 }); await t.wait(1500)
    const tog = t.page.locator('[data-zone-section-toggle="population"]')
    if ((await tog.getAttribute('aria-expanded')) !== 'true') { await tog.click(); await t.wait(800) }
    await t.page.locator('[data-zone-section="population"]').scrollIntoViewIfNeeded(); await t.wait(500)
    await t.shot('E52-zone-population', '[data-zone-section="population"]')
  },
  async e78(t) {
    await t.go('')
    await t.page.locator('[data-filtres-toggle]').first().click(); await t.wait(1500)
    await t.page.getByText('Analyser avec LABUSE').first().click()
    await t.page.locator('[data-ecran="analyse-scenario"]').waitFor({ timeout: 15000 }).catch(() => {})
    await t.page.waitForFunction(() => !/Analyse en cours/.test(document.querySelector('[data-ecran="analyse-scenario"]')?.textContent || ''), null, { timeout: 60000 }).catch(() => {})
    await t.wait(6000)
    await t.shot('E78-analyse-un-ecran', 'aside')
    const f = t.page.locator('[data-scn-filtrer]').first()
    if (await f.count()) { await f.click(); await t.wait(800); await t.shot('E78-analyse-filtrer', 'aside') }
  },
  async e44(t) {
    await t.go('')
    await t.mod('assemblage'); await t.wait(1500)
    await t.page.evaluate(() => window.__labuse.setMsel(['97415000CP2072', '97415000CP2073', '97415000CP1645'])); await t.wait(1200)
    await t.page.locator('[data-asm-verifier]').first().click(); await t.wait(12000)
    await t.shot('E44-assemblage-haut', 'aside')
    const sc = t.page.locator('aside .overflow-y-auto').first()
    await sc.evaluate((el) => { el.scrollTop = el.scrollHeight }).catch(() => {}); await t.wait(800)
    await t.shot('E44-assemblage-bas', 'aside')
  },
}
