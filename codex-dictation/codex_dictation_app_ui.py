from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from codex_dictation_app_runtime import release_status_text
from codex_dictation_settings import (
    APP_HOTKEY_LABELS,
    APP_NAME,
    AUDIO_PRESET_UI_LABELS,
    LAUNCHER_HOTKEY_LABELS,
    audio_preset_label,
)
from dictation_theme import FAMILY, GREEN, HEAVY, INK, MUTED, theme


class AppUIMixin:
    def _ui(self):
        root = self.root
        theme(root)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)
        style = ttk.Style(root)
        style.configure("TNotebook.Tab", padding=(12, 8), font=HEAVY)
        style.map(
            "TNotebook.Tab",
            foreground=[("selected", GREEN)],
            background=[("selected", "white")],
        )
        head = tk.Frame(root, bg=INK, padx=18, pady=12)
        head.grid(row=0, column=0, sticky="ew")
        tk.Label(
            head, text=APP_NAME, font=(FAMILY, -24, "bold"), fg="white", bg=INK
        ).pack(side="left")
        ttk.Button(
            head, text="회의첩용 TXT 저장", command=self.export_meeting_text, style="Go.TButton"
        ).pack(side="right")
        tk.Label(head, textvariable=self.status, fg="#cde7e8", bg=INK, anchor="w").pack(
            side="left", padx=20, fill="x", expand=True
        )
        self.tabs = ttk.Notebook(root)
        self.tabs.grid(row=1, column=0, sticky="nsew", padx=14, pady=(12, 0))
        current = self._tab("받아쓰기")
        history = self._tab("기록")
        capture = self._tab("마이크와 모델")
        profiles = self._tab("환경별 설정")
        output = self._tab("입력과 교정")
        hotkeys = self._tab("단축키")
        self.activity = self._tab("진단")
        self._current(current)
        self._history(history)
        self._mic(capture)
        self._profiles(profiles)
        self._output(output)
        self._hotkeys(hotkeys)
        self._help(self.activity)

        footer = ttk.Frame(root, padding=(16, 10))
        footer.grid(row=2, column=0, sticky="ew")
        ttk.Button(
            footer,
            text="설정 저장 및 적용",
            command=self.register_hotkeys,
            style="Go.TButton",
        ).pack(side="right")
        ttk.Label(
            footer, textvariable=self.app_hotkey_summary, foreground=MUTED, width=1
        ).pack(side="left", fill="x", expand=True)

    def _tab(self, title):
        frame = ttk.Frame(self.tabs, padding=16)
        frame.columnconfigure(0, weight=1)
        self.tabs.add(frame, text=title)
        return frame

    def _current(self, frame):
        frame.rowconfigure(4, weight=1)
        actions = ttk.Frame(frame)
        actions.grid(row=0, column=0, sticky="ew")
        for text, command in (
            ("수동 녹음 시작 · 중지", self.toggle_recording),
            ("항상 듣기 전환", self.toggle_always_listen),
            ("본문 복사", self.copy_last),
            ("본문 지우기", self.reset_text),
        ):
            ttk.Button(actions, text=text, command=command).pack(
                side="left", padx=(0, 8)
            )
        opts = ttk.Frame(frame)
        opts.grid(row=1, column=0, sticky="ew", pady=(14, 0))
        ttk.Checkbutton(
            opts,
            text="먼저 검토하기",
            variable=self.bools["review_only"],
            command=self.save_privacy,
        ).pack(side="left", padx=(0, 20))
        ttk.Checkbutton(
            opts,
            text="받아쓰기 기록을 이 PC에 저장",
            variable=self.bools["history_enabled"],
            command=self.save_privacy,
        ).pack(side="left")
        ttk.Label(
            frame,
            text="검토 중에는 음성 명령과 자동 입력을 멈춥니다. 검토를 끄면 인식한 내용이 다른 창에 바로 입력될 수 있습니다.",
            wraplength=680,
            foreground=MUTED,
        ).grid(row=2, column=0, sticky="w", pady=(6, 12))
        ttk.Label(frame, text="받아쓴 내용", font=HEAVY).grid(
            row=3, column=0, sticky="w"
        )
        self.txt = tk.Text(
            frame,
            wrap="word",
            height=4,
            width=1,
            padx=14,
            pady=12,
            undo=True,
            relief="flat",
            font=(FAMILY, -18),
            fg=INK,
            bg="white",
        )
        self.txt.grid(row=4, column=0, sticky="nsew", pady=8)
        ttk.Label(
            frame, textvariable=self.quick_start_summary, width=1, foreground=GREEN
        ).grid(row=5, column=0, sticky="ew")
        ttk.Label(
            frame,
            text="처음 녹음하면 선택한 모델을 내려받습니다. 기록은 암호화되지 않습니다.",
            foreground=MUTED,
        ).grid(row=6, column=0, sticky="w", pady=(6, 0))

    def reset_text(self):
        self.txt.delete("1.0", "end")
        self.last = ""

    def _history(self, frame):
        frame.columnconfigure(1, weight=1)
        frame.columnconfigure(0, weight=0)
        frame.rowconfigure(1, weight=1)
        ttk.Label(frame, text="최근 기록 검색").grid(row=0, column=0)
        ttk.Entry(frame, textvariable=self.history_query).grid(
            row=0, column=1, sticky="ew", padx=10
        )
        ttk.Button(frame, text="새로 고침", command=self.refresh_history_browser).grid(
            row=0, column=2
        )
        self.history_list = tk.Listbox(
            frame,
            height=6,
            width=1,
            relief="flat",
            activestyle="none",
            selectbackground=GREEN,
            selectforeground="white",
            exportselection=False,
        )
        self.history_list.grid(row=1, column=0, columnspan=3, sticky="nsew", pady=12)
        self.history_list.bind("<Double-Button-1>", lambda _: self._load_into_tab())
        ttk.Label(frame, textvariable=self.history_empty, foreground=MUTED).grid(
            row=2, column=0, columnspan=3, sticky="w"
        )
        buttons = ttk.Frame(frame)
        buttons.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(12, 0))
        for label, action in (
            ("불러오기", self._load_into_tab),
            ("복사", self.copy_selected_history),
            ("대상에 입력", self.paste_selected_history),
            ("선택 삭제", self.delete_history),
            ("모두 삭제", lambda: self.delete_history(all_entries=True)),
        ):
            ttk.Button(buttons, text=label, command=action).pack(
                side="left", padx=(0, 8)
            )

    def _load_into_tab(self):
        if self.load_selected_history():
            self.tabs.select(0)

    def _columns(self, frame, left, right):
        frame.columnconfigure((0, 1), weight=1, uniform="panes")
        panes = []
        for i, label in enumerate((left, right)):
            pane = ttk.LabelFrame(frame, text=label, padding=12)
            pane.columnconfigure(1, weight=1)
            pane.grid(row=0, column=i, sticky="new", padx=(0, 8) if i == 0 else (8, 0))
            panes.append(pane)
        return panes

    def _mic(self, frame):
        left, right = self._columns(frame, "녹음", "Whisper")
        self._combo(left, "입력 장치", "input_device", self.devices, 0)
        self._entry(left, "표본 속도 (Hz)", "sample_rate", 1)
        self._entry(left, "입력 증폭", "input_gain", 2)
        self._entry(left, "잡음 기준", "noise_gate_threshold", 3)
        self._entry(left, "최대 길이 (초)", "max_record_seconds", 4)
        self._entry(left, "무음 종료 (초)", "auto_stop_silence_seconds", 5)
        self._entry(left, "앞부분 여유 (초)", "always_listen_preroll_seconds", 6)
        self._check(left, "수동 녹음 중 무음 자동 종료", "enable_auto_stop", 7)
        self._check(left, "처음과 끝의 무음 잘라내기", "trim_silence", 8)
        self._combo(
            right,
            "모델",
            "whisper_model",
            ["tiny", "base", "small", "medium", "large-v3-turbo"],
            0,
        )
        self._combo(right, "처리 장치", "whisper_device", ["auto", "cpu", "cuda"], 1)
        self._combo(
            right,
            "연산 형식",
            "whisper_compute_type",
            ["auto", "int8", "int8_float16", "float16", "float32"],
            2,
        )
        self._combo(right, "언어", "language", ["자동", "한국어", "영어"], 3)
        self._entry(right, "인식 힌트", "initial_prompt", 4)
        self._check(right, "공백 정리", "normalize_whitespace", 5)
        self._check(right, "녹음 알림음", "beep_feedback", 6)
        self._check(right, "창을 항상 위에 표시", "keep_window_on_top", 7)
        self._check(
            right, "입력 대상에 포커스가 있을 때 항상 듣기", "always_listen_enabled", 8
        )
        ttk.Label(
            frame, textvariable=self.audio_status, foreground=MUTED, width=1
        ).grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))

    def _profiles(self, frame):
        left, right = self._columns(frame, "환경별 프로필", "입력 조정")
        ttk.Label(left, text="저장한 설정").grid(row=0, column=0)
        self.audio_profile_combo = ttk.Combobox(
            left,
            textvariable=self.vars["selected_audio_profile"],
            values=[],
            state="readonly",
            width=10,
        )
        self.audio_profile_combo.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        ttk.Label(left, text="이름").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(left, textvariable=self.audio_profile_name, width=12).grid(
            row=1, column=1, sticky="ew", padx=(8, 0), pady=(8, 0)
        )
        self._combo(
            right,
            "환경",
            "audio_preset",
            [audio_preset_label(key) for key in AUDIO_PRESET_UI_LABELS],
            0,
        )
        for pane, actions in (
            (
                left,
                [
                    ("선택한 프로필 적용", self.apply_selected_audio_profile),
                    ("현재 설정 저장", self.save_audio_profile),
                    ("선택한 프로필 삭제", self.delete_selected_audio_profile),
                ],
            ),
            (
                right,
                [
                    ("환경에 맞게 설정", self.apply_audio_preset),
                    ("항상 듣기 추천값 적용", self.apply_always_listen_tuning),
                    ("직전 조정 복원", self.revert_always_listen_tuning),
                    ("통계 초기화", self.reset_always_listen_tuning_stats),
                ],
            ),
        ):
            for i, (label, action) in enumerate(actions, 2):
                ttk.Button(pane, text=label, command=action).grid(
                    row=i, column=0, columnspan=2, sticky="ew", pady=(10, 0)
                )
        ttk.Label(
            frame, textvariable=self.tuning_status, wraplength=680, foreground=MUTED
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(12, 0))

    def _output(self, frame):
        left, right = self._columns(frame, "다른 창에 입력", "Ollama 교정")
        self._combo(
            left, "입력 방식", "output_mode", ["auto", "paste", "clipboard", "type"], 0
        )
        self._entry(left, "붙여넣기 단축키", "paste_hotkey", 1)
        self._check(left, "입력 직후 Enter 누르기", "auto_enter", 2)
        ttk.Label(
            left,
            text="자동 입력 중에는 보내기, 지우기, 붙여넣기, 실행 취소 등의 음성 명령도 실행됩니다. 중요한 작업 전에는 검토 모드를 켜세요.",
            wraplength=290,
            foreground=MUTED,
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=12)
        self._check(right, "AI 교정과 교정안 미리 받기", "llm_correction_enabled", 0)
        self._combo(right, "프로필", "llm_profile", ["균형", "정확도", "직접지정"], 1)
        self._entry(right, "모델", "llm_model", 2)
        self._entry(right, "서버 주소", "llm_base_url", 3)
        self._entry(right, "제한 시간 (초)", "llm_timeout_seconds", 4)
        self._check(right, "원격 HTTPS 서버로 본문 전송 허용", "allow_remote_llm", 5)
        ttk.Label(
            right,
            text="기본값은 이 PC의 Ollama입니다. 원격 전송을 허용하면 입력한 서버가 본문과 선택 영역을 받습니다.",
            wraplength=295,
            foreground=MUTED,
        ).grid(row=6, column=0, columnspan=2, sticky="w", pady=(12, 0))
        ttk.Label(frame, textvariable=self.llm_status, wraplength=680).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(12, 0)
        )

    def _hotkeys(self, frame):
        left, right = self._columns(frame, "받아쓰기", "런처 · AutoHotkey")
        for pane, labels in (
            (left, APP_HOTKEY_LABELS),
            (right, LAUNCHER_HOTKEY_LABELS),
        ):
            for i, (key, label) in enumerate(labels.items()):
                self._entry(pane, label, key, i)
        for i, text in enumerate((self.quick_start_hotkeys, self.hotkey_feedback), 1):
            ttk.Label(frame, textvariable=text, wraplength=690).grid(
                row=i, column=0, columnspan=2, sticky="w", pady=(12, 0)
            )

    def _help(self, frame):
        for i, text in enumerate(
            (
                self.quick_start_checklist,
                self.quick_start_trouble,
                self.quick_start_paths,
            )
        ):
            ttk.Label(frame, textvariable=text, wraplength=695, foreground=MUTED).grid(
                row=i, column=0, sticky="w", pady=(0, 5)
            )
        for i, actions in enumerate(
            (
                [
                    ("환경 점검", self.show_doctor),
                    ("점검 요약 복사", self.copy_doctor_report),
                    ("진단 ZIP 저장", self.export_diagnostic_bundle),
                    ("업데이트 확인", self.open_release_page),
                ],
                [
                    ("설정 열기", self.open_settings_path),
                    ("로그 열기", self.open_log_path),
                    ("데이터 폴더", self.open_data_root),
                ],
            ),
            3,
        ):
            row = ttk.Frame(frame)
            row.grid(row=i, column=0, sticky="ew", pady=3)
            for name, command in actions:
                ttk.Button(row, text=name, command=command).pack(
                    side="left", padx=(0, 6)
                )
        frame.rowconfigure(5, weight=1)
        self.log_text = tk.Text(
            frame,
            wrap="word",
            height=3,
            width=1,
            font=(FAMILY, -14),
            bg="white",
            fg=INK,
            relief="flat",
            padx=10,
            pady=8,
        )
        self.log_text.grid(row=5, column=0, sticky="nsew", pady=(6, 8))
        ttk.Label(frame, text=release_status_text(), foreground=MUTED).grid(
            row=6, column=0, sticky="w"
        )

    def _entry(self, parent, label, key, row):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(parent, textvariable=self.vars[key], width=10).grid(
            row=row, column=1, sticky="ew", pady=(6, 0), padx=(8, 0)
        )

    def _combo(self, parent, label, key, values, row):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=(6, 0))
        ttk.Combobox(
            parent,
            textvariable=self.vars[key],
            values=values,
            state="normal" if key in {"whisper_model", "input_device"} else "readonly",
            width=10,
        ).grid(row=row, column=1, sticky="ew", pady=(6, 0), padx=(8, 0))

    def _check(self, parent, label, key, row):
        ttk.Checkbutton(parent, text=label, variable=self.bools[key]).grid(
            row=row, column=0, columnspan=2, sticky="w", pady=(8, 0)
        )
