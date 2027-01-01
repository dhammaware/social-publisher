// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Vẽ ảnh thẻ 1080×1080 cho từ của ngày. Phông và logo lấy từ kho website.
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

const html = `<style>${faces}
body{margin:0;width:1080px;height:1080px;background:#F1E9D9;color:#2B2119;font-family:${family}}
.card{position:absolute;inset:48px;background:#fff;border:1px solid #DFD2BA;border-top:8px solid #8A3214;border-radius:18px;padding:64px 72px;display:flex;flex-direction:column}
img{height:64px;align-self:flex-start}
main{flex:1;min-height:0;display:flex;flex-direction:column;justify-content:center}
h1{margin:0;font-weight:600;font-size:170px;line-height:1.1;color:#8A3214;white-space:nowrap}
.sound{font-size:38px;color:#6A5B49;margin:14px 0 52px}
.vi{font-size:56px;line-height:1.35}
.en{font-size:38px;color:#6A5B49;margin-top:24px}
footer{display:flex;justify-content:space-between;font-size:30px;color:#6A5B49;border-top:1px solid #DFD2BA;padding-top:24px}</style>
<div class="card"><img src="data:image/svg+xml;base64,${base64("assets/dhammasadda-wordmark-static.svg")}">
<main><h1 lang="pi">${escape(card.lemma)}</h1><div class="sound">${escape(card.ipa)} · ${escape(card.pos)}</div>
<div class="vi">${escape(card.meaningVi)}</div><div class="en" lang="en">${escape(card.meaningEn)}</div></main>
<footer><span>Từ Pāli của ngày</span><span>dhammaware.org</span></footer></div>`;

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
    const lines = [document.querySelector(".vi"), document.querySelector(".en")];
    while (main.scrollHeight > main.clientHeight && size(lines[0]) > 28)
      for (const el of lines) el.style.fontSize = `${size(el) - 2}px`;
    return title.scrollWidth <= main.clientWidth && main.scrollHeight <= main.clientHeight;
  });
  if (!fits) throw new Error("chữ không vừa ảnh thẻ");
  await page.screenshot({ path: outPath });
} finally {
  await browser.close();
}
