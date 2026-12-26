import { chromium } from "playwright-core";
import { preview } from "vite";
import assert from "node:assert/strict";
const server = await preview({
  preview: { host: "127.0.0.1", port: 4191, strictPort: true },
});
const browser = await chromium.launch({ channel: "chrome" });
try {
  const page = await browser.newPage({
    viewport: { width: 1140, height: 760 },
  });
  page.setDefaultTimeout(5000);
  await page.goto("http://127.0.0.1:4191");
  const click = (name) =>
    page.getByRole("button", { name, exact: true }).first().click();
  await page.getByText("Quick controls").waitFor();
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: "preview.png" });
  await click("Start preview");
  await page.waitForFunction(
    () => document.querySelectorAll("h3")[1].textContent === "1",
    null,
    { timeout: 9000 },
  );
  await click("Stop preview");
  const t = await page.locator("h3").allTextContents();
  await page.waitForTimeout(1150);
  assert.deepEqual(await page.locator("h3").allTextContents(), t);
  assert.equal(t[2], "2");
  await click("Profiles");
  await page.locator("input").fill("Demo");
  await click("Create profile");
  await page.getByRole("switch", { name: "Egg hatching" }).click();
  await page.reload();
  await page.getByText("Demo", { exact: false }).waitFor();
  assert(await page.getByRole("switch", { name: "Egg hatching" }).isChecked());
  await page.setViewportSize({ width: 960, height: 690 });
  console.log(
    t,
    await page
      .locator("main")
      .evaluate((el) => [el.scrollHeight, el.clientHeight]),
  );
  console.log("PASS");
} finally {
  await browser.close();
  server.httpServer.close();
}
