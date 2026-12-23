import { api } from "./api.js";
import { $, dateNow } from "./ui.js";
import { collectionPreview } from "./library.js";

// 잘못된 바이트를 대체 문자로 바꾸면 원문과 백업이 조용히 달라진다.
export async function readText(file) {
  const bytes = await file.arrayBuffer();
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    throw Error("UTF-8로 저장된 원문이나 백업 파일을 선택하세요.");
  }
}

export async function readBackup(file) {
  if (file.size > 12 * 1024 ** 2)
    throw Error("12 MiB 이내의 백업 파일을 선택하세요.");
  const text = await readText(file);
  let backup;
  try {
    backup = JSON.parse(text);
  } catch {
    throw Error("JSON 백업 파일을 확인하세요.");
  }
  if (backup?.schema !== "meeting-book/1")
    throw Error("회의첩에서 저장한 JSON 백업을 선택하세요.");
  return backup;
}

export async function reviewCollection(file, showDialog, afterRestore) {
  if (file.size > 64 * 1024 ** 2)
    throw Error("64 MiB 이내의 전체 백업 파일을 선택하세요.");
  const { rows, review } = await api("collection", {}, file);
  const { count, html } = collectionPreview(rows);
  showDialog(
    "전체 백업 확인",
    html,
    count ? count + "건 추가" : "",
    async () => {
      await api("collection", { review }, file);
      await afterRestore("회의 " + count + "건을 추가했습니다.");
    },
  );
}

export function exportLibrary(showDialog) {
  showDialog(
    "저장된 회의 전체 백업",
    `<p>검색 조건과 관계없이 보관함까지 한 파일에 저장합니다. 원문과 메모, 참석자, 할 일이 포함된 평문입니다. 연결한 녹음은 제외됩니다.</p>
       <p class="sub">회의 1,000건, 64 MiB까지 지원합니다. 내려받은 JSONL 파일은 백업 불러오기에서 확인하세요.</p>`,
    "전체 백업 저장",
    async () => {
      const file = await api("export_library");
      download(
        file,
        ".jsonl",
        "application/x-ndjson",
        "회의첩 전체",
        dateNow(),
      );
    },
  );
}

function checkTaskCount(rows) {
  if (rows.length > 2000)
    throw Error("검색과 상태로 내보낼 할 일을 2,000개 이하로 좁혀 주세요.");
}

export async function exportAgenda(rows, showDialog) {
  checkTaskCount(rows);
  const today = dateNow();
  const load = () => api("task_agenda", { rows, today });
  const preview = await load();
  showDialog(
    "다음 회의 안건",
    `<p>조회한 미완료 작업 ${rows.length}개를 기한별로 모았어요. 완료한 작업과 원문 발언, 메모는 빠집니다.</p>
     <label for="agendaText">저장할 내용</label>
     <textarea readonly rows="10" id="agendaText"></textarea>
     <p class="sub">평문 파일에 담당자와 회의 제목이 들어갑니다. 공유 전에 내용을 확인하세요.</p>`,
    "안건 저장 (.md)",
    async () => {
      // 미리보기와 저장 사이에 다른 탭에서 바뀐 회의는 다시 조회한다.
      const latest = await load();
      if (latest.file !== preview.file)
        throw Error("안건이 달라졌습니다. 새로 고침 후 다시 확인하세요.");
      download(latest.file, ".md", "text/markdown;charset=utf-8", "다음 회의 안건", today);
    },
  );
  $("#agendaText").value = preview.file;
}

export function exportTasks(rows, showDialog) {
  checkTaskCount(rows);
  showDialog(
    "할 일 CSV 저장",
    `<p>현재 목록의 할 일 ${rows.length}개를 기한 순으로 저장합니다. 할 일 전체 문장, 담당자, 기한, 완료 여부, 회의 제목과 날짜, 검토 상태가 들어갑니다.</p>
    <p class="sub">평문 파일입니다. 원문 발언과 메모는 제외됩니다. 전달 전 개인정보를 확인하세요.</p>`,
    "CSV 저장",
    async () => {
      const result = await api("task_csv", { rows });
      download(
        result.file,
        ".csv",
        "text/csv;charset=utf-8",
        "후속 작업",
        dateNow(),
      );
    },
  );
}

function download(content, ext, mime, name, day) {
  const title = name.replace(/[\\/:*?"<>|]/g, "-").slice(0, 52);
  const a = document.createElement("a");
  a.download = day + "-" + title + ext;
  a.href = URL.createObjectURL(new Blob([content], { type: mime }));
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}
export function exportsDialog(showDialog) {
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
export async function exportFile(mode, doc) {
  const { title, date } = doc;
  if (mode === "backup") {
    download(
      JSON.stringify(doc, null, 2) + "\n",
      ".json",
      "application/json",
      title,
      date,
    );
  } else {
    const { file } = await api("markdown", {
      doc,
      full: mode === "full",
    });
    download(
      file,
      mode === "full" ? "-전체.md" : ".md",
      "text/markdown",
      title,
      date,
    );
  }
}
