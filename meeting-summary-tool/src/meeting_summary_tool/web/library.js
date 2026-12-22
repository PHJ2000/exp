import { esc, dateNow, shortDate, button, blank } from "./ui.js";

export const isLate = (task, today = dateNow()) =>
  Boolean(!task.done && task.due && task.due < today);

export function listMarkup(items, page, query, type, today = dateNow()) {
  const q = query.trim().toLocaleLowerCase();
  const includes = (x) => x.toLocaleLowerCase().includes(q);
  const records = items.filter((m) => m.archived === (page === "archived"));
  const id = (m) => `data-id="${m.id}"`;
  let count, html;
  if (page === "tasks") {
    // 필터를 통과한 일만 복제하고 체크박스에는 원래 회의의 인덱스를 유지한다.
    const tasks = [];
    for (const m of records) {
      m.tasks.forEach((t, i) => {
        if (type === "done" && !t.done) return;
        if (type === "open" && t.done) return;
        if (type === "late" && !isLate(t, today)) return;
        if (q && !includes([m.title, t.owner, t.text].join(" "))) return;
        tasks.push({ ...t, m, i });
      });
    }
    tasks.sort((a, b) => (a.due || "z").localeCompare(b.due || "z"));
    count = `할 일 ${tasks.length}개`;
    html =
      tasks
        .map(
          (t) => `<article class="paper taskrow ${t.done ? "done" : ""}">
   <input type="checkbox" aria-label="${esc(t.text)} 완료" data-task="${t.i}" ${id(t.m)} ${t.done ? "checked" : ""}>
   <div class="taskinfo"><p class="tasktitle">${esc(t.text)}</p><div class="meta"><span>${esc(t.owner || "담당 미정")}</span><span class="${isLate(t, today) ? "late" : ""}">${t.due ? shortDate(t.due) : "기한 미정"} ${isLate(t, today) ? "· 기한 지남" : ""}</span>
   <span>${esc(t.m.title)}</span></div></div>${button("open", "회의록", "arrow", "small", id(t.m))}</article>`,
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
  return { count, html };
}
