import {chromium} from 'playwright'
import fs from 'node:fs/promises'
const browser=await chromium.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true})
try {
 const page=await browser.newPage({viewport:{width:1440,height:1100}})
 await page.addInitScript(()=>localStorage.setItem('labuse_consent_cookies_v1','refuse'))
 await page.goto('http://localhost:5173/socle/#idu=97415000BP0979')
 const terrain=page.locator('[data-drawer="terrain"]')
 await terrain.waitFor({timeout:180000})
 if(await terrain.locator('.tiroir').getAttribute('aria-expanded')!=='true')await terrain.locator('.tiroir').click()
 await terrain.getByRole('button',{name:'Relief, occupation et contrôles',exact:false}).click()
 const block=terrain.locator('[data-cartofriches]')
 await block.waitFor({timeout:30000})
 const text=await block.innerText()
 if(!text.includes('AGORAH_site_1169')||!text.includes('rattachement cadastral à confirmer'))throw new Error(text)
 await block.scrollIntoViewIfNeeded()
 await page.screenshot({path:'../artifacts/cartofriches-correction-20261205/fiche-nouveau-site.png'})
 await fs.writeFile('../artifacts/cartofriches-correction-20261205/controle-ecran.json',JSON.stringify({idu:'97415000BP0979',texte:text},null,2))
 console.log('Nouveau site et réserve cadastrale visibles dans Terrain')
} finally { await browser.close() }
