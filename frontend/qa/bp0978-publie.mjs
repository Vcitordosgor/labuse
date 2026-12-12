import {chromium} from 'playwright'
import fs from 'node:fs/promises'
const out='../artifacts/bp0978-actualisation-20261205'
const browser=await chromium.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true})
const page=await browser.newPage({viewport:{width:1440,height:1100}})
await page.addInitScript(()=>localStorage.setItem('labuse_consent_cookies_v1','refuse'))
await page.goto('http://localhost:5173/socle/#idu=97415000BP0978')
await page.locator('[data-drawer="potentiel"]').waitFor({timeout:180000})
const texts={}
for(const name of ['identite','urbanisme','potentiel','risques','terrain','bati','reseaux','marche','fiscalite','quartier','sources']){
 const panel=page.locator(`[data-drawer="${name}"]`)
 if(await panel.locator('.tiroir').getAttribute('aria-expanded')!=='true')await panel.locator('.tiroir').click()
 for(let i=0;i<60;i++){
  const closed=panel.locator('[data-repli-toggle][aria-expanded="false"]')
  if(!await closed.count())break
  await closed.first().click()
 }
 for(let i=0;i<40;i++){
  const closed=panel.locator('details:not([open])')
  if(!await closed.count())break
  await closed.first().locator('summary').first().click()
 }
 texts[name]=await panel.innerText()
 if(/1\s?143/.test(texts[name]))throw Error(`Ancienne valeur dans ${name}`)
}
const text=texts.potentiel
if(!/1\s?151/.test(text)||!/3\s?485/.test(text)||!/2\s?334/.test(text)||text.includes('pas encore intégré'))throw Error('Chaîne du potentiel incohérente')
const potentialPanel=page.locator('[data-drawer="potentiel"]')
if(await potentialPanel.locator('.tiroir').getAttribute('aria-expanded')!=='true')await potentialPanel.locator('.tiroir').click()
await potentialPanel.locator('.tiroir').evaluate(el=>el.scrollIntoView({block:'start'}))
await page.locator('[data-drawer="potentiel"]').screenshot({path:out+'/potentiel-publie.png'})
const button=page.getByRole('button',{name:/Analyse LABUSE/i}).first()
if(await button.count())await button.click()
const body=await page.locator('body').innerText()
if(/1\s?143/.test(body))throw Error('Ancienne valeur dans Analyse LABUSE')
await fs.writeFile(out+'/controle-ecran.json',JSON.stringify({sections:11,ancienne_valeur_absente:true,chaine_calcul_visible:true,texts},null,2))
await browser.close()
console.log('11 sections et Analyse LABUSE contrôlées ; ancien chiffre absent.')
