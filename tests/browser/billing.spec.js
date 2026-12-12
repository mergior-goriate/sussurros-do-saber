const {test,expect}=require('@playwright/test');
const {execFileSync}=require('node:child_process');
let fixture;
test.beforeAll(()=>{fixture=JSON.parse(execFileSync('python',['tests/browser/billing_fixture.py'],{encoding:'utf8'}));});
test.beforeEach(async({context})=>{await context.addCookies([{name:'session',value:fixture.cookie,url:'http://127.0.0.1:5000',httpOnly:true,sameSite:'Lax'}]);});
test('payment history shows clear financial states without enabling test access',async({page})=>{
 await page.goto('/premium/pagamentos');
 await expect(page.getByRole('heading',{name:'A minha assinatura',exact:true})).toBeVisible();
 for(const text of ['Pendente','Confirmado','Recusado','Expirado'])await expect(page.getByText(`${text} · Teste`,{exact:true})).toBeVisible();
 for(const width of [320,768,1440]){
  await page.setViewportSize({width,height:900});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
 }
});
test('pending payment and disabled checkout do not request card data',async({page})=>{
 await page.goto(`/premium/pagamentos/${fixture.orders.pending}`);
 await expect(page.getByRole('heading',{name:'Pendente',exact:true})).toBeVisible();
 await expect(page.getByText('Teste: este pedido não activa acesso real.',{exact:true})).toBeVisible();
 await page.goto(`/premium/aderir/${fixture.plan}`);
 await expect(page.getByText('Os pagamentos deste plano ainda não estão disponíveis. Nenhuma cobrança foi iniciada.',{exact:true})).toBeVisible();
 await expect(page.locator('input[autocomplete="cc-number"],input[name="pan"],input[name="cvv"],input[name="card_number"]')).toHaveCount(0);
});

test('confirmation retains accessible layout at mobile, tablet and desktop widths',async({page})=>{
 await page.goto(`/premium/aderir/${fixture.plan}`);
 await expect(page.getByRole('heading',{name:'Confirmar subscrição',exact:true})).toBeVisible();
 for(const width of [320,768,1440]){
  await page.setViewportSize({width,height:900});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
  await page.screenshot({path:`test-results/subscription-confirm-${width}.png`,fullPage:true});
 }
 await page.goto(`/premium/pagamentos/${fixture.orders.paid}`);
 await expect(page.getByRole('link',{name:'Descarregar comprovativo PDF'})).toBeVisible();
});

test('monthly and annual plan survive authentication in the Premium account form',async({page,context})=>{
 for(const ident of [fixture.plan,fixture.annual]){
  await context.clearCookies();
  await page.goto(`/premium/aderir/${ident}`);
  await expect(page).toHaveURL(/premium\/entrar/);
  const form=page.locator('form').filter({has:page.locator('input[name="premium_return"]')});
  await form.locator('input[name="email"]').fill(fixture.email);
  await form.locator('input[name="password"]').fill(fixture.password);
  await form.getByRole('button',{name:'Entrar',exact:true}).click();
  await expect(page).toHaveURL(new RegExp(`/premium/aderir/${ident}$`));
  await expect(page.getByRole('heading',{name:'Confirmar subscrição',exact:true})).toBeVisible();
 }
});

test('Premium sign-in opens the dashboard before a subscription is purchased', async ({ page, context }) => {
 await context.clearCookies();
 await page.goto('/premium/entrar');
 const reject = page.getByRole('button', { name: 'Recusar não essenciais', exact: true });
 if (await reject.isVisible()) await reject.click();
 const form = page.locator('form.premium-member-form');
 await form.locator('input[name="email"]').fill(fixture.email);
 await form.locator('input[name="password"]').fill(fixture.password);
 await form.getByRole('button', { name: 'Entrar', exact: true }).click();
 await expect(page).toHaveURL(/\/premium\/painel$/);
 await expect(page.getByRole('heading', { name: 'Painel Premium', exact: true })).toBeVisible();
 await expect(page.locator('.site-header, #cookieConsent, #reader-dialog')).toHaveCount(0);
 await expect(page.getByRole('link', { name: 'Voltar ao portal' })).toBeVisible();
 await expect(page.getByRole('link', { name: 'Ver planos Premium' })).toBeVisible();
 await expect(page.getByRole('button', { name: 'Inscrever-me neste curso' })).toHaveCount(0);

 for (const width of [320, 768, 1440]) {
  await page.setViewportSize({ width, height: 900 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy();
 }
 const menu = page.getByRole('navigation', { name: 'Navegação Premium' });
 const theme = page.getByRole('button', { name: 'Alternar tema' });
 const initialTheme = await theme.getAttribute('aria-pressed');
 await theme.click();
 const updatedTheme = initialTheme === 'true' ? 'false' : 'true';
 await expect(theme).toHaveAttribute('aria-pressed', updatedTheme);
 await menu.getByRole('link', { name: 'Pagamentos' }).click();
 await expect(page).toHaveURL(/\/premium\/pagamentos$/);
 await expect(menu.getByRole('link', { name: 'Pagamentos' })).toHaveAttribute('aria-current', 'page');
 await expect(theme).toHaveAttribute('aria-pressed', updatedTheme);
 await page.goto('/premium/');
 await expect(page.locator('.site-header')).toBeVisible();
});

test('the Premium workspace compares published monthly and annual plans', async ({ page }) => {
 await page.goto('/premium/painel/planos');
 await expect(page.getByRole('heading', { name: 'Planos e subscrição', exact: true })).toBeVisible();
 const monthly = page.locator(`article[aria-labelledby="workspace-plan-${fixture.plan}"]`);
 const annual = page.locator(`article[aria-labelledby="workspace-plan-${fixture.annual}"]`);
 await expect(monthly).toContainText('500.00 MZN');
 await expect(annual).toContainText('1234.56 MZN');

 const periods = page.getByRole('navigation', { name: 'Período dos planos' });
 await periods.getByRole('link', { name: 'Anual', exact: true }).click();
 await expect(monthly).toHaveCount(0);
 await expect(annual).toBeVisible();
 await expect(periods.getByRole('link', { name: 'Anual', exact: true })).toHaveAttribute('aria-current', 'true');
 for (const width of [320, 768, 1440]) {
  await page.setViewportSize({ width, height: 900 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy();
 }
 await annual.getByRole('link', { name: 'Consultar condições' }).click();
 await expect(page).toHaveURL(new RegExp(`/premium/planos/${fixture.annual}/condicoes$`));
});
