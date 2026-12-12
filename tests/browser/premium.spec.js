const {test,expect}=require('@playwright/test');
const {execFileSync}=require('node:child_process');
let fixture;
test.beforeAll(()=>{fixture=JSON.parse(execFileSync('python',['tests/browser/premium_fixture.py'],{encoding:'utf8'}));});
async function cookie(context,value){await context.addCookies([{name:'session',value,url:'http://127.0.0.1:5000',httpOnly:true,sameSite:'Lax'}]);}
for(const width of [320,768,1440]){
 test(`Premium layout and keyboard at ${width}px`,async({page})=>{
  await page.setViewportSize({width,height:900});
  await page.goto('/premium');
  const reject=page.getByRole('button',{name:'Recusar não essenciais',exact:true});
  if(await reject.isVisible())await reject.click();
  await expect(page.getByRole('heading',{level:1})).toHaveText('Mais espaço para aprender.');
  await expect(page.getByText('O conhecimento científico continua aberto')).toBeVisible();
  for(const dark of [false,true]){
   await page.evaluate(dark=>document.documentElement.classList.toggle('dark',dark),dark);
   expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
   await page.screenshot({path:`test-results/premium-${width}-${dark?'dark':'light'}.png`,fullPage:true});
  }
  await page.goto('/premium/biblioteca');
  await expect(page.locator('.premium-library-heading')).toHaveCount(0);
  await expect(page.getByRole('heading',{level:1})).toHaveText('Biblioteca Premium');
  const nav=await page.locator('.premium-public-workspace-nav').boundingBox();
  const filters=await page.locator('.premium-catalogue-filter').boundingBox();
  expect(nav).not.toBeNull();
  expect(filters).not.toBeNull();
  expect(filters.y-(nav.y+nav.height)).toBeLessThanOrEqual(32);
  await page.locator('#premium-kind').focus();
  await page.keyboard.press('ArrowDown');
  await expect(page.locator('#premium-kind')).toHaveValue('course');
  await page.keyboard.press('Tab');
  await expect(page.getByLabel('Categoria',{exact:true})).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByLabel('Recurso',{exact:true})).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByLabel('Formato',{exact:true})).toBeFocused();
  await page.keyboard.press('Tab');
  const edition=page.getByLabel('Idioma da edição',{exact:true});
  await expect(edition).toBeFocused();
  await page.keyboard.press('End');
  await expect(edition).toHaveValue('all');
  await page.keyboard.press('Tab');
  const sort=page.getByLabel('Ordenar por',{exact:true});
  await expect(sort).toBeFocused();
  await page.keyboard.press('ArrowDown');
  await expect(sort).toHaveValue('newest');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button',{name:'Filtrar',exact:true})).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(url=>url.pathname==='/premium/biblioteca' && url.searchParams.get('tipo')==='course' && url.searchParams.get('idioma')==='all' && url.searchParams.get('ordem')==='newest');
  await expect(edition).toHaveValue('all');
  await expect(sort).toHaveValue('newest');
  for(const dark of [false,true]){
   await page.evaluate(dark=>document.documentElement.classList.toggle('dark',dark),dark);
   expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
   await page.screenshot({path:`test-results/library-${width}-${dark?'dark':'light'}.png`,fullPage:true});
  }
 });
}
test('anonymous, free reader and subscriber access are distinct',async({page,context})=>{
 const path=`/premium/conteudos/${fixture.content_id}`;
 let response=await page.goto(path);expect(response.status()).toBe(403);
 expect(await page.content()).not.toContain(fixture.secret);
 await cookie(context,fixture.free_cookie);
 response=await page.goto(path);expect(response.status()).toBe(403);
 expect(await page.content()).not.toContain(fixture.secret);
 await cookie(context,fixture.member_cookie);
 response=await page.goto(path);expect(response.status()).toBe(200);
 await expect(page.getByText(fixture.secret)).toBeVisible();
 expect(response.headers()['cache-control']).toContain('no-store');
});
test('primary admin grants and cancels complimentary access',async({page,context,browser})=>{
 await cookie(context,fixture.admin_cookie);
 await page.goto('/admin/premium/assinaturas/nova');
 await page.getByLabel('Identificador da conta').fill(String(fixture.owner_id));
 await page.getByLabel('Plano',{exact:true}).selectOption(String(fixture.plan_id));
 await page.getByLabel('Início em UTC').fill('2026-01-01T00:00');
 await page.getByLabel('Fim em UTC').fill('2090-01-01T00:00');
 await page.getByLabel('Motivo da oferta').fill('Oferta para ensaio no navegador');
 await page.getByLabel('Confirmo que este acesso é uma oferta sem cobrança.').check();
 await page.getByRole('button',{name:'Conceder acesso',exact:true}).click();
 await expect(page).toHaveURL(/\/admin\/premium\/?$/);
 const row=page.locator('.premium-admin-card').filter({hasText:`Conta #${fixture.owner_id}`});
 await row.getByRole('link',{name:'Gerir acesso'}).click();
 await page.setViewportSize({width:320,height:900});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
 const reader=await browser.newContext();await cookie(reader,fixture.free_cookie);
 const readerPage=await reader.newPage();
 expect((await readerPage.goto(`/premium/conteudos/${fixture.content_id}`)).status()).toBe(200);
 await page.getByLabel('Estado',{exact:true}).selectOption('cancelled');
 await page.getByLabel('Motivo da alteração').fill('Cancelamento da oferta de teste');
 await page.getByRole('button',{name:'Guardar alteração'}).click();
 expect((await readerPage.goto(`/premium/conteudos/${fixture.content_id}`)).status()).toBe(403);
 await reader.close();
});

test('library combines search and category without exposing reserved body',async({page})=>{
 await page.goto('/premium/biblioteca');
 await page.getByLabel('Pesquisar recursos',{exact:true}).fill(fixture.title);
 await page.getByLabel('Categoria',{exact:true}).selectOption('Investigação de teste');
 await page.getByRole('button',{name:'Filtrar',exact:true}).click();
 await expect(page.getByRole('heading',{name:fixture.title})).toBeVisible();
 expect(await page.content()).not.toContain(fixture.secret);
 await page.getByLabel('Pesquisar recursos',{exact:true}).fill('sem-resultado-inexistente');
 await page.getByRole('button',{name:'Filtrar',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Sem resultados para estes filtros'})).toBeVisible();
});

for(const width of [320,768,1440]){
 test(`Premium administration layout at ${width}px`,async({page,context})=>{
  await cookie(context,fixture.admin_cookie);
  await page.setViewportSize({width,height:1000});
  await page.goto('/admin/premium/');
  await expect(page.getByRole('navigation',{name:'Gestão Premium'}).getByRole('link',{name:'Visão geral',exact:true})).toHaveAttribute('aria-current','page');
  await expect(page.getByRole('heading',{name:'Planos Premium',exact:true})).toBeVisible();
  for(const dark of [false,true]){
   await page.evaluate(dark=>document.body.classList.toggle('admin-dark',dark),dark);
   expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
   await page.screenshot({path:`test-results/admin-premium-${width}-${dark?'dark':'light'}.png`,fullPage:true});
  }
 });
}
for(const width of [320,1440]){
 test(`Premium grouped administration navigation at ${width}px`,async({page,context})=>{
  await cookie(context,fixture.admin_cookie);
  await page.setViewportSize({width,height:900});
  await page.goto('/admin/premium/');
  const nav=page.getByRole('navigation',{name:'Gestão Premium'});
  const catalogue=nav.locator('summary').filter({hasText:'Catálogo'});
  const commercial=nav.locator('summary').filter({hasText:'Comercial'});
  await catalogue.focus();
  await page.keyboard.press('Enter');
  await expect(nav.getByRole('link',{name:'Biblioteca Exclusiva',exact:true})).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(catalogue).toBeFocused();
  await expect(nav.getByRole('link',{name:'Biblioteca Exclusiva',exact:true})).toBeHidden();
  await commercial.click();
  await expect(nav.getByRole('link',{name:'Cupões',exact:true})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
  await nav.getByRole('link',{name:'Cupões',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Cupões de desconto',exact:true})).toBeVisible();
  await commercial.click();
  await expect(nav.getByRole('link',{name:'Cupões',exact:true})).toHaveAttribute('aria-current','page');
  await page.screenshot({path:`test-results/premium-workspace-${width}.png`,fullPage:true});
 });
}

test('a single configured plan stays readable on desktop',async({page})=>{
 await page.setViewportSize({width:1440,height:1000});
 await page.goto('/premium');
 const reject=page.getByRole('button',{name:'Recusar não essenciais',exact:true});
 if(await reject.isVisible())await reject.click();
 // Exercise the one-card layout without changing configured products or prices.
 await page.locator('.premium-plan-card').evaluateAll(cards=>cards.slice(1).forEach(card=>card.remove()));
 await page.locator('#planos').evaluate(section=>section.classList.add('premium-plans-single'));
 const card=page.locator('.premium-plan-card');
 await expect(card).toHaveCount(1);
 const box=await card.boundingBox();
 expect(box.width).toBeLessThanOrEqual(541);
 await expect(card.getByText('Renovação e cancelamento',{exact:true})).toHaveCount(0);
 await expect(card.getByRole('link',{name:'Consultar condições'})).toHaveAttribute('href', /\/premium\/planos\/\d+\/condicoes$/);
 await card.screenshot({path:'test-results/premium-single-plan.png'});
 for(const dark of [false,true]){
  await page.evaluate(dark=>document.documentElement.classList.toggle('dark',dark),dark);
  await page.locator('#planos').screenshot({path:`test-results/premium-plan-section-${dark?'dark':'light'}.png`});
 }
 await page.locator('.premium-formats').screenshot({path:'test-results/premium-formats-redesign.png'});
 await expect(page.getByRole('heading',{name:'Já recebeu um acesso?',exact:true})).toHaveCount(0);
 const premiumNav=page.getByRole('navigation',{name:'Premium',exact:true});
 const login=premiumNav.getByRole('link',{name:'Entrar no Premium',exact:true});
 await expect(login).toBeVisible();
 await expect(login).toHaveAttribute('href',/\/premium\/entrar$/);
});

test('private PDF and integrated reader require a valid member',async({page,context})=>{
 let response=await page.goto('/premium/ficheiros/'+fixture.pdf_id);
 expect(response.status()).toBe(403);
 await cookie(context,fixture.member_cookie);
 response=await page.goto('/premium/conteudos/'+fixture.book_id+'/leitor');
 expect(response.status()).toBe(200);
 await expect(page.getByRole('heading',{name:fixture.book_title,exact:true})).toBeVisible();
 await expect(page.locator('iframe.premium-document-frame')).toHaveAttribute('src',new RegExp('/premium/ficheiros/'+fixture.pdf_id));
 await page.getByLabel('Marcador de leitura',{exact:true}).fill('Retomar esta leitura');
 await page.getByRole('button',{name:'Guardar posição e marcador',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Marcadores guardados'})).toBeVisible();
});
test('resource editor adapts event fields and stays within the screen',async({page,context})=>{
 await cookie(context,fixture.admin_cookie);
 for(const width of [320,768,1440]){
  await page.setViewportSize({width,height:1000});
  await page.goto('/admin/premium/conteudos/novo');
  await expect(page.getByRole('heading',{name:'Adicionar recurso',exact:true})).toBeVisible();
  await page.getByLabel('Tipo de recurso',{exact:true}).selectOption('event');
  await expect(page.getByLabel('Capacidade',{exact:true})).toBeVisible();
  await page.getByLabel('Tipo de recurso',{exact:true}).selectOption('ebook');
  await expect(page.getByLabel('Capacidade',{exact:true})).toBeHidden();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
  await page.screenshot({path:'test-results/premium-resource-editor-'+width+'.png',fullPage:true});
 }
});

test('plan terms show the price and available action on desktop and mobile', async ({ page }) => {
  for (const width of [320, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(`/premium/planos/${fixture.plan_id}/condicoes`);
    const reject = page.getByRole('button', { name: 'Recusar não essenciais', exact: true });
    if (await reject.isVisible()) await reject.click();
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(fixture.plan_name);
    await expect(page.getByRole('heading', { name: 'Pagamento e validade' })).toBeVisible();
    const summary = page.locator('.premium-contract-summary');
    await expect(summary).toContainText('150.00 MZN');
    await expect(summary.getByRole('link', { name: 'Conhecer a biblioteca' })).toBeVisible();
    await expect(summary.getByRole('link', { name: 'Subscrever agora' })).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy();
    await page.screenshot({ path: `test-results/premium-conditions-${width}.png`, fullPage: true });
  }
});

test('expanding annual benefits does not stretch the monthly plan', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/premium');
  const reject = page.getByRole('button', { name: 'Recusar não essenciais', exact: true });
  if (await reject.isVisible()) await reject.click();

  const monthly = page.getByRole('article').filter({ has: page.locator(`#premium-plan-${fixture.plan_id}`) });
  const annual = page.getByRole('article').filter({ has: page.locator(`#premium-plan-${fixture.annual_plan_id}`) });
  await expect(monthly.locator('.premium-plan-ribbon')).toHaveText(/Mensal/i);
  await expect(annual.locator('.premium-plan-ribbon')).toHaveText(/Anual/i);
  const monthlyBefore = await monthly.boundingBox();
  const annualBefore = await annual.boundingBox();
  await annual.getByText('Benefícios incluídos', { exact: true }).focus();
  await page.keyboard.press('Enter');
  await expect(annual.getByText('Livros digitais', { exact: true })).toBeVisible();
  expect((await annual.boundingBox()).height).toBeGreaterThan(annualBefore.height);
  expect((await monthly.boundingBox()).height).toBeCloseTo(monthlyBefore.height, 0);
  await expect(monthly.getByRole('link', { name: 'Consultar condições' })).toBeVisible();
});
