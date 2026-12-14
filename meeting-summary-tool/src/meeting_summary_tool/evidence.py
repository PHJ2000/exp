"""현재 발언과 편집한 회의록을 대조한다. 이전 검사 결과는 저장하거나 신뢰하지 않는다."""
from __future__ import annotations

from .summarize.local import due_date, owner, sentences, supported


def inspect_record(record):
    """검증된 회의첩 한 건에서 발언 단위로 근거와 수정 제안을 계산한다."""
    groups = {
        "summary": [{"text": t} for t in record["summary"].splitlines() if t.strip()],
        "decisions": record["decisions"],
        "tasks": record["tasks"],
    }
    wanted = {" ".join(item["text"].split()) for items in groups.values() for item in items}
    by_text = {phrase: [] for phrase in wanted}
    for ref, row in enumerate(record["segments"], 1):
        for phrase in sentences(row["text"]):
            if phrase in by_text:
                ids = by_text[phrase]
                if not ids or ids[-1] != ref:
                    ids.append(ref)

    checked = 0
    flagged = 0
    result = {}
    for group, entries in groups.items():
        rows = result[group] = []
        for item in entries:
            checked += 1
            phrase = " ".join(item["text"].split())
            matches = by_text[phrase]
            original = item.get("source")
            ref = original if original in matches else None
            issues = []
            changes = {}
            if not matches:
                issues.append("원문과 다른 문장")
            elif ref is None:
                if len(matches) > 1:
                    issues.append("같은 문장이 여러 발언에 있음")
                elif group == "summary":
                    ref = matches[0]
                else:
                    issues.append("근거 번호 확인" if original else "근거 미연결")
                    changes["source"] = matches[0]
            candidate = ref or changes.get("source")
            if candidate and group != "summary":
                if not supported(phrase, group):
                    issues.append("결정·약속 표현 확인")
                    changes.clear()
                elif group == "tasks":
                    row = record["segments"][candidate - 1]
                    for key, label, value in (
                        ("owner", "담당자", owner(phrase, row["speaker"])),
                        ("due", "기한", due_date(phrase, record["date"])),
                    ):
                        if value and item[key] != value:
                            issues.append(label + " 차이")
                            changes[key] = value
                        elif not value and item[key]:
                            issues.append(label + " 직접 확인")
            if issues:
                flagged += 1
            rows.append({
                "ref": ref, "matches": matches[:5], "count": len(matches),
                "issues": issues, "changes": changes,
            })
    return {"groups": result, "checked": checked, "flagged": flagged}
