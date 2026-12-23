const token =
  location.hash.slice(1) || sessionStorage.getItem("meeting-key") || "";
if (location.hash) {
  sessionStorage.setItem("meeting-key", token);
  history.replaceState(null, "", "/");
}

export async function api(action, fields = {}, file = null) {
  const headers = {
    "X-Book-Key": token,
    "Content-Type": file ? "application/octet-stream" : "application/json",
  };
  const collection = action === "collection";
  if (collection) {
    if (fields.review) headers["X-Book-Review"] = fields.review;
  } else if (file) {
    const { language, ...meta } = fields;
    headers["X-Metadata"] = encodeURIComponent(JSON.stringify(meta));
    headers["X-Language"] = language;
    headers["X-Media-Suffix"] = "." + file.name.split(".").pop().toLowerCase();
  }
  let res;
  try {
    res = await fetch(collection ? "/collection" : file ? "/audio" : "/api", {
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
  if (res.ok && action === "export_library") return res.blob();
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
