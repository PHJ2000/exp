"""같은 구간의 검수 원문과 회의첩 JSON에서 글자나 단어 오류율을 계산한다."""

import argparse
import json
import re
import unicodedata
from pathlib import Path


def units(text, mode):
    normalized = unicodedata.normalize("NFC", text).casefold().replace("’", "'")
    words = re.findall(r"[^\W_]+(?:'[^\W_]+)?", normalized)
    if mode == "words":
        return words
    return [c for word in words for c in word if c.isalnum()]


def distance(reference, hypothesis):
    """한 행씩 비교해 편집 거리를 계산한다."""
    if len(reference) < len(hypothesis):
        reference, hypothesis = hypothesis, reference
    previous = list(range(len(hypothesis) + 1))
    for a in reference:
        row = [previous[0] + 1]
        for j, b in enumerate(hypothesis):
            row.append(min(previous[j] + (a != b), previous[j + 1] + 1, row[-1] + 1))
        previous = row
    return previous[-1]


def evaluate(reference, doc, mode):
    if not isinstance(doc, dict) or doc.get("schema") != "meeting-book/1":
        raise ValueError("회의첩 JSON 백업을 선택하세요.")
    segments = doc.get("segments")
    if not isinstance(segments, list) or any(
        not isinstance(s, dict) or not isinstance(s.get("text"), str) for s in segments
    ):
        raise ValueError("발언 목록을 확인하세요.")
    gold = units(reference, mode)
    guess = units(" ".join(s["text"] for s in segments), mode)
    if not gold:
        raise ValueError("검수 원문에 비교할 내용이 없습니다.")
    if len(gold) * len(guess) > 50_000_000:
        raise ValueError("비교할 구간을 더 짧게 나누세요.")
    return distance(gold, guess), len(gold)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, help="화자와 시각을 뺀 UTF-8 검수 원문")
    parser.add_argument("backup", type=Path, help="같은 구간의 JSON 백업")
    parser.add_argument("--unit", choices=["chars", "words"], default="chars")
    args = parser.parse_args()
    try:
        if max(args.reference.stat().st_size, args.backup.stat().st_size) > 12 * 1024**2:
            raise ValueError("각 입력은 12 MiB까지 비교할 수 있습니다.")
        errors, n = evaluate(
            args.reference.read_text(encoding="utf-8-sig"),
            json.loads(args.backup.read_text(encoding="utf-8-sig")),
            args.unit,
        )
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError):
        parser.error("파일 경로, UTF-8 형식과 JSON 내용을 확인하세요.")
    except ValueError as exc:
        parser.error(str(exc))
    metric = "글자" if args.unit == "chars" else "단어"
    print(f"기준 {metric} {n}개 · 편집 거리 {errors} · {metric} 오류율 {errors / n:.2%}")


if __name__ == "__main__":
    main()
