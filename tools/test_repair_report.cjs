const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { pathToFileURL } = require('node:url');

(async () => {
  const browser = await chromium.launch();
  try {
    for (const width of [1440, 390, 320]) {
      const page = await browser.newPage({ viewport: { width, height: 900 }, acceptDownloads: true });
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(pathToFileURL(process.argv[2]).href);
      await page.click('[data-case="1"]');
      const repair = await page.locator('#repair').innerText();
      for (const text of ['J1.B6', 'J1.B7', '24', '编辑器重开：未验证', '实板：未验证']) {
        assert.ok(repair.includes(text), repair);
      }
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      const downloaded = page.waitForEvent('download');
      await page.click('#download');
      const report = JSON.parse(fs.readFileSync(await (await downloaded).path()));
      assert.equal(report.repair.target_resolved, true);
      assert.equal(report.repair.editor_reopened, false);
      assert.equal(report.repair.hardware_verified, false);
      await page.click('[data-case="0"]');
      assert.equal(await page.locator('#repair').innerText(), '');
      assert.deepEqual(errors, []);
      await page.close();
      console.log(width, 'repair report passed');
    }
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
