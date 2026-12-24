#!/usr/bin/env node
// Photographs and records a page at phone, tablet and desktop size, for the visual check of a review.
//
//   npx -y -p playwright node capture.mjs <url> <folder> [--steps steps.mjs]
//
// Writes <size>.png (the whole page), <size>.webm (the recording) and <size>-1.png, -2.png... (moments
// from the recording, in order), and prints what a script can tell for certain: sideways scrolling,
// console errors and failed requests. Without --steps the recording scrolls from top to bottom.
// A steps file does more: `export default async (page, moment, scroll) => { await page.click("#menu"); await moment(); }`
// The whole page is then taken where the steps end. `scroll()` goes from top to bottom, taking moments.
import { existsSync, mkdirSync, realpathSync, renameSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { delimiter, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const SIZES = { phone: [390, 844], tablet: [820, 1180], desktop: [1440, 900] };

function playwright() {
  // `npx -p` only puts the package on PATH, so follow its command back to the package.
  const command = (process.env.PATH || "").split(delimiter).map((dir) => join(dir, "playwright")).find(existsSync);
  for (const from of [command && realpathSync(command), join(process.cwd(), "package.json")]) {
    try { return createRequire(from)("playwright"); } catch { /* try the next place */ }
  }
  throw new Error("Playwright was not found. Run this through: npx -y -p playwright node capture.mjs ...");
}

// The page itself, or the biggest scrolling box inside it: many apps scroll a panel and keep the window still.
const markScroller = () => {
  const boxes = [document.scrollingElement, ...document.querySelectorAll("body *")].filter((box) => {
    const style = getComputedStyle(box);
    return box === document.scrollingElement || (/auto|scroll/.test(style.overflowY + style.overflowX) && box.clientWidth > 0);
  });
  const down = boxes.filter((box) => box.scrollHeight > box.clientHeight + 4);
  window.captureScroller = down.sort((a, b) => b.clientWidth * b.clientHeight - a.clientWidth * a.clientHeight)[0] || document.scrollingElement;
};
// How far the page, or a box that takes up most of its width, can be pushed sideways. Smaller boxes, such as code, may.
const sidewaysBy = () => Math.max(document.documentElement.scrollWidth - document.documentElement.clientWidth, ...[...document.querySelectorAll("body *")]
  .filter((box) => /auto|scroll/.test(getComputedStyle(box).overflowX) && box.clientHeight > innerHeight / 2 && box.clientWidth > document.documentElement.clientWidth / 2)
  .map((box) => box.scrollWidth - box.clientWidth));

async function toTop(page) {
  await page.evaluate(markScroller);
  await page.evaluate(() => { for (const box of [document.scrollingElement, window.captureScroller]) box.scrollTo({ top: 0, behavior: "instant" }); });
}

async function scrollThrough(page, moment) {
  await toTop(page);
  await moment();
  for (let step = 0; step < 6; step++) {
    const moved = await page.evaluate(() => {
      const box = window.captureScroller, before = box.scrollTop;
      box.scrollBy({ top: box.clientHeight * 0.8, behavior: "instant" });
      return box.scrollTop > before;
    });
    if (!moved) return;
    await page.waitForTimeout(500);
    await moment();
  }
}

async function capture(browser, name, [width, height], url, folder, steps) {
  const viewport = { width, height };
  // Recordings go inside the page, so they are no wider than 800 pixels. The pictures keep full size.
  const shrink = Math.min(1, 800 / width), size = { width: 2 * Math.round(width * shrink / 2), height: 2 * Math.round(height * shrink / 2) };
  const facts = { name, errors: [], failed: [], moments: 0 };
  const watch = (page) => {
    page.on("pageerror", (error) => facts.errors.push(error.message));
    page.on("console", (message) => message.type() === "error" && facts.errors.push(message.text()));
    page.on("requestfailed", (request) => facts.failed.push(request.url()));
    page.on("response", (reply) => reply.status() >= 400 && facts.failed.push(`${reply.status()} ${reply.url()}`));
  };
  const context = await browser.newContext({ viewport, hasTouch: name !== "desktop", isMobile: name !== "desktop", recordVideo: { dir: folder, size } });
  const page = await context.newPage();
  watch(page);
  try {
    await page.goto(url, { waitUntil: "load" });
    await page.waitForTimeout(800);
    const wholePage = () => page.screenshot({ path: join(folder, `${name}.png`), fullPage: true });
    const moment = async () => {
      await page.screenshot({ path: join(folder, `${name}-${++facts.moments}.png`) });
      await page.waitForTimeout(400);
    };
    if (!steps) await wholePage();
    facts.sideways = await page.evaluate(sidewaysBy);
    if (steps) {
      await steps(page, moment, () => scrollThrough(page, moment));
      await page.waitForLoadState("load");
      // Or a panel would show its end, and a fixed header would be drawn in the middle of the picture.
      await toTop(page);
      await page.waitForTimeout(800);
      await wholePage();
    } else await scrollThrough(page, moment);
    facts.sideways = Math.max(facts.sideways, await page.evaluate(sidewaysBy));
  } finally {
    await context.close();
    const video = await page.video()?.path();
    if (video && existsSync(video)) renameSync(video, join(folder, `${name}.webm`));
  }
  return facts;
}

// Chrome now and then starts without ever answering, most often when another one starts at the same moment.
async function startChrome(tries = 2) {
  const browser = await playwright().chromium.launch({ channel: "chrome" });
  let timer;
  const answered = await Promise.race([browser.newPage().then((page) => page.close()).then(() => true), new Promise((done) => { timer = setTimeout(done, 15_000, false); })]);
  clearTimeout(timer);
  if (answered) return browser;
  browser.close().catch(() => {});
  if (tries > 1) return startChrome(tries - 1);
  throw new Error("Chrome started but did not answer. Close other automated browsers and try again.");
}

async function main([url, folder, flag, file]) {
  if (!url || !folder || (flag && (flag !== "--steps" || !file))) {
    throw new Error("usage: capture.mjs <url> <folder> [--steps steps.mjs]");
  }
  folder = resolve(folder);
  const steps = file ? (await import(pathToFileURL(resolve(file)))).default : null;
  mkdirSync(folder, { recursive: true });
  const browser = await startChrome();
  try {
    for (const name of Object.keys(SIZES)) for (let n = 1; existsSync(join(folder, `${name}-${n}.png`)); n++) rmSync(join(folder, `${name}-${n}.png`));
    const all = await Promise.all(Object.entries(SIZES).map(([name, size]) => capture(browser, name, size, url, folder, steps)));
    for (const { name, sideways, errors, failed, moments } of all) {
      console.log(`${name}: ${name}.png, ${name}.webm, ${moments} moments`);
      console.log(sideways > 0 ? `  scrolls sideways by ${sideways}px` : "  no sideways scrolling");
      for (const error of new Set(errors)) console.log(`  console error: ${error}`);
      for (const request of new Set(failed)) console.log(`  failed request: ${request}`);
    }
  } finally {
    await browser.close();
  }
}

main(process.argv.slice(2)).catch((error) => {
  console.error(`capture: ${error.message}`);
  if (/ffmpeg/i.test(error.message)) console.error("Recording needs Playwright's ffmpeg: npx -y playwright install ffmpeg");
  process.exit(1);
});
