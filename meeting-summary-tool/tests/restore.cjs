// 복원 요청이 느려도 다른 회의에 입력한 내용이 사라지지 않아야 한다.
const assert = require("node:assert/strict");

module.exports = async function restore(p, act, doc, title) {
  const original = "복원 전에 쓴 메모";
  await p.locator("#summary").fill(original);
  const imported = { ...doc, title: "복원본", summary: "불러온 원문" };
  const file = {
    name: "회의.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(imported)),
  };

  let resume;
  const hold = new Promise((resolve) => {
    resume = resolve;
  });
  const delay = async (route) => {
    if (route.request().postDataJSON().action === "import") await hold;
    await route.continue();
  };
  await p.route("**/api", delay);
  const request = p.waitForRequest(
    (r) => r.url().endsWith("/api") && r.postDataJSON().action === "import",
  );
  p.once("dialog", (dialog) => dialog.accept());
  await p.setInputFiles("#restoreFile", file);
  await request;
  const locked = await p.locator("#main").evaluate((el) => el.inert);
  const extra = "복원 대기 중 입력한 메모";
  try {
    if (!locked) await p.locator("#summary").fill(extra);
  } finally {
    resume();
  }
  await p.waitForFunction(
    () => document.querySelector("#summary")?.value === "불러온 원문",
  );
  await p.unroute("**/api", delay);
  await act("library");
  await p.locator(".listcard .open").filter({ hasText: title }).first().click();
  assert.equal(
    await p.locator("#summary").inputValue(),
    locked ? original : extra,
  );
  assert.equal(locked, true);
  assert.equal(await p.locator("#main").evaluate((el) => el.inert), false);

  // 실패 후 잠금이 풀리고 원래 문서를 계속 편집할 수 있다.
  const fail = (route) =>
    route.fulfill({
      status: 422,
      json: { error: "복원 테스트 오류" },
    });
  await p.route("**/api", fail);
  p.once("dialog", (dialog) => dialog.accept());
  await p.setInputFiles("#restoreFile", { ...file, name: "다른 회의.json" });
  await p.locator("#alert").filter({ hasText: "복원 테스트 오류" }).waitFor();
  await p.unroute("**/api", fail);
  assert.equal(await p.locator("#main").evaluate((el) => el.inert), false);
  assert.equal(await p.locator("#summary").inputValue(), original);
  await act("hideAlert");
  await p.locator("#summary").fill(doc.summary);
  await act("save");
  await p.getByText("저장됨", { exact: true }).waitFor();

  // 파일을 추가한 뒤 목록을 읽지 못했더라도 복원 재시도를 유도하지 않는다.
  let imports = 0;
  const failList = (route) => {
    const action = route.request().postDataJSON().action;
    if (action === "import") imports++;
    if (action === "list" && imports)
      return route.fulfill({ status: 500, json: { error: "목록 오류" } });
    return route.continue();
  };
  await p.route("**/api", failList);
  p.once("dialog", (dialog) => dialog.accept());
  await p.setInputFiles("#restoreFile", file);
  await p.locator("#alert").filter({ hasText: "복원했습니다." }).waitFor();
  await p.unroute("**/api", failList);
  assert.equal(imports, 1);
  assert.equal(await p.inputValue("#summary"), imported.summary);
  await act("hideAlert");
  await act("library");
  await p.locator(".listcard .open").filter({ hasText: title }).first().click();
  await p.locator("#summary").waitFor();
};

module.exports.checkConflict = async (p, act, url, title) => {
  await act("save");
  await p.getByText("저장됨", { exact: true }).waitFor();
  const other = await p.context().newPage();
  other.setDefaultTimeout(8000);
  const changed = "다른 탭에서 저장한 결과";
  const local = "덮어쓰지 않고 보관한 편집본";
  try {
    await other.goto(url);
    await other
      .locator(".listcard .open")
      .filter({ hasText: title })
      .first()
      .click();
    await other.locator("#summary").fill(changed);
    await other.locator('[data-do="save"]').click();
    await other.getByText("저장됨", { exact: true }).waitFor();
  } finally {
    await other.close();
  }

  await p.locator("#summary").fill(local);
  await act("save");
  await p.locator("#recovery:visible").waitFor();
  const [file] = await Promise.all([
    p.waitForEvent("download"),
    p.locator('#recovery [data-do="backup"]').click(),
  ]);
  const fs = require("node:fs");
  assert.equal(
    JSON.parse(fs.readFileSync(await file.path(), "utf8")).summary,
    local,
  );
  p.once("dialog", (dialog) => dialog.accept());
  await act("reopen");
  await p.waitForFunction(
    (text) => document.querySelector("#summary")?.value === text,
    changed,
  );
  assert.equal(await p.locator("#recovery").isVisible(), false);
};
