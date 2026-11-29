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
}
