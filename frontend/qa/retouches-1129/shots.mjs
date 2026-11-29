// RETOUCHES-1129 — captures avant/après, écran par écran.
//   node frontend/qa/retouches-1129/shots.mjs avant  <scene…>   → front de main (copie, :10501)
//   node frontend/qa/retouches-1129/shots.mjs apres  <scene…>   → front de la branche (:10500)
// Les deux fronts parlent à la même API (:7700, base labuse en lecture seule).
// Sortie : captures/retouches-1129/<scene>__<phase>.png
import { chromium } from 'playwright'
import fs from 'node:fs'
import { SCENES } from './scenes.mjs'

const [phase, ...noms] = process.argv.slice(2)
if (!['avant', 'apres'].includes(phase)) { console.error('phase = avant | apres'); process.exit(2) }
const BASE = phase === 'avant' ? 'http://127.0.0.1:10501/socle/' : 'http://127.0.0.1:10500/socle/'
const OUT = new URL('../../../captures/retouches-1129/', import.meta.url).pathname
fs.mkdirSync(OUT, { recursive: true })

const browser = await chromium.launch({ channel: 'chrome', headless: true })
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
await ctx.addInitScript(() => { try { localStorage.setItem('labuse_consent_cookies_v1', 'refuse') } catch { /* */ } })
const page = await ctx.newPage()
const errors = []
page.on('pageerror', (e) => errors.push(String(e)))

const t = {
  page,
  phase,
  async go(hash = '') {
    await page.goto(BASE + hash, { waitUntil: 'domcontentloaded' })
    await page.waitForFunction(() => window.__labuse, null, { timeout: 30000 })
    await page.waitForTimeout(3500)   // fin de l'animation d'ouverture
  },
  async mod(m) { await page.evaluate((x) => window.__labuse.setModule(x), m); await page.waitForTimeout(1500) },
  async view(v) { await page.evaluate((x) => window.__labuse.setView(x), v); await page.waitForTimeout(1200) },
  wait: (ms) => page.waitForTimeout(ms),
  chemin: (nom) => `${OUT}${nom}__${phase}.png`,
  async shot(nom, clip) {
    const path = `${OUT}${nom}__${phase}.png`
    if (clip) {
      const el = page.locator(clip).first()
      if (await el.count()) { await el.screenshot({ path }).catch(() => page.screenshot({ path })) }
      else await page.screenshot({ path })
    } else await page.screenshot({ path })
    console.log('  ', nom, phase)
  },
}

const liste = noms.length ? noms : Object.keys(SCENES)
for (const n of liste) {
  if (!SCENES[n]) { console.log('scène inconnue', n); continue }
  try { await SCENES[n](t) } catch (e) { console.log('ÉCHEC', n, String(e).slice(0, 200)) }
}
if (errors.length) console.log('erreurs page:', errors.slice(0, 5))
await browser.close()
