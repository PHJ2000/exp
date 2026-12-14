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


def find_missing(record, limit=80):
    """기존 목록을 그대로 둔 채 원문에서 검토할 문장을 찾는다.

    이름이 같은 화자에게서 완전히 같은 문장이 반복되면 하나만 제안한다.
    직접 고쳐 쓴 항목이 이미 발언에 연결돼 있으면 재등록을 주의시킨다.
    """
    seen = set()
    unattached = set()
    linked = set()
    segments = record["segments"]
    for group in ("decisions", "tasks"):
        for entry in record[group]:
            source = entry.get("source")
            phrase = " ".join(entry["text"].split()).casefold()
            if source:
                linked.add((group, source))
                seen.add((group, segments[source - 1]["speaker"], phrase))
            else:
                unattached.add((group, phrase))
    choices = []
    for number, segment in enumerate(segments, 1):
        speaker = segment["speaker"]
        for text in sentences(segment["text"]):
            folded = text.casefold()
            for group in ("decisions", "tasks"):
                key = (group, speaker, folded)
                if key in seen or (group, folded) in unattached or not supported(text, group):
                    continue
                if len(choices) == limit:
                    return {"items": choices, "more": True}
                seen.add(key)
                entry = {"text": text, "source": number}
                if group == "tasks":
                    entry.update(
                        owner=owner(text, speaker) or "",
                        due=due_date(text, record["date"]) or "",
                        done=False,
                    )
                choices.append({
                    "group": group, "entry": entry,
                    "alreadyLinked": (group, number) in linked,
                })
    return {"items": choices, "more": False}
