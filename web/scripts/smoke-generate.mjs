/**
 * Drive generate and review through the browser, offline and free.
 *
 * This is the path most likely to break quietly: the intake form has to produce the
 * exact `values` and `narrative` shapes the renderer expects, and a mistake there
 * shows up as a document missing its facts rather than as an error.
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

await page.goto(`${base}/generate`, { waitUntil: "networkidle" });

// Prefill from the example case, which is what a first-time user would do.
await page
  .getByRole("combobox")
  .filter({ hasText: /example case/ })
  .click();
await page.getByRole("option").first().click();
await page.waitForTimeout(400);
await page.screenshot({ path: `${out}/generate-filled.png`, fullPage: true });

const filled = await page.locator("input[id='plaintiff_name']").inputValue();
console.log(`plaintiff_name prefilled as: ${filled || "(empty)"}`);

await page.getByRole("button", { name: /Generate the document/ }).click();
await page.waitForSelector(
  "text=/Drafted and passed every check|Drafted, but escalated/",
  {
    timeout: 180000,
  },
);
await page.waitForTimeout(800);
await page.screenshot({ path: `${out}/generate-done.png`, fullPage: true });
console.log("generated");

// The provenance view is the claim worth checking: every line tied to an element.
await page
  .getByRole("button", { name: /Show where each line came from/ })
  .click();
await page.waitForTimeout(500);
await page.screenshot({
  path: `${out}/generate-provenance.png`,
  fullPage: false,
});

// Checks tab.
await page.getByRole("tab", { name: /Checks/ }).click();
await page.waitForTimeout(400);
await page.screenshot({ path: `${out}/generate-checks.png`, fullPage: true });

// Leave the page and come back. A drafted document cost model calls and a filled
// intake form cost the lawyer's time, so neither may be lost to a side trip.
await page.goto(`${base}/template`, { waitUntil: "networkidle" });
await page.goto(`${base}/generate`, { waitUntil: "networkidle" });
await page.waitForSelector(
  "text=/Drafted and passed every check|Drafted, but escalated/",
  { timeout: 30000 },
);
const kept = await page.locator("input[id='plaintiff_name']").inputValue();
if (kept !== filled)
  throw new Error(`intake form lost on return: "${filled}" -> "${kept}"`);
console.log(`after a side trip the document and "${kept}" are still there`);
await page.screenshot({ path: `${out}/generate-restored.png`, fullPage: true });

// And the review screen for the document just produced.
await page.getByRole("link", { name: /Review and edit/ }).click();
await page.waitForSelector("textarea", { timeout: 30000 });
await page.waitForTimeout(1200);

// Make an edit that should attribute to a slot value, and wait for the server to say so.
const editor = page.locator("textarea").first();
const original = await editor.inputValue();
await editor.fill(original.replace("Labor Court Munich", "Labor Court Berlin"));
// Wait for a non-zero count: the label appears as soon as the text differs, so
// waiting for the label alone would race the debounced attribution request.
await page.waitForFunction(
  () => /[1-9]\d* edit\(s\) attributed/.test(document.body.innerText),
  undefined,
  { timeout: 20000 },
);
await page.screenshot({ path: `${out}/review-edited.png`, fullPage: true });
const attributed = await page
  .locator("text=/edit\\(s\\) attributed/")
  .first()
  .textContent();
console.log(`review says: ${attributed?.trim()}`);

await browser.close();
console.log(
  problems.length
    ? `console errors: ${[...new Set(problems)].join(" | ")}`
    : "no console errors",
);
