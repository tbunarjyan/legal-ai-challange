/**
 * The screenshots the README embeds, regenerated from a real run.
 *
 * Separate from `screenshots.mjs`, which photographs whole pages for checking the UI.
 * These are framed and cropped to be legible at the width GitHub renders them, and
 * they are committed, so this script exists to keep them honest rather than
 * hand-tended: `node scripts/readme-shots.mjs` with both servers running.
 *
 * It forces the offline backend, so regenerating them costs nothing.
 */

import { mkdir } from "node:fs/promises";
import { chromium } from "playwright";

const base = process.env.BASE_URL ?? "http://localhost:3000";
const out = "../docs/images";
const width = 1360;

await mkdir(out, { recursive: true });

const browser = await chromium.launch({ channel: "chrome" });
// 1.5x rather than 2x: still sharp on a retina display at the width GitHub renders
// these, and roughly half the bytes to carry around in the repository.
const context = await browser.newContext({
  viewport: { width, height: 860 },
  deviceScaleFactor: 1.5,
});
await context.addInitScript(() => {
  window.localStorage.setItem(
    "lps.backend",
    JSON.stringify({ provider: "fake", useCache: false }),
  );
});

const page = await context.newPage();
const shot = async (name, options = {}) => {
  await page.waitForTimeout(500);
  await page.screenshot({ path: `${out}/${name}.png`, ...options });
  console.log(`  ${name}.png`);
};

// The template, opened on the section where all three kinds of text appear at once.
await page.goto(`${base}/template`, { waitUntil: "networkidle" });
const section = page.getByRole("button", { name: /legal grounds/i }).first();
await section.click();
await section.scrollIntoViewIfNeeded();
await page.mouse.wheel(0, -120);
await shot("template");

// The intake form: what a lawyer is actually asked for.
await page.goto(`${base}/generate`, { waitUntil: "networkidle" });
await page
  .getByRole("combobox")
  .filter({ hasText: /example case/ })
  .click();
await page.getByRole("option").first().click();
await shot("generate");

// A real draft, then the view that ties every line back to where it came from.
await page.getByRole("button", { name: /Generate the document/ }).click();
await page.waitForSelector(
  "text=/Drafted and passed every check|Drafted, but escalated/",
  { timeout: 180000 },
);
await page
  .getByRole("button", { name: /Show where each line came from/ })
  .click();
// Frame the join between the drafted background and the locked statutory grounds,
// which is the only place all three kinds of line are on screen together.
await page
  .getByText("legal_grounds.00", { exact: true })
  .scrollIntoViewIfNeeded();
await page.mouse.wheel(0, -320);
await shot("provenance");

// The checks that ran against it.
await page.getByRole("tab", { name: /Checks/ }).click();
await page.mouse.wheel(0, 260);
await shot("checks");

// Every run the system has done, and the stages of the one just made.
await page.goto(`${base}/runs`, { waitUntil: "networkidle" });
await shot("runs");

await browser.close();
console.log("done");
