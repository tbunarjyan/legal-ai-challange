/**
 * Screenshot every page, for checking the UI without opening a browser.
 *
 * Not part of the build. `node scripts/screenshots.mjs` with both servers running.
 */

import { mkdir } from "node:fs/promises";
import { chromium } from "playwright";

const base = process.env.BASE_URL ?? "http://localhost:3000";
const out = "../out/screens";

const pages = [
  ["overview", "/"],
  ["learn", "/learn"],
  ["template", "/template"],
  ["generate", "/generate"],
  ["review", "/review"],
  ["runs", "/runs"],
  ["evaluation", "/evaluation"],
];

await mkdir(out, { recursive: true });
// The installed Chrome, rather than downloading a Playwright build for a script
// that only takes pictures.
const browser = await chromium.launch({ channel: "chrome" });
const context = await browser.newContext({
  viewport: { width: 1440, height: 1000 },
});
const page = await context.newPage();
const problems = [];
page.on("console", (message) => {
  if (message.type() === "error") problems.push(message.text());
});

for (const [name, path] of pages) {
  await page.goto(`${base}${path}`, { waitUntil: "networkidle" });
  await page.waitForTimeout(700);
  await page.screenshot({ path: `${out}/${name}.png`, fullPage: true });
  console.log(`${name.padEnd(11)} ${path}`);
}

await browser.close();
if (problems.length) {
  console.log("\nconsole errors:");
  for (const problem of [...new Set(problems)]) console.log(`  ${problem}`);
} else {
  console.log("\nno console errors");
}
