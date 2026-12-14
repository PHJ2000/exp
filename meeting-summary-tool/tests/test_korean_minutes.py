"""회의 날짜가 2026년 12월 14일인 가상 회의 발언 모음. 외부 녹음은 포함하지 않는다."""

import unittest

from meeting_summary_tool.summarize.local import due_date, owner, supported

# 발언자 지윤. 각 문장마다 분류와 근거로 확정할 수 있는 필드만 기입한다.
CASES = [
    ("회의실 예약은 제가 맡겠습니다.", "tasks", "지윤", None),
    ("자료를 내일 오전에 보내겠습니다.", "tasks", "지윤", "2026-12-15"),
    ("제가 수정본을 모레까지 드릴게요.", "tasks", "지윤", "2026-12-16"),
    ("민지님, 수요일까지 시안을 올려 주세요.", "tasks", "민지", "2026-12-16"),
    ("소라 님께서 다음 주 화요일까지 검토해 주세요.", "tasks", "소라", "2026-12-22"),
    ("현우님이 내일까지 할 일을 정리하기로 했습니다.", "decisions", None, None),
    ("제가 수요일까지 1차 결과를 전달해 두겠습니다.", "tasks", "지윤", "2026-12-16"),
    ("두 분이 같이 작성해 주세요.", "tasks", None, None),
    ("지윤님과 민지님이 함께 확인해 주세요.", "tasks", None, None),
    ("할 일: 계약서 검토 (담당자: 소라, 기한: 2026-12-17)", "tasks", "소라", "2026-12-17"),
    ("조치: 화면 점검, 담당: 민지 / 기한: 내일", "tasks", "민지", "2026-12-15"),
    ("목요일까지 수정안을 보내 주세요.", "tasks", None, "2026-12-17"),
    ("내일이나 모레까지 제가 회신할게요.", "tasks", "지윤", None),
    ("이번 주 금요일까지 제가 회의실을 예약하겠습니다.", "tasks", "지윤", "2026-12-18"),
    ("민지님에게 제가 수정본을 보내겠습니다.", "tasks", "지윤", None),
    ("제가 @민지에게 발표 자료를 보낼게요.", "tasks", "지윤", None),
    ("제가 자료를 정리해서 전달하겠습니다.", "tasks", "지윤", None),
    ("자료를 이번 주 목요일까지 정리해 주세요.", "tasks", None, "2026-12-17"),
    ("소라님, 회의 일정을 잡아주세요.", "tasks", "소라", None),
    ("시안은 두 번째 버전으로 확정했습니다.", "decisions", None, None),
    ("결정 사항: 다음 회의는 월요일입니다.", "decisions", None, None),
    ("다음 분기부터 주 2회 모이기로 했습니다.", "decisions", None, None),
    ("공개 일정은 다음 주로 합의했습니다.", "decisions", None, None),
    ("내일 보내 주실 수 있을까요?", None, None, None),
    ("여건이 되면 제가 정리하겠습니다.", None, None, None),
    ("공유할게요?", None, None, None),
    ("보내겠다고 말한 적은 없습니다.", None, None, None),
    ("예산이 확정될 경우 제가 요청하겠습니다.", None, None, None),
    ("이미 완료했습니다.", None, None, None),
    ("제안은 검토 중이고 아직 결정하지 않았습니다.", None, None, None),
    ("회의실은 예약하지 않겠습니다.", None, None, None),
    ("자료를 배포하기로 했지만 철회했습니다.", None, None, None),
    ("제가 내일 발송할게요라고 가정해 봅시다.", None, None, None),
    ("할 일: 다음 회의에서 논의할지 미정입니다.", None, None, None),
    ("시안은 공유하겠다는 제안만 있었습니다.", None, None, None),
    ("감사합니다.", None, None, None),
]


def evaluate():
    for text, kind, name, day in CASES:
        actual = []
        for key in ["decisions", "tasks"]:
            if supported(text, key):
                actual.append(key)
        got = (
            actual,
            owner(text, "지윤") if "tasks" in actual else None,
            due_date(text, "2026-12-14") if "tasks" in actual else None,
        )
        yield text, ([kind] if kind else [], name, day), got


class KoreanMinutesTests(unittest.TestCase):
    def test_agenda_examples(self):
        for phrase, expected, got in evaluate():
            with self.subTest(phrase=phrase):
                self.assertEqual(got, expected)
