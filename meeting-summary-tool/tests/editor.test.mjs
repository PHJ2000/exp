import assert from "node:assert/strict";
import test from "node:test";
import {
  listMarkup,
  taskForm,
  taskUpdate,
  retainEntries,
} from "../src/meeting_summary_tool/web/library.js";
import { Draft } from "../src/meeting_summary_tool/web/draft.js";
import {
  createInspection,
  inspectionMarkup,
} from "../src/meeting_summary_tool/web/evidence.js";
import { segmentEnd } from "../src/meeting_summary_tool/web/recording.js";

function fixture() {
  const record = { id: "first", rev: 1, doc: { summary: "처음" } };
  const writes = [],
    labels = [],
    saved = [];
  const draft = new Draft(record, {
    write: (data) =>
      new Promise((resolve, reject) => {
        writes.push({ data: structuredClone(data), resolve, reject });
      }),
    label: (s) => labels.push(s),
    onSaved: (entry) => saved.push(structuredClone(entry)),
    onConflict: () => labels.push("충돌"),
    onError: (e) => assert.fail(e.message),
  });
  return { record, draft, writes, labels, saved };
}

test("동시 저장은 합치고 응답을 기다리는 동안 쓴 내용은 새 수정 번호로 저장", async () => {
  const { draft, record, writes, labels, saved } = fixture();
  draft.changed();
  const jobs = Array.from({ length: 40 }, () => draft.flush());
  for (let n = 0; n < 100; n++) {
    record.doc.summary = "수정 " + n;
    draft.changed();
  }
  assert.equal(writes.length, 1);
  assert.equal(writes[0].data.doc.summary, "처음");
  writes[0].resolve({ id: "first", rev: 2 });
  await Promise.resolve();
  assert.equal(writes.length, 2);
  assert.equal(writes[1].data.rev, 2);
  assert.equal(writes[1].data.doc.summary, "수정 99");
  assert.ok(!labels.includes("저장됨"));
  assert.deepEqual(saved, []);
  writes[1].resolve({ id: "first", rev: 3 });
  await Promise.all(jobs);
  assert.deepEqual(saved, [record]);
  assert.equal(record.rev, 3);
  assert.equal(draft.dirty, false);
  assert.equal(labels.at(-1), "저장됨");
});

for (const code of [404, 409]) {
  test(
    "다른 탭의 변경을 덮어쓰지 않고 백업 가능 상태 유지 " + code,
    async () => {
      const { draft, record, writes, labels } = fixture();
      draft.changed();
      const job = draft.flush();
      writes[0].reject(Object.assign(new Error("다른 탭"), { code }));
      await assert.rejects(job, /다른 탭/);
      record.doc.summary = "충돌 이후 추가";
      draft.changed();
      await assert.rejects(draft.flush(), /백업/);
      assert.equal(draft.dirty, true);
      assert.equal(draft.blocked, true);
      assert.equal(writes.length, 1);
      assert.deepEqual(labels.slice(-2), ["충돌", "저장 안 됨"]);
      assert.equal(record.rev, 1);
      assert.equal(record.doc.summary, "충돌 이후 추가");
    },
  );
}

test("가짜 완료와 연결 끊김을 구분하고 직접 다시 저장 가능", async () => {
  const { draft, record, writes, saved } = fixture();
  draft.changed();
  for (const response of [
    null,
    { id: "other", rev: 2 },
    { id: "first", rev: 9 },
    new Error("연결 끊김"),
  ]) {
    const job = draft.flush();
    if (response instanceof Error) writes.at(-1).reject(response);
    else writes.at(-1).resolve(response);
    await assert.rejects(job, /저장 결과|연결 끊김/);
    assert.equal(record.rev, 1);
    assert.equal(draft.dirty, true);
    assert.equal(draft.blocked, false);
    assert.deepEqual(saved, []);
  }
  const retry = draft.flush();
  writes.at(-1).resolve({ id: "first", rev: 2 });
  await retry;
  assert.deepEqual(saved, [record]);
});

test("닫은 회의의 늦은 응답은 다음 회의의 화면을 바꾸지 않음", async () => {
  const { draft, writes, labels, saved } = fixture();
  draft.changed();
  const job = draft.flush();
  draft.close();
  writes[0].resolve({ id: "first", rev: 2 });
  await job;
  assert.ok(!labels.includes("저장됨"));
  assert.deepEqual(saved, []);
  assert.equal(draft.timer, null);
});

test("발언의 종료 시각이 없으면 같은 시각과 누락된 시각을 건너뛰어 다음 구간을 찾음", () => {
  const parts = [
    { start: 0, end: 1.25 },
    { start: 3 },
    { start: 3 },
    { start: null },
    { start: 6 },
  ];
  assert.equal(segmentEnd(parts, 0), 1.25);
  assert.equal(segmentEnd(parts, 1), 6);
  assert.equal(segmentEnd(parts, 4), undefined);
});

test("대조 화면은 요약 줄바꿈과 검토 순서를 유지하고 원문을 HTML로 실행하지 않음", () => {
  const doc = {
    summary: "<tag>\r\n\n둘\u2028셋",
    segments: [{ speaker: "<b>발언자", start: 4 }],
  };
  const row = { ref: 1, issues: [], changes: {} };
  const result = {
    groups: { summary: [row, row, { ...row, issues: ["검토"] }] },
    missing: { items: [] },
    flagged: 1,
  };
  const view = createInspection(result, doc);
  assert.deepEqual(
    view.entries.map((r) => r.line),
    ["<tag>", "둘", "셋"],
  );
  let html = inspectionMarkup(view, { doc });
  assert.match(html, /셋/);
  assert.doesNotMatch(html, /둘/);
  view.flaggedOnly = false;
  html = inspectionMarkup(view, { doc });
  assert.match(html, /&lt;tag&gt;/);
  assert.doesNotMatch(html, /<b>발언자/);
});

test("기한순으로 정렬한 체크박스는 원본 색인을 유지하고 오늘 기한과 보관한 회의를 제외", () => {
  const tasks = [
    { text: "다음", done: false, due: "2026-05-10" },
    { text: "지남", done: false, due: "2026-05-01", owner: "민정" },
    { text: "오늘", done: false, due: "2026-05-09" },
    { text: "이전", done: true, due: "2026-03-09" },
    { text: "미정", done: false, due: "" },
  ];
  const meeting = {
    id: "test1",
    title: "공유 계획",
    date: "2026-05-01",
    archived: false,
    attendees: ["민정"],
    tasks,
  };
  const items = [
    meeting,
    { ...meeting, id: "test2", archived: true, title: "보관한 회의" },
  ];
  const list = (type, query = "") =>
    listMarkup(items, "tasks", query, type, "2026-05-09");
  assert.equal(list("late").count, "할 일 1개");
  assert.match(list("late").html, /data-task="1" data-id="test1"/);
  assert.doesNotMatch(list("open").html, /test2/);
  assert.equal(list("open", "민정").count, "할 일 1개");
  assert.equal(list("done").count, "할 일 1개");
  assert.deepEqual(
    [...list("open").html.matchAll(/data-task="(\d+)"/g)].map((m) => +m[1]),
    [1, 2, 0, 4],
  );
  assert.equal(listMarkup(items, "archived", "민정", "").count, "회의 1건");
  assert.equal(tasks[0].text, "다음");
});

test("미정 필터는 미완료인 것만 골라 회의 번호와 버전, 원래 위치를 순서대로 보관한다", () => {
  const tasks = [
    { text: "나중", done: false, owner: "수연", due: "2026-06-09" },
    { text: "오늘", done: false, owner: "", due: "2026-05-09" },
    { text: "제외", done: true, owner: "", due: "" },
    { text: "미정", done: false, owner: "수연", due: "" },
  ];
  const record = {
    id: "meeting1",
    rev: 4,
    date: "2026-05-07",
    title: "정리",
    tasks,
    archived: false,
  };
  const visible = (type, q = "") =>
    listMarkup([record], "tasks", q, type, "2026-05-09").selection;
  const at = (index) => ({ id: record.id, rev: 4, index });
  assert.deepEqual(visible("incomplete"), [at(1), at(3)]);
  assert.deepEqual(visible("unassigned"), [at(1)]);
  assert.deepEqual(visible("today"), [at(1)]);
  assert.deepEqual(visible("undated"), [at(3)]);
  assert.deepEqual(visible("incomplete", "수연"), [at(3)]);
});

test("할 일 편집은 근거와 다른 항목을 유지하고 완료 여부만 바뀌면 검토 표시도 남긴다", () => {
  const task = {
    text: "<일정>",
    source: 1,
    due: "",
    owner: '"이름"',
    done: false,
  };
  const record = {
    title: "<회의>",
    date: "2026-05-09",
    tasks: [task],
    reviewed: true,
    segments: [{ text: "<공유>", start: 14, speaker: "<발언자>" }],
  };
  assert.equal(taskUpdate(record, 0, { done: true }).reviewed, true);
  const changed = taskUpdate(record, 0, { owner: "지윤" });
  assert.equal(changed.reviewed, false);
  assert.equal(changed.tasks[0].source, 1);
  assert.equal(task.owner, '"이름"');
  const html = taskForm(record, 0);
  assert.match(html, /근거 재확인/);
  assert.doesNotMatch(html, /<발언자>|<공유>|<일정>|<회의>/);
  assert.match(html, /&quot;이름&quot;/);
});

test("다시 정리할 때 선택한 목록만 남기고 빈 목록은 새 결과를 사용한다", () => {
  const old = {
    tasks: [{ text: "기존", done: true, owner: "단비" }],
    decisions: [],
    reviewed: true,
  };
  const fresh = {
    tasks: [{ text: "새 일" }],
    decisions: [{ text: "확정" }],
    summary: "새 요약",
  };
  const kept = retainEntries(old, fresh, new Set(["tasks", "decisions"]));
  assert.equal(kept.reviewed, false);
  assert.deepEqual(kept.tasks, old.tasks);
  assert.deepEqual(kept.decisions, fresh.decisions);
  kept.tasks[0].done = false;
  assert.equal(old.tasks[0].done, true);
  assert.deepEqual(retainEntries(old, fresh, new Set()).tasks, fresh.tasks);
});

test("다음 회의 안건은 검색에 남은 미완료 항목만 기한순으로 추린다", () => {
  const record = {
    id: "current", rev: 3, archived: false, title: "개발",
    date: "2026-06-01",
    tasks: [
      { text: "다음 작업", done: false, owner: "민서", due: "" },
      { text: "끝", done: true, owner: "민서", due: "2026-06-08" },
      { text: "오늘", done: false, owner: "민서", due: "2026-06-09" },
      { text: "다른 작업", done: false, owner: "기획", due: "" },
    ],
  };
  const rows = [record, { ...record, id: "old", archived: true }];
  const output = listMarkup(rows, "tasks", "민서", "", "2026-06-09");
  assert.equal(output.selection.length, 3);
  assert.deepEqual(output.pending, [
    { id: "current", rev: 3, index: 2 },
    { id: "current", rev: 3, index: 0 },
  ]);
  assert.deepEqual(listMarkup(rows, "tasks", "", "done").pending, []);
});
