import { api } from "./api.js";
import { $, $$, esc, icon, dateNow, shortDate, stamp, attr, button, blank } from "./ui.js";
import { listMarkup, isLate, taskForm, taskUpdate, retainEntries, collectionPreview } from "./library.js";
import { Draft } from "./draft.js";
import { marker, groupNames, createInspection, inspectionMarkup, matchesSource } from "./evidence.js";
import { recordingTypes, setRecording, updateRecording, attachPlayer, stopPlayback } from "./recording.js";

const main = $("#main"),
  modal = $("#modal"),
  state = $("#saveState");
$$("i[data-icon]").forEach((el) => (el.outerHTML = icon(el.dataset.icon)));
const example = `[00:00] 지윤: 이번 회의에서는 공개 일정과 고객 안내를 정리해요.
[00:18] 한결: 지난 테스트에서 가입을 마치지 못한 분이 세 명 있었어요.
[00:35] 지윤: 초대장에 가입 예시를 넣기로 했습니다.
[01:04] 한결: 제가 내일까지 안내 문구를 수정할게요.
[01:29] 소라: 금요일까지 모바일 화면을 다시 확인하겠습니다.
[02:08] 지윤: 첫 공개 인원은 스무 명으로 확정했습니다.
[02:34] 소라: 유료 전환 시점은 아직 미정입니다.
[03:10] 지윤: 다음 주 월요일까지 참여자 명단을 공유할게요.`;
let options = {},
  items = [],
  page = "",
  current = null,
  sourceFile = null,
  busy = false,
  newDirty = false,
  draft = null,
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
    if (e.target.id !== "pick") newDirty = true;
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
  newDirty = true;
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
    newDirty = false;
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
let visibleTasks = [];
function library() {
  const archive = page === "archived",
    task = page === "tasks";
  const title = task ? "모든 할 일" : archive ? "보관함" : "회의록";
  heading(title, button("refresh", "새로 고침", "replay", "text"));
  main.innerHTML = `<div class="sheet"><div class="headline"><div><h1>${title}</h1><p>${task ? "기한 순으로 정리했어요. 확인·수정에서 연결된 발언과 할 일 전체를 볼 수 있습니다." : archive ? "보관한 회의를 복원하거나 영구 삭제할 수 있습니다." : "제목, 참석자와 할 일로 회의록을 찾으세요."}</p></div></div>
 <div class="filters"><input type="search" aria-label="검색" id="search" placeholder="${task ? "할 일이나 담당자 검색" : "회의 제목, 참석자, 할 일 검색"}">
 <select id="filter" aria-label="상태 선택">${task ? '<option value="open">미완료</option><option value="late">기한 지남</option><option value="today">오늘 기한</option><option value="incomplete">정보 미정</option><option value="unassigned">담당 미정</option><option value="undated">기한 미정</option><option value="done">완료</option><option value="">전체</option>' : '<option value="">전체 상태</option><option value="draft">검토 전</option><option value="reviewed">검토 완료</option>'}</select></div>
 <div class="resultbar"><p id="results" aria-live="polite"></p>${task ? button("exportTasks", "조회 결과 CSV", "down", "small") : items.length ? button("exportLibrary", "전체 백업", "down", "small") : ""}</div><div id="list" class="list"></div></div>`;
  $("#filter").onchange = drawList;
  $("#search").oninput = drawList;
  drawList();
}
function drawList() {
  const result = listMarkup(items, page, $("#search").value, $("#filter").value);
  $("#results").textContent = result.count;
  $("#list").innerHTML = result.html;
  visibleTasks = result.selection;
  if (page === "tasks") $('[data-do="exportTasks"]').disabled = !visibleTasks.length;
}
async function readTask(id, index) {
  const ref = items.find((r) => r.id === id);
  const latest = await api("read", { id });
  if (!ref || latest.rev !== ref.rev || latest.archived || !latest.doc.tasks[index])
    throw Error("다른 창의 수정 사항이 있습니다. 새로 고침 후 다시 선택하세요.");
  return latest;
}

async function saveTask(record, index, changes) {
  const doc = taskUpdate(record.doc, index, changes);
  const { rev } = await api("save", { ...record, doc });
  updateOverview({ ...record, rev, doc });
  if (page === "tasks") drawList();
}

async function changeTask(input) {
  const index = Number(input.dataset.task);
  busySet(true);
  try {
    const latest = await readTask(input.dataset.id, index);
    await saveTask(latest, index, { done: input.checked });
    toast(input.checked ? "할 일을 완료했습니다." : "미완료로 되돌렸습니다.");
  } catch (e) {
    input.checked = !input.checked;
    error(e.message);
  } finally {
    busySet(false);
  }
}

async function editTask(id, index) {
  let latest;
  busySet(true);
  try {
    latest = await readTask(id, index);
  } finally {
    busySet(false);
  }
  showDialog("할 일 확인", taskForm(latest.doc, index), "저장", async (form) => {
    const compact = (name) => form.get(name).trim().replace(/\s+/g, " ");
    const changes = {
      text: compact("text"),
      owner: compact("owner"),
      due: form.get("due"),
      done: form.has("done"),
    };
    if (!changes.text) throw Error("할 일 내용을 입력하세요.");
    busySet(true);
    try {
      await saveTask(latest, index, changes);
      toast("할 일을 저장했습니다.");
    } catch (e) {
      if (e.code === 409 || e.code === 404)
        throw Error("다른 창에서 바뀐 회의입니다. 수정 내용을 복사하고 닫은 뒤 목록을 새로 고치세요.");
      throw e;
    } finally {
      busySet(false);
    }
  });
  const due = $("#dialogForm input[name=due]");
  due.oninput = () => syncEmptyDate(due);
  due.oninvalid = () =>
    error("기한을 모두 입력하거나 기한 지우기를 누르세요.");
}

// 일부 WebKit에서 날짜를 지운 직후 빈 칸에 이전 편집기의 유효성 상태가 남는다.
function syncEmptyDate(due) {
  if (!due.value && due.matches(":invalid") && due.validity.valid) due.value = "";
}

function exportTasks() {
  const rows = visibleTasks;
  if (rows.length > 2000) throw Error("검색과 상태로 내보낼 할 일을 2,000개 이하로 좁혀 주세요.");
  showDialog("할 일 CSV 저장",
    `<p>현재 목록의 할 일 ${rows.length}개를 기한 순으로 저장합니다. 할 일 전체 문장, 담당자, 기한, 완료 여부, 회의 제목과 날짜, 검토 상태가 들어갑니다.</p>
    <p class="sub">평문 파일입니다. 원문 발언과 메모는 제외됩니다. 전달 전 개인정보를 확인하세요.</p>`,
    "CSV 저장", async () => {
      const result = await api("task_csv", { rows });
      download(result.file, ".csv", "text/csv;charset=utf-8", "후속 작업", dateNow());
    });
}
function openRecord(record, recordingFile = null) {
  draft?.close();
  setRecording(recordingFile);
  current = record;
  page = "editor";
  newDirty = false;
  draft = new Draft(record, {
    write: (payload) => api("save", payload),
    label: saveLabel,
    onSaved: updateOverview,
    onConflict: () => { $("#recovery").hidden = false; },
    onError: (e) => error(e.message),
  });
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
function updateOverview(record) {
  const found = items.find((m) => m.id === record.id);
  if (!found) return;
  const { title, date, attendees, tasks, reviewed } = record.doc;
  Object.assign(found, {
    title, date, attendees, tasks: tasks.map((task) => ({ ...task, text: Array.from(task.text).slice(0, 250).join("") })), reviewed, rev: record.rev,
  });
  sidebar();
}

function changed() {
  if (!current || current.archived) return;
  invalidateInspection();
  draft.changed();
}

async function save() {
  await draft?.flush();
}

async function leave() {
  if (busy) return false;
  if (
    page === "new" &&
    newDirty &&
    !confirm("입력 중인 새 회의를 닫을까요? 아직 저장하지 않았습니다.")
  )
    return false;
  if (page === "editor" && draft?.dirty) {
    if (draft.blocked) {
      if (!confirm("이 탭의 미저장 편집을 버리고 닫을까요?")) return false;
    } else {
      await save();
      if (draft.dirty) return false;
    }
  }
  draft?.cancelTimer();
  return true;
}
async function go(where, id) {
  if (page === "new" && where === "new" && !newDirty) return;
  if (!(await leave())) return;
  busySet(true);
  try {
    if (where === "open") {
      openRecord(await api("read", { id }));
      return;
    }
    await refresh();
    newDirty = false;
    sourceFile = null;
    setRecording(null);
    draft?.close();
    draft = null;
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
  return matchesSource(source, entry.text)
    ? marker(entry.source)
    : '<span class="late">근거 재확인</span>';
}
let inspection = null;
let requestNumber = 0;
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
  const at = draft.version,
    selected = current,
    id = ++requestNumber;
  const check = $("#inspect"),
    label = $("#evidenceCount");
  check.disabled = true;
  label.textContent = "현재 발언과 대조하는 중…";
  try {
    const result = await api("evidence", { doc: doc() });
    if (
      current !== selected ||
      at !== draft.version ||
      id !== requestNumber ||
      !check.isConnected
    )
      return;
    inspection = createInspection(result, doc());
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

function renderInspection() {
  const pane = $("#evidenceBox");
  pane.hidden = false;
  pane.innerHTML = inspectionMarkup(inspection, current);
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
    if (current.archived || draft.blocked || !el.isConnected) return;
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
    if (current.archived || draft.blocked) return;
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
    saveLabel(draft.blocked ? "저장 안 됨" : draft.dirty ? "변경됨" : "저장됨", draft.blocked);
  main.innerHTML = `<article class="editor">
 <div id="recovery" class="notice" ${draft.blocked ? "" : "hidden"}>다른 창에서 바뀌어 덮어쓰지 않았습니다. ${button("backup", "내 편집본 백업", "down", "small")} ${button("reopen", "다시 열기", "restore", "small")}</div>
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
  updateRecording(doc().segments);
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
    updateRecording(doc().segments);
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
modal.addEventListener("cancel", (e) => { if (busy) e.preventDefault(); });
modal.addEventListener("close", () => {
  if (!modal.open) stopPlayback();
});
window.addEventListener("pagehide", () => {
  setRecording(null);
  if (current) updateRecording(doc().segments);
});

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
function download(content, ext, mime, name = doc().title, day = doc().date) {
  const title = name.replace(/[\\/:*?"<>|]/g, "-")
    .slice(0, 52);
  const a = document.createElement("a");
  a.download = day + "-" + title + ext;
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
  if (draft?.dirty) await save();
  busySet(true);
  try {
    await api(action, { id: ref.id, rev: ref.rev });
  } finally {
    busySet(false);
  }
  draft?.close();
  draft = null;
  current = null;
  newDirty = false;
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
  if (action === "clearDue") {
    const due = el.form.elements.namedItem("due");
    $("#dialogError").textContent = "";
    due.value = "";
    syncEmptyDate(due);
    due.focus();
    return;
  }
  if (action === "editTask") return editTask(id, i);
  if (action === "exportLibrary") {
    showDialog("저장된 회의 전체 백업",
      `<p>검색 조건과 관계없이 보관함까지 한 파일에 저장합니다. 원문과 메모, 참석자, 할 일이 포함된 평문입니다. 연결한 녹음은 제외됩니다.</p>
       <p class="sub">회의 1,000건, 64 MiB까지 지원합니다. 내려받은 JSONL 파일은 백업 불러오기에서 확인하세요.</p>`,
      "전체 백업 저장", () => duringTransfer(async () => {
        const file = await api("export_library");
        download(file, ".jsonl", "application/x-ndjson", "회의첩 전체", dateNow());
      }));
    return;
  }
  if (action === "exportTasks") return exportTasks();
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
    newDirty = true;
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
    updateRecording(doc().segments);
    $('[data-do="connectFile"]').focus();
    return;
  }
  if (action === "segment") {
    editSegment(i);
    attachPlayer(doc().segments, i);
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
    const keep = (key, name) => doc()[key].length ?
      `<label class="task-done"><input type="checkbox" name="${key}" checked> 현재 ${name} ${doc()[key].length}개 유지</label>` : "";
    showDialog("원문으로 다시 정리",
      `<p>발언으로 요약을 새로 만듭니다. 선택한 목록은 직접 고친 내용과 완료 상태까지 그대로 둡니다.</p>
      ${keep("decisions", "결정") }${keep("tasks", "할 일")}
      <p class="sub">체크를 해제하거나 비어 있는 목록은 새 결과로 교체합니다. 유지한 목록에는 근거 대조에서 누락 후보를 추가할 수 있어요.</p>`,
      "다시 정리", async (form) => {
        busySet(true);
        try {
          await save();
          saveLabel("다시 정리 중…");
          const update = await api("regenerate", { doc: doc() });
          snapshot();
          current.doc = retainEntries(doc(), update.doc, form);
          changed();
          editor(true);
        } catch (e) {
          if (!draft.dirty) saveLabel("저장됨");
          throw e;
        } finally {
          busySet(false);
        }
      });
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
      draft.cancelTimer();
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
async function duringTransfer(task) {
  busySet(true);
  try {
    return await task();
  } finally {
    busySet(false);
  }
}

async function reviewCollection(file) {
  if (file.size > 64 * 1024 ** 2)
    throw Error("64 MiB 이내의 전체 백업 파일을 선택하세요.");
  const { rows, review } = await duringTransfer(() => api("collection", {}, file));
  const { count, html } = collectionPreview(rows);
  showDialog("전체 백업 확인", html, count ? count + "건 추가" : "", () =>
    duringTransfer(async () => {
      await api("collection", { review }, file);
      try {
        await refresh();
        if (["library", "archived", "tasks"].includes(page)) drawList();
        toast("회의 " + count + "건을 추가했습니다.");
      } catch {
        modal.close();
        error("복원했습니다. 회의 목록은 새로 고침 후 확인하세요.");
      }
    }));
  modal.addEventListener("close", () => {
    if (!modal.open) $("#modalBody").replaceChildren();
  }, { once: true });
}

$("#restoreFile").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file || busy) return;
  e.target.value = "";
  try {
    if (/\.jsonl$/i.test(file.name)) {
      await reviewCollection(file);
      return;
    }
    if (file.size > 12 * 1024 ** 2)
      throw Error("12 MiB 이내의 백업 파일을 선택하세요.");
    const backup = JSON.parse(await file.text());
    if (backup?.schema !== "meeting-book/1")
      throw Error("회의첩에서 저장한 JSON 백업을 선택하세요.");
    if (busy || !confirm("백업을 새 회의로 불러올까요? 기존 회의는 유지됩니다."))
      return;
    if (page === "new" && newDirty && !confirm("저장하지 않은 입력을 닫을까요?"))
      return;
    // 복원 중 새 편집이 생기면 새 문서로 넘어갈 때 유실될 수 있다.
    busySet(true);
    try {
      if (draft?.dirty) await save();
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
  if (newDirty || draft?.dirty || busy) {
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
