import { $, stamp } from "./ui.js";

// Only the current tab may refer to the local recording. No blob URL or
// file handle belongs in a saved document or its backup.
export const recordingTypes = [
  "wav",
  "mp3",
  "m4a",
  "flac",
  "aac",
  "ogg",
  "opus",
  "mp4",
  "webm",
  "mov",
];
let recording = null;
export function stopPlayback() {
  const player = $("#listenPlayer");
  if (!player) return;
  player.pause();
  player.onloadedmetadata = player.onerror = player.ontimeupdate = null;
  player.removeAttribute("src");
  player.load();
  player.remove();
}
export function setRecording(file) {
  stopPlayback();
  if (recording) URL.revokeObjectURL(recording.url);
  recording = file ? { url: URL.createObjectURL(file), name: file.name } : null;
}
export function updateRecording(segments) {
  const panel = $("#listening");
  if (!panel) return;
  panel.hidden = !segments.some((row) => row.start != null);
  $('[data-do="detachFile"]').hidden = !recording;
  $("#recordingState").textContent = recording
    ? recording.name +
      " · 이 탭에서만 연결됨. 발언을 눌러 해당 구간을 들을 수 있습니다."
    : "원본을 선택하면 발언 시각부터 들을 수 있습니다. 녹음은 회의록에 저장되지 않습니다.";
}
// 다음으로 시간이 증가하는 발언까지만 듣는다. 긴 녹음의 뒷부분을 복제하지 않는다.
export function segmentEnd(segments, index) {
  const { start, end } = segments[index];
  if (end > start) return end;
  for (let i = index + 1; i < segments.length; i++) {
    if (segments[i].start > start) return segments[i].start;
  }
}

export function attachPlayer(segments, index) {
  const segment = segments[index];
  if (!recording || segment.start == null) return;
  const start = segment.start;
  const end = segmentEnd(segments, index);
  const section = document.createElement("div");
  section.className = "listen";
  section.innerHTML = `<div class="tools"><button type="button" class="small" id="listenClip" disabled>이 구간 듣기</button>
    <span class="sub" id="clipInfo" role="status">녹음을 확인하는 중…</span></div>
    <audio id="listenPlayer" controls preload="metadata" aria-label="원본 녹음"></audio>`;
  $("#modalTitle").after(section);
  const player = $("#listenPlayer"),
    clip = $("#listenClip"),
    info = $("#clipInfo");
  let stop = null;
  function unavailable(message) {
    info.textContent = message;
    clip.disabled = true;
    player.hidden = true;
  }
  player.onerror = () =>
    unavailable(
      "브라우저에서 이 형식을 재생할 수 없습니다. 다른 파일을 연결하세요.",
    );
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
        if (player.isConnected && $("#modal").open)
          info.textContent =
            "아래 재생 버튼을 누르거나 파일을 다시 연결하세요.";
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
