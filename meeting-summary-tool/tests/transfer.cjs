const assert = require("node:assert/strict");

// 불러오기와 내보내기 도중 사용자가 다른 회의로 이동하거나 중복 요청할 수 없는지 확인한다.
module.exports = async (p, act, doc) => {
  const main = p.locator("#main");
  const locked = () => main.evaluate((el) => el.inert);
  const unlocked = () =>
    p.waitForFunction(() => !document.querySelector("#main").inert);
  const file = {
    name: "느린 백업.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(doc)),
  };
  await p.evaluate(() => {
    const hold = new Promise((resolve) => {
      window.releaseRead = resolve;
    });
    const read = File.prototype.arrayBuffer;
    File.prototype.arrayBuffer = async function () {
      delete File.prototype.arrayBuffer;
      window.readStarted = true;
      await hold;
      return read.call(this);
    };
  });
  const confirm = p.waitForEvent("dialog").then((d) => d.dismiss());
  await p.setInputFiles("#restoreFile", file);
  await p.waitForFunction(() => window.readStarted);
  const reading = await locked();
  await p.evaluate(() => window.releaseRead());
  await confirm;
  await unlocked();
  assert.equal(await p.inputValue("#summary"), doc.summary);

  const broken = Buffer.concat([
    Buffer.from('{"schema":"meeting-book/1","title":"'),
    Buffer.from([0xff]),
    Buffer.from('"}'),
  ]);
  let prompted = false;
  const reject = (d) => {
    prompted = true;
    return d.dismiss();
  };
  p.on("dialog", reject);
  await p.setInputFiles("#restoreFile", { ...file, buffer: broken });
  await p.waitForFunction(
    () => document.querySelector("#restoreFile").value === "",
  );
  await unlocked();
  p.off("dialog", reject);
  const invalidRejected = !prompted && (await p.locator("#alert").isVisible());
  if (invalidRejected) await act("hideAlert");

  let resume;
  const hold = new Promise((resolve) => {
    resume = resolve;
  });
  let requests = 0;
  const delay = async (route) => {
    if (route.request().postDataJSON().action === "markdown") {
      requests++;
      await hold;
    }
    await route.continue();
  };
  await p.route("**/api", delay);
  await act("export");
  const request = p.waitForRequest(
    (r) => r.url().endsWith("/api") && r.postDataJSON().action === "markdown",
  );
  const receipt = p.waitForEvent("download");
  await act("full");
  await request;
  const exporting = await locked();
  if (exporting) {
    await p.locator('[data-do="full"]').evaluate((button) => button.click());
    await p.keyboard.press("Escape");
  }
  const stillOpen = await p.locator("#modal").isVisible();
  resume();
  const download = await receipt;
  await p.locator("#modal").waitFor({ state: "hidden" });
  await p.unroute("**/api", delay);
  assert.equal(
    download.suggestedFilename().replaceAll("_", " "),
    doc.date + "-" + doc.title + "-전체.md",
  );
  assert.deepEqual(
    { reading, invalidRejected, exporting, stillOpen, requests },
    {
      reading: true,
      invalidRejected: true,
      exporting: true,
      stillOpen: true,
      requests: 1,
    },
  );
  assert.equal(await locked(), false);
  console.log(
    "읽기 취소, 손상된 UTF-8 거절, 느린 내보내기 중 중복 실행 방지 통과",
  );
};
