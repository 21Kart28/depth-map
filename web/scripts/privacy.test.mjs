// @vitest-environment node
import { readFileSync } from "node:fs";
import { expect, test } from "vitest";

const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
const html = read("public/privacy.html");
const css = read("public/privacy.css");

test("the privacy page has the colors of the app", () => {
  const colors = (text) => new Map([...text.matchAll(/(--[\w-]+): ([^;]+);/g)].map((m) => [m[1], m[2]]));
  const tokens = colors(read("src/tokens.css"));
  for (const [name, value] of colors(css)) expect([name, tokens.get(name)]).toEqual([name, value]);
});

// the headers in vercel.json allow files of the site's own and nothing written into the page
test("the privacy page works under the site's security headers", () => {
  expect(html).not.toMatch(/<style|\sstyle=|\son\w+=|<script>|javascript:/);
  const loaded = [...html.matchAll(/<(?:script|link|img)[^>]*(?:src|href)="([^"]+)"/g)].map((m) => m[1]);
  for (const file of [...loaded, ...[...css.matchAll(/url\(([^)]+)\)/g)].map((m) => m[1])]) {
    expect(file).toMatch(/^\/[\w-]+\.\w+$/);
    expect(read(`public${file}`).length).toBeGreaterThan(0);
  }
});

test("the privacy page names nobody and holds nothing back", () => {
  expect(html).not.toMatch(/[\w.]+@[\w.]+\.\w+/);
  expect(html).not.toMatch(/<!--/);
  expect(html).toMatch(/your voice stays on your device/);
});
