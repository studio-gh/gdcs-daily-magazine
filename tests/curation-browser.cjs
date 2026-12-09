const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const base = process.env.CSM_BASE_URL || 'http://127.0.0.1:4173';

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXECUTABLE_PATH || undefined });
  for (const viewport of [{width: 1280, height: 900}, {width: 390, height: 844}]) {
    const context = await browser.newContext({viewport});
    const page = await context.newPage();
    await page.goto(base + '/');
    const first = page.locator('.curation-controls').first();
    assert.ok(await page.locator('.curation-controls').count() > 0);
    assert.equal(await first.locator('[data-rating="5"]').isDisabled(), true);
    await first.locator('[data-action="approve"]').click();
    await first.locator('[data-rating="5"]').click();
    await first.locator('[data-action="save"]').click();
    await page.reload();
    assert.equal(await page.locator('.curation-controls').first().locator('[data-action="approve"]').getAttribute('aria-pressed'), 'true');
    if (viewport.width < 600) await page.locator('.menu-button').click();
    await page.locator('.library-open').click();
    await page.locator('[data-filter="Rated"]').click();
    assert.equal(await page.locator('.library-count').innerText(), '1 article');
    await page.locator('.library-item [data-action="reject"]').click();
    await page.locator('[data-filter="Rejected"]').click();
    assert.equal(await page.locator('.library-count').innerText(), '1 article');
    await page.locator('[data-filter="Saved"]').click();
    assert.equal(await page.locator('.library-count').innerText(), '0 articles');
    await page.locator('[data-filter="Rejected"]').click();
    await page.locator('.library-item [data-action="reject"]').click();
    await page.locator('[data-filter="All"]').click();
    assert.equal(await page.locator('.library-count').innerText(), '0 articles');
    await page.goto(base + '/archive/2026-11-15/');
    assert.ok(await page.locator('.curation-controls').count() > 0);
    await page.locator('.curation-controls [data-action="save"]').first().click();
    await page.goto(base + '/weekly/2026-W46/');
    assert.ok(await page.locator('.curation-controls').count() > 0);
    await page.locator('.library-open').click();
    await page.locator('[data-filter="Saved"]').click();
    assert.equal(await page.locator('.library-count').innerText(), '1 article');
    await page.locator('.library-annotation summary').click();
    await page.locator('.library-annotation textarea').fill('A useful motion reference');
    await page.locator('.library-annotation input[name="tags"]').fill('Motion, Identity');
    await page.locator('.library-annotation button').click();
    await page.locator('.library-search').fill('useful motion');
    assert.equal(await page.locator('.library-count').innerText(), '1 article');
    await page.locator('.library-search').fill('no match here');
    assert.equal(await page.locator('.library-count').innerText(), '0 articles');
    await page.locator('.library-search').fill('');
    await page.locator('.library-tag').selectOption('Motion');
    assert.equal(await page.locator('.library-count').innerText(), '1 article');
    const downloadPromise = page.waitForEvent('download');
    await page.locator('.library-export').click();
    const download = await downloadPromise;
    const path = await download.path();
    await page.evaluate(() => localStorage.removeItem('csm-editorial-library-v1'));
    await page.reload();
    await page.locator('.library-open').click();
    await page.locator('.library-import').setInputFiles(path);
    await page.waitForFunction(() => document.querySelector('.curation-notice').textContent.startsWith('Imported'));
    assert.equal(await page.locator('.library-count').innerText(), '1 article');
    await page.locator('.library-annotation summary').click();
    assert.equal(await page.locator('.library-annotation textarea').inputValue(), 'A useful motion reference');
    await context.close();
  }

  const stableIssue = base + '/archive/2026-12-08/';
  for (const width of [320, 390, 768, 1024, 1440]) {
    const context = await browser.newContext({viewport: {width, height: 844}, reducedMotion: 'reduce'});
    const page = await context.newPage();
    await page.route('**/*', route => new URL(route.request().url()).origin === new URL(base).origin ? route.continue() : route.abort());
    const response = await page.goto(stableIssue);
    assert.equal(response.status(), 200);
    const mood = page.locator('.moodboard-grid .mood-item');
    const first = await mood.nth(0).boundingBox(), second = await mood.nth(1).boundingBox();
    assert.ok(first.height >= 390 && second.height >= 390);
    if (width >= 1024) {
      assert.ok(first.width > second.width * 1.9 && second.width > 250);
    } else if (width <= 640) {
      assert.ok(Math.abs(first.width - (width - 36)) < 1 && second.y > first.y + first.height);
      assert.ok(await page.locator('.scroll-cue').isVisible());
    } else {
      assert.ok(Math.abs(first.width - second.width) < 1 && second.x > first.x);
    }
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
    const bookmark = page.locator('.curation-controls [data-action="save"]').first();
    await bookmark.focus();
    await page.keyboard.press('Space');
    assert.equal(await bookmark.getAttribute('aria-pressed'), 'true');
    assert.equal(await bookmark.evaluate(el => el === document.activeElement), true);
    if (width < 980) await page.locator('.menu-button').click();
    const library = page.locator('.library-open');
    await library.click();
    assert.equal(await page.locator('dialog').evaluate(el => el.matches(':modal')), true);
    assert.equal(await page.locator('.library-count').textContent(), '1 article');
    await page.keyboard.press('Escape');
    await page.waitForFunction(() => !document.querySelector('dialog').open && document.activeElement.matches('.library-open'));
    await page.evaluate(() => { window.print = () => { window.didPrint = true; }; });
    await page.getByRole('button', {name:'Print this issue'}).click();
    assert.equal(await page.evaluate(() => window.didPrint), true);
    await page.emulateMedia({media: 'print'});
    assert.equal(await bookmark.isVisible(), false);
    assert.equal(await mood.first().isVisible(), true);
    await context.close();
  }
  const noScript = await browser.newContext({javaScriptEnabled: false});
  const noScriptPage = await noScript.newPage();
  await noScriptPage.goto(stableIssue, {waitUntil: 'domcontentloaded'});
  assert.equal(await noScriptPage.locator('.lead-story').evaluate(el => getComputedStyle(el).opacity), '1');
  await noScript.close();
  await browser.close();
  console.log('Curation browser checks passed');
})().catch(error => { console.error(error); process.exit(1); });
