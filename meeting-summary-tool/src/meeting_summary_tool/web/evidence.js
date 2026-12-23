import { attr, button, esc, icon, stamp } from "./ui.js";

export const marker = (ref) =>
  ref
    ? `<button type="button" class="ref" ${attr("source", ref - 1)}>${icon("ref")} 발언 ${ref}</button>`
    : "";

export const groupNames = {
  summary: "요약",
  decisions: "결정",
  tasks: "할 일",
};
const fieldNames = { owner: "담당자", due: "기한", source: "근거 발언" };

export function createInspection(result, record) {
  const summary = record.summary
    .split(/\r\n|[\r\n\u2028\u2029]/)
    .filter((t) => t.trim());
  const entries = [];
  for (const [key, group] of Object.entries(result.groups)) {
    group.forEach((item, i) => {
      const line = key === "summary" ? summary[i] : record[key][i].text;
      entries.push({ ...item, key, i, line });
    });
  }
  return {
    entries,
    result,
    offset: 0,
    flaggedOnly: result.flagged > 0,
  };
}

function missingSuggestions(inspection, current) {
  const { result } = inspection;
  const { items, more } = result.missing;
  if (!items.length) return "";
  const visible = inspection.showMissing || 5;
  const rows = items
    .slice(0, visible)
    .map(({ group, entry, alreadyLinked }, i) => {
      const segment = current.doc.segments[entry.source - 1];
      const label = groupNames[group];
      const meta =
        group === "tasks"
          ? `<p class="sub">담당자 ${esc(entry.owner || "미정")} · 기한 ${esc(entry.due || "미정")}</p>`
          : "";
      return `<div class="evidence-row">
       <strong>${label} 후보</strong>${marker(entry.source)} ${esc(segment.speaker || "화자 미지정")} ${stamp(segment.start)}
       <p>${esc(entry.text)}</p>${meta}
       ${alreadyLinked ? '<p class="late">이 발언에 연결된 항목이 있습니다. 중복인지 확인하세요.</p>' : ""}
       ${current.archived ? "" : button("addMissing", label + " 추가", "plus", "small", `data-i="${i}" aria-label="발언 ${entry.source}의 ${label} 추가"`)}
    </div>`;
    })
    .join("");
  return `<details id="suggestions"${inspection.expanded ? " open" : ""}>
    <summary>누락 후보 ${items.length}건${more ? " 이상" : ""} 확인</summary>
    <p class="sub">원문에 있는 결정·약속 표현입니다. 문장을 고쳐 썼거나 일부러 뺀 항목도 포함될 수 있습니다. 선택한 항목만 추가합니다.</p>
    ${rows}
    ${items.length > visible ? button("moreMissing", "후보 더 보기", "", "small") : ""}
    ${more ? '<p class="sub">앞 80건까지 표시합니다. 필요한 항목을 반영한 뒤 다시 대조하세요.</p>' : ""}
  </details>`;
}

export function inspectionMarkup(inspection, current) {
  const { entries, offset, flaggedOnly, result } = inspection;
  const subset = entries.filter((r) => !flaggedOnly || r.issues.length);
  const limit = 20;
  const rows = subset
    .slice(offset, offset + limit)
    .map((row) => {
      const { key, i, line, ref, issues, matches, changes } = row;
      const refs = ref ? [ref] : matches;
      const old = key === "summary" ? null : current.doc[key][i].source;
      const detail =
        old && !ref
          ? `<p class="sub">기존 연결 · 발언 ${old} (문장 불일치)</p>`
          : "";
      const pointers = refs
        .map((n) => {
          const seg = current.doc.segments[n - 1];
          return `<span class="evidence-ref">${marker(n)} ${esc(seg.speaker || "화자 미지정")} ${stamp(seg.start)}</span>`;
        })
        .join("");
      const proposals = current.archived
        ? ""
        : Object.entries(changes)
            .map(([field, value]) => {
              const previous = current.doc[key][i][field];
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
  return `<div class="tools">
    ${result.flagged ? button("filterEvidence", flaggedOnly ? "전체 보기" : "확인 필요만 보기", "", "small") : ""}
    ${button("closeEvidence", "대조 접기", "", "small")}
   </div><p class="sub">공백을 정리한 뒤 문장 전체를 비교합니다. 직접 요약한 표현도 차이로 표시됩니다. 담당자와 날짜 제안은 반영하기 전에 원문을 확인하세요.</p>
   ${missingSuggestions(inspection, current)}
   ${rows || "<p>비교할 요약이나 항목이 없습니다.</p>"}
   <div class="tools">${offset ? button("earlierEvidence", "이전 20건", "", "small") : ""}
    ${offset + limit < subset.length ? button("laterEvidence", "다음 20건", "", "small") : ""}</div>`;
}

export function matchesSource(source, text) {
  const clean = (text) => text.trim().replace(/\s+/g, " ");
  return source
    .split(/(?<=[.?!。？！])\s+|\n+/)
    .some((part) => clean(part) === clean(text));
}
