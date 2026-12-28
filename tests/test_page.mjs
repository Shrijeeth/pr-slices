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
  await tab.goto(pathToFileURL(join(folder, name)).href);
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
  await tab.locator("#list button").first().click();
  assert.equal(await tab.evaluate(() => window.pwned), undefined);
  assert.equal(await tab.locator("img[src=x]").count(), 0);
  assert.deepEqual(errors, []);
});

test("every look is readable in every slice, whatever colour the project has", async () => {
  await Promise.all(LOOKS.flatMap((look) => (["project", "mono"].includes(look) ? ["light", "dark"] : ["light"]).map(async (scheme) => {
    const { tab, slices } = await open({ keep: { look }, scheme });
    await tab.locator("#list button").first().click();
    await tab.locator(".acts .main").click();
    for (const slice of slices) {
      await tab.locator(`#${slice}`).click();
      assert.deepEqual(await tab.evaluate(faint), [], `${look} ${scheme} ${slice}`);
    }
  })));
});

test("nothing pushes the page sideways, in any layout or size", async () => {
  await Promise.all([390, 820, 1100, 1440].flatMap((width) => ["workbench", "guided", "tabs"].map(async (view) => {
    const { tab, slices } = await open({ width, keep: { view } });
    for (const slice of slices) {
      await tab.locator(`#${slice}`).click();
      assert.equal(await tab.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), 0, `${view} ${width} ${slice}`);
    }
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
  await tab.locator(".acts .main").focus();
  await tab.keyboard.press("Enter");
  await tab.keyboard.press("Enter");
  assert.ok(await tab.locator("#peek").isVisible());
  await tab.reload();
  assert.match(await tab.locator("#count").textContent(), /^2 of 14/);
});

test("a slice is never hidden behind an open diff", async () => {
  for (const width of [390, 1100, 1300]) {
    const { tab } = await open({ width });
    await tab.locator("#start button").click();
    await tab.evaluate(() => document.querySelector("#tab-Map").click());
    assert.ok(await tab.locator("#s-Map").isVisible());
    assert.ok(await tab.locator("#peek").isHidden());
  }
});

test("tooltips wear the current look, wait for the first hover, and work from the keyboard", async () => {
  await Promise.all(LOOKS.map(async (look) => {
    const { tab, errors } = await open({ keep: { look } }), tip = tab.locator("#tip");
    const over = tab.locator(".seg label");
    await tab.evaluate(() => {
      const box = document.querySelector("#tip"), open = box.showPopover.bind(box);
      addEventListener("pointerover", (event) => { if (event.target.closest("[data-tip]")) window.hovered ??= performance.now(); }, true);
      box.showPopover = () => { window.waited ??= performance.now() - window.hovered; open(); };
    });
    await over.nth(0).hover();
    await tip.waitFor();
    assert.ok(await tab.evaluate(() => window.waited) > 400, `${look}: shown at once on a passing hover`);
    assert.match(await tip.textContent(), /sidebar/);
    for (const [n, words] of [[1, /One slice at a time/], [2, /full width/]]) {
      await over.nth(n).hover();
      await tab.waitForTimeout(60);
      assert.match(await tip.textContent(), words, look);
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
  await tab.locator(".seg input").first().focus();
  await tab.keyboard.press("ArrowRight");
  assert.match(await tab.locator("#tip").textContent(), /One slice at a time/);
  assert.ok(await tab.locator("#tip").isVisible());
  assert.equal(await tab.evaluate(() => document.activeElement.getAttribute("aria-describedby")), "tip");
  const ring = () => tab.evaluate(() => getComputedStyle(document.activeElement.closest("label")).outlineStyle);
  assert.equal(await ring(), "solid");
  // The new layout moves the control across the page.
  for (const key of ["ArrowLeft", "ArrowRight"]) {
    await tab.keyboard.press(key);
    const [tip, control] = await tab.evaluate(() => [document.querySelector("#tip"), document.activeElement.closest("label")].map((one) => one.getBoundingClientRect().toJSON()));
    assert.ok(tip.left < control.right && tip.right > control.left && Math.abs(tip.top - control.bottom) < 20, `${key}: the tooltip is at ${tip.left},${tip.top}, its control at ${control.left},${control.top}`);
  }
  await tab.keyboard.press("Escape");
  assert.ok(await tab.locator("#tip").isHidden());
  // Chosen with the mouse, then a shortcut to another tab or window and back. A tooltip is right only if the browser itself
  // says the keyboard was used: Chrome does after Shift, and WebKit on Linux moves the choice whatever is held with the arrow.
  for (const key of ["Meta", "Meta+Alt+ArrowRight", "Control+ArrowRight", "Alt+ArrowRight", "Shift"]) {
    await tab.locator(".seg label").first().click();
    await tab.mouse.move(900, 600);
    await tab.waitForTimeout(250);
    await tab.keyboard.press(key);
    const byKeyboard = await tab.evaluate(() => { const one = document.querySelector(".seg input:checked"); one.blur(); one.focus(); return one.matches(":focus-visible"); });
    assert.equal(await tab.locator("#tip").isVisible(), byKeyboard, `${key}: a tooltip opens on coming back to the window`);
  }
});

test("on a phone, menus are big enough to tap, do not make an iPhone zoom in, and the chosen tab is in full view", async () => {
  const { tab, slices } = await open({ width: 390, height: 844 });
  for (const slice of slices) {
    await tab.locator(`#${slice}`).click();
    const [clear, small] = await tab.evaluate((id) => [
      document.querySelector("#tabs").getBoundingClientRect().right - document.getElementById(id).getBoundingClientRect().right,
      [...document.querySelectorAll("select, input:not([type=checkbox], [type=radio])")].filter((one) => one.checkVisibility() && (one.offsetHeight < 44 || parseFloat(getComputedStyle(one).fontSize) < 16)).map((one) => one.outerHTML.slice(0, 60)),
    ], slice);
    assert.ok(clear >= 30, `${slice} is ${clear}px from the edge, under the fade`);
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
  assert.deepEqual(slices.slice(0, 3), ["tab-Overview", "tab-Behaviour", "tab-Findings"]);
  await tab.locator(".need button", { hasText: "1 business change and 1 technical change affect all users" }).click();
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
  await tab.locator("#tab-Overview").click();
  assert.match(await tab.locator("#start").textContent(), /No file needs reading/);
  await tab.locator("#tab-Behaviour").click();
  assert.match(await tab.locator("#s-Behaviour").innerText(), /No changes\. Only internal code\.[^]*No changes\. Nothing calls it\./);
  assert.deepEqual(errors, []);
});
