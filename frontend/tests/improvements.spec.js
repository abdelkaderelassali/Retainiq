import { test, expect } from '@playwright/test'
import path from 'node:path'

test('priority economics, actual threshold and header geometry',async({page,request})=>{
 const overview=await(await request.get('/api/overview')).json()
 const priorities=await(await request.get('/api/predictions?positive_only=1&limit=5')).json()
 await page.setViewportSize({width:1600,height:1050});await page.goto('/')
 await expect(page.locator('.priority-economics')).toHaveCount(5)
 await expect(page.locator('.priority-economics').first()).toContainText('u.')
 await expect(page.locator('.priority-economics').first()).toContainText('/mois')
 expect(priorities.rows.every((row,index)=>index===0||priorities.rows[index-1].retention_value>=row.retention_value)).toBeTruthy()
 await expect(page.locator('.hist-threshold')).toHaveAttribute('data-threshold',String(overview.model.threshold))
 await expect(page.locator('.kpi-card').nth(1)).toContainText('seuil ≥')
 await expect(page.locator('.kpi-card').nth(2).locator('strong')).toContainText('u.')
 expect((await page.locator('.app-topbar').boundingBox()).y).toBe(0)
 expect((await page.locator('.app-sidebar').boundingBox()).y).toBe(0)
 await page.screenshot({path:path.resolve('../artifacts/improvements-overview.png'),fullPage:true})
})

test('empty histogram bins have exactly zero height',async({page,request})=>{
 const data=await(await request.get('/api/overview')).json()
 data.distribution=data.distribution.filter(row=>row.bucket!==9)
 await page.route('**/api/overview',route=>route.fulfill({json:data}))
 await page.goto('/')
 await expect(page.locator('.hist-column')).toHaveCount(10)
 await expect(page.locator('.hist-column').last().locator('.hist-bar')).toHaveCSS('height','0px')
})

test('three model comparison, top-decile metrics, reliability and PSI views',async({page})=>{
 await page.goto('/modele')
 await expect(page.locator('.candidate-comparison tbody tr')).toHaveCount(3)
 await expect(page.getByText('Précision · top 10 %',{exact:true})).toBeVisible()
 await expect(page.getByText('Lift · top 10 %',{exact:true})).toBeVisible()
 await page.getByRole('tab',{name:'Calibration',exact:true}).click()
 await expect(page.getByRole('img',{name:'Courbe de calibration sur les données de test'})).toBeVisible()
 await page.screenshot({path:path.resolve('../artifacts/improvements-calibration.png'),fullPage:false})
 await page.getByRole('tab',{name:'Dérive des données'}).click()
 await expect(page.locator('tbody tr')).toHaveCount(10)
 await expect(page.getByRole('cell',{name:'Score publié',exact:true})).toBeVisible()
})

test('actual per-client SHAP is additive and visible beside rule signals',async({page,request})=>{
 test.setTimeout(90000)
 const customers=await(await request.get('/api/customers?page=1&page_size=20')).json()
 const row=customers.rows[0]
 const response=await request.get(`/api/explanations?snapshot_id=${row.snapshot_id}`,{timeout:60000})
 expect(response.ok()).toBeTruthy()
 const explanation=await response.json()
 expect(Math.abs(explanation.base_value+explanation.contributions.reduce((total,item)=>total+item.contribution,0)-row.churn_probability)).toBeLessThan(1e-6)
 await page.goto('/clients');await page.getByRole('button',{name:`Voir ${row.customer_id}`,exact:true}).click()
 await page.getByRole('button',{name:'Expliquer ce score'}).click()
 await expect(page.locator('.shap-row')).toHaveCount(9,{timeout:60000})
 await expect(page.getByRole('heading',{name:'Signaux de revue'})).toBeVisible()
 await page.screenshot({path:path.resolve('../artifacts/improvements-shap.png'),fullPage:false})
})

test('operator follow-up UI records contact and outcome without altering the live pilot',async({page})=>{
 const assignment={campaign_id:'ui-fixture',customer_id:'fixture',arm:'treatment',assigned_at:new Date().toISOString(),outcome:'pending',contacted_at:null}
 await page.route('**/api/campaigns/client?*',route=>route.fulfill({json:{assignment}}))
 await page.route('**/api/campaigns/contact',async route=>{
  expect(route.request().postDataJSON().idempotency_key).toMatch(/^[0-9a-f-]{36}$/)
  assignment.contacted_at=new Date().toISOString();await route.fulfill({json:{assignment}})
 })
 await page.route('**/api/campaigns/outcome',async route=>{
  assignment.outcome=route.request().postDataJSON().outcome;await route.fulfill({json:{assignment}})
 })
 await page.goto('/clients');await page.locator('.row-open').first().click()
 await page.getByRole('button',{name:'Marquer comme contacté'}).click()
 await expect(page.getByRole('button',{name:/Contact enregistré/})).toBeDisabled()
 await page.getByLabel('Résultat observé').selectOption('retained')
 await page.getByRole('button',{name:'Enregistrer',exact:true}).click()
 await expect(page.getByRole('status').filter({hasText:'Suivi enregistré.'})).toBeVisible()
 await page.keyboard.press('Escape');await page.goto('/campagnes')
 await expect(page.getByRole('heading',{name:'Campagne pilote',exact:true})).toBeVisible()
 await expect(page.getByRole('heading',{name:'Suivi manuel, distinct du laboratoire uplift'})).toBeVisible()
})
