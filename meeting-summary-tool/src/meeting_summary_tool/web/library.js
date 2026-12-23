import { esc, dateNow, shortDate, button, blank, stamp } from "./ui.js";

import { matchesSource } from "./evidence.js";

export const isLate = (task, today = dateNow()) =>
  Boolean(!task.done && task.due && task.due < today);

export function listMarkup(items, page, query, type, today = dateNow()) {
  const q = query.trim().toLocaleLowerCase();
  const includes = (x) => x.toLocaleLowerCase().includes(q);
  const records = items.filter((m) => m.archived === (page === "archived"));
  const id = (m) => `data-id="${m.id}"`;
  let count, html;
  const selection = [];
  const pending = [];
  if (page === "tasks") {
    // 필터를 통과한 일만 복제하고 체크박스에는 원래 회의의 인덱스를 유지한다.
    const tasks = [];
    for (const m of records) {
      m.tasks.forEach((t, i) => {
        if (type === "done" && !t.done) return;
        if (type === "open" && t.done) return;
        if (type === "late" && !isLate(t, today)) return;
        if (type === "today" && (t.done || t.due !== today)) return;
        if (type === "unassigned" && (t.done || t.owner)) return;
        if (type === "undated" && (t.done || t.due)) return;
        if (type === "incomplete" && (t.done || (t.owner && t.due))) return;
        if (q && !includes([m.title, t.owner, t.text].join(" "))) return;
        tasks.push({ ...t, m, i });
      });
    }
    tasks.sort((a, b) => (a.due || "z").localeCompare(b.due || "z"));
    for (const { m, i, done } of tasks) {
      const ref = { id: m.id, rev: m.rev, index: i };
      selection.push(ref);
      if (!done) pending.push(ref);
    }
    count = `할 일 ${tasks.length}개`;
    html =
      tasks
        .map(
          (t) => `<article class="paper taskrow ${t.done ? "done" : ""}">
   <input type="checkbox" aria-label="${esc(t.text)} 완료" data-task="${t.i}" ${id(t.m)} ${t.done ? "checked" : ""}>
   <div class="taskinfo"><p class="tasktitle">${esc(t.text)}${Array.from(t.text).length >= 250 ? "…" : ""}</p><div class="meta"><span>${esc(t.owner || "담당 미정")}</span><span class="${isLate(t, today) ? "late" : ""}">${t.due ? shortDate(t.due) : "기한 미정"} ${isLate(t, today) ? "· 기한 지남" : ""}</span>
   <span>${esc(t.m.title)} · ${shortDate(t.m.date)}</span></div></div>
   <div class="task-actions">${button("editTask", "확인·수정", "pen", "small", `${id(t.m)} data-i="${t.i}"`)}
   ${button("open", "회의록", "arrow", "text small", id(t.m))}</div></article>`,
        )
        .join("") ||
      blank("해당하는 할 일이 없습니다", "검색어나 상태를 바꿔 보세요.");
  } else {
    const rows = records.filter(
      (m) =>
        (!q ||
          includes(
            [
              m.title,
              ...m.attendees,
              ...m.tasks.flatMap((t) => [t.owner, t.text]),
            ].join(" "),
          )) &&
        (!type || m.reviewed === (type === "reviewed")),
    );
    count = `회의 ${rows.length}건`;
    html =
      rows
        .map(
          (
            m,
          ) => `<article class="listcard paper"><button class="open" data-do="open" ${id(m)}><span class="cardtitle">${esc(m.title)}</span>
   <span class="meta"><span>${shortDate(m.date)}</span><span>${esc(m.attendees.slice(0, 4).join(", ") || "참석자 미입력")}</span></span></button>
   <div class="buttons"><span class="badge ${m.reviewed ? "" : "draft"}">${m.reviewed ? "검토 완료" : "검토 전"}</span>
   ${m.archived ? button("restore", "복원", "restore", "small", id(m)) + button("delete", "삭제", "trash", "danger small", id(m)) : `<span class="remaining">남은 일 ${m.tasks.filter((t) => !t.done).length}</span>`}</div></article>`,
        )
        .join("") ||
      blank(
        records.length
          ? "검색 결과가 없습니다"
          : page === "archived"
            ? "보관한 회의가 없습니다"
            : "아직 회의록이 없습니다",
        records.length ? "검색 조건을 바꿔 보세요." : "",
        page === "library" ? button("new", "새 회의", "plus", "primary") : "",
      );
  }
  return { count, html, selection, pending };
}

export function taskForm(record, index) {
  const task = record.tasks[index];
  const segment = record.segments[task.source - 1];
  const label =
    segment &&
    [
      matchesSource(segment.text, task.text)
        ? "발언 " + task.source
        : "근거 재확인 · 연결된 발언 " + task.source,
      stamp(segment.start),
      segment.speaker,
    ]
      .filter(Boolean)
      .join(" · ");
  return `<div class="fields follow-fields">
    <p class="sub">${esc(record.title)} · ${shortDate(record.date)}</p>
    <label>할 일<textarea rows="3" name="text" maxlength="12000" required>${esc(task.text)}</textarea></label>
    ${segment ? `<details class="source-quote" open><summary>${esc(label)}</summary><p>${esc(segment.text)}</p></details>` : '<p class="sub">연결된 발언이 없습니다.</p>'}
    <label>담당자<input name="owner" maxlength="80" placeholder="미정" value="${esc(task.owner)}"></label>
    <div class="task-date">
      <label>기한<input type="date" name="due" value="${esc(task.due)}"></label>
      ${button("clearDue", "기한 지우기", "", "small text")}
    </div>
    <label class="task-done"><input type="checkbox" name="done" ${task.done ? "checked" : ""}> 완료</label>
    ${record.reviewed ? "<small>내용, 담당자 또는 기한을 고치면 회의가 검토 전으로 돌아갑니다.</small>" : ""}
  </div>`;
}

export function taskUpdate(doc, index, changes) {
  const original = doc.tasks[index];
  const updated = { ...original, ...changes };
  const edited = ["text", "owner", "due"].some(
    (key) => original[key] !== updated[key],
  );
  const tasks = doc.tasks.slice();
  tasks[index] = updated;
  return { ...doc, tasks, reviewed: doc.reviewed && !edited };
}

export function retainEntries(original, generated, keep) {
  const result = { ...generated, reviewed: false };
  // 발언 순서는 그대로 유지되므로 기존 항목의 발언 번호와 완료 상태도 함께 남긴다.
  for (const key of ["decisions", "tasks"]) {
    if (keep.has(key) && original[key].length)
      result[key] = structuredClone(original[key]);
  }
  return result;
}

export function collectionPreview(rows) {
  const added = rows.filter((row) => !row.duplicate);
  const similar = added.filter((row) => row.similar).length;
  const list = rows
    .map((row) => {
      const status = row.duplicate
        ? "건너뜀"
        : row.similar
          ? "동일 제목 · 추가"
          : "추가";
      return `<li><span>${esc(row.date)} · ${row.archived ? "보관함" : "회의록"} · ${status}</span><br>${esc(row.title)}</li>`;
    })
    .join("");
  return {
    count: added.length,
    html: `<p>총 ${rows.length}건 중 <strong>추가 ${added.length}건</strong> · 중복 ${rows.length - added.length}건</p>
      <p class="sub">내용과 보관 상태가 같은 회의는 건너뜁니다. 기존 회의는 변경하지 않습니다.</p>
      ${similar ? `<p class="notice">같은 날짜와 제목의 회의 ${similar}건은 내용이나 보관 상태가 달라 별도로 추가합니다.</p>` : ""}
      <ol class="backup-preview" tabindex="0" aria-label="회의별 복원 결과 미리보기">${list}</ol>`,
  };
}
