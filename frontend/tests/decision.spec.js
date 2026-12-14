import {test,expect} from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'
const previews=[]
let initialState
test.afterAll(()=>fs.writeFileSync(path.resolve('../artifacts/decision-browser-fixtures.json'),JSON.stringify({plan_ids:previews})))

test('decision center shows constrained plan, fair baselines, simulated experiment and uplift evidence',async({page,request})=>{
 const state=await(await request.get('/api/decisions')).json()
 initialState=state
 expect(state.model.train_count).toBe(48000);expect(state.model.test_count).toBe(12000)
 expect(state.plan.summary.contacts).toBeLessThanOrEqual(state.plan.params.capacity)
 expect(state.plan.summary.cost).toBeLessThanOrEqual(state.plan.params.budget)
 expect(new Set(state.plan.selected.map(row=>row.customer_id)).size).toBe(state.plan.selected.length)
 expect(state.plan.random.trials).toBe(100)
 await page.goto('/decisions')
 await expect(page.getByRole('heading',{name:'Centre de décision',exact:true})).toBeVisible()
 await expect(page.getByText('Laboratoire simulé.',{exact:true})).toBeVisible()
 await expect(page.locator('.decision-strategies article')).toHaveCount(3)
 await expect(page.locator('.decision-table tbody tr')).toHaveCount(state.plan.selected.length)
 await page.screenshot({path:path.resolve('../artifacts/decision-center.png'),fullPage:true})
 await page.getByRole('tab',{name:'Résultats de campagne',exact:true}).click()
 await expect(page.getByRole('heading',{name:'Expérience simulée · groupe témoin 20 %'})).toBeVisible()
 await expect(page.locator('.decision-table tbody tr')).toHaveCount(state.run.rows.length)
 expect(state.run.rows.filter(row=>row.arm==='control').every(row=>row.cost===0&&!row.contacted&&row.action==='none')).toBeTruthy()
 await page.screenshot({path:path.resolve('../artifacts/decision-campaign.png')})
 await page.getByRole('tab',{name:'Modèle uplift',exact:true}).click()
 await expect(page.locator('.decision-table tbody tr')).toHaveCount(4)
 await expect(page.getByText(/RMSE d’uplift contre/)).toBeVisible()
})

test('budget form builds a real limited plan and handles zero resources',async({page})=>{
 test.setTimeout(60000)
 await page.goto('/decisions')
 await page.getByLabel('Budget disponible (u.)').fill('80')
 await page.getByLabel('Capacité de contact',{exact:true}).fill('6')
 let resultPromise=page.waitForResponse(response=>response.url().endsWith('/api/decisions/plan')&&response.request().method()==='POST')
 await page.getByRole('button',{name:'Construire le plan',exact:true}).click()
 let response=await resultPromise;expect(response.ok()).toBeTruthy();let {plan}=await response.json();previews.push(plan.id)
 expect(plan.params.budget).toBe(80);expect(plan.params.capacity).toBe(6)
 expect(plan.summary.cost).toBeLessThanOrEqual(80);expect(plan.summary.contacts).toBeLessThanOrEqual(6)
 await expect(page.locator('.decision-table tbody tr')).toHaveCount(plan.selected.length)
 await page.getByLabel('Budget disponible (u.)').fill('0')
 await page.getByLabel('Capacité de contact',{exact:true}).fill('0')
 resultPromise=page.waitForResponse(response=>response.url().endsWith('/api/decisions/plan')&&response.request().method()==='POST')
 await page.getByRole('button',{name:'Construire le plan',exact:true}).click()
 response=await resultPromise;expect(response.ok()).toBeTruthy();({plan}=await response.json());previews.push(plan.id)
 expect(plan.summary.contacts).toBe(0);expect(plan.summary.cost).toBe(0)
 await expect(page.getByText(/Aucune action rentable et abordable/)).toBeVisible()
 await expect(page.getByRole('button',{name:'Lancer la campagne simulée',exact:true})).toBeDisabled()
})

test('individual client exposes four action values from the uplift model',async({page,request})=>{
 const customers=await(await request.get('/api/customers?page=1&page_size=20')).json()
 const row=customers.rows[0]
 const data=await(await request.get(`/api/decisions/client?snapshot_id=${row.snapshot_id}`)).json()
 expect(data.options).toHaveLength(4)
 expect(data.recommended.net_value).toBe(Math.max(...data.options.map(item=>item.net_value)))
 await page.goto('/clients');await page.getByRole('button',{name:`Voir ${row.customer_id}`,exact:true}).click()
 await expect(page.getByRole('heading',{name:'Prochaine meilleure action',exact:true})).toBeVisible()
 await page.locator('.next-action').getByText('Comparer les quatre options').click()
 await expect(page.locator('.next-action')).toContainText('Ne rien faire')
})

test('real Kafka-created tasks appear and completion control sends the task id',async({page,request})=>{
 const data=await(await request.get('/api/alerts')).json()
 expect(data.rows.length).toBeGreaterThan(0)
 const task=data.rows.find(row=>row.status==='open');expect(task).toBeTruthy()
 await page.route('**/api/alerts/complete',async route=>{
  expect(route.request().postDataJSON().task_id).toBe(task.task_id)
  task.status='done';await route.fulfill({json:{done:true}})
 })
 await page.route('**/api/alerts',route=>route.fulfill({json:data}))
 await page.goto('/decisions');await page.getByRole('tab',{name:'Alertes temps réel',exact:true}).click()
 await expect(page.getByRole('heading',{name:'Échec de paiement, revue immédiate'})).toBeVisible()
 await page.screenshot({path:path.resolve('../artifacts/decision-alerts.png')})
 const row=page.locator('tbody tr').filter({hasText:task.customer_id})
 await row.getByRole('button',{name:'Marquer traitée',exact:true}).click()
 await expect(row.getByRole('button',{name:'Traitée',exact:true})).toBeDisabled()
})

test('decision center is navigable on mobile without page overflow',async({page,request})=>{
 const state=initialState||await(await request.get('/api/decisions')).json()
 await page.route('**/api/decisions',route=>route.fulfill({json:state}))
 await page.setViewportSize({width:390,height:844});await page.goto('/decisions')
 await expect(page.getByRole('heading',{name:'Centre de décision',exact:true})).toBeVisible()
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBeTruthy()
 await page.screenshot({path:path.resolve('../artifacts/decision-mobile.png'),fullPage:true})
 await page.getByRole('tab',{name:'Alertes temps réel',exact:true}).click()
 await expect(page.getByRole('heading',{name:'Échec de paiement, revue immédiate'})).toBeVisible()
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBeTruthy()
})
