import { test, expect } from '@playwright/test'
import path from 'node:path'

test('deployed calibration compares all three mappings and avoids saturated scores',async({page,request})=>{
 const data=await(await request.get('/api/overview')).json()
 expect(data.model.calibration.sigmoid_validation_brier).toBeGreaterThan(0)
 const top=await(await request.get('/api/customers?page=1&page_size=20&sort=risk')).json()
 expect(top.rows.every(row=>row.churn_probability>0&&row.churn_probability<1)).toBeTruthy()
 await page.goto('/modele');await page.getByRole('tab',{name:'Calibration',exact:true}).click()
 await expect(page.getByText(/Comparaison sur validation indépendante/)).toContainText('sigmoïde :')
 await page.screenshot({path:path.resolve('../artifacts/fixes-calibration.png')})
})

test('quarantine shows the actual injected rejection',async({page,request})=>{
 const data=await(await request.get('/api/system')).json()
 expect(data.last_run.rejected_count).toBeGreaterThan(0)
 expect(data.last_run.metrics.rejected_examples.some(row=>row.snapshot_id==='demo-invalid-negative-fee-v1')).toBeTruthy()
 await page.goto('/systeme')
 await expect(page.getByRole('heading',{name:'Preuve de rejet — quarantaine'})).toBeVisible()
 await expect(page.getByText(/Injection volontaire de démonstration/)).toBeVisible()
 await page.screenshot({path:path.resolve('../artifacts/fixes-quarantine.png')})
})

test('seeded pilot displays simulated assignments and outcomes',async({page,request})=>{
 const data=await(await request.get('/api/campaigns')).json()
 const simulated=data.rows.filter(row=>row.simulated)
 expect(simulated.length).toBeGreaterThanOrEqual(16)
 expect(simulated.some(row=>row.contacted_at)).toBeTruthy()
 expect(simulated.some(row=>row.outcome==='retained')).toBeTruthy()
 expect(simulated.some(row=>row.outcome==='churned')).toBeTruthy()
 expect(simulated.filter(row=>row.arm==='control').every(row=>!row.contacted_at)).toBeTruthy()
 await page.goto('/campagnes')
 await expect(page.getByRole('heading',{name:'Démonstration — données simulées'})).toBeVisible()
 await expect(page.getByText('Simulé',{exact:true})).toHaveCount(simulated.length)
 await page.screenshot({path:path.resolve('../artifacts/fixes-campaign.png'),fullPage:true})
})
