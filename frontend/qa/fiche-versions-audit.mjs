import { chromium } from 'playwright'
import fs from 'node:fs/promises'
const out='../artifacts/audit-versions-fiche-20261205'
const browser=await chromium.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true})
const page=await browser.newPage({viewport:{width:1440,height:1100}})
await page.addInitScript(()=>localStorage.setItem('labuse_consent_cookies_v1','refuse'))
await page.goto('http://localhost:5173/socle/#idu=97415000BP0978')
const panel=page.locator('[data-drawer="potentiel"]')
await panel.waitFor({timeout:180000})
if(await panel.locator('.tiroir').getAttribute('aria-expanded')!=='true')await panel.locator('.tiroir').click()
for(let i=0;i<30;i++){
 const closed=panel.locator('[data-repli-toggle][aria-expanded="false"]')
 if(!await closed.count())break
 await closed.first().click()
}
const text=await panel.innerText()
if(!text.includes('1 143')||!text.includes('1 151')||!text.includes('pas encore intégré'))throw Error('Note de recalcul non visible')
await panel.screenshot({path:out+'/potentiel-recalcul.png'})
await fs.writeFile(out+'/controle-ecran.json',JSON.stringify({idu:'97415000BP0978',note_recalcul_visible:true,text},null,2))
await browser.close()
console.log('Distinction calcul publié/recalcul courant visible dans la fiche.')
