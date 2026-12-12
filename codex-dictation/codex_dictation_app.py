from __future__ import annotations

import queue
import threading

import tkinter as tk

from codex_dictation_audio import AlwaysListen, Recorder, default_input_device_name, get_input_devices
from codex_dictation_app_actions import AppActionsMixin
from codex_dictation_app_runtime import AppRuntimeMixin
from codex_dictation_app_ui import AppUIMixin
from codex_dictation_diagnostics import first_run_guidance
from codex_dictation_output_state import OutputState
from codex_dictation_postedit import AICorrectionPrefetchState, OllamaPostEditor
from codex_dictation_settings import APP_TITLE, audio_preset_label, language_label, llm_profile_label, load_settings, save_settings
from codex_dictation_targeting import WinInfo
from codex_dictation_transcription import WhisperBackend


class App(AppRuntimeMixin, AppActionsMixin, AppUIMixin):
    def __init__(self, root: tk.Tk, launch_target: WinInfo | None = None, show_window: bool = False):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry(f"{min(980, root.winfo_screenwidth()-36)}x{min(730,root.winfo_screenheight()-86)}")
        self.root.minsize(780, 630)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.launch_target = launch_target
        self.show_window = show_window
        self.s = load_settings()
        self.show_window = show_window or self.s.review_only
        if not self.s.input_device:
            self.s.input_device = default_input_device_name()
        save_settings(self.s)
        self.log_q = queue.Queue()
        self.res_q = queue.Queue()
        self.jobs = queue.Queue()
        self.backend = WhisperBackend()
        self.audio_status = tk.StringVar(value="Audio | waiting for input")
        self.tuning_status = tk.StringVar(value="Always-listen Tuning | 표본 수집 중")
        self.llm_status = tk.StringVar(value="LLM | 대기")
        self.quick_start_summary = tk.StringVar(value="빠른 점검 정보를 불러오는 중...")
        self.quick_start_hotkeys = tk.StringVar(value="핵심 단축키를 불러오는 중...")
        self.quick_start_checklist = tk.StringVar(value="")
        self.quick_start_paths = tk.StringVar(value="")
        self.quick_start_trouble = tk.StringVar(value="")
        self.hotkey_feedback = tk.StringVar(value="핫키를 바꾼 뒤에는 이곳에서 현재 적용값과 충돌 경고를 먼저 확인하세요.")
        self.model_status_brief = "첫 전사 시 모델 준비"
        self.hotkey_status_brief = "단축키 등록 대기"
        self.last_doctor_report = ""
        self.posteditor = OllamaPostEditor(self.log, self._set_llm_status)
        self.rec = Recorder(self.s, self.log)
        self.listen = AlwaysListen(self.s, self.log, self.enqueue_audio, self.target_active)
        self.transcribing = False
        self.active_transcription_source = ""
        self.last = ""
        self.output_state = OutputState()
        self.last_target = None
        self.last_target_context = None
        self.last_target_window = launch_target
        self.last_always_listen_tuning_backup = None
        self.startup_minimized = False
        self.internal_buffer = ""
        self.buffer_slots = {i: "" for i in range(1, 11)}
        self.ai_correction_seq = 0
        self.ai_prefetch_lock = threading.Lock()
        self.ai_prefetch = AICorrectionPrefetchState()
        self.transcription_worker = threading.Thread(target=self._transcription_loop, daemon=True)
        self.transcription_worker.start()
        self.vars = {key: tk.StringVar(value=str(getattr(self.s, key))) for key in [
            "input_device",
            "sample_rate",
            "input_gain",
            "noise_gate_threshold",
            "whisper_model",
            "whisper_device",
            "whisper_compute_type",
            "initial_prompt",
            "record_hotkey",
            "always_listen_hotkey",
            "paste_last_hotkey",
            "toggle_output_hotkey",
            "toggle_enter_hotkey",
            "launcher_toggle_hotkey",
            "launcher_show_hotkey",
            "launcher_hide_hotkey",
            "launcher_exit_hotkey",
            "output_mode",
            "paste_hotkey",
            "max_record_seconds",
            "auto_stop_silence_seconds",
            "always_listen_preroll_seconds",
            "llm_model",
            "llm_base_url",
            "llm_timeout_seconds",
            "selected_audio_profile",
        ]}
        self.vars["audio_preset"] = tk.StringVar(value=audio_preset_label(self.s.audio_preset))
        self.vars["language"] = tk.StringVar(value=language_label(self.s.language))
        self.vars["llm_profile"] = tk.StringVar(value=llm_profile_label(self.s.llm_profile))
        self.audio_profile_name = tk.StringVar(value=self.s.selected_audio_profile)
        self.bools = {key: tk.BooleanVar(value=getattr(self.s, key)) for key in [
            "review_only",
            "history_enabled",
            "allow_remote_llm",
            "auto_enter",
            "trim_silence",
            "normalize_whitespace",
            "beep_feedback",
            "keep_window_on_top",
            "enable_auto_stop",
            "always_listen_enabled",
            "llm_correction_enabled",
        ]}
        self.status = tk.StringVar(value="Idle")
        self.target = tk.StringVar(value="")
        self.app_hotkey_summary = tk.StringVar(value="")
        self.history_query = tk.StringVar(value="")
        self.history_empty = tk.StringVar(value="기록을 불러오는 중...")
        self.history_items = []
        self.devices = [device["name"] for device in get_input_devices()]
        self._ui()
        summary, checklist, paths, trouble = first_run_guidance(
            self.s,
            input_device_count=len(self.devices),
            model_status=self.model_status_brief,
            hotkey_status=self.hotkey_status_brief,
        )
        self.quick_start_summary.set(summary)
        self.quick_start_checklist.set(checklist)
        self.quick_start_paths.set(paths)
        self.quick_start_trouble.set(trouble)
        self.refresh_hotkey_overview()
        self.history_query.trace_add("write", self.on_history_query_changed)
        self.refresh_history_browser(preserve_selection=False)
        self.refresh_audio_profile_choices()
        self.refresh_target()
        self.refresh_status("Starting")
        self._sync_llm_status_idle()
        self.root.after(20, self.ensure_window_visible_on_startup)
        self.root.after(50, self.bootstrap_after_launch)
        self.root.after(80, self.poll)
        self.root.after(120, self.poll_record)
        self.root.after(120, self.poll_diagnostics)
        self.root.after(150, self.poll_target)
