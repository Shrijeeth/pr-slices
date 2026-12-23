// Runs the recorder in Chrome against a page with known faults. Run: npm run test:browser
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { fileURLToPath, pathToFileURL } from "node:url";
import { promisify } from "node:util";

const run = promisify(execFile);
const script = fileURLToPath(new URL("../skills/review-pr/scripts/capture.mjs", import.meta.url));
let folder;
before(() => {
  folder = mkdtempSync(join(tmpdir(), "capture-"));
  writeFileSync(join(folder, "page.html"), `<!doctype html><meta name=viewport content="width=device-width">
    <body style="margin:0;height:3000px"><div style="width:600px">Wider than a phone</div>
    <button onclick="document.title='clicked'">Go</button><script>console.error("known fault")</script>`);
  writeFileSync(join(folder, "steps.mjs"), `export default async (page, moment) => {
    await page.click("button"); if (await page.title() !== "clicked") throw new Error("no click"); await moment(); };`);
});
after(() => rmSync(folder, { recursive: true, force: true }));

test("each size gets a picture, a recording and moments, and faults are reported", async () => {
  const url = pathToFileURL(join(folder, "page.html")).href, out = join(folder, "screens");
  const { stdout } = await run("node", [script, url, out]);
  for (const size of ["phone", "tablet", "desktop"]) {
    assert.equal(readFileSync(join(out, `${size}.png`)).subarray(1, 4).toString(), "PNG");
    assert.equal(readFileSync(join(out, `${size}.webm`)).subarray(0, 4).toString("hex"), "1a45dfa3");
  }
  assert.match(stdout, /phone: .*\n {2}scrolls sideways by 210px\n {2}console error: known fault/);
  assert.match(stdout, /desktop: .*\n {2}no sideways scrolling/);
  assert.ok(readdirSync(out).includes("phone-3.png"));

  // A second run with its own steps leaves no moments behind from the first.
  await run("node", [script, url, out, "--steps", join(folder, "steps.mjs")]);
  assert.deepEqual(readdirSync(out).filter((name) => /^phone-\d/.test(name)), ["phone-1.png"]);
});

test("an app that scrolls a panel, not the window, is scrolled and measured too", async () => {
  writeFileSync(join(folder, "shell.html"), `<!doctype html><meta name=viewport content="width=device-width">
    <body style="margin:0;height:100vh;overflow:hidden"><main style="height:100%;overflow:auto"><div style="width:900px;height:4000px">Wide</div></main>`);
  const { stdout } = await run("node", [script, pathToFileURL(join(folder, "shell.html")).href, join(folder, "shell")]);
  assert.match(stdout, /phone: .* [4-7] moments\n {2}scrolls sideways by 510px/);
  assert.match(stdout, /desktop: .* [4-7] moments\n {2}no sideways scrolling/);
});

test("a wrong call explains itself", async () => {
  await assert.rejects(run("node", [script]), /usage: capture\.mjs/);
});
