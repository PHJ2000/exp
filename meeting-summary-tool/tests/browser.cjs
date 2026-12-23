// 선택 검사. 별도 설치한 Playwright와 새 임시 저장소만 사용한다.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { once } = require("node:events");
const { spawn } = require("node:child_process");
const engine = process.env.ENGINE || "chromium";
const browserType = require("playwright")[engine];
const root = path.resolve(__dirname, "..");
function wav(seconds) {
  const hz = 16000, buffer = Buffer.alloc(44 + seconds * hz * 2);
  buffer.write("RIFF", 0);
  buffer.writeUInt32LE(buffer.length - 8, 4);
  buffer.write("WAVEfmt ", 8);
  buffer.writeUInt32LE(16, 16);
  buffer.writeUInt16LE(1, 20);
  buffer.writeUInt16LE(1, 22);
  buffer.writeUInt32LE(hz, 24);
  buffer.writeUInt32LE(hz * 2, 28);
  buffer.writeUInt16LE(2, 32);
  buffer.writeUInt16LE(16, 34);
  buffer.write("data", 36);
  buffer.writeUInt32LE(buffer.length - 44, 40);
  return { name: "local-review-clip.wav", mimeType: "audio/wav", buffer };
}
async function playback(p, act, width) {
  let uploads = 0;
  p.on("request", (r) => { if (r.url().endsWith("/audio")) uploads++; });
  await p.setInputFiles("#recordingFile", wav(25));
  await p.locator('.segment[data-i="1"]').click();
  await p.waitForSelector("#listenClip:enabled");
  await p.waitForFunction(() => Math.abs(document.querySelector("audio").currentTime - 18) < 0.3);
  assert(await p.evaluate(() => {
    const modal = document.querySelector("#modal");
    return modal.scrollWidth <= modal.clientWidth + 1;
  }));
  await p.click("#listenClip");
  await p.waitForFunction(() => document.querySelector("audio").currentTime > 18.1);
  if (process.env.CHECKS_DIR && width === 375 && engine === "chromium")
    await p.screenshot({ path: path.join(process.env.CHECKS_DIR, "meeting-clip.png") });
  await act("closeDialog");
  await p.waitForFunction(() => !document.querySelector("#listenPlayer"));
  await p.locator('.segment[data-i="2"]').click();
  await p.waitForFunction(() => document.querySelector("#clipInfo")?.textContent.includes("녹음보다"));
  await act("closeDialog");
  await act("detachFile");
  assert.equal(await p.locator("#recordingState").innerText().then((text) => text.includes("local-review")), false);
  await p.setInputFiles("#recordingFile", wav(26));
  assert.equal(uploads, 0);
}

async function omissions(p, act, width) {
  await p.locator('[data-key="done"]').last().check();
  await p.locator("[data-group=tasks] [data-do=remove]").first().click();
  await act("inspect");
  await p.locator("#suggestions summary").click();
  await p.getByRole("button", { name: "발언 4의 할 일 추가" }).waitFor();
  assert.equal(await p.locator("[data-group=tasks] .entry").count(), 2);
  if (process.env.CHECKS_DIR && width === 1280 && engine === "chromium")
    await p.screenshot({ path: path.join(process.env.CHECKS_DIR, "meeting-omissions.png") });
  await act("addMissing");
  await p.waitForFunction(() => document.querySelectorAll("[data-group=tasks] .entry").length === 3);
  await p.waitForSelector("#evidenceBox:visible");
  assert.equal(await p.locator("#suggestions").count(), 0);
  assert.equal(await p.locator("[data-key=owner]").last().inputValue(), "한결");
  assert.equal(await p.locator("[data-key=done]").nth(1).isChecked(), true);
  await act("undo");
  assert.equal(await p.locator("[data-group=tasks] .entry").count(), 2);
  await act("inspect");
  await p.locator("#suggestions summary").click();
  await act("addMissing");
  await p.waitForSelector("#evidenceBox:visible");
  assert.equal(await p.locator("[data-group=tasks] .entry").count(), 3);
}
async function run() {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), "meeting-book-"));
  const server = spawn(
    process.env.PYTHON || "python",
    [
      "-u",
      "dist/meeting-book.pyz",
      "--serve",
      "--workspace",
      folder,
      "--no-browser",
      "--offline",
    ],
    { cwd: root, stdio: ["ignore", "pipe", "inherit"] },
  );
  let browser;
  try {
    const url = await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(Error("서버 연결 실패")), 10000);
      server.on("error", reject);
      let output = "";
      server.stdout.on("data", (chunk) => {
        output += chunk.toString("utf8");
        const match = output.match(
          /http:\/\/127\.0\.0\.1:\d+\/#[A-Za-z0-9_-]{40,}/,
        );
        if (match) {
          clearTimeout(timeout);
          resolve(match[0]);
        }
      });
    });
    browser = await browserType.launch(
      engine === "chromium"
        ? {
            channel: process.env.CHROME_CHANNEL || undefined,
          }
        : {},
    );
    for (const width of [1280, 375, 820]) {
      const context = await browser.newContext({ viewport: { width, height: 850 } });
      const p = await context.newPage();
      p.setDefaultTimeout(8000);
      const errors = [];
      p.on("pageerror", (e) => errors.push(e.message));
      const act = (name) =>
        p
          .locator('[data-do="' + name + '"]:visible')
          .first()
          .click();
      await p.goto(url);
      await act("new");
      await p.setInputFiles("#pick", wav(1));
      await p.waitForSelector("#language:visible");
      await p.selectOption("#language", "en");
      assert.equal(await p.inputValue("#title"), "local-review-clip");
      await act("clearFile");
      await p.waitForSelector("#body:visible");
      await act("sample");
      await p.locator("#title").fill("예제 " + width);
      await p.locator("#make").click();
      await p.locator("#summary").waitFor();
      assert.equal(await p.locator("[data-group=tasks] .entry").count(), 3);
      assert.equal(await p.locator("[data-group=decisions] .entry").count(), 2);
      assert.ok(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      await playback(p, act, width);
      await act("source");
      await p.locator(".segment.focus").waitFor();
      await act("inspect");
      const summaryRef = p.locator(
        '[data-result="summary-0"] [data-do="source"]',
      );
      await summaryRef.waitFor();
      assert.match(
        await p.locator("#evidenceCount").innerText(),
        /확인 필요 0건/,
      );
      await summaryRef.click();
      await p.locator('.segment.focus[data-i="0"]').waitFor();
      const owner = p.locator("[data-key=owner]").first();
      await owner.fill("서연");
      assert.ok(await p.locator("#evidenceBox").isHidden());
      await act("inspect");
      const correction = p.locator(
        '[data-result="tasks-0"] [data-field="owner"]',
      );
      await correction.waitFor();
      assert.match(
        await p.locator('[data-result="tasks-0"]').innerText(),
        /담당자 차이/,
      );
      assert.ok(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      await correction.click();
      await p.waitForFunction(
        () => document.querySelector('[data-key="owner"]').value === "한결",
      );
      await act("undo");
      assert.equal(await owner.inputValue(), "서연");
      const original = await p.locator("#summary").inputValue();
      await p.locator("#summary").fill("<img src=x> 확인할 문장");
      await act("inspect");
      await p.locator('[data-result="summary-0"]').waitFor();
      assert.equal(await p.locator("#evidenceBox img").count(), 0);
      assert.match(
        await p.locator('[data-result="summary-0"]').innerText(),
        /원문과 다른/,
      );
      await p.locator("#summary").fill(original);
      await p.locator('.segment[data-i="3"]').click();
      await p.locator("#speech").fill("보류하기로 했습니다.");
      await p.locator("#dialogForm button[type=submit]").click();
      await act("inspect");
      await p.locator('[data-result="tasks-0"]').waitFor();
      assert.match(
        await p.locator('[data-result="tasks-0"]').innerText(),
        /문장 불일치/,
      );
      assert.equal(
        await p.locator('[data-result="tasks-0"] [data-do="source"]').count(),
        0,
      );
      await act("undo");
      assert.equal(await owner.inputValue(), "서연");
      await act("save");
      await p.getByText("저장됨", { exact: true }).waitFor();
      await act("tasks");
      await p.locator("#search").fill("서연");
      assert.ok(await p.locator("[data-task]").count());
      await require("./followup.cjs")(p, act, width, url, engine);
      await act("library");
      await p
        .locator(".listcard .open")
        .filter({ hasText: "예제 " + width })
        .first()
        .click();
      assert(!((await p.locator("#recordingState").textContent()).includes("local-review")));
      await require("./followup.cjs").regenerate(p, act);
      await p.setInputFiles("#recordingFile", wav(24));
      await act("export");
      const [file] = await Promise.all([
        p.waitForEvent("download"),
        act("backup"),
      ]);
      assert.equal(
        JSON.parse(fs.readFileSync(await file.path(), "utf8")).tasks[0].owner,
        "서연",
      );
      assert(!fs.readFileSync(await file.path(), "utf8").includes("local-review"));
      if (width === 1280)
        await require("./transfer.cjs")(p, act, JSON.parse(fs.readFileSync(await file.path(), "utf8")));
      if (width === 1280)
        await require("./restore.cjs")(
          p, act, JSON.parse(fs.readFileSync(await file.path(), "utf8")), "예제 " + width,
        );
      await omissions(p, act, width);
      if (width === 1280)
        await require("./restore.cjs").checkConflict(p, act, url, "예제 " + width);
      await act("archive");
      await p.locator("#search").waitFor();
      await require("./collection.cjs")(p, act, width, engine);
      assert.deepEqual(errors, []);
      await context.close();
      console.log("구간 재생·연결 해제·누락 추가·근거 수정·되돌리기·재열기·백업 통과", engine, width);
    }
  } finally {
    if (browser) await browser.close();
    if (server.pid && server.exitCode === null) {
      const closed = once(server, "exit");
      server.kill();
      await closed;
    }
    fs.rmSync(folder, { recursive: true, force: true });
  }
}
run().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
