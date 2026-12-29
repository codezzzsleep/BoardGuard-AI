const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("fs");
const { pathToFileURL } = require("url");
if (!process.argv[2]) throw Error("Usage: node tools/test_report.cjs demo.html");
(async () => {
  const browser = await chromium.launch();
  for (const [width, height] of [
    [1440, 1050],
    [390, 844],
    [320, 780],
  ]) {
    const page = await browser.newPage({ viewport: { width, height }, acceptDownloads: true });
    let errors = [];
    page.on("pageerror", (err) => errors.push(err.message));
    page.on("console", (msg) => {
      if (msg.type() === "error") errors.push(msg.text());
    });
    await page.goto(pathToFileURL(process.argv[2]).href);
    await page.waitForSelector(".block", { timeout: 3000 });
    await page.waitForTimeout(120);

    for (let i = 0; i < 6; i++) {
      await page.click('[data-case="' + i + '"]');
      await page.waitForTimeout(50);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      const txt = await page.locator("#overview").innerText();
      assert.ok(
        txt.includes(["共同失效点", "入口受阻", "先确认 SW1", "共同失效点", "原问题已消失", "新风险"][i]),
        txt,
      );
      if (i === 0) {
        assert.ok((await page.locator("#trial").innerText()).includes("流程受阻"));
        await page.selectOption("#experiment", { index: 3 });
        assert.ok((await page.locator("#trial").innerText()).includes("候选"));
      }

      if (i === 5) {
        await page.click('.change[data-code="s3.port.J1"]');
        assert.ok((await page.locator("#detail").innerText()).includes("B6"));
        assert.ok((await page.locator("#detail").innerText()).includes("改前"));
        await page.fill("#search", "USB_N");
        assert.ok((await page.locator(".check").count()) > 0);
        await page.click('[data-filter="risk"]');
        assert.equal(await page.locator(".check").count(), 1);
        const download = page.waitForEvent("download");
        await page.click("#download");
        const report = await download;
        assert.equal(JSON.parse(fs.readFileSync(await report.path())).diff.clean, false);
      }
    }
    console.log(width, errors);
    assert.deepEqual(errors, []);
    await page.close();
  }
  await browser.close();
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
