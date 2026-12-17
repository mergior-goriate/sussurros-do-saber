const {test,expect}=require('@playwright/test');
const {execFileSync}=require('node:child_process');
test('an English browser negotiates English once and can explicitly choose Portuguese',async({browser})=>{
 const context=await browser.newContext({locale:'en-US'});
 const page=await context.newPage();
 await page.goto('http://127.0.0.1:5000/');
 await expect(page).toHaveURL('http://127.0.0.1:5000/en/');
 await expect(page.locator('html')).toHaveAttribute('lang','en');
 await page.locator('.language-selector').getByRole('link',{name:'PT',exact:true}).click();
 await expect(page).toHaveURL('http://127.0.0.1:5000/');
 await expect(page.locator('html')).toHaveAttribute('lang','pt-MZ');
 await page.reload();
 await expect(page).toHaveURL('http://127.0.0.1:5000/');
 await context.close();
});
for(const width of [320,768,1440]){
 test(`reviewed PT/EN article, language switch and layout at ${width}px`,async({page})=>{
  const fixture=JSON.parse(execFileSync('python',['tests/browser/internationalization_fixture.py'],{encoding:'utf8'}));
  await page.setViewportSize({width,height:1000});
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  await page.goto('/artigo/'+fixture.slug);
  const selector=page.locator('.language-selector');await expect(selector).toBeVisible();
  await selector.getByRole('link',{name:'EN',exact:true}).click();
  await expect(page).toHaveURL(new RegExp('/en/artigo/'+fixture.slug+'$'));
  await expect(page.locator('html')).toHaveAttribute('lang','en');
  await expect(page.locator('h1').first()).toHaveText(fixture.title);
  for(const dark of [false,true]){
   await page.evaluate(dark=>document.documentElement.classList.toggle('dark',dark),dark);
   expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
  }
  await selector.getByRole('link',{name:'PT',exact:true}).click();
  await expect(page).toHaveURL(new RegExp('/artigo/'+fixture.slug+'$'));
  await expect(page.locator('html')).toHaveAttribute('lang','pt-MZ');
  await expect(page.locator('h1').first()).toHaveText(fixture.portuguese);
  expect(errors).toEqual([]);
 });
}
test('translation administration is private and exposes the queue and interface catalogue',async({page,context})=>{
 const cookie=execFileSync('python',['tests/browser/staff_fixture.py'],{encoding:'utf8'}).trim();
 await context.addCookies([{name:'session',value:cookie,url:'http://127.0.0.1:5000',httpOnly:true,sameSite:'Lax'}]);
 await page.goto('/admin/internacionalizacao/');
 await expect(page.getByRole('heading',{name:'Tradução de artigos',exact:true})).toBeVisible();
 await page.getByRole('link',{name:'Traduzir interface e páginas institucionais',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Interface e páginas institucionais',exact:true})).toBeVisible();
});

test('glossary search accepts unaccented text and reports empty results',async({page})=>{
 await page.goto('/recursos');
 await page.locator('#glossarySearch').fill('  hipotese ');
 await expect(page.locator('#glossaryList strong')).toHaveText(['Hipótese']);
 await page.locator('#glossarySearch').fill('xyz999');
 await expect(page.locator('#glossaryList')).toHaveText('Nenhum conceito encontrado.');
 await page.locator('#glossarySearch').clear();
 await expect(page.locator('#glossaryList strong')).toHaveCount(6);
});
test('manual English choice covers public navigation, tools and author sign-in',async({page})=>{
 await page.goto('/sobre');
 await page.locator('.language-selector').getByRole('link',{name:'EN',exact:true}).click();
 await expect(page).toHaveURL(/\/en\/sobre$/);
 await expect(page.getByRole('heading',{name:'Scientific knowledge that speaks to everyone.',exact:true})).toBeVisible();
 await page.goto('/servicos');
 await expect(page).toHaveURL(/\/en\/servicos$/);
 await page.goto('/recursos');
 await expect(page).toHaveURL(/\/en\/recursos$/);
 await page.locator('#dataValues').fill('1,2,3');
 await page.locator('#calculateStats').click();
 await expect(page.locator('#statsResult')).toContainText('Mean');
 await expect(page.locator('#statsResult')).toContainText('Median');
 await expect(page.locator('#statsResult strong')).toHaveText(['3','2.00','2','2']);
 await page.locator('#dataValues').fill('-3, 2, 7, 8');
 await page.locator('#calculateStats').click();
 await expect(page.locator('#statsResult strong')).toHaveText(['4','3.50','4.5','11']);
 await page.locator('#dataValues').fill('3, invalid, 7');
 await page.locator('#calculateStats').click();
 await expect(page.locator('#statsResult')).toHaveText('Enter valid values.');
 await page.goto('/contacto');
 await expect(page.getByRole('button',{name:'Send message',exact:true})).toBeVisible();
 await page.goto('/submissoes/entrar');
 await expect(page).toHaveURL(/\/en\/submissoes\/entrar$/);
 await expect(page.locator('html')).toHaveAttribute('lang','en');
 await page.goto('/sobre');
 await page.locator('.language-selector').getByRole('link',{name:'PT',exact:true}).click();
 await expect(page).toHaveURL(/\/sobre$/);
 await expect(page.locator('html')).toHaveAttribute('lang','pt-MZ');
});
