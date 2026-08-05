/**
 * Drive a real learn run through the browser and photograph what happens.
 *
 * Forces the offline backend first, so running this costs nothing. `node
 * scripts/smoke.mjs` with both servers up.
 */

import { mkdir } from "node:fs/promises";
import { chromium } from "playwright";

const base = process.env.BASE_URL ?? "http://localhost:3000";
const out = "../out/screens";

await mkdir(out, { recursive: true });
const browser = await chromium.launch({ channel: "chrome" });
const context = await browser.newContext({
  viewport: { width: 1440, height: 1000 },
});

// Choose the offline backend before the app loads, so no page ever offers a live one.
await context.addInitScript(() => {
  window.localStorage.setItem(
    "lps.backend",
    JSON.stringify({ provider: "fake", useCache: false }),
  );
});

const page = await context.newPage();
const problems = [];
page.on("console", (message) => {
  if (message.type() === "error") problems.push(message.text());
});

// A browser that has chosen nothing must land offline, whatever key is in .env.
const fresh = await browser.newContext();
const freshPage = await fresh.newPage();
await freshPage.goto(base, { waitUntil: "networkidle" });
const landedOn = await freshPage
  .locator("select, [role=combobox]")
  .first()
  .textContent();
console.log(
  landedOn?.includes("offline")
    ? "a first visit lands on the offline backend"
    : `WRONG: a first visit lands on ${landedOn}`,
);
await fresh.close();

await page.goto(`${base}/learn`, { waitUntil: "networkidle" });
await page.getByRole("button", { name: /Learn from \d+ filings?/ }).click();

// Photograph mid-run, to prove the stages arrive while the run is still going.
await page.waitForSelector(
  "text=/starting the run|working on the next stage/",
  { timeout: 15000 },
);
await page.screenshot({ path: `${out}/learn-running.png`, fullPage: false });
console.log("caught the run in progress");

await page.waitForSelector("text=/Learned dps-v/", { timeout: 120000 });
await page.waitForTimeout(600);
await page.screenshot({ path: `${out}/learn-done.png`, fullPage: true });
console.log("learn finished");

const stages = await page.locator("ol > li").count();
console.log(`${stages} stage rows rendered`);

await browser.close();
console.log(
  problems.length
    ? `console errors: ${[...new Set(problems)].join(" | ")}`
    : "no console errors",
);
