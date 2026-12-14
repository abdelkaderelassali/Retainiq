import { test, expect } from '@playwright/test'
import path from 'node:path'

test('deployed homepage is the new sidebar workspace, not the assistant landing',async({page,request})=>{
  const errors=[];page.on('pageerror',error=>errors.push(error.message))
  await page.setViewportSize({width:1600,height:1050})
  await page.goto('/?workspace=3')
  await expect(page.getByRole('heading',{name:'Vue d’ensemble',exact:true})).toBeVisible()
  await expect(page.locator('.kpi-card')).toHaveCount(4)
  await expect(page.locator('.priority-row')).toHaveCount(5)
  await expect(page.locator('.app-sidebar')).toBeVisible()
  await expect(page.locator('.composer')).toHaveCount(0)
  await expect(page.getByRole('heading',{name:'Anticipez le départ de vos clients'})).toHaveCount(0)
  expect((await (await request.get('/workspace-version.json')).json()).experience).toBe('sidebar-workspace')
  await page.screenshot({path:path.resolve('../artifacts/workspace-v3-overview.png'),fullPage:true})
  expect(errors).toEqual([])
})

test('server paginated clients, full-dataset search and drawer',async({page,request})=>{
  const first=await (await request.get('/api/customers?page=1&page_size=20')).json()
  const second=await (await request.get('/api/customers?page=2&page_size=20')).json()
  expect(first.rows).toHaveLength(20);expect(second.rows).toHaveLength(20)
  expect(first.rows[0].snapshot_id).not.toBe(second.rows[0].snapshot_id)
  const target=second.rows.at(-1).customer_id
  await page.goto('/clients')
  await expect(page.locator('tbody tr')).toHaveCount(20)
  await page.getByRole('button',{name:'Page suivante',exact:true}).click()
  await expect(page.getByText('2 /',{exact:false})).toBeVisible()
  await page.getByRole('textbox',{name:'Rechercher un client'}).fill(target)
  await expect(page.locator('tbody tr')).toHaveCount(1)
  await expect(page.getByRole('button',{name:target,exact:true})).toBeVisible()
  await page.getByRole('button',{name:target,exact:true}).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await expect(page.getByRole('heading',{name:'Signaux de revue'})).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await page.getByRole('textbox',{name:'Rechercher un client'}).fill('zz-no-client-987')
  await expect(page.getByText('Aucun client ne correspond à votre sélection.')).toBeVisible()
})

test('client filters, sorting and export work against the real API',async({page})=>{
  await page.goto('/clients')
  await page.getByRole('button',{name:'Filtres',exact:true}).click()
  await page.getByLabel('Offre',{exact:true}).selectOption('Premium')
  await expect(page.locator('tbody tr').first()).toBeVisible()
  expect((await page.locator('tbody tr td:nth-child(2)').allTextContents()).every(text=>text==='Premium')).toBeTruthy()
  await page.getByLabel('Trier les clients').selectOption('value')
  await page.getByLabel('Clients par page').selectOption('50')
  await expect(page.locator('tbody tr')).toHaveCount(50)
  const downloadPromise=page.waitForEvent('download')
  await page.getByRole('link',{name:'Exporter les clients'}).click()
  expect((await downloadPromise).suggestedFilename()).toBe('retainiq-clients.csv')
  await page.setViewportSize({width:1600,height:1050})
  await page.screenshot({path:path.resolve('../artifacts/workspace-v3-clients.png'),fullPage:true})
})

test('separate analytics, model and infrastructure screens',async({page})=>{
  await page.goto('/analyses')
  await expect(page.getByRole('heading',{name:'Analyses du churn'})).toBeVisible()
  await expect(page.getByText('ROC AUC',{exact:true})).toHaveCount(0)
  await page.getByLabel('Comparer le risque').selectOption('regions')
  await expect(page.getByText('Régions',{exact:true})).toBeVisible()
  await page.getByRole('tab',{name:'Historique',exact:true}).click()
  await expect(page.getByRole('img',{name:'Évolution du taux de résiliation historique'})).toBeVisible()
  await page.getByRole('link',{name:'Modèle prédictif',exact:true}).click()
  await expect(page).toHaveURL(/\/modele$/)
  await expect(page.getByRole('heading',{name:'Évaluation du modèle'})).toBeVisible()
  await expect(page.getByText('ROC AUC',{exact:true})).toBeVisible()
  await page.getByText('Évaluation détaillée',{exact:true}).click()
  await expect(page.locator('.model-details').getByText(/^Précision/)).toBeVisible()
  await page.getByRole('link',{name:'Infrastructure',exact:true}).click()
  await expect(page.locator('.service-row')).toHaveCount(5)
  await expect(page.getByText('ROC AUC',{exact:true})).toHaveCount(0)
})

test('data catalog and files stay in their own screen',async({page})=>{
  await page.goto('/donnees')
  await expect(page.getByRole('heading',{name:'Sources de données'})).toBeVisible()
  await page.getByRole('button',{name:'Explorer le catalogue de données'}).click()
  await page.getByRole('textbox',{name:'Rechercher un jeu de données'}).fill('silver')
  await page.locator('.dataset-row').first().click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  await page.getByRole('tab',{name:'Fichiers CSV'}).click()
  await page.locator('input[type=file]').setInputFiles({name:'clients.csv',mimeType:'text/csv',buffer:Buffer.from('customer_id,plan\nTEST-1,Premium\n')})
  await expect(page.getByRole('cell',{name:'TEST-1'})).toBeVisible()
})

test('assistant answers a real question with the local AI or the rule fallback',async({page,request})=>{
  test.setTimeout(200000)
  const status=await(await request.get('/api/assistant/status')).json()
  await page.goto('/assistant')
  await expect(page.locator('.composer')).toBeVisible()
  await page.getByRole('button',{name:'Quels clients risquent de partir ?'}).click()
  await expect(page.locator('.answer-panel').first()).toBeVisible()
  await expect(page.locator('.ai-thinking, .ai-answer, .answer-summary').first()).toBeVisible()
  await expect(page.locator('.ai-answer, .answer-summary').first()).toBeVisible({timeout:180000})
  await expect(page.locator('tbody tr')).toHaveCount(5)
  if(status.online){
    await expect(page.locator('.ai-answer .ai-text')).not.toBeEmpty()
    await expect(page.locator('.ai-sources code').first()).toContainText('Résumé du portefeuille')
  }
})

test('AI answer shows sources, number check and follow-up history',async({page})=>{
  const bodies=[]
  await page.route('**/api/analyze',async route=>{
    bodies.push(route.request().postDataJSON())
    const rows=[{snapshot_id:'s1',customer_id:'L000000119',plan:'Essential',region:'Rabat',churn_probability:.578,risk_band:'High',retention_value:13.79,monthly_fee:49,signals:''}]
    await route.fulfill({json:bodies.length===1
      ?{kind:'ai',model:'qwen2.5:7b',seconds:9.1,answer:'L’offre **Essential** est la plus risquée.\n\n- L000000119 : 57,8 %',tools:[{name:'lister_clients',arguments:{offre:'Essential',tri:'priorite'}}],rows,unverified_numbers:[]}
      :{kind:'ai',model:'qwen2.5:7b',seconds:4,answer:'Risque de 99 %.',tools:[],rows:[],unverified_numbers:['99']}})
  })
  await page.goto('/assistant')
  await page.locator('#question').fill('Quelle offre est la plus risquée ?')
  await page.locator('#question').press('Enter')
  await expect(page.locator('.ai-text strong')).toHaveText('Essential')
  await expect(page.locator('.ai-text li')).toHaveCount(1)
  await expect(page.locator('.ai-verify.ok')).toBeVisible()
  await expect(page.locator('.ai-sources code')).toHaveText('Liste de clients · Essential · par priorité')
  await page.locator('#question').fill('Et le premier ?')
  await page.getByRole('button',{name:'Envoyer'}).click()
  await expect(page.locator('.ai-verify.warn')).toContainText('99')
  expect(bodies[1].history).toEqual([{role:'user',content:'Quelle offre est la plus risquée ?'},{role:'assistant',content:'L’offre **Essential** est la plus risquée.\n\n- L000000119 : 57,8 %'}])
  await expect(page.locator('.thread-turn')).toHaveCount(2)
})

test('assistant falls back to rule answers when the AI is unavailable',async({page,request})=>{
  const overview=await(await request.get('/api/overview')).json()
  const rows=(await(await request.get('/api/predictions?positive_only=1&limit=20')).json()).rows
  await page.route('**/api/analyze',route=>route.fulfill({json:{kind:'retention',filters:{},overview,rows,ai_unavailable:true,ai_reason:'connection refused'}}))
  await page.goto('/assistant')
  await page.getByRole('button',{name:'Quels clients risquent de partir ?'}).click()
  await expect(page.locator('.ai-fallback')).toBeVisible()
  await expect(page.locator('tbody tr')).toHaveCount(5)
})

test('mobile workspace, page refresh and back navigation',async({page})=>{
  await page.setViewportSize({width:390,height:844})
  await page.goto('/')
  await expect(page.locator('.kpi-card')).toHaveCount(4)
  await page.screenshot({path:path.resolve('../artifacts/workspace-v3-mobile.png'),fullPage:true})
  await page.getByRole('button',{name:'Ouvrir la navigation'}).click()
  await page.getByRole('link',{name:/^Clients/}).click()
  await expect(page).toHaveURL(/\/clients$/)
  await page.reload()
  await expect(page.getByRole('heading',{name:'Clients',exact:true})).toBeVisible()
  for(const route of ['/analyses','/donnees','/modele','/systeme','/assistant']){
    await page.goto(route)
    await expect(page.locator('h1')).toBeVisible()
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy()
  }
  await page.goto('/clients')
  await page.getByRole('button',{name:'Ouvrir la navigation'}).click()
  await page.getByRole('link',{name:'Analyses du churn',exact:true}).click()
  await page.goBack()
  await expect(page).toHaveURL(/\/clients$/)
})
