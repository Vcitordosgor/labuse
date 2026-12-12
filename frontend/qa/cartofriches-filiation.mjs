import {chromium} from 'playwright'
import fs from 'node:fs/promises'
const browser=await chromium.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true})
const checks=[]
try {
 const page=await browser.newPage({viewport:{width:1440,height:1100}})
 await page.addInitScript(()=>localStorage.setItem('labuse_consent_cookies_v1','refuse'))
 for(const suffix of ['0979','0978','0980']){
  const idu=`97415000BP${suffix}`
  await page.goto(`http://localhost:5173/socle/#idu=${idu}`)
  const terrain=page.locator('[data-drawer="terrain"]')
  await terrain.waitFor({timeout:180000})
  if(await terrain.locator('.tiroir').getAttribute('aria-expanded')!=='true')await terrain.locator('.tiroir').click()
  const repli=terrain.getByRole('button',{name:'Relief, occupation et contrôles',exact:false})
  if(await repli.getAttribute('aria-expanded')!=='true')await repli.click()
  const block=terrain.locator('[data-friche-filiation]')
  await block.waitFor({timeout:30000})
  const value=await block.innerText()
  for(const fragment of ['Filiation cadastrale confirmée','BP0235','BP0978','BP0979','BP0980','16/02/2026','Point Cartofriches situé sur BP0979.','Ce point ne limite pas la friche']){
   if(!value.includes(fragment))throw new Error(`${idu}: ${fragment} absent : ${value}`)
  }
  if((await terrain.innerText()).includes('rattachement cadastral à confirmer'))throw new Error('Ancienne réserve encore affichée')
  await block.scrollIntoViewIfNeeded()
  if(suffix==='0979')await page.screenshot({path:'../artifacts/dfi-import-20261205/fiche-filiation-confirmee.png'})
  checks.push({idu,texte:value})
  console.log('Filiation visible',idu)
 }
 await fs.writeFile('../artifacts/dfi-import-20261205/controle-ecran.json',JSON.stringify(checks,null,2))
} finally { await browser.close() }
