// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Vẽ ảnh thẻ 1080×1080 cho từ của ngày. Phông lấy từ kho website.
// Dùng: node tools/render_card.mjs <card.json> <thư mục website> <card.png>
import { createRequire } from "node:module";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

const { chromium } = createRequire(import.meta.url)("playwright");
const [cardPath, siteDir, outPath] = process.argv.slice(2);
const card = JSON.parse(readFileSync(cardPath, "utf8"));
const base64 = (path) => readFileSync(join(siteDir, path)).toString("base64");
const escape = (text) => String(text).replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);

// Mỗi tệp phông một tên riêng, để các phần chữ (Latin, mở rộng, Việt) không đè nhau
const fonts = readdirSync(join(siteDir, "assets/fonts"))
  .filter((name) => /^SourceSerif.*\.woff2$/.test(name) && !name.includes("-700"));
if (!fonts.length) throw new Error("không thấy phông trong kho website");
const faces = fonts.map((name) =>
  `@font-face{font-family:"${name}";font-weight:${name.includes("600") ? "600 700" : 400};` +
  `src:url(data:font/woff2;base64,${base64(`assets/fonts/${name}`)})}`).join("");
const family = [...fonts.map((name) => `"${name}"`), "serif"].join(",");

// Bảng màu theo Tipiṭaka: nền tối điểm hổ phách, hoặc nền giấy ngà chữ đỏ đất
const THEMES = {
  dark: { background: "#0B0A09", accent: "#EAB052", text: "#F1E9D9", muted: "#A6998A", line: "#3A2F20" },
  light: { background: "#F1E9D9", accent: "#8A3214", text: "#2B2119", muted: "#6A5B49", line: "#CDBB9C" },
};
const theme = THEMES[card.theme] ?? THEMES.dark;

// Ba tầng: từ Pāli, nghĩa cốt lõi, nhãn nguồn
const html = `<style>${faces}
body{margin:0;width:1080px;height:1080px;background:${theme.background};color:${theme.text};font-family:${family}}
.frame{position:absolute;inset:40px;border:1px solid ${theme.line}}
main{position:absolute;inset:96px 96px 200px;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center}
h1{margin:0;font-weight:600;font-size:220px;line-height:1.15;color:${theme.accent};white-space:nowrap}
.rule{width:96px;height:3px;background:${theme.accent};margin:44px 0 52px;flex:none}
.meaning{font-size:64px;line-height:1.5;white-space:pre-line;text-wrap:balance}
footer{position:absolute;left:0;right:0;bottom:96px;text-align:center;font-size:32px;letter-spacing:.04em;color:${theme.muted}}</style>
<div class="frame"></div>
<main><h1 lang="pi">${escape(card.lemma)}</h1><div class="rule"></div><div class="meaning">${escape(card.meaning)}</div></main>
<footer>DhammaSadda · dhammaware.org</footer>`;

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1080, height: 1080 } });
  await page.setContent(html);
  await page.evaluate(() => document.fonts.ready);
  // Từ dài hay nghĩa dài thì thu cỡ chữ cho vừa khung
  const fits = await page.evaluate(() => {
    const size = (el) => parseFloat(getComputedStyle(el).fontSize);
    const main = document.querySelector("main");
    const title = document.querySelector("h1");
    while (title.scrollWidth > main.clientWidth && size(title) > 60) title.style.fontSize = `${size(title) - 4}px`;
    const meaning = document.querySelector(".meaning");
    while (main.scrollHeight > main.clientHeight && size(meaning) > 32) meaning.style.fontSize = `${size(meaning) - 2}px`;
    return title.scrollWidth <= main.clientWidth && main.scrollHeight <= main.clientHeight;
  });
  if (!fits) throw new Error("chữ không vừa ảnh thẻ");
  await page.screenshot({ path: outPath });
} finally {
  await browser.close();
}
