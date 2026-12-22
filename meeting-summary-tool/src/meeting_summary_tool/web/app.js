"use strict";
const paths = {
  plus: "M12 5v14M5 12h14",
  book: "M5 3h14v18H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM7 3v18m4-13h5m-5 4h4",
  check:
    "M5 12l4 4L20 5M20 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h9",
  archive: "M3 4h18v4H3zM5 8v12h14V8m-9 4h4",
  lock: "M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3m-4 4v3",
  help: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM9 9a3 3 0 1 1 4.4 2.6q-1.4.8-1.4 2M12 17v.1",
  restore: "M4 10a8.5 8.5 0 1 1 2 8M4 5v5h5m3-3v5l3 2",
  file: "M6 3h8l5 5v13H5V3h1Zm7 0v6h6m-11 4h8m-8 4h6",
  arrow: "M5 12h14m-6-6 6 6-6 6",
  back: "M19 12H5m6-6-6 6 6 6",
  down: "M12 3v12M7 10l5 5 5-5M4 16v4h16v-4",
  pen: "m15 5 4 4m-5-3 3-3 4 4-13 13-5 1 1-5Z",
  close: "M6 6l12 12M18 6 6 18",
  done: "M4 12l5 5L20 6",
  sample: "M8 5v14l11-7Z",
  ref: "M4 5h16v12h-9l-5 4v-4H4zM8 9h8m-8 4h5",
  replay: "M4 11a8 8 0 1 1 2 7M4 5v6h6",
  trash: "M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15m-8 5v6m4-6v6",
};
const $ = (s) => document.querySelector(s),
  $$ = (s) => [...document.querySelectorAll(s)];
const main = $("#main"),
  modal = $("#modal"),
  state = $("#saveState");
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const icon = (k) =>
  `<svg aria-hidden="true" class="i" viewBox="0 0 24 24"><path d="${paths[k]}"/></svg>`;
$$("i[data-icon]").forEach((el) => (el.outerHTML = icon(el.dataset.icon)));
const dateNow = () => {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 10);
};
const shortDate = (day) => day.replaceAll("-", ". ");
const stamp = (s) =>
  s == null
    ? ""
    : new Date(Math.floor(s) * 1000)
        .toISOString()
        .slice(11, 19)
        .replace(/^00:/, "");
const attr = (key, i) => `data-do="${key}" data-i="${i}"`;
const button = (action, name, ico = "", cls = "", data = "") =>
  `<button type="button" class="${cls}" data-do="${action}" ${data}>${ico ? icon(ico) : ""}${name}</button>`;
const blank = (title, detail = "", extra = "") =>
  `<section class="empty"><h2>${title}</h2><p>${detail}</p>${extra}</section>`;
const example = `[00:00] 지윤: 이번 회의에서는 공개 일정과 고객 안내를 정리해요.
[00:18] 한결: 지난 테스트에서 가입을 마치지 못한 분이 세 명 있었어요.
[00:35] 지윤: 초대장에 가입 예시를 넣기로 했습니다.
[01:04] 한결: 제가 내일까지 안내 문구를 수정할게요.
[01:29] 소라: 금요일까지 모바일 화면을 다시 확인하겠습니다.
[02:08] 지윤: 첫 공개 인원은 스무 명으로 확정했습니다.
[02:34] 소라: 유료 전환 시점은 아직 미정입니다.
[03:10] 지윤: 다음 주 월요일까지 참여자 명단을 공유할게요.`;
const token =
  location.hash.slice(1) || sessionStorage.getItem("meeting-key") || "";
if (location.hash) {
  sessionStorage.setItem("meeting-key", token);
  history.replaceState(null, "", "/");
}
let options = {},
  items = [],
  page = "",
  current = null,
  sourceFile = null,
  busy = false,
  dirty = false,
  version = 0,
  blocked = false,
  editorTimer,
  saving = null,
  toastTimer,
  slice = 0,
  query = "",
  highlight = null,
  undo = null;
const doc = () => current.doc;
const busySet = (on) => {
  busy = on;
  $("#rail").inert = on;
  $("#actions").inert = on;
  main.inert = on;
  main.setAttribute("aria-busy", String(on));
};
function toast(message) {
  clearTimeout(toastTimer);
  $("#toast").textContent = message;
  $("#toast").hidden = false;
  toastTimer = setTimeout(() => ($("#toast").hidden = true), 3000);
}
function error(message) {
  if (modal.open) {
    $("#dialogError").textContent = message;
    return;
  }
  $("#alert").innerHTML =
    esc(message) + button("hideAlert", "닫기", "", "small");
  $("#alert").hidden = false;
}
async function api(action, fields = {}, file = null) {
  const headers = {
    "X-Book-Key": token,
    "Content-Type": file ? "application/octet-stream" : "application/json",
  };
  if (file) {
    const { language, ...meta } = fields;
    headers["X-Metadata"] = encodeURIComponent(JSON.stringify(meta));
    headers["X-Language"] = language;
    headers["X-Media-Suffix"] = "." + file.name.split(".").pop().toLowerCase();
  }
  let res;
  try {
    res = await fetch(file ? "/audio" : "/api", {
      method: "POST",
      headers,
      body: file ?? JSON.stringify({ action, ...fields }),
      cache: "no-store",
    });
  } catch {
    throw Error(
      "앱 연결이 끊겼습니다. 실행한 터미널을 확인하세요. 편집 중이면 JSON 백업을 먼저 받아 두세요.",
    );
  }
  const payload = await res.json().catch(() => ({
    error: "요청을 읽지 못했습니다. 파일이나 회의 정보의 크기를 줄여 보세요.",
  }));
  if (!res.ok) {
    const e = Error(payload.error);
    e.code = res.status;
    throw e;
  }
  return payload;
}
function heading(name, buttons = "") {
  $("#place").textContent = name;
  $("#actions").innerHTML = buttons;
  state.textContent = "";
  state.className = "";
  document.title = name + " · 회의첩";
  window.scrollTo(0, 0);
  $("#alert").hidden = true;
}
function sidebar() {
  const active = items.filter((m) => !m.archived);
  $("#count").textContent = active.length;
  $("#openCount").textContent = active.reduce(
    (n, m) => n + m.tasks.filter((t) => !t.done).length,
    0,
  );
  $("#recent").innerHTML =
    active
      .slice(0, 6)
      .map(
        (m) =>
          `<button data-do="open" data-id="${m.id}" title="${esc(m.title)}">${icon("file")}<span>${esc(m.title)}</span></button>`,
      )
      .join("") || "<p>저장한 회의가 없습니다.</p>";
  $$("#rail button").forEach((el) => {
    const active =
      page === el.dataset.do ||
      (page === "editor" && current?.id === el.dataset.id);
    if (active) el.setAttribute("aria-current", "page");
    else el.removeAttribute("aria-current");
  });
}
async function refresh() {
  options = await api("list");
  items = options.items;
  sidebar();
}
function showDialog(title, html, yes = "", cb) {
  $("#modalBody").innerHTML =
    `<form id="dialogForm"><h2 id="modalTitle">${esc(title)}</h2>${html}<p id="dialogError" role="alert" class="late"></p><div class="end">${button("closeDialog", yes ? "취소" : "닫기")}${yes ? `<button class="primary" type="submit">${esc(yes)}</button>` : ""}</div></form>`;
  $("#dialogForm").onsubmit = async (e) => {
    e.preventDefault();
    if (!cb) return;
    const submit = e.currentTarget.querySelector("button[type=submit]");
    if (submit.disabled) return;
    submit.disabled = true;
    try {
      await cb(new FormData(e.currentTarget));
      modal.close();
    } catch (err) {
      error(err.message);
    } finally {
      submit.disabled = false;
    }
  };
  if (!modal.open) modal.showModal();
}
const titleFields = (r = {}) => `<div class="fields">
<div><label for="title">회의 제목</label><input id="title" name="title" placeholder="예) 3분기 제품 회의" maxlength="160" value="${esc(r.title)}" required></div>
<div><label for="day">회의 날짜</label><input id="day" type="date" name="date" value="${r.date || dateNow()}" required></div>
</div>`;
const extras = (
  r = {},
) => `<div class="fields"><div class="full"><label for="attendees">참석자 <span class="sub">쉼표로 구분</span></label><input id="attendees" name="attendees" maxlength="2000" value="${esc(r.attendees?.join(", "))}" placeholder="비워 두면 발언자 이름을 사용합니다"></div>
<div class="full"><label for="notes">메모</label><textarea id="notes" name="notes" maxlength="4000" rows="2">${esc(r.notes)}</textarea></div></div>`;
const wave = `<svg class="graphic" viewBox="0 0 65 68" aria-hidden="true"><rect x="12" y="4" width="42" height="56" rx="7" fill="#da8653" transform="rotate(9 32 32)"/><rect x="5" y="7" width="44" height="56" rx="7" fill="#fff" stroke="#b9cfc3" transform="rotate(-7 32 32)"/><path d="M14 34v4m6-9v14m6-21v26m6-22v17m6-11v5" stroke="#27624d" stroke-width="3" stroke-linecap="round"/></svg>`;
function newPage() {
  sourceFile = null;
  heading("새 회의", button("sample", "예제 채우기", "sample", "example"));
  main.innerHTML = `<div class="sheet"><div class="headline"><div><h1>회의 기록하기</h1><p>발언을 바탕으로 결정 사항과 할 일을 추려 드려요.</p></div></div>
 <form class="paper create" id="create">${titleFields()}
 <input type="file" id="pick" hidden accept=".txt,.md,.vtt,.srt,.json,.m4a,.mp3,.wav,.flac,.aac,.ogg,.opus,.mp4,.webm,.mov">
 <button type="button" class="drop" id="drop" data-do="pick">${wave}<span><b id="filename">녹음이나 전사 파일을 놓으세요</b><span class="sub" id="filetype">음성 · 영상 128 MB / TXT, MD, SRT, VTT, Voicepad JSON 2 MB</span></span><span class="select">파일 선택</span></button>
 <div class="fieldhead"><label for="body" id="bodyLabel">또는 원문 붙여넣기</label>${button("clearFile", "비우기", "", "text small")}</div>
 <textarea id="body" rows="5" placeholder="지윤: 초대장에 가입 예시를 넣기로 했습니다.&#10;한결: 제가 금요일까지 안내 문구를 준비할게요." required></textarea>
 <div id="audioFields" hidden><label for="language">음성 언어</label><select id="language"><option value="ko">한국어</option><option value="en">영어</option><option value="auto">자동 감지</option></select>
 <p class="notice">${!options.audio ? "이 실행 환경에는 음성 인식이 없습니다. 사용 방법에서 설치 안내를 확인하세요." : options.offline ? "오프라인 모드에서 저장된 Whisper 모델을 사용합니다." : "음성은 이 PC에서 처리합니다. 처음 사용할 때 모델을 내려받습니다."}</p></div>
 <details><summary>참석자와 메모 추가</summary>${extras()}</details>
 <div class="toolbar"><p id="progress" role="status">${options.ollama ? "선택한 로컬 Ollama에서 초안을 만듭니다." : "발언과 초안은 이 PC에 저장합니다. 업로드한 임시 음성 사본은 전사 후 삭제합니다."}</p>
 <button class="primary" type="submit" id="make">초안 만들기 ${icon("arrow")}</button></div></form></div>`;
  $("#language").value = options.language;
  $("#pick").onchange = (e) =>
    choose(e.target.files[0]).catch((e) => error(e.message));
  const drop = $("#drop");
  drop.ondragover = (e) => {
    e.preventDefault();
    drop.classList.add("over");
  };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (e) => {
    e.preventDefault();
    drop.classList.remove("over");
    choose(e.dataTransfer.files[0]).catch((e) => error(e.message));
  };
  $("#create").onsubmit = (e) => {
    e.preventDefault();
    make().catch((e) => error(e.message));
  };
  $("#create").oninput = (e) => {
    if (e.target.id !== "pick") dirty = true;
  };
}
function resetFile() {
  sourceFile = null;
  $("#filename").textContent = "녹음이나 전사 파일을 놓으세요";
  $("#filetype").textContent =
    "음성 · 영상 128 MB / TXT, MD, SRT, VTT, Voicepad JSON 2 MB";
  $("#bodyLabel").textContent = "또는 원문 붙여넣기";
  $("#body").hidden = $("#body").disabled = false;
  $("#body").value = "";
  $("#audioFields").hidden = true;
  $("#make").disabled = false;
  $("#pick").value = "";
}
async function choose(file) {
  if (!file) return;
  const ext = file.name.split(".").pop().toLowerCase();
  const audio = recordingTypes.includes(ext);
  if (!audio && !["txt", "md", "json", "srt", "vtt"].includes(ext))
    throw Error("지원하는 녹음, 자막 또는 텍스트 파일을 선택하세요.");
  if (!file.size || file.size > (audio ? 128 : 2) * 1024 ** 2)
    throw Error("비어 있거나 너무 큰 파일입니다.");
  const body = audio
    ? ""
    : new TextDecoder("utf-8", { fatal: true }).decode(
        await file.arrayBuffer(),
      );
  if (ext === "json" && JSON.parse(body)?.schema === "meeting-book/1")
    throw Error("회의첩 JSON은 백업 불러오기로 여세요.");
  if (!$("#body")) return;
  if (
    ($("#body").value || sourceFile) &&
    !confirm("기존 입력을 새 파일로 바꿀까요?")
  )
    return;
  sourceFile = { file, audio, ext };
  dirty = true;
  $("#filename").textContent = file.name;
  $("#filetype").textContent = audio
    ? "이 PC에서 음성 인식 · 최대 2시간"
    : "원문을 확인하고 초안을 만드세요.";
  if (!$("#title").value)
    $("#title").value = file.name.replace(/\.[^.]+$/, "").slice(0, 160);
  $("#bodyLabel").textContent = audio ? "입력한 녹음" : "파일 원문";
  $("#audioFields").hidden = !audio;
  $("#body").hidden = $("#body").disabled = audio;
  $("#body").value = body;
  $("#make").disabled = audio && !options.audio;
}
async function make() {
  if (busy) return;
  const meta = Object.fromEntries(new FormData($("#create")));
  const audio = sourceFile?.audio;
  const fields = audio
    ? { ...meta, language: $("#language").value }
    : {
        ...meta,
        filename: sourceFile?.file.name || "input.txt",
        body: $("#body").value,
      };
  const p = $("#progress");
  p.textContent = audio
    ? "음성 전사 중입니다. 첫 모델 준비와 긴 녹음 처리에는 시간이 걸립니다."
    : "발언에서 결정 사항과 할 일을 추리는 중입니다.";
  busySet(true);
  try {
    const saved = await api("create", fields, audio ? sourceFile.file : null);
    dirty = false;
    const recordingFile = audio ? sourceFile.file : null;
    sourceFile = null;
    openRecord(saved, recordingFile);
    await refresh();
  } catch (e) {
    p.textContent = "입력을 그대로 두었습니다. 확인 후 다시 시도하세요.";
    throw e;
  } finally {
    busySet(false);
  }
}
function library() {
  const archive = page === "archived",
    task = page === "tasks";
  const title = task ? "모든 할 일" : archive ? "보관함" : "회의록";
  heading(title, button("refresh", "새로 고침", "replay", "text"));
  main.innerHTML = `<div class="sheet"><div class="headline"><div><h1>${title}</h1><p>${task ? "여러 회의의 후속 작업을 기한 순으로 확인하세요." : archive ? "보관한 회의를 복원하거나 영구 삭제할 수 있습니다." : "제목, 참석자와 할 일로 회의록을 찾으세요."}</p></div></div>
 <div class="filters"><input type="search" aria-label="검색" id="search" placeholder="${task ? "할 일이나 담당자 검색" : "회의 제목, 참석자, 할 일 검색"}">
 <select id="filter" aria-label="상태 선택">${task ? '<option value="open">미완료</option><option value="late">기한 지남</option><option value="done">완료</option><option value="">전체</option>' : '<option value="">전체 상태</option><option value="draft">검토 전</option><option value="reviewed">검토 완료</option>'}</select></div>
 <p id="results" aria-live="polite"></p><div id="list" class="list"></div></div>`;
  $("#filter").onchange = drawList;
  $("#search").oninput = drawList;
  drawList();
}
function drawList() {
  const q = $("#search").value.trim().toLocaleLowerCase(),
    type = $("#filter").value;
  const includes = (x) => x.toLocaleLowerCase().includes(q);
  const records = items.filter((m) => m.archived === (page === "archived"));
  const id = (m) => `data-id="${m.id}"`;
  const list = $("#list");
  if (page === "tasks") {
    const tasks = records
      .flatMap((m) => m.tasks.map((t, i) => ({ ...t, m, i })))
      .filter(
        (t) =>
          includes([t.m.title, t.owner, t.text].join(" ")) &&
          (!type ||
            (type === "done"
              ? t.done
              : !t.done && (type !== "late" || isLate(t)))),
      )
      .sort((a, b) => (a.due || "z").localeCompare(b.due || "z"));
    $("#results").textContent = `할 일 ${tasks.length}개`;
    list.innerHTML =
      tasks
        .map(
          (t) => `<article class="paper taskrow ${t.done ? "done" : ""}">
   <input type="checkbox" aria-label="${esc(t.text)} 완료" data-task="${t.i}" ${id(t.m)} ${t.done ? "checked" : ""}>
   <div class="taskinfo"><p class="tasktitle">${esc(t.text)}</p><div class="meta"><span>${esc(t.owner || "담당 미정")}</span><span class="${isLate(t) ? "late" : ""}">${t.due ? shortDate(t.due) : "기한 미정"} ${isLate(t) ? "· 기한 지남" : ""}</span>
   <span>${esc(t.m.title)}</span></div></div>${button("open", "회의록", "arrow", "small", id(t.m))}</article>`,
        )
        .join("") ||
      blank("해당하는 할 일이 없습니다", "검색어나 상태를 바꿔 보세요.");
  } else {
    const rows = records.filter(
      (m) =>
        includes(
          [
            m.title,
            ...m.attendees,
            ...m.tasks.flatMap((t) => [t.owner, t.text]),
          ].join(" "),
        ) &&
        (!type || m.reviewed === (type === "reviewed")),
    );
    $("#results").textContent = `회의 ${rows.length}건`;
    list.innerHTML =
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
}
const isLate = (t) => !t.done && t.due && t.due < dateNow();
async function changeTask(input) {
  const ref = items.find((r) => r.id === input.dataset.id);
  input.disabled = true;
  try {
    const latest = await api("read", { id: ref.id });
    if (latest.rev !== ref.rev)
      throw Error(
        "다른 창의 수정 사항이 있습니다. 새로 고침 후 다시 선택하세요.",
      );
    latest.doc.tasks[+input.dataset.task].done = input.checked;
    await api("save", latest);
    await refresh();
    if (page === "tasks") drawList();
    toast(input.checked ? "할 일을 완료했습니다." : "미완료로 되돌렸습니다.");
  } catch (e) {
    input.checked = !input.checked;
    error(e.message);
  } finally {
    input.disabled = false;
  }
}
function openRecord(record, recordingFile = null) {
  clearTimeout(editorTimer);
  setRecording(recordingFile);
  current = record;
  page = "editor";
  dirty = false;
  blocked = false;
  version = 0;
  undo = null;
  highlight = null;
  query = "";
  slice = 0;
  sidebar();
  editor();
  window.scrollTo(0, 0);
}
function saveLabel(message, warn = false) {
  state.textContent = message;
  state.classList.toggle("error", warn);
}
function changed() {
  if (!current || current.archived) return;
  invalidateInspection();
  dirty = true;
  version++;
  clearTimeout(editorTimer);
  if (blocked) return;
  saveLabel("변경됨");
  editorTimer = setTimeout(() => save().catch((e) => error(e.message)), 850);
}
async function save() {
  clearTimeout(editorTimer);
  if (!current || !dirty) return;
  if (blocked) throw Error("현재 편집본을 JSON으로 백업한 뒤 다시 여세요.");
  if (saving) {
    await saving;
    if (dirty) await save();
    return;
  }
  const at = version,
    record = current;
  saveLabel("저장 중…");
  saving = (async () => {
    try {
      const response = await api("save", {
        id: record.id,
        rev: record.rev,
        doc: record.doc,
      });
      record.rev = response.rev;
      if (at === version) {
        dirty = false;
        saveLabel("저장됨");
      }
      const found = items.find((m) => m.id === record.id);
      if (found) {
        const { title, date, attendees, tasks, reviewed } = record.doc;
        Object.assign(found, {
          title,
          date,
          attendees,
          tasks: structuredClone(tasks),
          reviewed,
          rev: response.rev,
        });
        sidebar();
      }
    } catch (e) {
      if (e.code === 409 || e.code === 404) {
        blocked = true;
        $("#recovery").hidden = false;
      }
      saveLabel("저장 안 됨", true);
      throw e;
    } finally {
      saving = null;
    }
  })();
  await saving;
  if (record === current && dirty && at !== version) await save();
}
async function leave() {
  if (busy) return false;
  if (
    page === "new" &&
    dirty &&
    !confirm("입력 중인 새 회의를 닫을까요? 아직 저장하지 않았습니다.")
  )
    return false;
  if (page === "editor" && dirty) {
    if (blocked) {
      if (!confirm("이 탭의 미저장 편집을 버리고 닫을까요?")) return false;
    } else {
      await save();
      if (dirty) return false;
    }
  }
  clearTimeout(editorTimer);
  return true;
}
async function go(where, id) {
  if (page === "new" && where === "new" && !dirty) return;
  if (!(await leave())) return;
  busySet(true);
  try {
    if (where === "open") {
      openRecord(await api("read", { id }));
      return;
    }
    await refresh();
    dirty = false;
    sourceFile = null;
    setRecording(null);
    current = null;
    page = where;
    sidebar();
    if (where === "new") newPage();
    else library();
  } finally {
    busySet(false);
  }
}
function entryMarker(entry) {
  if (!entry.source) return "";
  const source = doc().segments[entry.source - 1].text;
  const clean = (text) => text.trim().replace(/\s+/g, " ");
  const attached = source
    .split(/(?<=[.?!。？！])\s+|\n+/)
    .some((part) => clean(part) === clean(entry.text));
  return attached
    ? marker(entry.source)
    : '<span class="late">근거 재확인</span>';
}
const marker = (ref) =>
  ref
    ? `<button type="button" class="ref" ${attr("source", ref - 1)}>${icon("ref")} 발언 ${ref}</button>`
    : "";
let inspection = null;
let requestNumber = 0;
const groupNames = { summary: "요약", decisions: "결정", tasks: "할 일" };
const fieldNames = { owner: "담당자", due: "기한", source: "근거 발언" };

function invalidateInspection() {
  requestNumber++;
  inspection = null;
  const pane = $("#evidenceBox");
  if (!pane) return;
  pane.hidden = true;
  pane.replaceChildren();
  $("#evidenceCount").textContent = "편집 후 다시 대조하세요.";
  $("#inspect").disabled = false;
  $("#inspect").setAttribute("aria-expanded", "false");
}

async function inspectEvidence() {
  const at = version,
    selected = current,
    id = ++requestNumber;
  const check = $("#inspect"),
    label = $("#evidenceCount");
  check.disabled = true;
  label.textContent = "현재 발언과 대조하는 중…";
  try {
    const result = await api("evidence", { doc: doc() });
    if (
      at !== version ||
      current !== selected ||
      id !== requestNumber ||
      !check.isConnected
    )
      return;
    const summary = doc()
      .summary.split(/\r\n|[\r\n\u2028\u2029]/)
      .filter((t) => t.trim());
    const entries = [];
    for (const [key, group] of Object.entries(result.groups)) {
      group.forEach((item, i) => {
        const line = key === "summary" ? summary[i] : doc()[key][i].text;
        entries.push({ ...item, key, i, line });
      });
    }
    inspection = {
      entries,
      result,
      offset: 0,
      flaggedOnly: result.flagged > 0,
    };
    const count = result.missing.items.length;
    label.textContent = `전체 ${result.checked}건 · 확인 필요 ${result.flagged}건` +
      (count ? ` · 누락 후보 ${count}건${result.missing.more ? " 이상" : ""}` : "");
    check.setAttribute("aria-expanded", "true");
    renderInspection();
  } catch (e) {
    if (id === requestNumber && check.isConnected) {
      label.textContent = "빈 항목과 입력 내용을 확인하세요.";
      throw e;
    }
  } finally {
    if (id === requestNumber) check.disabled = false;
  }
}

function missingSuggestions(result) {
  const { items, more } = result.missing;
  if (!items.length) return "";
  const visible = inspection.showMissing || 5;
  const rows = items.slice(0, visible).map(({ group, entry, alreadyLinked }, i) => {
    const segment = doc().segments[entry.source - 1];
    const label = groupNames[group];
    const meta = group === "tasks"
      ? `<p class="sub">담당자 ${esc(entry.owner || "미정")} · 기한 ${esc(entry.due || "미정")}</p>`
      : "";
    return `<div class="evidence-row">
       <strong>${label} 후보</strong>${marker(entry.source)} ${esc(segment.speaker || "화자 미지정")} ${stamp(segment.start)}
       <p>${esc(entry.text)}</p>${meta}
       ${alreadyLinked ? '<p class="late">이 발언에 연결된 항목이 있습니다. 중복인지 확인하세요.</p>' : ""}
       ${current.archived ? "" : button("addMissing", label + " 추가", "plus", "small", `data-i="${i}" aria-label="발언 ${entry.source}의 ${label} 추가"`)}
    </div>`;
  }).join("");
  return `<details id="suggestions"${inspection.expanded ? " open" : ""}>
    <summary>누락 후보 ${items.length}건${more ? " 이상" : ""} 확인</summary>
    <p class="sub">원문에 있는 결정·약속 표현입니다. 문장을 고쳐 썼거나 일부러 뺀 항목도 포함될 수 있습니다. 선택한 항목만 추가합니다.</p>
    ${rows}
    ${items.length > visible ? button("moreMissing", "후보 더 보기", "", "small") : ""}
    ${more ? '<p class="sub">앞 80건까지 표시합니다. 필요한 항목을 반영한 뒤 다시 대조하세요.</p>' : ""}
  </details>`;
}

function renderInspection() {
  const pane = $("#evidenceBox"),
    { entries, offset, flaggedOnly, result } = inspection;
  const subset = entries.filter((r) => !flaggedOnly || r.issues.length);
  const limit = 20;
  pane.hidden = false;
  const rows = subset
    .slice(offset, offset + limit)
    .map((row) => {
      const { key, i, line, ref, issues, matches, changes } = row;
      const refs = ref ? [ref] : matches;
      const old = key === "summary" ? null : doc()[key][i].source;
      const detail =
        old && !ref
          ? `<p class="sub">기존 연결 · 발언 ${old} (문장 불일치)</p>`
          : "";
      const pointers = refs
        .map((n) => {
          const seg = doc().segments[n - 1];
          return `<span class="evidence-ref">${marker(n)} ${esc(seg.speaker || "화자 미지정")} ${stamp(seg.start)}</span>`;
        })
        .join("");
      const proposals = current.archived
        ? ""
        : Object.entries(changes)
            .map(([field, value]) => {
              const previous = doc()[key][i][field];
              const name = fieldNames[field];
              const attr = `data-group-key="${key}" data-i="${i}" data-field="${field}"`;
              return `<div class="proposal"><span>${name} · ${esc(previous || "미정")} → <b>${esc(value)}</b></span>
         ${button("applyEvidence", "반영", "check", "small", attr + ` aria-label="${groupNames[key]} ${i + 1}번 ${name} 반영"`)}</div>`;
            })
            .join("");
      return `<div class="evidence-row" data-result="${key}-${i}">
      <strong>${groupNames[key]} ${i + 1}</strong> <span class="${issues.length ? "late" : "sub"}">${esc(issues.join(" · ") || "문장 일치")}</span>
      <p>${esc(line)}</p>${detail}${pointers}
      ${!ref && row.count > refs.length ? `<p class="sub">같은 문장이 나온 ${row.count}개 발언 중 앞 5개입니다.</p>` : ""}
      ${proposals}</div>`;
    })
    .join("");
  pane.innerHTML = `<div class="tools">
    ${result.flagged ? button("filterEvidence", flaggedOnly ? "전체 보기" : "확인 필요만 보기", "", "small") : ""}
    ${button("closeEvidence", "대조 접기", "", "small")}
   </div><p class="sub">공백을 정리한 뒤 문장 전체를 비교합니다. 직접 요약한 표현도 차이로 표시됩니다. 담당자와 날짜 제안은 반영하기 전에 원문을 확인하세요.</p>
   ${missingSuggestions(result)}
   ${rows || "<p>비교할 요약이나 항목이 없습니다.</p>"}
   <div class="tools">${offset ? button("earlierEvidence", "이전 20건", "", "small") : ""}
    ${offset + limit < subset.length ? button("laterEvidence", "다음 20건", "", "small") : ""}</div>`;
}

async function evidenceAction(action, el, i) {
  if (action === "inspect") {
    await inspectEvidence();
    return;
  }
  if (!inspection) return;
  if (action === "closeEvidence") {
    $("#evidenceBox").hidden = true;
    $("#inspect").setAttribute("aria-expanded", "false");
    $("#inspect").focus();
    return;
  }
  if (action === "moreMissing") {
    inspection.expanded = true;
    inspection.showMissing = (inspection.showMissing || 5) + 5;
    renderInspection();
    $("#suggestions summary")?.focus({ preventScroll: true });
    return;
  }
  if (action === "addMissing") {
    if (current.archived || blocked || !el.isConnected) return;
    const proposal = inspection.result.missing.items[i];
    if (!proposal) return;
    const { entry, group } = proposal;
    if (doc()[group].length >= 500) throw Error("각 목록은 최대 500개입니다.");
    const visible = inspection.showMissing;
    snapshot();
    doc()[group].push(structuredClone(entry));
    doc().reviewed = false;
    changed();
    editor(true);
    const record = current;
    await inspectEvidence();
    if (record !== current || !inspection) return;
    inspection.expanded = true;
    inspection.showMissing = visible;
    renderInspection();
    ($("#suggestions summary") || $("#inspect")).focus({ preventScroll: true });
    toast(`발언 ${entry.source}에서 ${groupNames[group]} 항목을 추가했습니다. 되돌리기로 복구할 수 있습니다.`);
    return;
  }
  if (action === "applyEvidence") {
    if (current.archived || blocked) return;
    const { groupKey: group, field } = el.dataset;
    const item = inspection.result.groups[group][i];
    if (!Object.hasOwn(item.changes, field)) return;
    snapshot();
    doc()[group][i][field] = item.changes[field];
    doc().reviewed = false;
    changed();
    editor(true);
    await inspectEvidence();
    $("#inspect")?.focus({ preventScroll: true });
    toast("선택한 항목만 반영했습니다. 되돌리기로 복구할 수 있습니다.");
    return;
  }
  if (action === "filterEvidence") {
    inspection.flaggedOnly = !inspection.flaggedOnly;
    inspection.offset = 0;
  } else inspection.offset += action === "earlierEvidence" ? -20 : 20;
  renderInspection();
  $("#evidenceBox").focus();
}

function entries(key) {
  const task = key === "tasks",
    label = task ? "할 일" : "결정 사항",
    all = doc()[key];
  return `<section class="paper" data-group="${key}"><div class="grouphead"><h2>${label} <span class="n">${all.length}</span></h2>
 ${current.archived ? "" : button("add", "추가", "plus", "text small", `aria-label="${label} 추가"`)}</div>
 ${
   all
     .map(
       (
         entry,
         i,
       ) => `<div class="entry ${entry.done ? "done" : ""}" data-index="${i}">
 ${task ? `<input type="checkbox" data-key="done" aria-label="${i + 1}번 할 일 완료" ${entry.done ? "checked" : ""}>` : `<span class="index">${i + 1}</span>`}
 <div><textarea aria-label="${i + 1}번 ${label}" data-key="text" maxlength="12000" rows="1" placeholder="${label} 입력">${esc(entry.text)}</textarea>
 ${task ? `<div class="attrs"><label>담당자<input aria-label="${i + 1}번 담당자" maxlength="80" data-key="owner" placeholder="미정" value="${esc(entry.owner)}"></label><label>기한<input aria-label="${i + 1}번 기한" type="date" class="${isLate(entry) ? "late" : ""}" data-key="due" value="${entry.due}"></label></div>` : ""}
 <span class="entry-source">${entryMarker(entry)}</span></div>
 ${current.archived ? "" : button("remove", "", "close", "icon", `aria-label="${i + 1}번 ${label} 삭제"`)}
 </div>`,
     )
     .join("") || `<p class="sub">등록된 ${label}이 없습니다.</p>`
 }
 </section>`;
}
function editor(preserve = false) {
  invalidateInspection();
  const y = scrollY,
    r = doc(),
    read = current.archived;
  heading(
    read ? "보관한 기록" : "회의록",
    button(read ? "archived" : "library", "목록", "back", "text") +
      (read
        ? button("restore", "복원", "restore")
        : button("save", "저장", "done")) +
      button("export", "내보내기", "down", "primary"),
  );
  if (!read)
    saveLabel(blocked ? "저장 안 됨" : dirty ? "변경됨" : "저장됨", blocked);
  main.innerHTML = `<article class="editor">
 <div id="recovery" class="notice" ${blocked ? "" : "hidden"}>다른 창에서 바뀌어 덮어쓰지 않았습니다. ${button("backup", "내 편집본 백업", "down", "small")} ${button("reopen", "다시 열기", "restore", "small")}</div>
 <div class="headline"><div class="intro">
 <span class="badge ${r.reviewed ? "" : "draft"}">${r.reviewed ? "검토 완료" : "검토 전 초안"}</span>
 <h1>${esc(r.title)}</h1>
 <div class="meta"><span>${shortDate(r.date)}</span><span>${esc(r.attendees.join(", ") || "참석자 미입력")}</span>
 ${!read ? button("meta", "정보 수정", "pen", "text small") : ""}</div>
 ${r.notes ? `<p class="detail">${esc(r.notes)}</p>` : ""}</div>
 ${read ? "" : `<div class="tools">${button("review", r.reviewed ? "검토 다시 열기" : "검토 완료", "check", "small")}${button("archive", "보관", "archive", "small")}</div>`}</div>
 ${r.warnings.map((m) => `<p class="notice">${esc(m)}</p>`).join("")}
 <div id="undoBar" class="notice" ${undo ? "" : "hidden"}>이전 편집본이 있습니다. ${button("undo", "되돌리기", "restore", "small")}</div>
 <div class="workspace"><div class="summary">
 <section class="summary-top paper">
 <div class="grouphead"><h2>회의 요약</h2><span class="badge neutral">${r.provider === "ollama" ? "로컬 Ollama" : "원문 발췌"}</span></div>
 <textarea id="summary" aria-label="회의 요약" maxlength="20000" rows="4">${esc(r.summary)}</textarea>
 <div class="evidence-head">
 ${button("inspect", "근거 대조", "ref", "small", 'id="inspect" aria-controls="evidenceBox" aria-expanded="false"')}
 <span id="evidenceCount" class="sub" role="status">요약·결정·할 일을 현재 발언과 비교합니다.</span>
 </div>
 <div id="evidenceBox" aria-label="발언 대조 결과" role="region" tabindex="-1" hidden></div>
 </section>${entries("decisions")}${entries("tasks")}
 <p class="detail">표시된 결정과 기한은 검토가 필요합니다. 발언 번호를 선택하면 해당 원문으로 이동합니다.</p>
 </div>
 <section class="paper source" id="source">
 <div class="grouphead"><h2>발언 원문 <span class="n">${r.segments.length}</span></h2>
 ${read ? "" : button("rename", "화자 이름 변경", "pen", "text small")}</div>
 <div id="listening" hidden>
   <div class="tools">
     <input type="file" id="recordingFile" accept="${recordingTypes.map((v) => "." + v).join(",")}" hidden>
     ${button("connectFile", "녹음 연결", "file", "small")}
     ${button("detachFile", "연결 해제", "", "text small")}
   </div>
   <p class="sub" id="recordingState" role="status"></p>
 </div>
 <input id="find" type="search" aria-label="발언 검색" placeholder="화자, 발언 내용 검색" value="${esc(query)}">
 <div id="segments" class="segment-list"></div><div id="pager" class="pager"></div>
 ${read ? "" : `<div class="tools">${button("regenerate", "원문으로 다시 정리", "replay", "small")}<span class="sub">발언을 눌러 수정</span></div>`}
 </section></div></article>`;
  updateRecording();
  $("#recordingFile").onchange = (e) => {
    const input = e.target, file = input.files[0];
    input.value = "";
    if (!file) return;
    if (!file.size || file.size > 128 * 1024 ** 2 ||
        !recordingTypes.includes(file.name.split(".").pop().toLowerCase())) {
      error("재생할 음성 또는 영상 파일을 확인하세요. 최대 128 MiB입니다.");
      return;
    }
    setRecording(file);
    updateRecording();
  };
  $("#find").oninput = (e) => {
    query = e.target.value;
    slice = 0;
    highlight = null;
    segments();
  };
  segments();
  if (read)
    $$("main textarea,main .entry input").forEach((el) => (el.disabled = true));
  if (preserve) window.scrollTo(0, y);
}
function segments() {
  const term = query.trim().toLowerCase();
  const matches = doc()
    .segments.map((t, i) => ({ ...t, i }))
    .filter(
      (t) => !term || (t.speaker + " " + t.text).toLowerCase().includes(term),
    );
  const list = $("#segments"),
    size = 40;
  list.innerHTML =
    matches
      .slice(slice, slice + size)
      .map(
        (
          t,
        ) => `<button type="button" class="segment ${t.i === highlight ? "focus" : ""}" ${attr("segment", t.i)}>
 <span class="seg-meta"><span>${t.i + 1}</span><b>${esc(t.speaker || "화자 미지정")}</b>${stamp(t.start)}<span class="edit-mark">${icon(current.archived ? "file" : "pen")}</span></span>
 <span class="seg-body">${esc(t.text)}</span></button>`,
      )
      .join("") || "<p class='detail'>일치하는 발언이 없습니다.</p>";
  list.scrollTop = 0;
  $("#pager").innerHTML =
    matches.length <= size
      ? ""
      : button("prev", "이전", "back", "small", slice ? "" : "disabled") +
        `<span class="sub">${slice + 1}–${Math.min(slice + size, matches.length)} / ${matches.length}</span>` +
        button(
          "next",
          "다음",
          "arrow",
          "small",
          slice + size >= matches.length ? "disabled" : "",
        );
}
function focusSource(i) {
  query = "";
  $("#find").value = "";
  slice = Math.floor(i / 40) * 40;
  highlight = i;
  segments();
  const el = $(`.segment[data-i="${i}"]`);
  el.focus({ preventScroll: true });
  el.scrollIntoView({ block: "center" });
}
function snapshot() {
  undo = structuredClone(doc());
}
// Only the current tab may refer to the local recording. No blob URL or
// file handle belongs in a saved document or its backup.
const recordingTypes = [
  "wav", "mp3", "m4a", "flac", "aac", "ogg", "opus", "mp4", "webm", "mov",
];
let recording = null;
function stopPlayback() {
  const player = $("#listenPlayer");
  if (!player) return;
  player.pause();
  player.onloadedmetadata = player.onerror = player.ontimeupdate = null;
  player.removeAttribute("src");
  player.load();
  player.remove();
}
modal.addEventListener("close", () => {
  if (!modal.open) stopPlayback();
});
function setRecording(file) {
  stopPlayback();
  if (recording) URL.revokeObjectURL(recording.url);
  recording = file ? { url: URL.createObjectURL(file), name: file.name } : null;
}
function updateRecording() {
  const panel = $("#listening");
  if (!panel) return;
  panel.hidden = !doc().segments.some((row) => row.start != null);
  $('[data-do="detachFile"]').hidden = !recording;
  $("#recordingState").textContent = recording
    ? recording.name + " · 이 탭에서만 연결됨. 발언을 눌러 해당 구간을 들을 수 있습니다."
    : "원본을 선택하면 발언 시각부터 들을 수 있습니다. 녹음은 회의록에 저장되지 않습니다.";
}
window.addEventListener("pagehide", () => {
  setRecording(null);
  if (current) updateRecording();
});

function attachPlayer(index) {
  const segment = doc().segments[index];
  if (!recording || segment.start == null) return;
  const start = segment.start;
  const next = doc().segments.slice(index + 1).find((s) => s.start > start);
  const end = segment.end > start ? segment.end : next?.start;
  const section = document.createElement("div");
  section.className = "listen";
  section.innerHTML = `<div class="tools"><button type="button" class="small" id="listenClip" disabled>이 구간 듣기</button>
    <span class="sub" id="clipInfo" role="status">녹음을 확인하는 중…</span></div>
    <audio id="listenPlayer" controls preload="metadata" aria-label="원본 녹음"></audio>`;
  $("#modalTitle").after(section);
  const player = $("#listenPlayer"), clip = $("#listenClip"), info = $("#clipInfo");
  let stop = null;
  function unavailable(message) {
    info.textContent = message;
    clip.disabled = true;
    player.hidden = true;
  }
  player.onerror = () => unavailable("브라우저에서 이 형식을 재생할 수 없습니다. 다른 파일을 연결하세요.");
  player.onloadedmetadata = () => {
    if (start >= player.duration) {
      unavailable("발언 시각이 녹음보다 깁니다. 연결한 파일을 확인하세요.");
      return;
    }
    const finish = Math.min(end ?? player.duration, player.duration);
    info.textContent = `${stamp(start)} – ${stamp(finish)} · 원본 파일을 확인하세요.`;
    player.currentTime = start;
    clip.disabled = false;
    clip.onclick = async () => {
      stop = finish;
      player.currentTime = start;
      try {
        await player.play();
      } catch {
        if (player.isConnected && modal.open)
          info.textContent = "아래 재생 버튼을 누르거나 파일을 다시 연결하세요.";
      }
    };
  };
  player.ontimeupdate = () => {
    if (stop !== null && player.currentTime >= stop) {
      player.pause();
      stop = null;
    }
  };
  player.src = recording.url;
}
function editSegment(i) {
  const s = doc().segments[i];
  if (current.archived) {
    showDialog(
      "발언 " + (i + 1),
      `<p>${esc(s.speaker || "화자 미지정")} · ${stamp(s.start)}</p><p>${esc(s.text)}</p>`,
    );
    return;
  }
  showDialog(
    "발언 " + (i + 1) + " 수정",
    `<label for="speaker">화자</label><input id="speaker" name="speaker" value="${esc(s.speaker)}" maxlength="80">
 <label for="speech">발언 내용</label><textarea id="speech" name="speech" rows="4" maxlength="12000" required>${esc(s.text)}</textarea>
 <p class="sub">원문만 바뀝니다. 편집한 뒤 근거 대조에서 요약과 할 일에 미친 영향을 확인하세요.</p>`,
    "수정",
    (data) => {
      const value = data.get("speech").trim();
      if (!value) throw Error("발언 내용이 필요합니다.");
      snapshot();
      s.speaker = data.get("speaker").trim();
      s.text = value;
      doc().reviewed = false;
      changed();
      editor(true);
      focusSource(i);
    },
  );
}
function rename() {
  const names = [...new Set(doc().segments.map((t) => t.speaker))];
  showDialog(
    "같은 화자 이름 바꾸기",
    `<label for="from">기존 이름</label><select id="from" name="from">${names.map((s) => `<option value="${esc(s)}">${esc(s || "화자 미지정")}</option>`).join("")}</select>
 <label for="to">새 이름</label><input id="to" name="to" maxlength="80" required>
 <p class="sub">해당 발언과 같은 이름의 참석자, 담당자를 한 번에 변경합니다. 한 발언만 바꾸려면 발언을 직접 선택하세요.</p>`,
    "이름 바꾸기",
    (data) => {
      const from = data.get("from"),
        to = data.get("to").trim(),
        r = doc();
      if (!to) throw Error("새 화자 이름을 입력하세요.");
      snapshot();
      r.segments.forEach((t) => {
        if (t.speaker === from) t.speaker = to;
      });
      if (from)
        r.tasks.forEach((t) => {
          if (t.owner === from) t.owner = to;
        });
      r.attendees = [
        ...new Set([...r.attendees.map((n) => (n === from ? to : n)), to]),
      ];
      r.reviewed = false;
      changed();
      editor(true);
    },
  );
}
function metadata() {
  const r = doc();
  showDialog(
    "회의 정보 수정",
    titleFields(r) +
      extras(r) +
      `<p class="sub">회의 날짜를 수정해도 기존 할 일의 기한은 유지합니다.</p>`,
    "적용",
    (data) => {
      const next = Object.fromEntries(data);
      if (!next.title.trim()) throw Error("회의 제목을 입력하세요.");
      const names = next.attendees
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      if (names.length > 200 || names.some((s) => s.length > 80))
        throw Error("참석자는 최대 200명, 이름은 80자까지입니다.");
      snapshot();
      Object.assign(r, {
        ...next,
        attendees: [...new Set(names)],
        reviewed: false,
      });
      changed();
      editor(true);
    },
  );
}
function download(content, ext, mime) {
  const title = doc()
    .title.replace(/[\\/:*?"<>|]/g, "-")
    .slice(0, 52);
  const a = document.createElement("a");
  a.download = doc().date + "-" + title + ext;
  a.href = URL.createObjectURL(new Blob([content], { type: mime }));
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}
function exportsDialog() {
  const option = (action, title, hint) =>
    `<button class="option" type="button" data-do="${action}">${title}<span>${hint}</span></button>`;
  showDialog(
    "내보내기",
    option(
      "brief",
      "공유용 Markdown",
      "요약, 참석자, 메모, 결정 사항과 할 일만 저장",
    ) +
      option("full", "전체 Markdown", "전체 발언과 근거 링크 포함") +
      option(
        "backup",
        "JSON 백업",
        "다시 편집 가능한 회의 한 건과 모든 발언 포함",
      ) +
      "<p class='sub'>모두 평문 파일입니다. 전달하기 전에 참석자와 메모 등 개인정보를 확인하세요.</p>",
  );
}
async function exportFile(mode) {
  if (mode === "backup") {
    download(
      JSON.stringify(doc(), null, 2) + "\n",
      ".json",
      "application/json",
    );
  } else {
    const { file } = await api("markdown", {
      doc: doc(),
      full: mode === "full",
    });
    download(file, mode === "full" ? "-전체.md" : ".md", "text/markdown");
  }
  modal.close();
  toast("파일을 내보냈습니다.");
}
function showHelp() {
  showDialog(
    "회의첩 사용 방법",
    `<p><b>처음이라면</b> 새 회의에서 예제 채우기를 선택하세요. ‘화자 이름: 발언’ 형태의 텍스트를 넣거나 자막 파일을 선택할 수 있어요.</p>
 <p><b>음성 인식</b>은 Windows 묶음에 포함되어 있습니다. 소스에서 음성을 이용하려면 프로젝트 폴더에서 <code>python -m pip install ".[audio]"</code>로 준비하고 앱을 다시 여세요. 자동 화자 분리는 지원하지 않습니다.</p>
 <p><b>초안 만들기</b>를 누르면 이 PC의 저장소에 발언과 정리한 내용을 보관합니다. 모델 다운로드를 제외한 기본 모드에는 인터넷이 필요 없습니다.</p>
 <p><b>수정</b>한 내용은 자동으로 저장합니다. 발언을 선택해 원문을 바꾸거나 근거를 확인하세요. 삭제하려면 보관함으로 옮긴 뒤 삭제를 선택하세요.</p>
 <p>이 화면을 연 주소를 공유하지 마세요. 앱을 종료하려면 실행한 터미널에서 Ctrl+C를 누르세요.</p>`,
  );
}
async function move(action, id) {
  const ref = id ? items.find((m) => m.id === id) : current;
  if (!ref) return;
  if (
    action === "delete" &&
    !confirm("보관한 회의를 영구 삭제할까요? 이 작업은 되돌릴 수 없습니다.")
  )
    return;
  if (current && dirty) await save();
  busySet(true);
  try {
    await api(action, { id: ref.id, rev: ref.rev });
  } finally {
    busySet(false);
  }
  current = null;
  dirty = false;
  clearTimeout(editorTimer);
  await go(
    action === "archive"
      ? "library"
      : action === "restore"
        ? "open"
        : "archived",
    ref.id,
  );
  if (action === "restore") await refresh();
  toast(
    action === "archive"
      ? "보관함으로 옮겼습니다."
      : action === "restore"
        ? "회의록을 복원했습니다."
        : "회의록을 삭제했습니다.",
  );
}
async function click(el) {
  const { do: action, id } = el.dataset;
  const i = Number(el.dataset.i);
  if (action === "hideAlert") {
    $("#alert").hidden = true;
    return;
  }
  if (action === "closeDialog") {
    modal.close();
    return;
  }
  if (action === "help") {
    showHelp();
    return;
  }
  if (action === "import") {
    $("#restoreFile").value = "";
    $("#restoreFile").click();
    return;
  }
  if (["new", "tasks", "library", "archived", "open"].includes(action)) {
    await go(action, id);
    return;
  }
  if (action === "refresh") {
    await refresh();
    drawList();
    return;
  }
  if (["restore", "archive", "delete"].includes(action)) {
    await move(action, id);
    return;
  }
  if (action === "sample") {
    if (
      (sourceFile || $("#body").value) &&
      !confirm("입력한 원문을 예제로 바꿀까요?")
    )
      return;
    resetFile();
    $("#title").value = "첫 공개 준비 회의";
    $("#body").value = example;
    dirty = true;
    $("#make").focus();
    return;
  }
  if (action === "pick") {
    $("#pick").value = "";
    $("#pick").click();
    return;
  }
  if (action === "clearFile") {
    if (!$("#body").value || confirm("입력한 내용을 비울까요?")) resetFile();
    return;
  }
  if (!current) return;
  if (action === "export") {
    exportsDialog();
    return;
  }
  if (["brief", "full", "backup"].includes(action)) {
    await exportFile(action);
    return;
  }
  if (action === "prev" || action === "next") {
    slice += action === "next" ? 40 : -40;
    segments();
    return;
  }
  if (
    [
      "inspect",
      "closeEvidence",
      "filterEvidence",
      "applyEvidence",
      "addMissing",
      "moreMissing",
      "earlierEvidence",
      "laterEvidence",
    ].includes(action)
  ) {
    await evidenceAction(action, el, i);
    return;
  }
  if (action === "source") {
    focusSource(i);
    return;
  }
  if (action === "connectFile") {
    $("#recordingFile").click();
    return;
  }
  if (action === "detachFile") {
    setRecording(null);
    updateRecording();
    $('[data-do="connectFile"]').focus();
    return;
  }
  if (action === "segment") {
    editSegment(i);
    attachPlayer(i);
    return;
  }
  if (current.archived) return;
  if (action === "save") {
    await save();
    toast("회의록을 저장했습니다.");
    return;
  }
  if (action === "reopen") {
    await go("open", current.id);
    return;
  }
  if (action === "review") {
    doc().reviewed = !doc().reviewed;
    changed();
    editor(true);
    await save();
    return;
  }
  if (action === "rename") {
    rename();
    return;
  }
  if (action === "meta") {
    metadata();
    return;
  }
  if (action === "undo" && undo) {
    current.doc = undo;
    undo = null;
    changed();
    editor(true);
    return;
  }
  if (action === "regenerate") {
    if (
      !confirm(
        "발언 원문에서 초안을 다시 만들까요? 수정한 요약, 결정, 담당자, 완료 상태와 기한이 새 결과로 교체됩니다.",
      )
    )
      return;
    busySet(true);
    saveLabel("다시 정리 중…");
    try {
      await save();
      const update = await api("regenerate", { doc: doc() });
      snapshot();
      current.doc = update.doc;
      changed();
      editor(true);
    } finally {
      busySet(false);
    }
    return;
  }
  if (action === "add" || action === "remove") {
    const group = el.closest("[data-group]").dataset.group,
      arr = doc()[group];
    snapshot();
    if (action === "remove") {
      arr.splice(+el.closest(".entry").dataset.index, 1);
    } else {
      if (arr.length >= 500) throw Error("각 목록은 최대 500개입니다.");
      arr.push(
        group === "tasks"
          ? { text: "", owner: "", due: "", done: false, source: null }
          : { text: "", source: null },
      );
    }
    doc().reviewed = false;
    changed();
    editor(true);
    if (action === "add") {
      clearTimeout(editorTimer);
      $$(`[data-group="${group}"] textarea`).at(-1).focus();
    }
  }
}
document.addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-do]");
  if (btn && !btn.disabled && !busy) click(btn).catch((e) => error(e.message));
});
main.addEventListener("input", (e) => {
  const el = e.target;
  if (!current || current.archived) return;
  const entry = el.closest(".entry");
  if (el.id === "summary") doc().summary = el.value;
  else if (entry) {
    const arr = doc()[el.closest("[data-group]").dataset.group];
    const item = arr[Number(entry.dataset.index)];
    item[el.dataset.key] = el.type === "checkbox" ? el.checked : el.value;
    entry.classList.toggle("done", !!item.done);
    if (el.dataset.key === "text")
      entry.querySelector(".entry-source").innerHTML = entryMarker(item);
    entry
      .querySelector("[data-key=due]")
      ?.classList.toggle("late", !!isLate(item));
  } else return;
  if (el.dataset.key !== "done" && doc().reviewed) {
    doc().reviewed = false;
    const badge = $(".intro .badge");
    badge.classList.add("draft");
    badge.textContent = "검토 전 초안";
    $('[data-do="review"]').innerHTML = icon("check") + "검토 완료";
  }
  changed();
});
main.addEventListener("change", (e) => {
  if (e.target.matches("[data-task]")) changeTask(e.target);
});
$("#restoreFile").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  try {
    if (file.size > 12 * 1024 ** 2)
      throw Error("12 MiB 이내의 백업 파일을 선택하세요.");
    const backup = JSON.parse(await file.text());
    if (backup?.schema !== "meeting-book/1")
      throw Error("회의첩에서 저장한 JSON 백업을 선택하세요.");
    if (busy || !confirm("백업을 새 회의로 불러올까요? 기존 회의는 유지됩니다."))
      return;
    if (page === "new" && dirty && !confirm("저장하지 않은 입력을 닫을까요?"))
      return;
    // 복원 중 새 편집이 생기면 새 문서로 넘어갈 때 유실될 수 있다.
    busySet(true);
    try {
      if (current && dirty) await save();
      const result = await api("import", { doc: backup });
      openRecord(result);
      await refresh();
      toast("새 회의로 복원했습니다.");
    } finally {
      busySet(false);
    }
  } catch (e) {
    error(
      e instanceof SyntaxError ? "JSON 백업 파일을 확인하세요." : e.message,
    );
  }
};
window.addEventListener("beforeunload", (e) => {
  if (dirty || busy) {
    e.preventDefault();
    e.returnValue = "";
  }
});
window.addEventListener("keydown", (e) => {
  if (
    (e.ctrlKey || e.metaKey) &&
    e.key.toLowerCase() === "s" &&
    current &&
    !current.archived &&
    !modal.open
  ) {
    e.preventDefault();
    save()
      .then(() => toast("저장했습니다."))
      .catch((e) => error(e.message));
  }
});
async function init() {
  busySet(true);
  try {
    await refresh();
    busySet(false);
    await go(items.some((m) => !m.archived) ? "library" : "new");
  } catch (e) {
    busySet(false);
    main.innerHTML = blank("앱 연결을 확인하세요", esc(e.message));
    $("#rail").inert = true;
  }
}
init();
