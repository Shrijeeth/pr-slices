// Opens the review page with hostile and awkward data. Run: npm run test:browser
// In Safari's or Firefox's engine: PAGE_BROWSER=webkit (or firefox) node --test tests/test_page.mjs, after npx playwright install webkit firefox
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { fileURLToPath, pathToFileURL } from "node:url";
import * as playwright from "playwright";

const HOSTILE = `</script><img src=x onerror="window.pwned=1"><b>x</b>`;
const LONG = "a_very_long_name_without_any_place_to_break_".repeat(4);
const LOOKS = ["project", "mono", "swiss", "script", "course", "proof", "gate", "atlas", "edition"];
const paths = [...Array.from({ length: 12 }, (_, n) => `src/part${n % 3}/file${n}.py`), `src/${LONG}.py`, "src/app.html"];
const patch = ["@@ -0,0 +1,300 @@", ...Array.from({ length: 300 }, (_, n) => `+line ${n + 1} ${n % 3 ? "" : LONG}`)];
const review = {
  recommendation: "approve after fixes", summary: HOSTILE, scope: { decision: "fits", reason: HOSTILE },
  layers: [0, 1, 2].map((n) => ({ name: `Part ${n} ${HOSTILE}`, files: paths.filter((path) => path.includes(`part${n}/`)) })),
  edges: [{ from: paths[0], to: paths[1], label: "calls" }],
  findings: [{ severity: "high", confidence: "confirmed", path: paths[5], line: 260, title: HOSTILE, detail: LONG, in_diff: true }],
  tests: [{ suite: "t.py", command: "run", result: "not run", verifies: [HOSTILE], covers: [paths[0]] }],
  behaviour_changes: ["business", "technical"].flatMap((kind) => [
    { kind, where: "New entry", case: `More than 50 lines \u0007 ${HOSTILE}`, before: "Saved", after: "Refused", affects: "all users", switch: "none", stated: kind === "business", before_at: "old/gone.py:3", after_at: `${paths[4]}:20` },
    { kind, where: LONG, case: LONG, before: LONG, after: LONG, affects: "new feature only", switch: "the `beta` flag", stated: true, before_at: `${LONG}:1`, after_at: null },
    ...["LICENSE:3", `${paths[4]}:301`].map((after_at) => ({ kind, where: "Caller", case: "Refused", before: "Saved", after: "Lost", affects: "new feature only", switch: "none", stated: true, before_at: null, after_at }))]),
  no_behaviour_changes: {}, screens: [], no_screens: "No screen here.", listen: ["One."], not_checked: [HOSTILE],
};
const pr = { repo: "a/b", url: "https://example.invalid/1", title: HOSTILE, author: "me", state: "OPEN", base_name: "main", head_name: "x", head: "abc1234",
  threads: [], checks: [{ name: "ci", result: "success" }, { name: "slow", result: "" }] };
const page = (change = {}) => {
  const file = (path, n) => ({ path, old_path: null, status: "A", added: 300 - n, deleted: 0, kind: "source", duplicate_of: null, summary: HOSTILE, needs_reading: true, patch, cut: 0 });
  const data = { pr, review, files: paths.map(file), uncovered: [paths[2]], visual: ["src/app.html"], brand: { color: "#ffee00", source: HOSTILE }, ...change };
  return readFileSync(fileURLToPath(new URL("../skills/review-pr/assets/viewer.html", import.meta.url)), "utf8")
    .replace("__PR_SLICES_DATA__", () => JSON.stringify(data).replaceAll("<", "\\u003c"));
};
let browser, folder;
before(async () => { folder = mkdtempSync(join(tmpdir(), "page-")); writeFileSync(join(folder, "a.html"), page()); browser = await (process.env.PAGE_BROWSER ? playwright[process.env.PAGE_BROWSER].launch() : playwright.chromium.launch({ channel: "chrome" })); });
after(async () => { await browser.close(); rmSync(folder, { recursive: true, force: true }); });

async function open({ width = 1440, height = 900, keep = {}, name = "a.html", scheme = "light" } = {}) {
  const context = await browser.newContext({ viewport: { width, height }, reducedMotion: "reduce", colorScheme: scheme }), tab = await context.newPage(), errors = [];
  tab.setDefaultTimeout(15000);
  tab.on("pageerror", (error) => errors.push(error.message));
  tab.on("console", (message) => message.type() === "error" && errors.push(message.text()));
  tab.on("request", (request) => /^(http|ws)/.test(request.url()) && errors.push(`network: ${request.url()}`));
  await tab.addInitScript((all) => { for (const [key, value] of Object.entries(all)) if (!localStorage.getItem(`pr-slices:${key}`)) localStorage.setItem(`pr-slices:${key}`, value); }, keep);
  const [file, hash = ""] = name.split("#");
  await tab.goto(pathToFileURL(join(folder, file)).href + (hash && "#" + hash));
  return { tab, errors, slices: await tab.locator("#tabs [role=tab]").evaluateAll((all) => all.map((one) => one.id)) };
}

// Text whose colour is too close to what is behind it, by the WCAG AA formula.
const faint = () => {
  const pen = Object.assign(document.createElement("canvas"), { width: 1, height: 1 }).getContext("2d", { willReadFrequently: true });
  const paint = (colors) => { pen.clearRect(0, 0, 1, 1); for (const color of colors) { pen.fillStyle = color; pen.fillRect(0, 0, 1, 1); } return [...pen.getImageData(0, 0, 1, 1).data]; };
  const light = (rgb) => rgb.slice(0, 3).map((v) => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4).reduce((t, v, n) => t + v * [0.2126, 0.7152, 0.0722][n], 0);
  const found = [], walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const text = walk.currentNode.textContent.trim(), box = walk.currentNode.parentElement;
    if (!text || box.closest("script,option,.hide,.skip,:disabled") || !box.checkVisibility({ opacityProperty: true }) || !box.getBoundingClientRect().width) continue;
    const under = [];
    for (let e = box; e; e = e.parentElement) under.unshift(getComputedStyle(e).backgroundColor);
    const style = getComputedStyle(box), a = light(paint(["#fff", ...under, style.color])), b = light(paint(["#fff", ...under]));
    const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    if (ratio < (parseFloat(style.fontSize) >= 24 ? 2.99 : 4.49)) found.push(`${ratio.toFixed(2)} ${box.tagName}.${box.className} ${text.slice(0, 20)}`);
  }
  return [...new Set(found)].slice(0, 5);
};

test("text from the pull request stays text", async () => {
  const { tab, errors } = await open();
  await tab.locator("#start .main").click();
  assert.equal(await tab.evaluate(() => window.pwned), undefined);
  assert.equal(await tab.locator("img[src=x]").count(), 0);
  assert.deepEqual(errors, []);
});

test("every look is readable in every slice, whatever colour the project has", async () => {
  await Promise.all(LOOKS.flatMap((look) => (["project", "mono"].includes(look) ? ["light", "dark"] : ["light"]).map(async (scheme) => {
    const { tab, slices } = await open({ keep: { look }, scheme });
    await tab.locator("#start .main").click();
    await tab.locator("#peek .acts .main").click();
    assert.deepEqual(await tab.evaluate(faint), [], `${look} ${scheme} while reading`);
    for (const slice of slices) {
      await tab.locator(`#${slice}`).click();
      assert.deepEqual(await tab.evaluate(faint), [], `${look} ${scheme} ${slice}`);
    }
    await tab.locator("#s-Files .seg label", { hasText: "Map" }).click();
    assert.deepEqual(await tab.evaluate(faint), [], `${look} ${scheme} map`);
    await tab.locator(".tool").click();
    assert.deepEqual(await tab.evaluate(faint), [], `${look} ${scheme} display`);
  })));
});

test("nothing pushes the page sideways, in any layout or size", async () => {
  await Promise.all([390, 820, 1100, 1440].flatMap((width) => ["workbench", "guided", "tabs"].map(async (view) => {
    const { tab, slices } = await open({ width, keep: { view } });
    const over = () => tab.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    for (const slice of slices) {
      await tab.locator(`#${slice}`).click();
      assert.equal(await over(), 0, `${view} ${width} ${slice}`);
    }
    await tab.locator("#s-Files .seg label", { hasText: "Map" }).click();
    assert.equal(await over(), 0, `${view} ${width} map`);
    await tab.locator("#tab-Findings").click();
    await tab.locator("#s-Findings .link").first().click();
    assert.equal(await over(), 0, `${view} ${width} while reading`);
  })));
});

test("the riskiest file is first, and its finding opens in view even with wrapped lines", async () => {
  for (const width of [1440, 390]) {
    const { tab } = await open({ width });
    if (width > 900) assert.equal(await tab.locator("#list button").first().getAttribute("data-path"), paths[5]);
    await tab.locator(".need button").first().click();
    await tab.waitForTimeout(500);
    const row = await tab.locator(".diff .hit").boundingBox(), top = await tab.locator("#peek .top").boundingBox();
    assert.ok(row.y > top.y + top.height && row.y < 700, `${width}: line at ${row.y}`);
  }
});

test("a file can be reviewed from the keyboard, and is remembered", async () => {
  const { tab } = await open();
  await tab.keyboard.press("j");
  await tab.locator("#peek .acts .main").focus();
  await tab.keyboard.press("Enter");
  await tab.keyboard.press("Enter");
  assert.ok(await tab.locator("#peek").isVisible());
  await tab.reload();
  assert.match(await tab.locator("#count").textContent(), /^2 of 14/);
});

test("a slice is never hidden behind an open diff", async () => {
  for (const width of [390, 1100, 1440]) {
    const { tab } = await open({ width });
    await tab.locator("#start .main").click();
    await tab.evaluate(() => document.querySelector("#tab-Tests").click());
    assert.ok(await tab.locator("#s-Tests").isVisible());
    assert.ok(await tab.locator("#peek").isHidden());
  }
});

test("tooltips wear the current look, wait for the first hover, and work from the keyboard", async () => {
  await Promise.all(LOOKS.map(async (look) => {
    const { tab, errors } = await open({ keep: { look } }), tip = tab.locator("#tip");
    await tab.locator("#start .main").click();
    const over = tab.locator("#list button");
    await tab.evaluate(() => {
      const box = document.querySelector("#tip"), open = box.showPopover.bind(box);
      addEventListener("pointerover", (event) => { if (event.target.closest("[data-tip]")) window.hovered ??= performance.now(); }, true);
      box.showPopover = () => { window.waited ??= performance.now() - window.hovered; open(); };
    });
    await over.nth(0).hover();
    await tip.waitFor();
    assert.ok(await tab.evaluate(() => window.waited) > 400, `${look}: shown at once on a passing hover`);
    assert.ok((await tip.textContent()).startsWith(await over.nth(0).getAttribute("data-path")), look);
    for (const n of [2, 1]) {
      await over.nth(n).hover();
      await tab.waitForTimeout(60);
      assert.ok((await tip.textContent()).startsWith(await over.nth(n).getAttribute("data-path")), look);
    }
    assert.deepEqual(await tab.evaluate(faint), [], look);
    const [accent, border] = await tip.evaluate((box) => { const probe = document.createElement("i"); probe.style.color = "var(--accent)"; document.body.append(probe); return [getComputedStyle(probe).color, getComputedStyle(box).borderTopColor]; });
    assert.equal(border, accent, look);
    await tab.locator("#list button").nth(1).hover();
    await tab.waitForTimeout(60);
    const box = await tip.boundingBox(), row = await tab.locator("#list button").nth(1).boundingBox();
    assert.ok(box.x >= row.x + row.width && box.y >= 0 && box.x + box.width <= 1440, `${look}: covers the list or leaves the screen`);
    await tab.mouse.down();
    assert.ok(await tip.isHidden());
    await tab.mouse.up();
    assert.deepEqual(errors, []);
  }));
  const { tab } = await open();
  await tab.locator("#start .main").click();
  await tab.locator("#list button").first().focus();
  await tab.keyboard.press("Tab");
  assert.ok((await tab.locator("#tip").textContent()).startsWith(await tab.locator("#list button").nth(1).getAttribute("data-path")));
  await tab.keyboard.press("Escape");
  assert.ok(await tab.locator("#tip").isHidden());
});

test("layouts and looks are chosen in one menu, with the arrow keys too, and are remembered", async () => {
  const { tab, errors } = await open();
  await tab.locator(".tool").click();
  await tab.keyboard.press("ArrowDown");
  assert.equal(await tab.evaluate(() => document.body.dataset.view), "guided");
  assert.equal(await tab.evaluate(() => getComputedStyle(document.activeElement.closest("label")).outlineStyle), "solid");
  await tab.locator(".choices label", { hasText: "Star atlas" }).click();
  await tab.locator("#looks .main").focus();
  await tab.evaluate(() => document.querySelector("#start .main").focus());
  assert.ok(await tab.locator("#looks").isHidden(), "it closes when the keyboard moves on");
  await tab.locator(".tool").click();
  await tab.locator("button", { hasText: "Keyboard shortcuts" }).click();
  assert.ok(await tab.locator("#help").isVisible() && await tab.locator("#looks").isHidden());
  await tab.locator("#help .main").click();
  await tab.locator("#next .main").click();
  assert.ok(await tab.locator("#s-Behaviour").isVisible());
  await tab.reload();
  assert.deepEqual(await tab.evaluate(() => [document.body.dataset.view, document.body.dataset.look]), ["guided", "atlas"]);
  assert.deepEqual(errors, []);
});

// A picture of one colour, drawn in the browser.
const paint = (tab, colour, width, height) => tab.evaluate(([colour, width, height]) => { const one = Object.assign(document.createElement("canvas"), { width, height }), pen = one.getContext("2d"); pen.fillStyle = colour; pen.fillRect(0, 0, width, height); return one.toDataURL(); }, [colour, width, height]);
const loaded = (tab) => tab.waitForFunction(() => [...document.querySelectorAll("#shot img")].every((one) => one.complete && one.naturalWidth && one.closest(".frame").scrollHeight > one.closest(".frame").clientHeight));
test("a screen is shown before and after, side by side or with a slider", async () => {
  const { tab: brush } = await open(), [red, blue] = [await paint(brush, "#f00", 390, 3000), await paint(brush, "#00f", 390, 2400)];
  const screen = (name, before, issues = []) => ({ name, image: blue, before, issues });
  writeFileSync(join(folder, "screens.html"), page({ review: { ...review, no_before: `New page ${HOSTILE}`, screens: [screen("Phone, 390 px", red, [HOSTILE]), screen(LONG, null)] } }));
  for (const width of [1440, 390]) {
    const { tab, errors } = await open({ width, name: "screens.html" }), mode = (name) => tab.locator("#ways label", { hasText: name }).click();
    await tab.locator("#tab-Screens").click();
    assert.equal(await tab.locator("#ways input:checked").inputValue(), width > 700 ? "side" : "slider");
    await mode("Side by side");
    await loaded(tab);
    const tops = () => tab.locator(".frame").evaluateAll((all) => all.map((one) => Math.round(one.scrollTop)));
    await tab.locator(".frame").first().evaluate((one) => { one.scrollTop = 120; });
    await tab.waitForTimeout(150);
    assert.deepEqual(await tops(), [120, 120]);
    assert.deepEqual(await tab.locator("#shot figure").evaluateAll((all) => all.map((one) => [one.querySelector("figcaption").textContent, one.querySelector("img").src])), [["Beforemain", red], ["Afterx", blue]]);
    await mode("Slider");
    const seen = () => tab.evaluate(() => { const [after, before] = document.querySelectorAll(".swipe img"), old = before.closest(".old"), edge = document.querySelector(".swipe i").getBoundingClientRect(), box = after.getBoundingClientRect(); return { clip: old.style.clipPath, edge: Math.round(100 * (edge.left + 1 - box.left) / box.width), pictures: [before.src, after.src] }; });
    assert.deepEqual(await seen(), { clip: "inset(0px 50% 0px 0px)", edge: 50, pictures: [red, blue] });
    const box = await tab.locator(".swipe").boundingBox();
    await tab.mouse.click(box.x + box.width * 0.25, box.y + 60);
    assert.ok(Math.abs((await seen()).edge - 25) <= 3, JSON.stringify(await seen()));
    await tab.locator(".swipe input").focus();
    await tab.keyboard.press("End");
    assert.equal((await seen()).edge, 100);
    // These pictures fit on a wide screen, so there is nothing to choose there.
    assert.equal(await tab.locator("#zoom").isVisible(), width === 390);
    await tab.locator("#s-Screens .seg label").nth(1).click();
    assert.ok(await tab.locator("#ways").isHidden());
    assert.equal(await tab.locator("#shot img").count(), 1);
    assert.match(await tab.locator("#shot").innerText(), /No problems seen at this size[^]*No picture of the old version\. New page/);
    assert.equal(await tab.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), 0);
    assert.equal(await tab.evaluate(() => window.pwned), undefined);
    assert.deepEqual(errors, []);
  }
});

test("a wide screenshot can be read at full size, and both versions stay together", async () => {
  const { tab: brush } = await open(), [red, blue] = [await paint(brush, "#f00", 1440, 1500), await paint(brush, "#00f", 1440, 1500)];
  writeFileSync(join(folder, "wide.html"), page({ review: { ...review, screens: [{ name: "Desktop", image: blue, before: red, issues: [] }] } }));
  for (const width of [1440, 390]) {
    const { tab, errors } = await open({ width, name: "wide.html#screens", keep: { compare: "side" } }), wide = () => tab.locator("#shot img").first().evaluate((one) => one.getBoundingClientRect().width);
    await tab.locator("#zoom").waitFor();
    assert.ok(await wide() < 700);
    await tab.locator("#zoom label", { hasText: "Full size" }).click();
    await loaded(tab);
    assert.equal(await wide(), 1440);
    await tab.locator(".frame").first().evaluate((one) => one.scrollTo(300, 90));
    await tab.waitForTimeout(150);
    assert.deepEqual(await tab.locator(".frame").evaluateAll((all) => all.map((one) => [one.scrollLeft, one.scrollTop])), [[300, 90], [300, 90]]);
    await tab.locator("#ways label", { hasText: "Slider" }).click();
    await tab.waitForTimeout(150);
    const edge = () => tab.evaluate(() => { const line = document.querySelector(".swipe i").getBoundingClientRect(), box = document.querySelector(".frame").getBoundingClientRect(); return line.left >= box.left - 2 && line.right <= box.right + 2; });
    await loaded(tab);
    assert.equal(await wide(), 1440, "in the slider too");
    assert.ok(await edge(), "the edge starts in view");
    await tab.locator(".swipe input").focus();
    await tab.keyboard.press("End");
    await tab.waitForTimeout(150);
    assert.ok(await edge(), "the edge stays in view");
    assert.equal(await tab.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), 0);
    assert.deepEqual(errors, []);
  }
});

test("pictures of different widths are compared at one scale", async () => {
  const { tab: brush } = await open(), [narrow, wide] = [await paint(brush, "#f00", 1440, 900), await paint(brush, "#00f", 1800, 900)];
  writeFileSync(join(folder, "scale.html"), page({ review: { ...review, screens: [{ name: "Desktop", image: wide, before: narrow, issues: [] }] } }));
  const { tab } = await open({ name: "scale.html#screens", keep: { compare: "side" } }), scales = () => tab.locator("#shot img").evaluateAll((all) => all.map((one) => (one.getBoundingClientRect().width / one.naturalWidth).toFixed(3)));
  for (const way of ["Side by side", "Slider"]) for (const size of ["Fit", "Full size"]) {
    await tab.locator("#ways label", { hasText: way }).click();
    await tab.locator("#zoom label", { hasText: size }).click();
    await tab.waitForFunction(() => [...document.querySelectorAll("#shot img")].every((one) => one.style.width));
    const [one, two] = await scales();
    assert.ok(Math.abs(one - two) < 0.002 && (size === "Fit" ? one < 1 : +one === 1), `${way}, ${size}: ${one} and ${two}`);
  }
});

test("the link that skips to the review stays on the part, and in the review", async () => {
  for (const hash of ["", "#findings"]) {
    const { tab } = await open({ name: "a.html" + hash }), part = () => tab.evaluate(() => document.querySelector("#tabs [aria-selected=true]").id), was = await part();
    const skip = async () => { await tab.locator("#skip").focus(); await tab.keyboard.press("Enter"); await tab.waitForTimeout(250); return tab.evaluate(() => document.activeElement.id); };
    assert.equal(await skip(), "main");
    assert.equal(await part(), was);
    await tab.keyboard.press("j");
    assert.equal(await skip(), "peek", "the file covers the part");
  }
});

test("Forward goes on past a file that was closed", async () => {
  const { tab } = await open(), go = async (by) => { await tab.evaluate((by) => history.go(by), by); await tab.waitForTimeout(300); return tab.evaluate(() => document.querySelector("#tabs [aria-selected=true]").id); };
  await tab.locator("#tab-Findings").click();
  await tab.locator("#s-Findings .link").first().click();
  await tab.keyboard.press("Escape");
  await tab.locator("#tab-Tests").click();
  assert.deepEqual([await go(-1), await go(-1), await go(1), await go(1), await go(-1)], ["tab-Findings", "tab-Summary", "tab-Findings", "tab-Tests", "tab-Findings"]);
  await tab.locator("#tab-Files").click();
  await tab.evaluate(() => scrollTo(0, 300));
  await tab.locator("#tab-Tests").click();
  assert.deepEqual([await go(-1), await tab.evaluate(() => scrollY)], ["tab-Files", 300], "in the same place");
  assert.equal(await go(-1), "tab-Findings");
  await tab.evaluate(() => { location.hash = "#files"; });
  await tab.waitForTimeout(300);
  assert.deepEqual([await go(-1), await go(1)], ["tab-Findings", "tab-Files"], "a typed address is a step too");
});

test("closing a file leads back to the same place in the list", async () => {
  for (const [width, view] of [[1440, "workbench"], [1440, "tabs"], [390, "workbench"]]) {
    const { tab } = await open({ width, name: "a.html#files", keep: { view } }), y = () => tab.evaluate(() => Math.round(scrollY));
    for (const close of ["Escape", "Back"]) {
      await tab.evaluate(() => scrollTo(0, 400));
      const was = await y();
      assert.ok(was > 200, `${width}: ${was}`);
      await tab.evaluate(() => [...document.querySelectorAll("#files .link")].find((one) => one.getBoundingClientRect().top > 200).click());
      await (close === "Back" ? tab.evaluate(() => history.back()) : tab.keyboard.press("Escape"));
      await tab.waitForTimeout(300);
      assert.ok(await tab.locator("#peek").isHidden());
      // In Tabs the list stays beside the file and gets narrower, and Safari does not keep the same line in place then.
      const off = Math.abs(await y() - was);
      assert.ok(off <= (view === "tabs" ? 60 : 1), `${width} ${view} ${close}: ${off} px off`);
    }
  }
});

test("the file to start with follows the order that was chosen", async () => {
  const { tab } = await open({ name: "a.html#files" });
  await tab.locator("#s-Files .order").selectOption({ label: "A to Z" });
  const first = await tab.locator("#files .link").first().innerText();
  await tab.locator("#tab-Summary").click();
  await tab.locator("#start .main").click();
  assert.ok((await tab.locator("#peek h2").innerText()).endsWith(first.split("/").pop()), first);
});

test("the browser's Back closes the diff, then returns to the part before", async () => {
  for (const width of [1440, 390]) {
    const { tab, errors } = await open({ width }), at = () => tab.evaluate(() => [document.querySelector("#tabs [aria-selected=true]").id, !document.querySelector("#peek").hidden]);
    const back = async () => { await tab.evaluate(() => history.back()); await tab.waitForTimeout(250); return at(); };
    await tab.locator("#tab-Tests").click();
    await tab.locator("#tab-Files").click();
    await tab.locator("#files button.link, #files .link").first().click();
    await tab.keyboard.press("j");
    assert.deepEqual(await at(), ["tab-Files", true]);
    assert.deepEqual(await back(), ["tab-Files", false]);
    await tab.locator("#files .link").first().click();
    await tab.keyboard.press("Escape");
    assert.deepEqual(await back(), ["tab-Tests", false], "a diff that was closed is not a stop on the way back");
    assert.deepEqual(await back(), ["tab-Summary", false]);
    assert.deepEqual(errors, []);
  }
});

test("a problem opened from the summary leads back to it", async () => {
  const { tab } = await open();
  await tab.locator(".need button").first().focus();
  await tab.keyboard.press("Enter");
  assert.ok(await tab.locator("#peek").isVisible());
  await tab.keyboard.press("Escape");
  assert.ok(await tab.locator("#s-Summary").isVisible());
  assert.ok(await tab.locator(".need button").first().evaluate((one) => one === document.activeElement));
});

test("the map names the files it has no place for", async () => {
  const { tab } = await open({ name: "a.html#map" }), shown = await tab.locator("#graph .node").evaluateAll((all) => all.map((one) => one.dataset.node));
  assert.deepEqual([...shown].sort(), [...paths].sort());
  assert.match(await tab.locator("#graph .layer").last().innerText(), /Other changed files/);
});

test("links to parts that moved still lead there", async () => {
  for (const [hash, part, inside] of [["overview", "Summary", ".verdict"], ["map", "Files", "#graph"], ["listen", "Summary", "#listen"], ["behaviour", "Behaviour", "#changes-business"]]) {
    writeFileSync(join(folder, `${hash}.html`), page());
    const { tab } = await open({ name: `${hash}.html#${hash}` });
    assert.equal(await tab.locator("#tabs [aria-selected=true]").getAttribute("id"), `tab-${part}`, hash);
    assert.ok(await tab.locator(inside).isVisible(), hash);
  }
});

test("a file can be found by name, in the list and beside the code", async () => {
  const { tab } = await open();
  await tab.keyboard.press("/");
  await tab.keyboard.type("file7");
  assert.equal(await tab.locator("#files > li:visible").count(), 1);
  await tab.locator("#files .link").filter({ visible: true }).click();
  assert.equal(await tab.locator("#list > li:visible").count(), 1);
  await tab.locator("#sort .find").fill("nothing like it");
  assert.equal(await tab.locator("#files > li:visible").count(), 0);
  assert.ok(await tab.locator("#queue .no-match").isVisible());
});

test("the size of the change is in the summary on a phone too", async () => {
  const { tab } = await open({ width: 390 });
  assert.match(await tab.locator("#s-Summary").innerText(), /14 files, \+\d[\d.,]* −0/);
  assert.ok(await tab.locator(".checks button").evaluateAll((all) => all.length > 0 && all.every((one) => one.getBoundingClientRect().height >= 44)));
});

test("on a phone, menus are big enough to tap, do not make an iPhone zoom in, and the chosen tab is in full view", async () => {
  const { tab, slices } = await open({ width: 390, height: 844 });
  for (const slice of slices) {
    await tab.locator(`#${slice}`).click();
    const [clear, small] = await tab.evaluate((id) => [
      document.querySelector("#tabs").getBoundingClientRect().right - document.getElementById(id).getBoundingClientRect().right,
      [...document.querySelectorAll("select, input:not([type=checkbox], [type=radio])")].filter((one) => one.checkVisibility() && (one.offsetHeight < 44 || parseFloat(getComputedStyle(one).fontSize) < 16)).map((one) => one.outerHTML.slice(0, 60)),
    ], slice);
    assert.ok(clear >= 0, `${slice} is cut off by ${-clear}px`);
    assert.deepEqual(small, [], slice);
  }
});

test("without screenshots, the page says what the check needs, but only when the screen could change", async () => {
  writeFileSync(join(folder, "no-ui.html"), page({ visual: [] }));
  const [ui, none] = [await open(), await open({ name: "no-ui.html" })];
  assert.match(await ui.tab.locator("main").textContent(), /needs the app running locally, or a staging link/);
  for (const { tab } of [ui, none]) await tab.locator("#tab-Screens").click();
  const [asked, quiet] = await Promise.all([ui, none].map(({ tab }) => tab.locator("main").innerText()));
  assert.match(asked, /No screen here\.[^]*local setup[^]*staging or preview link that runs this pull request's code[^]*app\.html/);
  assert.match(quiet, /No screen here\./);
  assert.doesNotMatch(quiet, /staging/);
  assert.deepEqual([...ui.errors, ...none.errors], []);
});

test("behaviour changes come before the findings, business first, and lead to the code", async () => {
  const { tab, errors, slices } = await open();
  assert.deepEqual(slices.slice(0, 3), ["tab-Summary", "tab-Behaviour", "tab-Screens"]);
  assert.match(await tab.locator(".shift").first().innerText(), /New entry: More than 50 lines[^]*Saved[^]*Refused/);
  await tab.locator("button", { hasText: "All 8 changes" }).click();
  assert.match(await tab.locator("#s-Behaviour").innerText(), /What people will notice[^]*live on deploy[^]*Controlled by the beta flag[^]*What code, services and operators will notice[^]*not in the description/);
  assert.equal(await tab.locator("#changes-business .tag.medium").count(), 0);
  // Only a line this page can show is a link: not one in an unchanged file, nor one past the end of the diff.
  assert.equal(await tab.locator("#changes-business .link").count(), 1);
  assert.match(await tab.locator("#changes-business").innerText(), /LICENSE:3, not in the diff on this page[^]*file4\.py:301, not in the diff on this page/);
  assert.deepEqual(await tab.locator("#changes-business .more").first().locator("code, .link").evaluateAll((all) => [...new Set(all.map((one) => getComputedStyle(one).fontSize))]), ["13px"]);
  await tab.locator("#changes-business .link").click();
  assert.match(await tab.locator(".diff .hit").textContent(), /line 20/);
  assert.deepEqual(errors, []);
});

test("each table can be saved as an image, without file names, whatever look is chosen", async () => {
  const { tab, errors } = await open({ keep: { look: "gate" }, scheme: "dark" });
  await tab.locator("#tab-Behaviour").click();
  // What goes into the picture, read back from the address it is drawn from.
  await tab.evaluate(() => { const { set } = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, "src"); Object.defineProperty(HTMLImageElement.prototype, "src", { set(value) { window.drawn = decodeURIComponent(value); set.call(this, value); } }); });
  for (const kind of ["business", "technical"]) {
    const [file] = await Promise.all([tab.waitForEvent("download"), tab.locator(`#changes-${kind} .btn`).click()]);
    assert.equal(file.suggestedFilename(), `${kind}-changes-abc1234.png`);
    const png = readFileSync(await file.path());
    assert.equal(png.subarray(1, 4).toString(), "PNG");
    const look = await tab.evaluate(async (data) => {
      const image = await createImageBitmap(await new Response(Uint8Array.from(atob(data), (one) => one.charCodeAt(0))).blob()), pen = Object.assign(document.createElement("canvas"), { width: image.width, height: image.height }).getContext("2d");
      pen.drawImage(image, 0, 0);
      const all = pen.getImageData(0, 0, image.width, image.height).data;
      let dark = 0;
      for (let n = 0; n < all.length; n += 4) dark += all[n] < 90;
      return { width: image.width, corner: [...all.slice(0, 4)], dark: dark / (all.length / 4) };
    }, png.toString("base64"));
    assert.ok(look.width >= 1200 && look.dark > 0.005 && look.dark < 0.3, JSON.stringify(look));
    assert.deepEqual(look.corner, [255, 255, 255, 255]);
    const drawn = await tab.evaluate(() => window.drawn);
    assert.match(drawn, /More than 50 lines/);
    assert.doesNotMatch(drawn, /old\/gone\.py|file4\.py/);
  }
  assert.equal(await tab.evaluate(() => window.pwned), undefined);
  assert.deepEqual(errors, []);
});

test("a review with almost nothing in it still opens", async () => {
  const bare = { ...review, behaviour_changes: [], no_behaviour_changes: { business: "Only `internal` code.", technical: "Nothing calls it." }, layers: [], edges: [], findings: [], tests: [], not_checked: [] };
  writeFileSync(join(folder, "bare.html"), page({ review: bare, uncovered: [], visual: [], files: [{ path: "x.lock", old_path: null, status: "M", added: 1, deleted: 0, kind: "generated", duplicate_of: null, summary: "", needs_reading: false, patch: [], cut: 0 }], pr: { ...pr, checks: [], url: null } }));
  const { tab, errors, slices } = await open({ name: "bare.html" });
  for (const slice of slices) await tab.locator(`#${slice}`).click();
  await tab.keyboard.press("j");
  await tab.locator("#tab-Summary").click();
  assert.match(await tab.locator("#start").textContent(), /No file needs reading/);
  await tab.locator("#tab-Behaviour").click();
  assert.match(await tab.locator("#s-Behaviour").innerText(), /No changes\. Only internal code\.[^]*No changes\. Nothing calls it\./);
  assert.deepEqual(errors, []);
});
