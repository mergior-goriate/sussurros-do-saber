const {test,expect} = require('@playwright/test');

test('publication strip is separated from the newsletter, keeps all three logos clickable, and adapts to mobile', async ({page}) => {
  await page.emulateMedia({reducedMotion:'reduce'});
  for (const width of [1440,768,390,320]) {
    await page.setViewportSize({width,height:900});
    await page.goto('/');
    const consent = page.getByRole('button',{name:'Recusar não essenciais'});
    if (await consent.isVisible()) await consent.click();
    const strip = page.locator('.footer-editions');
    await strip.scrollIntoViewIfNeeded();
    const links=strip.getByRole('link');
    await expect(links).toHaveCount(3);
    for (const item of await links.all()) {
      await expect(item).toBeVisible();
      const image=item.locator('img');
      await expect.poll(() => image.evaluate(img=>img.complete&&img.naturalWidth>0)).toBeTruthy();
      const box=await item.boundingBox();
      expect(box.height).toBeGreaterThanOrEqual(44);
      const logo=await image.boundingBox();
      expect(logo.height).toBeLessThanOrEqual(width<=700?31:37);
      expect(box.x).toBeGreaterThanOrEqual(0);
      expect(box.x+box.width).toBeLessThanOrEqual(width+1);
    }
    const bottom=await page.locator('.newsletter-signup').boundingBox();
    const band=await strip.boundingBox();
    expect(band.height).toBeLessThanOrEqual(58);
    const gap=band.y-(bottom.y+bottom.height);
    expect(gap).toBeGreaterThanOrEqual(23);
    expect(gap).toBeLessThanOrEqual(49);
    await expect(page.locator('.footer-layout')).toBeVisible();
    expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width+1);
    await page.evaluate(()=>document.documentElement.classList.add('dark'));
    await expect(strip).toHaveCSS('background-color','rgb(32, 44, 53)');
  }
  for (const path of ['/noticias','/en/news']) {
    await page.goto(path);
    const newsletter=await page.locator('.news-page-newsletter').boundingBox();
    const band=await page.locator('.footer-editions').boundingBox();
    expect(band.y-(newsletter.y+newsletter.height)).toBeGreaterThanOrEqual(23);
    expect(band.y-(newsletter.y+newsletter.height)).toBeLessThanOrEqual(49);
  }
  await page.goto('/en/');
  const strip=page.locator('.footer-editions');
  await expect(strip).toHaveAttribute('aria-label','Sussurros do Saber publications');
  for (const [name,href] of [['Sussurros do Saber','/en/'],['SS News','/en/news'],['Scientific journal','/en/revistas']]) {
    await expect(strip.getByRole('link',{name,exact:true})).toHaveAttribute('href',href);
  }
  await strip.getByRole('link',{name:'SS News',exact:true}).click();
  await expect(page).toHaveURL(/\/en\/news$/);
  await page.locator('.footer-editions').getByRole('link',{name:'Scientific journal',exact:true}).click();
  await expect(page).toHaveURL(/\/en\/revistas$/);
});
