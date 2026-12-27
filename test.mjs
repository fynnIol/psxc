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
  await click("Christmas");
  await page.getByText("Farm Gingerbread Chests", { exact: true }).waitFor();
  assert(
    await page.getByRole("button", { name: "Start", exact: true }).isDisabled(),
  );
  await click("Dashboard");
  await page.getByText("Session settings").waitFor();
  await click("Settings");
  await page.locator("input").fill("Demo");
  await click("Create profile");
  await click("Hatching");
  await page.getByRole("switch", { name: "Egg hatching" }).click();
  await page.reload();
  await click("Hatching");
  await page.locator("article").getByText("Demo", { exact: true }).waitFor();
  assert(await page.getByRole("switch", { name: "Egg hatching" }).isChecked());
  await page.setViewportSize({ width: 960, height: 690 });
  console.log(
    await page
      .locator("main")
      .evaluate((el) => [el.scrollHeight, el.clientHeight]),
  );
  console.log("PASS");
} finally {
  await browser.close();
  server.httpServer.close();
}
