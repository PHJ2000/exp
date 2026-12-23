// 실행본에서 목록의 위치, 수정 충돌과 필터 내보내기를 함께 검사한다.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

module.exports = async function followup(p, act, width, url, engine) {
  const submit = () => p.locator("#dialogForm button[type=submit]").click();
  const closed = () => p.locator("#modal").waitFor({ state: "hidden" });
  const owner = p.locator("#modal[open] input[name=owner]");
  const edit = p.locator('[data-do="editTask"][data-i="0"]').first();
  const title = "예제 " + width;
  await p.locator("#search").fill(title);
  await edit.click();
  const quote = p.locator(".source-quote");
  assert.match(await quote.innerText(), /발언 4/);
  assert.equal(await owner.inputValue(), "서연");
  assert.ok(
    await p.evaluate(() => {
      const modal = document.querySelector("#modal");
      return (
        modal.scrollWidth <= modal.clientWidth + 1 &&
        document.documentElement.scrollWidth <= innerWidth
      );
    }),
  );
  if (process.env.CHECKS_DIR && engine === "chromium")
    await p.screenshot({
      path: path.join(process.env.CHECKS_DIR, `followup-${width}.png`),
    });
  if (width === 1280) {
    const other = await p.context().newPage();
    other.setDefaultTimeout(8000);
    try {
      await other.goto(url);
      await other
        .locator(".listcard .open")
        .filter({ hasText: title })
        .first()
        .click();
      await other.locator("[data-key=owner]").first().fill("수정 전");
      await other.locator('[data-do="save"]').click();
      await other.getByText("저장됨", { exact: true }).waitFor();
    } finally {
      await other.close();
    }
    await owner.fill("내 초안");
    await submit();
    await p.waitForFunction(() =>
      document.querySelector("#dialogError").textContent.includes("다른 창"),
    );
    assert.equal(await owner.inputValue(), "내 초안");
    await act("closeDialog");
    await act("exportTasks");
    await submit();
    await p.waitForFunction(() =>
      document.querySelector("#dialogError").textContent.includes("새로 고침"),
    );
    await act("closeDialog");
    await act("refresh");
    await p.locator(".taskrow").filter({ hasText: "수정 전" }).waitFor();
    await edit.click();
    assert.equal(await owner.inputValue(), "수정 전");
  }
  await owner.fill("");
  if (width === 820) await p.locator("#dialogForm input[name=due]").fill("");
  else await act("clearDue");
  assert.equal(await p.locator("#dialogForm input[name=due]").inputValue(), "");
  await submit();
  await closed();
  await p.selectOption("#filter", "incomplete");
  assert.equal(await p.locator(".taskrow").count(), 1);
  await edit.click();
  await owner.fill("취소할 값");
  await act("closeDialog");
  await edit.click();
  assert.equal(await owner.inputValue(), "");
  await owner.fill("서연");
  await p.locator("#dialogForm input[name=due]").fill("2027-01-04");
  await submit();
  await closed();
  assert.equal(await p.locator(".taskrow").count(), 0);
  assert.ok(await p.locator('[data-do="exportTasks"]').isDisabled());
  assert.ok(await p.locator('[data-do="exportAgenda"]').isDisabled());
  await p.selectOption("#filter", "open");
  await p.locator("#search").fill("서연");
  await act("exportTasks");
  const [download] = await Promise.all([p.waitForEvent("download"), submit()]);
  const csv = fs.readFileSync(await download.path(), "utf8");
  assert.match(csv, /2027-01-04","서연"/);
  assert.ok(csv.includes(title));
  assert.doesNotMatch(csv, /보류하기로|명단을 공유/);
  await closed();
  await act("exportAgenda");
  const preview = p.locator("#agendaText");
  await preview.waitFor();
  const content = await preview.inputValue();
  assert.match(content, /# 다음 회의 안건/);
  assert.match(content, /담당 서연 · 기한 2027-01-04/);
  assert.ok(content.includes(title));
  assert.doesNotMatch(content, /보류하기로|명단을 공유/);
  assert.ok(await preview.evaluate((el) => el.readOnly && el.closest("dialog").scrollWidth <= innerWidth));
  if (process.env.CHECKS_DIR && width === 820)
    await p.locator("#modal").screenshot({path:path.join(process.env.CHECKS_DIR, `agenda-${engine}.png`)});
  await act("closeDialog");
  await closed();
  await act("exportAgenda");
  await preview.waitFor();
  const [agenda] = await Promise.all([p.waitForEvent("download"),submit()]);
  assert.equal(fs.readFileSync(await agenda.path(), "utf8"), content);
  assert.match(agenda.suggestedFilename().normalize("NFC"), /다음[ _]회의[ _]안건\.md$/);
  await closed();
  console.log("후속 작업 수정·미정 필터·CSV와 안건 미리보기·저장 통과", engine, width);
};

module.exports.regenerate = async (p, act) => {
  const done = p.locator("[data-key=done]").first();
  await done.check();
  await act("regenerate");
  assert.ok(await p.locator("#modal input[name=tasks]").isChecked());
  await p.locator("#dialogForm button[type=submit]").click();
  await p.locator("#modal").waitFor({ state: "hidden" });
  assert.ok(await done.isChecked());
  assert.equal(
    await p.locator("[data-key=owner]").first().inputValue(),
    "서연",
  );
  await act("undo");
  await act("regenerate");
  await p.locator("#modal input[name=tasks]").uncheck();
  assert.equal(await done.isChecked(), true);
  await p.locator("#dialogForm button[type=submit]").click();
  await p.locator("#modal").waitFor({ state: "hidden" });
  assert.equal(await p.locator("[data-group=tasks] .entry").count(), 3);
  assert.equal(await done.isChecked(), false);
  assert.equal(
    await p.locator("[data-key=owner]").first().inputValue(),
    "한결",
  );
  await act("undo");
  assert.equal(await p.locator("[data-group=tasks] .entry").count(), 3);
  assert.ok(await done.isChecked());
  await done.uncheck();
};
