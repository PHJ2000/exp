"""원문에서만 인용하고 추출한 각 항목을 원문 줄에 연결한다."""

from __future__ import annotations

import re
from collections import Counter
from datetime import date, timedelta

from ..models import ActionItem, DecisionItem, TranscriptDocument, TranscriptSegment

DECISION = re.compile(
    r"^(?:결정(?:\s*사항)?|확정|합의|decision|agreed)\s*[:：]|[가-힣]기로\s*(?:했|합|하였|결정|확정|합의)|"
    r"(?:로|을|를|에|서|으로)\s*(?:결정|확정|합의)(?:했|합|되었|됐|하겠)|"
    r"\b(?:we (?:have )?(?:agreed|decided)|was approved|is confirmed)\b",
    re.IGNORECASE,
)
ACTION = re.compile(
    r"^(?:할\s*일|조치|액션(?:\s*아이템)?|task|action(?: item)?|to-?do)\s*[:：]|"
    r"(?:하|드리|보내|올리|맡|쓰|줄이|고치|전달해\s*두|해\s*두|잡|받|확인해\s*보)(?:겠습니다|겠다)(?![가-힣])|"
    r"(?:할|릴|낼|울|쓸|줄|볼|맡을|칠|둘|잡을)게요(?![가-힣])|부탁드립니다|부탁해요|(?:해|올려|보내|잡아|전해|공유해|작성해|정리해|알려|남겨)\s*주세요(?![가-힣])|"
    r"\b(?:I(?:'ll| will)|[a-z][a-z0-9_-]+ will (?:send|draft|update|write|prepare|check|review|share|follow up))\b",
    re.IGNORECASE,
)
NEGATIVE = re.compile(
    r"보류|취소|논의 중|검토 중|제안합니다|미확정|미결정|미정(?:입|이|$)|결정\s*보류|(?:확정|결정|합의)하지\s*않|[?？]|(?:안|못)\s*(?:하기로|하겠습니다)|지\s*않겠습니다|(?:유보|취소|철회)(?:했|합|됐|되|$)|\b(?:not yet|undecided|cancelled|canceled|will not|won't)\b",
    re.IGNORECASE,
)
FILLER = re.compile(
    r"^(?:네|아니요|알겠습니다|시작하겠습니다|안녕하세요|감사합니다|수고하셨습니다|좋아요|okay|ok|yes|thanks)[.!,\s]*$",
    re.IGNORECASE,
)
FIRST_PERSON = re.compile(
    r"제가|저는|(?:할|릴|낼|울|쓸|줄|볼|맡을|칠|둘|잡을)게요|(?:하|드리|보내|맡|두|잡|올리|확인해\s*보)겠습니다|^I(?:'ll| will)\b",
    re.IGNORECASE,
)
EXPLICIT_OWNER = re.compile(
    r"(?:담당(?:자)?|owner)\s*[:=：]\s*@?([\w.-]{1,32})|(?:^|\s)@([\w.-]{1,32})",
    re.IGNORECASE,
)
SUBJECT = re.compile(
    r"^(?:할 일|조치|액션|task|action|todo)?[:：]?\s*([가-힣A-Za-z]{2,16})\s*님(?:이|께서|은|는|[ ,])|^([A-Z][\w-]+)\s+will\b"
)
WEEKDAYS = "월화수목금토일"
DATE_MENTION = re.compile(
    r"(?<!\d)(?:\d{4}[-./년]\s*\d{1,2}[-./월]\s*\d{1,2}(?!\d)|\d{1,2}월\s*\d{1,2}일)"
    r"|(?:다음\s*주|이번\s*주)?[ \t]{0,3}[월화수목금토일]요일"
    r"|(?<!\w)(?:모레|내일|오늘|tomorrow|today)(?=까지|이나|나|은|는|[ ,).]|$)",
    re.IGNORECASE,
)
UNCERTAIN = re.compile(
    r"아직\s*(?:검토|논의)|(?:할|될|일|해\s*볼)\s*(?:수도|예정일|것\s*같)"
    r"|(?:하지|하기로|하기는|할\s*수)\s*(?:않|못|없)|하지는\s*않|지\s*못하"
    r"|(?:다|야|냐|까|나요|까요)\s*[?？]|(?:^|\s)만약|(?:되면|하면|다면|다면야|있으면|없으면|라면)\s+"
    r"|(?:될|할|인|된|있을|없는|나올)\s*경우(?:에|라면|에는)?(?:\s|[,，])|(?:대신|라고)\s*가정"
    r"|\b(?:if|unless|might|maybe|tentative|proposed|declined|no longer|not approved)\b",
    re.IGNORECASE,
)


def sentences(raw: str):
    for part in re.split(r"(?<=[.?!。？！])\s+|\n+", raw):
        value = " ".join(part.split())
        if value:
            yield value


def supported(text: str, group: str) -> bool:
    if NEGATIVE.search(text) or UNCERTAIN.search(text) or FILLER.fullmatch(text):
        return False
    return bool((DECISION if group == "decisions" else ACTION).search(text))


def due_date(text: str, meeting_date: str | None) -> str | None:
    # Two dates can be a range, an earlier proposal or a correction.
    if sum(1 for _ in DATE_MENTION.finditer(text)) > 1:
        return None
    stamp = re.search(
        r"(?<!\d)(\d{4})[-./년]\s*(\d{1,2})[-./월]\s*(\d{1,2})(?!\d)", text
    )
    try:
        if stamp:
            return date(*map(int, stamp.groups())).isoformat()
        if not meeting_date:
            return None
        base = date.fromisoformat(meeting_date)
        day = re.search(r"(?<!\d)(\d{1,2})월\s*(\d{1,2})일", text)
        if day:
            exact = date(base.year, int(day[1]), int(day[2]))
            if exact < base:
                return None
            return exact.isoformat()
        for token, delta in (
            ("모레", 2),
            ("내일", 1),
            ("오늘", 0),
            ("tomorrow", 1),
            ("today", 0),
        ):
            if re.search(rf"(?:^|[\s(,]){token}(?:까지|[ ,).]|$)", text, re.IGNORECASE):
                return (base + timedelta(days=delta)).isoformat()
        day = re.search(
            r"(다음\s*주|이번\s*주)?\s*([월화수목금토일])요일(?:까지|에|[ ,.]|$)", text
        )
        if day:
            delta = WEEKDAYS.index(day[2]) - base.weekday()
            if day[1] and day[1].startswith("다음"):
                delta += 7
            elif day[1] and delta < 0:
                return None
            return (
                base + timedelta(days=delta if delta >= 0 else delta + 7)
            ).isoformat()
    except (ValueError, OverflowError):
        pass
    return None


def owner(text, speaker):
    # Mentions with a recipient particle name the addressee, not the assignee.
    explicit = [
        match for match in EXPLICIT_OWNER.finditer(text)
        if not (match[2] and match[2].rstrip(".").endswith(("에게", "께", "한테", "에게는", "한테는")))
    ]
    if len(explicit) > 1 or re.search(r"\b(?:저희|우리|다들|각자|함께)\b|님(?:과|하고|이랑|,\s*[\w가-힣]+님)\s*", text):
        return None
    if explicit:
        tail = text[explicit[0].end():]
        # A new labelled field after a separator does not name a second owner.
        if (re.match(r"\s*(?:[,、/&+]\s*@?[\w가-힣]|및\s+)", tail)
                and not re.match(r"\s*[,、/]\s*(?:기한|마감(?:일)?|날짜|업무|due)\s*[:=：]", tail, re.I)):
            return None
    explicit = explicit[0] if explicit else SUBJECT.match(text)
    if explicit:
        name = explicit[1] or explicit[2]
        if name.rstrip(".").casefold() in {"we", "they", "he", "she", "it", "you", "미정", "없음", "tbd", "everyone"}:
            return None
        return name.rstrip(".") or None
    if speaker and FIRST_PERSON.search(text) and not re.search(r"\b(?:같이|함께)\b", text):
        return speaker
    return None


def from_transcript(doc: TranscriptDocument, meeting_date: str | None = None):
    segments = doc.segments or [TranscriptSegment(t) for t in doc.iter_lines()]
    if not any(s.text.strip() for s in segments):
        raise ValueError("요약할 발언이 없습니다.")
    decisions = []
    tasks = []
    seen = set()
    candidates = []
    counts = Counter()
    for ref, row in enumerate(segments, 1):
        for text in sentences(row.text):
            if not text or FILLER.fullmatch(text):
                continue
            key = (row.speaker, text.casefold())
            if key in seen:
                continue
            seen.add(key)
            decision = supported(text, "decisions")
            task = supported(text, "tasks")
            if decision and len(decisions) < 200:
                decisions.append(DecisionItem(text=text, source=ref))
            if task and len(tasks) < 200:
                tasks.append(
                    ActionItem(
                        text=text,
                        owner=owner(text, row.speaker),
                        due_date=due_date(text, meeting_date),
                        source=ref,
                    )
                )
            tokens = set(re.findall(r"[\w가-힣]{2,}", text.lower()))
            counts.update(tokens)
            candidates.append((ref, text, tokens, decision, task))

    def score(pair):
        index, (_, text, tokens, decision, task) = pair
        weight = sum(min(counts[t], 8) for t in tokens) / max(len(tokens), 1)
        return (
            weight
            + 4 * decision
            + 0.5 * task
            + min(len(text), 48) / 24
            + (3 if index == 0 else 0)
        )

    order = sorted(enumerate(candidates), key=score, reverse=True)
    selected = []
    covered = set()
    for index, (_, text, tokens, _, _) in order:
        if tokens and len(tokens & covered) / len(tokens) > 0.85:
            continue
        selected.append(index)
        covered.update(tokens)
        if len(selected) == 4:
            break
    # Keep complete sentences so the exported link can be verified later.
    lines = []
    remaining = 20_000
    for index in sorted(selected):
        phrase = candidates[index][1]
        if len(phrase) <= remaining:
            lines.append(phrase)
            remaining -= len(phrase) + 1
    summary = "\n".join(lines) or next(sentences(segments[0].text), "")
    return summary, decisions, tasks
