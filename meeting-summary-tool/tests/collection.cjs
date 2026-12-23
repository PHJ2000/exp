const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

// 시험용 저장소에 방금 만든 회의 한 건을 지우고 전체 백업에서 되찾는다.
module.exports = async (p, act, width, engine) => {
  const submit = p.locator("#dialogForm button[type=submit]");
  await p.fill("#search", "검색결과와관계없이전체");
  await act("exportLibrary");
  const [download] = await Promise.all([
    p.waitForEvent("download"),
    submit.click(),
  ]);
  assert.match(download.suggestedFilename(), /\.jsonl$/);
  const buffer = fs.readFileSync(await download.path());
  assert(!buffer.includes("local-review"));
  const file = {
    name: "회의첩.jsonl",
    mimeType: "application/x-ndjson",
    buffer,
  };
  await p.locator("#modal").waitFor({ state: "hidden" });
  await act("archived");
  const title = "예제 " + width;
  const row = p.locator(".listcard").filter({ hasText: title }).first();
  const before = p.locator(".listcard");
  await row.waitFor();
  const total = await before.count();
  p.once("dialog", (d) => d.accept());
  await row.locator("[data-do=delete]").click();
  await p.waitForFunction(
    (n) => document.querySelectorAll(".listcard").length === n,
    total - 1,
  );
  await p.setInputFiles("#restoreFile", {
    ...file,
    buffer: buffer.subarray(0, buffer.length - 1),
  });
  await p.locator("#alert").filter({ hasText: "검사값" }).waitFor();
  await act("hideAlert");
  for (const apply of [false, true]) {
    await p.setInputFiles("#restoreFile", file);
    await p.locator(".backup-preview").waitFor();
    assert.equal(await submit.innerText(), "1건 추가");
    assert.match(await p.innerText(".backup-preview"), new RegExp(title));
    assert.ok(
      await p
        .locator("#modal")
        .evaluate((d) => d.scrollWidth <= d.clientWidth + 1),
    );
    if (apply && process.env.CHECKS_DIR && engine === "chromium")
      await p.screenshot({
        path: path.join(process.env.CHECKS_DIR, "collection-" + width + ".png"),
      });
    if (apply) await submit.click();
    else await act("closeDialog");
    await p.locator("#modal").waitFor({ state: "hidden" });
    assert.equal(await before.count(), apply ? total : total - 1);
  }
  await row.waitFor();
  await p.setInputFiles("#restoreFile", file);
  await p.locator(".backup-preview").waitFor();
  assert.equal(await submit.count(), 0);
  await act("closeDialog");
  console.log(
    "전체 백업 손상 거절·취소·보관함 복원·다시 불러오기 중복 제외",
    engine,
    width,
  );
};
