from __future__ import annotations

import json
import os
import math
from uuid import uuid4
import re
import shutil
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from dictation_storage import write_text


def _legacy_runtime_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _user_data_root() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        return Path(local_app_data).resolve() / "CodexDictation"
    if sys.platform.startswith("win"):
        return Path.home().resolve() / "AppData" / "Local" / "CodexDictation"
    return Path.home().resolve() / ".codex-dictation"


APP_NAME = "Codex Dictation"
APP_VERSION = "0.2.0-beta.1"
APP_TITLE = f"{APP_NAME} v{APP_VERSION}"
LEGACY_ROOT = _legacy_runtime_root()
DATA_ROOT = _user_data_root()
ROOT = DATA_ROOT
SETTINGS_FILENAME = "codex_dictation.settings.json"
HISTORY_FILENAME = "codex_dictation.history.jsonl"
LOG_FILENAME = "codex_dictation.log"
SETTINGS_PATH = DATA_ROOT / SETTINGS_FILENAME
HISTORY_PATH = DATA_ROOT / HISTORY_FILENAME
LOG_PATH = DATA_ROOT / LOG_FILENAME
LEGACY_SETTINGS_PATH = LEGACY_ROOT / SETTINGS_FILENAME
LEGACY_HISTORY_PATH = LEGACY_ROOT / HISTORY_FILENAME
LEGACY_LOG_PATH = LEGACY_ROOT / LOG_FILENAME
AI_PREFETCH_CACHE_SIZE = 3
DEFAULT_LLM_MODEL = "gemma3:4b"
APP_HOTKEY_FIELDS = (
    "always_listen_hotkey",
    "record_hotkey",
    "paste_last_hotkey",
    "toggle_output_hotkey",
    "toggle_enter_hotkey",
)
DEFAULT_APP_HOTKEYS = {
    "always_listen_hotkey": "f7",
    "record_hotkey": "f8",
    "paste_last_hotkey": "f9",
    "toggle_output_hotkey": "f10",
    "toggle_enter_hotkey": "f11",
}
APP_HOTKEY_LABELS = {
    "always_listen_hotkey": "항상 듣기",
    "record_hotkey": "수동 녹음",
    "paste_last_hotkey": "마지막 문장",
    "toggle_output_hotkey": "출력 모드 전환",
    "toggle_enter_hotkey": "Enter 전환",
}
LAUNCHER_HOTKEY_FIELDS = (
    "launcher_toggle_hotkey",
    "launcher_show_hotkey",
    "launcher_hide_hotkey",
    "launcher_exit_hotkey",
)
DEFAULT_LAUNCHER_HOTKEYS = {
    "launcher_toggle_hotkey": "f1",
    "launcher_show_hotkey": "f2",
    "launcher_hide_hotkey": "f3",
    "launcher_exit_hotkey": "f4",
}
LAUNCHER_HOTKEY_LABELS = {
    "launcher_toggle_hotkey": "런처 토글",
    "launcher_show_hotkey": "런처 표시",
    "launcher_hide_hotkey": "런처 숨기기",
    "launcher_exit_hotkey": "런처 종료",
}
HOTKEY_MODIFIER_ORDER = ("ctrl", "alt", "shift", "win")
HOTKEY_MODIFIER_ALIASES = {
    "ctrl": "ctrl",
    "control": "ctrl",
    "^": "ctrl",
    "alt": "alt",
    "!": "alt",
    "option": "alt",
    "shift": "shift",
    "+": "shift",
    "win": "win",
    "windows": "win",
    "meta": "win",
    "command": "win",
    "cmd": "win",
    "#": "win",
}
HOTKEY_KEY_ALIASES = {
    "esc": "escape",
    "return": "enter",
    "del": "delete",
    "ins": "insert",
    "pgup": "pageup",
    "pgdn": "pagedown",
    "spacebar": "space",
}
ALL_CONFIGURABLE_HOTKEY_FIELDS = APP_HOTKEY_FIELDS + LAUNCHER_HOTKEY_FIELDS


def display_path(path: Path | str, *, base: Path | None = None) -> str:
    candidate = Path(path)
    resolved_base = (base or ROOT).resolve()
    try:
        return candidate.resolve().relative_to(resolved_base).as_posix()
    except ValueError:
        return candidate.name


def ensure_runtime_data_dir() -> Path:
    DATA_ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    return DATA_ROOT


def _migrate_legacy_file(legacy_path: Path, target_path: Path) -> None:
    if target_path.exists() or not legacy_path.exists():
        return
    ensure_runtime_data_dir()
    try:
        shutil.copy2(legacy_path, target_path)
    except Exception:
        pass


def ensure_runtime_paths() -> None:
    ensure_runtime_data_dir()
    _migrate_legacy_file(LEGACY_SETTINGS_PATH, SETTINGS_PATH)
    _migrate_legacy_file(LEGACY_HISTORY_PATH, HISTORY_PATH)
    _migrate_legacy_file(LEGACY_LOG_PATH, LOG_PATH)

LANGUAGE_UI_LABELS = {"auto": "자동", "ko": "한국어", "en": "영어"}
LLM_PROFILE_MODELS = {"balanced": "gemma3:4b", "accurate": "gemma3:12b"}
LLM_PROFILE_UI_LABELS = {"balanced": "균형", "accurate": "정확도", "custom": "직접지정"}
AUDIO_PRESET_UI_LABELS = {"manual": "직접 조정", "quiet": "조용한 방", "normal": "보통", "noisy": "시끄러운 방"}
DEFAULT_AUDIO_PRESET = "manual"
AUDIO_PROFILE_SETTING_KEYS = (
    "input_device",
    "input_gain",
    "noise_gate_threshold",
    "auto_stop_silence_seconds",
    "always_listen_preroll_seconds",
    "voice_trigger_min_rms",
    "voice_trigger_ratio",
    "voice_trigger_consecutive_blocks",
    "always_listen_enabled",
)
AUDIO_PRESET_VALUES = {
    "manual": {},
    "quiet": {"input_gain": 1.35, "noise_gate_threshold": 0.003, "voice_trigger_min_rms": 0.014, "voice_trigger_ratio": 2.0},
    "normal": {"input_gain": 1.0, "noise_gate_threshold": 0.006, "voice_trigger_min_rms": 0.018, "voice_trigger_ratio": 2.2},
    "noisy": {"input_gain": 1.0, "noise_gate_threshold": 0.012, "voice_trigger_min_rms": 0.03, "voice_trigger_ratio": 3.0},
}


@dataclass
class Settings:
    input_device: str = ""
    sample_rate: int = 16000
    channels: int = 1
    input_gain: float = 1.0
    audio_preset: str = DEFAULT_AUDIO_PRESET
    noise_gate_threshold: float = 0.0
    whisper_model: str = "large-v3-turbo"
    whisper_device: str = "auto"
    whisper_compute_type: str = "auto"
    language: str = "auto"
    initial_prompt: str = ""
    record_hotkey: str = DEFAULT_APP_HOTKEYS["record_hotkey"]
    always_listen_hotkey: str = DEFAULT_APP_HOTKEYS["always_listen_hotkey"]
    paste_last_hotkey: str = DEFAULT_APP_HOTKEYS["paste_last_hotkey"]
    toggle_output_hotkey: str = DEFAULT_APP_HOTKEYS["toggle_output_hotkey"]
    toggle_enter_hotkey: str = DEFAULT_APP_HOTKEYS["toggle_enter_hotkey"]
    launcher_toggle_hotkey: str = DEFAULT_LAUNCHER_HOTKEYS["launcher_toggle_hotkey"]
    launcher_show_hotkey: str = DEFAULT_LAUNCHER_HOTKEYS["launcher_show_hotkey"]
    launcher_hide_hotkey: str = DEFAULT_LAUNCHER_HOTKEYS["launcher_hide_hotkey"]
    launcher_exit_hotkey: str = DEFAULT_LAUNCHER_HOTKEYS["launcher_exit_hotkey"]
    output_mode: str = "type"
    paste_hotkey: str = "ctrl+v"
    auto_enter: bool = False
    trim_silence: bool = True
    trim_threshold: float = 0.008
    normalize_whitespace: bool = True
    max_record_seconds: int = 45
    min_record_seconds: float = 0.25
    beep_feedback: bool = False
    keep_window_on_top: bool = False
    enable_auto_stop: bool = False
    auto_stop_silence_seconds: float = 0.65
    always_listen_enabled: bool = False
    review_only: bool = True
    history_enabled: bool = False
    allow_remote_llm: bool = False
    always_listen_preroll_seconds: float = 0.25
    voice_trigger_min_rms: float = 0.018
    voice_trigger_ratio: float = 2.2
    voice_trigger_consecutive_blocks: int = 2
    llm_correction_enabled: bool = False
    llm_profile: str = "balanced"
    llm_model: str = DEFAULT_LLM_MODEL
    llm_base_url: str = "http://127.0.0.1:11434"
    llm_timeout_seconds: float = 8.0
    selected_audio_profile: str = ""
    audio_profiles: dict[str, dict[str, object]] = field(default_factory=dict)


def normalize_language_value(value: str | None) -> str:
    raw = (value or "").strip().lower()
    aliases = {
        "": "auto",
        "auto": "auto",
        "자동": "auto",
        "자동으로": "auto",
        "자동감지": "auto",
        "자동 감지": "auto",
        "오토": "auto",
        "ko": "ko",
        "kr": "ko",
        "한국어": "ko",
        "한국어로": "ko",
        "한글": "ko",
        "한글로": "ko",
        "korean": "ko",
        "en": "en",
        "영어": "en",
        "영어로": "en",
        "english": "en",
        "잉글리시": "en",
    }
    return aliases.get(raw, "auto")


def language_label(value: str | None) -> str:
    return LANGUAGE_UI_LABELS.get(normalize_language_value(value), "자동")


def language_model_arg(value: str | None) -> str | None:
    normalized = normalize_language_value(value)
    return None if normalized == "auto" else normalized


def normalize_llm_profile_value(value: str | None) -> str:
    raw = (value or "").strip().lower()
    aliases = {
        "balanced": "balanced",
        "균형": "balanced",
        "accurate": "accurate",
        "정확도": "accurate",
        "custom": "custom",
        "직접지정": "custom",
        "직접 지정": "custom",
    }
    return aliases.get(raw, "balanced")


def llm_profile_label(value: str | None) -> str:
    return LLM_PROFILE_UI_LABELS.get(normalize_llm_profile_value(value), "균형")


def normalize_audio_preset_value(value: str | None) -> str:
    raw = (value or "").strip().lower()
    aliases = {
        "manual": "manual",
        "직접": "manual",
        "직접조정": "manual",
        "직접 조정": "manual",
        "quiet": "quiet",
        "조용한방": "quiet",
        "조용한 방": "quiet",
        "normal": "normal",
        "보통": "normal",
        "noisy": "noisy",
        "시끄러운방": "noisy",
        "시끄러운 방": "noisy",
    }
    return aliases.get(raw, DEFAULT_AUDIO_PRESET)


def audio_preset_label(value: str | None) -> str:
    normalized = normalize_audio_preset_value(value)
    return AUDIO_PRESET_UI_LABELS.get(normalized, AUDIO_PRESET_UI_LABELS[DEFAULT_AUDIO_PRESET])


def normalize_output_mode_value(value: str | None) -> str:
    raw = (value or "").strip().lower()
    aliases = {
        "": "auto",
        "auto": "auto",
        "자동": "auto",
        "automatic": "auto",
        "paste": "paste",
        "붙여넣기": "paste",
        "clipboard": "clipboard",
        "클립보드": "clipboard",
        "type": "type",
        "typing": "type",
        "직접입력": "type",
        "직접 입력": "type",
    }
    return aliases.get(raw, "auto")


def _normalize_hotkey_token(token: str) -> str:
    stripped = token.strip().lower()
    compact = stripped.replace(" ", "")
    if compact in HOTKEY_MODIFIER_ALIASES:
        return HOTKEY_MODIFIER_ALIASES[compact]
    if compact in HOTKEY_KEY_ALIASES:
        return HOTKEY_KEY_ALIASES[compact]
    return HOTKEY_KEY_ALIASES.get(stripped, compact)


def _normalize_hotkey_value_core(value: str | None) -> str:
    raw = (value or "").strip().lower()
    if not raw:
        return ""

    tokens: list[str] = []
    if re.match(r"^[\^!#+]+[^+]+$", raw):
        prefix_tokens: list[str] = []
        key_start = 0
        for index, char in enumerate(raw):
            if char in HOTKEY_MODIFIER_ALIASES:
                prefix_tokens.append(HOTKEY_MODIFIER_ALIASES[char])
                key_start = index + 1
                continue
            break
        key_token = raw[key_start:].strip()
        tokens = prefix_tokens + ([key_token] if key_token else [])
    else:
        normalized_separators = re.sub(r"\s*\+\s*", "+", raw)
        tokens = [token for token in normalized_separators.split("+") if token.strip()]

    if not tokens:
        return ""

    modifiers: list[str] = []
    primary = ""
    for token in tokens:
        normalized = _normalize_hotkey_token(token)
        if not normalized:
            continue
        if normalized in HOTKEY_MODIFIER_ORDER:
            if normalized not in modifiers:
                modifiers.append(normalized)
            continue
        if primary:
            return ""
        primary = normalized

    if not primary:
        return ""

    ordered_modifiers = [modifier for modifier in HOTKEY_MODIFIER_ORDER if modifier in modifiers]
    return "+".join([*ordered_modifiers, primary])


def normalize_hotkey_value(value: str | None, *, fallback: str = "") -> str:
    normalized = _normalize_hotkey_value_core(value)
    if normalized:
        return normalized
    if fallback:
        return _normalize_hotkey_value_core(fallback)
    return ""


def app_hotkey_items(settings: Settings) -> tuple[dict[str, str], ...]:
    return tuple(
        {
            "field": field,
            "label": APP_HOTKEY_LABELS[field],
            "value": normalize_hotkey_value(getattr(settings, field, ""), fallback=DEFAULT_APP_HOTKEYS[field]),
            "default": DEFAULT_APP_HOTKEYS[field],
        }
        for field in APP_HOTKEY_FIELDS
    )


def launcher_hotkey_items(settings: Settings) -> tuple[dict[str, str], ...]:
    return tuple(
        {
            "field": field,
            "label": LAUNCHER_HOTKEY_LABELS[field],
            "value": normalize_hotkey_value(getattr(settings, field, ""), fallback=DEFAULT_LAUNCHER_HOTKEYS[field]),
            "default": DEFAULT_LAUNCHER_HOTKEYS[field],
        }
        for field in LAUNCHER_HOTKEY_FIELDS
    )


def hotkey_items(settings: Settings) -> tuple[dict[str, str], ...]:
    return app_hotkey_items(settings) + launcher_hotkey_items(settings)


def hotkey_conflicts(settings: Settings) -> dict[str, tuple[str, ...]]:
    conflicts: dict[str, list[str]] = {}
    for item in hotkey_items(settings):
        conflicts.setdefault(item["value"], []).append(item["field"])
    return {
        hotkey: tuple(fields)
        for hotkey, fields in conflicts.items()
        if hotkey and len(fields) > 1
    }


def _normalize_configured_hotkeys(settings: Settings) -> None:
    for field in APP_HOTKEY_FIELDS:
        setattr(
            settings,
            field,
            normalize_hotkey_value(
                getattr(settings, field, ""),
                fallback=DEFAULT_APP_HOTKEYS[field],
            ),
        )
    for field in LAUNCHER_HOTKEY_FIELDS:
        setattr(
            settings,
            field,
            normalize_hotkey_value(
                getattr(settings, field, ""),
                fallback=DEFAULT_LAUNCHER_HOTKEYS[field],
            ),
        )


def normalize_audio_profile_name(value: str | None) -> str:
    return " ".join((value or "").strip().split())[:40]


def snapshot_audio_profile(settings: Settings) -> dict[str, object]:
    profile: dict[str, object] = {}
    for key in AUDIO_PROFILE_SETTING_KEYS:
        profile[key] = getattr(settings, key)
    return profile


def normalize_audio_profiles(profiles: object) -> dict[str, dict[str, object]]:
    if not isinstance(profiles, dict):
        return {}
    normalized: dict[str, dict[str, object]] = {}
    for raw_name, raw_values in profiles.items():
        name = normalize_audio_profile_name(str(raw_name))
        if not name or not isinstance(raw_values, dict):
            continue
        values: dict[str, object] = {}
        for key in AUDIO_PROFILE_SETTING_KEYS:
            if key in raw_values:
                values[key] = setting_value(key, raw_values[key])
        if values:
            normalized[name] = values
    return normalized


def apply_audio_profile(settings: Settings, profile: dict[str, object]) -> None:
    for key in AUDIO_PROFILE_SETTING_KEYS:
        if key not in profile:
            continue
        current = getattr(settings, key)
        value = profile[key]
        if isinstance(current, bool):
            setattr(settings, key, bool(value))
        elif isinstance(current, int):
            setattr(settings, key, int(value))
        elif isinstance(current, float):
            setattr(settings, key, float(value))
        else:
            setattr(settings, key, str(value))
    settings.audio_preset = DEFAULT_AUDIO_PRESET


def resolve_llm_model(settings: Settings) -> str:
    profile = normalize_llm_profile_value(settings.llm_profile)
    if profile in LLM_PROFILE_MODELS:
        return LLM_PROFILE_MODELS[profile]
    custom = (settings.llm_model or "").strip()
    return custom or DEFAULT_LLM_MODEL


NUMERIC_RANGES = {
    "sample_rate": (8000, 192000),
    "channels": (1, 2),
    "input_gain": (0, 30),
    "noise_gate_threshold": (0, 1),
    "trim_threshold": (0, 1),
    "max_record_seconds": (1, 1800),
    "min_record_seconds": (0, 30),
    "auto_stop_silence_seconds": (0.05, 60),
    "always_listen_preroll_seconds": (0, 10),
    "voice_trigger_min_rms": (0, 1),
    "voice_trigger_ratio": (0.1, 100),
    "voice_trigger_consecutive_blocks": (1, 100),
    "llm_timeout_seconds": (0.5, 300),
}


def setting_value(key: str, raw, *, strict: bool = False):
    default = getattr(Settings(), key)
    if isinstance(default, bool):
        return raw if type(raw) is bool else default
    if isinstance(default, str):
        return raw if isinstance(raw, str) and "\x00" not in raw and len(raw) <= 8192 else default
    if key == "audio_profiles":
        return normalize_audio_profiles(raw)
    low, high = NUMERIC_RANGES[key]
    try:
        if isinstance(raw, bool) or isinstance(default, int) and isinstance(raw, float) and not raw.is_integer():
            raise ValueError
        result = type(default)(raw)
        if math.isfinite(result) and low <= result <= high:
            return result
    except (TypeError, ValueError, OverflowError):
        pass
    if strict:
        raise ValueError(f"{key} 항목에 {low} ~ {high} 범위의 숫자를 입력하세요.")
    return default


def load_settings() -> Settings:
    ensure_runtime_paths()
    if not SETTINGS_PATH.exists():
        settings = Settings()
        save_settings(settings)
        return settings
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError
    except (ValueError, RecursionError):
        # Preserve the exact original instead of silently resetting a corrupt file.
        recovery = SETTINGS_PATH.with_suffix(f".invalid-{uuid4().hex}.json")
        SETTINGS_PATH.rename(recovery)
        settings = Settings()
        save_settings(settings)
        return settings
    allowed = Settings.__dataclass_fields__
    settings = Settings(**{k: setting_value(k, v) for k, v in data.items() if k in allowed})
    settings.audio_preset = normalize_audio_preset_value(settings.audio_preset)
    settings.language = normalize_language_value(settings.language)
    settings.llm_profile = normalize_llm_profile_value(settings.llm_profile)
    settings.output_mode = normalize_output_mode_value(settings.output_mode)
    _normalize_configured_hotkeys(settings)
    settings.selected_audio_profile = normalize_audio_profile_name(settings.selected_audio_profile)
    return settings


def save_settings(settings: Settings) -> None:
    ensure_runtime_paths()
    _normalize_configured_hotkeys(settings)
    write_text(SETTINGS_PATH, json.dumps(asdict(settings), indent=2, allow_nan=False) + "\n", overwrite=True)
