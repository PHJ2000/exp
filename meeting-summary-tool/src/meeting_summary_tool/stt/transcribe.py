"""마이크에 접근하지 않고 오디오 파일을 구간별로 전사한다."""

from __future__ import annotations

import threading
from pathlib import Path

from ..io.audio_loader import resolve_audio_path
from ..io.imports import AUDIO_TYPES
from ..models import TranscriptDocument, TranscriptSegment

SAMPLE_RATE = 16000


class TranscriptionError(RuntimeError):
    pass


def _load_whisper_model(model_name, device, compute_type, offline=False):
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise TranscriptionError(
            "오디오 전사 기능을 설치해 주세요. 텍스트와 자막은 바로 사용할 수 있습니다."
        ) from exc
    try:
        return WhisperModel(
            model_name,
            device=device,
            compute_type=compute_type,
            local_files_only=offline,
        )
    except Exception as exc:
        raise TranscriptionError(
            "모델을 열 수 없습니다. 모델 폴더와 오프라인 옵션을 확인하세요."
        ) from exc


class Cancelled(TranscriptionError):
    pass


def _audio_chunks(path: Path, stop: threading.Event, *, chunk_seconds: int = 300):
    """5분씩 나누어 읽고 끝부분의 조용한 구간을 경계로 쓴다."""
    import av
    import numpy as np

    with (
        path.open("rb") as fp,
        av.open(fp, options={"protocol_whitelist": "file"}) as media,
    ):
        if not media.streams.audio:
            raise ValueError("오디오 트랙이 없습니다.")
        track = media.streams.audio[0]
        length = (track.duration or 0) * float(track.time_base or 0) or (
            media.duration or 0
        ) / av.time_base
        resampler = av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)
        pending = []
        count = 0
        start = 0

        def frames():
            for frame in media.decode(track):
                if stop.is_set():
                    raise Cancelled
                frame.pts = None
                yield from resampler.resample(frame)
            yield from resampler.resample(None)

        for packet in frames():
            values = packet.to_ndarray().reshape(-1)
            pending.append(values)
            count += values.size
            if count < chunk_seconds * SAMPLE_RATE:
                continue
            samples = np.concatenate(pending)
            block = SAMPLE_RATE // 20
            span = min(chunk_seconds // 2, 4) * SAMPLE_RATE
            edge = chunk_seconds * SAMPLE_RATE
            cut = edge
            if span:
                levels = np.abs(samples[edge - span : edge].reshape(-1, block)).mean(
                    axis=1
                )
                cut = edge - span + int(levels.argmin()) * block + block // 2
            if start + cut > SAMPLE_RATE * 7200:
                raise TranscriptionError("2시간 이내의 녹음을 선택하세요.")
            yield start, samples[:cut], length
            start += cut
            pending = [samples[cut:].copy()]
            count = pending[0].size
        if start + count > SAMPLE_RATE * 7200:
            raise TranscriptionError("2시간 이내의 녹음을 선택하세요.")
        if count:
            yield start, np.concatenate(pending), length


def transcribe_audio(
    audio_path: str | Path,
    *,
    model_name="small",
    device="cpu",
    compute_type="int8",
    language="ko",
    beam_size=3,
    vad_filter=True,
    offline=False,
) -> TranscriptDocument:
    path = resolve_audio_path(audio_path)
    if not path.is_file():
        raise FileNotFoundError("녹음 파일을 찾을 수 없습니다.")
    if not path.stat().st_size or path.suffix.lower() not in AUDIO_TYPES:
        raise ValueError("녹음 파일의 형식과 크기를 확인해 주세요.")
    model = _load_whisper_model(model_name, device, compute_type, offline)
    rows = []
    duration = 0
    detected = None if language == "auto" else language
    try:
        for start, samples, length in _audio_chunks(path, threading.Event()):
            if length > 7201:
                raise TranscriptionError("2시간 이내의 녹음을 선택하세요.")
            offset = start / SAMPLE_RATE
            duration = offset + len(samples) / SAMPLE_RATE
            raw, info = model.transcribe(
                samples,
                language=detected,
                beam_size=beam_size,
                vad_filter=vad_filter,
                condition_on_previous_text=False,
            )
            for seg in raw:
                if not seg.text.strip():
                    continue
                detected = detected or info.language
                rows.append(
                    TranscriptSegment(
                        text=seg.text.strip(),
                        start_sec=round(offset + seg.start, 3),
                        end_sec=round(min(offset + seg.end, duration), 3),
                    )
                )
                if len(rows) > 10000:
                    raise TranscriptionError(
                        "발언 구간이 10,000개를 초과합니다. 녹음을 나눠 주세요."
                    )
    except TranscriptionError:
        raise
    except Exception as exc:
        raise TranscriptionError(
            "음성을 읽지 못했습니다. 재생 가능한 오디오인지 확인하세요."
        ) from exc
    if not rows:
        raise TranscriptionError(
            "발언을 찾지 못했습니다. 녹음 음량과 언어를 확인하세요."
        )
    return TranscriptDocument(
        path,
        segments=rows,
        full_text="\n".join(s.text for s in rows),
        language=detected or "auto",
        duration_sec=duration,
        model_name="faster-whisper",
        device=device,
    )
