// Régression visuelle et conservation des informations de la fiche.
// Node depuis frontend : node qa/fiche-suite.mjs (API et Vite locaux démarrés).
import assert from 'node:assert/strict'
import fs from 'node:fs/promises'
import { chromium } from 'playwright'

const idu = '97415000BW2027'
const response = await fetch(`http://127.0.0.1:8000/parcels/${idu}`)
assert.equal(response.status, 200)
const actual = await response.json()
let payload = structuredClone(actual)
const browser = await chromium.launch({
  executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true,
})
const page = await browser.newPage({ viewport: { width: 1440, height: 4000 } })
await page.addInitScript(() => localStorage.setItem('labuse_consent_cookies_v1', 'refuse'))
const errors = []
page.on('pageerror', e => { errors.push(e.message); console.error('Erreur navigateur :', e.message) })
await page.route(url => url.pathname.endsWith(`/parcels/${idu}`), route => route.fulfill({ json: payload }))
await page.route(`**/parcels/${idu}/exposition`, route => route.fulfill({ json: { idu, orientation: 'Nord-Ouest', aspect_deg: 315 } }))
await page.goto(`http://localhost:5173/socle/#idu=${idu}`)
await page.locator('[data-drawer="terrain"] .tiroir').waitFor({ timeout: 60000 })

async function open(name) {
  const panel = page.locator(`[data-drawer="${name}"]`)
  if (await panel.locator('.tiroir').getAttribute('aria-expanded') !== 'true') await panel.locator('.tiroir').click()
  await panel.locator('.t-open').waitFor({ state: 'visible' })
  await page.waitForTimeout(250)
  return panel
}
async function unfold(panel) {
  for (let i = 0; i < 80; i++) {
    const closed = panel.locator('[data-repli-toggle][aria-expanded="false"]')
    if (!await closed.count()) break
    await closed.first().click()
  }
}
const names = ['identite', 'urbanisme', 'potentiel', 'risques', 'terrain', 'bati', 'reseaux', 'marche', 'fiscalite', 'quartier', 'sources']
const texts = {}
for (const name of names) {
  const panel = await open(name)
  const spacing = await panel.evaluate(root => {
    const body = getComputedStyle(root.querySelector('.t-open'))
    const stack = root.querySelector('.fiche-section-stack')
    return { left: body.paddingLeft, right: body.paddingRight, bottom: body.paddingBottom, gap: stack ? getComputedStyle(stack).gap : null }
  })
  assert.deepEqual(spacing, { left: '14px', right: '14px', bottom: '14px', gap: '16px' }, `${name} : espacement partagé`)
  await page.mouse.move(0, 0)
  await panel.screenshot({ path: `/tmp/fiche-suite-${name}-final.png` })
  await unfold(panel)
  texts[name] = await panel.innerText()
}
assert.match(texts.terrain, /285 m²/)
assert.match(texts.terrain, /276 m²/)
assert.match(texts.terrain, /95,1 %/)
assert.match(texts.bati, /Aucun bâti significatif détecté/)
assert.match(texts.reseaux, /raccordement.*confirmer/i)
assert.match(texts.reseaux, /EDF SEI/)
assert.match(texts.reseaux, /85 %/)
assert.match(texts.reseaux, /1[\s\u202f]382/)
assert.match(texts.fiscalite, /41,77 %/)
assert.match(texts.fiscalite, /30,91 %/)
assert.match(texts.fiscalite, /1,43 %/)
assert.match(texts.fiscalite, /non déterminée/)
assert.match(texts.quartier, /28[\s\u202f]407/)
assert.match(texts.quartier, /7[\s\u202f]265/)
for (const source of actual.data_sources ?? []) assert.ok(texts.sources.toLocaleLowerCase('fr').includes(source.nom.toLocaleLowerCase('fr')), source.nom)

// Les détails dépliés et les valeurs doivent rester à l'intérieur de chaque carte.
for (const width of [1440, 900, 390]) {
  await page.setViewportSize({ width, height: 1100 })
  for (const name of names) {
    const panel = await open(name)
    const overflow = await panel.evaluate(root => {
      const bounds = root.getBoundingClientRect()
      return [...root.querySelectorAll('.t-open [data-forme="ligne"], .t-open [data-forme="tuiles"] > div, .t-open .terrain-direction')]
        .filter(el => {
          const box = el.getBoundingClientRect()
          return box.width && (box.right > bounds.right + 1 || box.left < bounds.left - 1 || el.scrollWidth > el.clientWidth + 2)
        }).map(el => el.textContent)
    })
    assert.deepEqual(overflow, [], `${name} à ${width}px`)
  }
}

// Cas avec bâti, sources discordantes et plusieurs établissements : aucune entrée perdue.
await page.setViewportSize({ width: 1440, height: 1100 })
payload = structuredClone(actual)
Object.assign(payload.le_bien, {
  disponible: true, nb_batiments: 2, emprise_batie_m2: 100,
  hauteur_nature: 'sourcé', hauteur_faitage_m: 8.5, hauteur_egout_m: 6.2,
  hauteur_survol: '2024-06', hauteur_bdtopo_m: 5.7,
  rnb: [{ rnb_id: 'TEST-RNB-1', lien: 'https://rnb.beta.gouv.fr', statut: 'construit' }],
  toit: { verdict: 'double_pente', libelle: 'Toit à deux pans', pente_mediane_deg: 20, methode: 'Méthode test conservée' },
})
payload.dpe_connu = { etiquette: 'C', etiquette_ges: 'B', annee: 2024 }
payload.etablissements = { n: 4, affiches: 4, note: 'Source établissements test', liste: Array.from({ length: 4 }, (_, i) => ({ siret: `test-${i}`, nom: `Établissement témoin ${i}`, actif: true, naf_label: 'Activité test' })) }
await page.reload()
await page.goto(`http://localhost:5173/socle/#idu=${idu}`)
let panel = await open('bati')
await unfold(panel)
let text = await panel.innerText()
for (const expected of ['8,5', '6,2', 'TEST-RNB-1', 'Toit à deux pans', 'Méthode test conservée', '2024', 'Établissement témoin 3']) assert.ok(text.includes(expected), expected)
assert.match(text, /sources comptent des bâtiments différents/i)
payload.le_bien = null
await page.reload()
await page.goto(`http://localhost:5173/socle/#idu=${idu}`)
panel = await open('bati')
assert.match(await panel.innerText(), /Données du bâti indisponibles/)
// Deux sources du même permis : une seule entrée, avec toutes ses précisions.
payload = structuredClone(actual)
payload.historique_site = { titre: 'Historique', n_permis: 2, source: 'Source historique témoin', honnetete: 'Réserve témoin', permis: [
  { permit_id: 'PC-TEST-COMMUN', type: 'PC', date_depot: '2023-01-02', date_autorisation: '2023-03-04', annule: true, note_incoherence: 'Note témoin' },
  { permit_id: 'PC-TEST-HISTORIQUE', type: 'PC', date_depot: null, date_autorisation: '2022-01-01' },
] }
await page.route('**/modules/parcelle-permis?**', route => route.fulfill({ json: { rattaches: [{ nature: 'PC', permit_id: 'PC-TEST-COMMUN', date: '2023-03-04', sur_parcelle: true, nb_lgt: 2, distance_m: 0 }], items: [] } }))
await page.reload()
await page.goto(`http://localhost:5173/socle/#idu=${idu}`)
panel = await open('urbanisme')
await unfold(panel)
await panel.locator('[data-permis-proximite]').waitFor()
text = await panel.innerText()
assert.equal(text.split('PC-TEST-COMMUN').length - 1, 1)
for (const expected of ['PC-TEST-HISTORIQUE', '02/01/2023', '04/03/2023', 'annulé', '2 lgt', 'Note témoin', 'Réserve témoin', 'Source historique témoin']) assert.ok(text.includes(expected), expected)
// Une nouvelle donnée remplace la valeur affichée sans recharger la page.
payload.terrain.pente_moy_deg = 12.3
payload.data_sources.push({ nom: 'Source arrivée après ouverture', fournisseur: 'Témoin QA', categorie: 'test', millesime: '2026', fiabilite: 'test' })
await page.evaluate(() => window.dispatchEvent(new Event('online')))
panel = await open('terrain')
await page.waitForFunction(() => document.querySelector('[data-drawer="terrain"] .t-open')?.textContent?.includes('12,3°'))
panel = await open('sources')
await unfold(panel)
assert.ok((await panel.innerText()).toLocaleLowerCase('fr').includes('source arrivée après ouverture'))
assert.deepEqual(errors, [])
await fs.writeFile('/tmp/fiche-suite-verification.json', JSON.stringify({ sections: names, widths: [1440, 900, 390], sources: actual.data_sources?.length, errors }, null, 2))
await browser.close()
console.log('11 sections, 3 largeurs, sources conservées, bâti présent/absent/indisponible : OK')
