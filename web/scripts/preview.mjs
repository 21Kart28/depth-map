// Takes public/preview.png, the picture a link to the site shows in a chat, from the first page
// itself: node scripts/preview.mjs http://localhost:5173
// It needs Playwright, which is no dependency of the page: npm install --no-save playwright
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const { chromium } = createRequire(import.meta.url)("playwright");
const [width, height] = [1200, 630];

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width, height }, reducedMotion: "reduce" });
await page.goto(process.argv[2] ?? "http://localhost:5173");
await page.locator(".hero .map-theme").first().waitFor();
// a picture has nothing to press
await page.addStyleTag({
  content: `.front > header nav, .hero .actions, .hero-more { visibility: hidden }
    .hero { min-height: ${height}px } .hero-text { padding-block: 4rem 0 }
    .hero .actions { display: none }`,
});
await page.evaluate(() => document.fonts.ready);
await page.waitForTimeout(600);
await page.screenshot({ path: fileURLToPath(new URL("../public/preview.png", import.meta.url)) });

// the same mark as in the tab, for a phone's home screen
const icon = await browser.newPage({ viewport: { width: 180, height: 180 } });
const mark = fileURLToPath(new URL("../public/favicon.svg", import.meta.url));
await icon.goto(`file://${mark}`);
await icon.evaluate(() => {
  document.documentElement.setAttribute("width", "180");
  document.documentElement.querySelector("rect").setAttribute("rx", "0");
});
await icon.screenshot({ path: fileURLToPath(new URL("../public/apple-touch-icon.png", import.meta.url)) });
await browser.close();
