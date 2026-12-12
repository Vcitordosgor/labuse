import { chromium } from 'playwright'
import fs from 'node:fs/promises'
const browser=await chromium.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true})
const page=await browser.newPage({viewport:{width:1440,height:1100}})
await page.addInitScript(()=>localStorage.setItem('labuse_consent_cookies_v1','refuse'))
const payloads={}
page.on('response',async r=>{if(r.url().includes('127.0.0.1:8000')||r.url().includes('localhost:5173'))try{if(r.headers()['content-type']?.includes('application/json'))payloads[new URL(r.url()).pathname]=await r.json()}catch{}})
await page.goto('http://localhost:5173/socle/#idu=97415000BW2027')
await page.locator('[data-drawer="terrain"]').waitFor({timeout:60000})
const sections={}
for(const name of ['identite','urbanisme','potentiel','risques','terrain','bati','reseaux','marche','fiscalite','quartier','sources']){
 const panel=page.locator(`[data-drawer="${name}"]`)
 if(await panel.locator('.tiroir').getAttribute('aria-expanded')!=='true')await panel.locator('.tiroir').click()
 for(let i=0;i<80;i++){
  const closed=panel.locator('[data-repli-toggle][aria-expanded="false"]')
  if(!await closed.count())break
  await closed.first().click()
 }
 for(let i=0;i<80;i++){const closed=panel.locator('details:not([open])');if(!await closed.count())break;await closed.first().locator('summary').first().click()}
 await page.waitForTimeout(600)
 sections[name]={text:await panel.innerText(),lines:await panel.locator('[data-forme="ligne"]').count(),tiles:await panel.locator('[data-forme="tuiles"] > div').count()}
}
await fs.writeFile('/tmp/fiche-data-dom.json',JSON.stringify({sections,payloads},null,2))
await browser.close()
console.log('Audit DOM enregistré')
