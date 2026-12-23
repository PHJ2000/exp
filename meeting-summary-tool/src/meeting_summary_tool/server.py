"""개인 PC에 바인딩한 로컬 웹 앱. 경로, 회의 내용과 세션 키를 접근 로그에 남기지 않는다."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import secrets
import sqlite3
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from urllib.parse import unquote

from .collection import LIMIT as MAX_BACKUP
from .collection import export_library, restore_library
from .evidence import find_missing, inspect_record
from .io.imports import AUDIO_TYPES, import_text
from .io.output_writer import markdown, task_agenda, task_csv
from .models import AudioInput
from .records import clean_record, date_value, extract, regenerate, text
from .store import Conflict, Library, Missing
from .stt.transcribe import TranscriptionError, transcribe_audio

ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/transfer.js": ("transfer.js", "text/javascript"),
    "/library.js": ("library.js", "text/javascript"),
    "/ui.js": ("ui.js", "text/javascript"),
    "/api.js": ("api.js", "text/javascript"),
    "/draft.js": ("draft.js", "text/javascript"),
    "/recording.js": ("recording.js", "text/javascript"),
    "/evidence.js": ("evidence.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
    "/icon.svg": ("icon.svg", "image/svg+xml"),
}
MAX_AUDIO = 128 * 1024 * 1024
MAX_JSON = 12 * 1024 * 1024


def parse_metadata(params):
    attendees = text(params.get("attendees", ""), 4000)
    title = text(params.get("title", ""), 160, required=True)
    day = date_value(params.get("date"))
    return AudioInput(
        Path("local.txt"),
        title,
        day,
        [x.strip() for x in attendees.split(",") if x.strip()],
        text(params.get("notes", ""), 12000, multiline=True),
    )


class Book(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, args):
        self.library = Library(args.workspace or Path.home() / "MeetingBook")
        self.token = secrets.token_urlsafe(32)
        self.audio = threading.Lock()
        self.model = args.whisper_model
        self.offline = args.offline
        self.ollama = args.summary_model if args.summary_provider == "ollama" else None
        self.language = args.language
        super().__init__(("127.0.0.1", args.port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.host

    def call(self, params):
        if not isinstance(params, dict):
            raise ValueError("요청 형식이 잘못되었습니다.")
        task = params.get("action")
        uid = params.get("id")
        if task == "list":
            return {
                "items": self.library.list(),
                "ollama": bool(self.ollama),
                "offline": self.offline,
                "audio": bool(importlib.util.find_spec("faster_whisper")),
                "language": self.language,
            }
        if task == "task_csv":
            return {"file": task_csv(self.library.selected_tasks(params.get("rows")))}
        if task == "task_agenda":
            rows = self.library.selected_tasks(params.get("rows"))
            return {"file": task_agenda(rows, params.get("today"))}
        if task == "create":
            meta = parse_metadata(params)
            name = text(params.get("filename", "input.txt"), 255)
            doc = import_text(params.get("body"), name)
            return self.library.create(extract(meta, doc, ollama=self.ollama))
        if task == "import":
            return self.library.create(params.get("doc"))
        if task == "regenerate":
            return {"doc": regenerate(params.get("doc"), ollama=self.ollama)}
        if task == "evidence":
            record = clean_record(params.get("doc"))
            return {**inspect_record(record), "missing": find_missing(record)}
        if task == "markdown":
            return {
                "file": markdown(
                    params.get("doc"), include_transcript=params.get("full") is True
                )
            }
        if not isinstance(uid, str) or not re.fullmatch("[a-f0-9]{32}", uid):
            raise ValueError("올바른 회의를 선택하세요.")
        if task == "read":
            return self.library.read(uid)
        return self.library.change(uid, params.get("rev"), task, params.get("doc"))


class Handler(BaseHTTPRequestHandler):
    server: Book
    timeout = 30

    def log_message(self, *args):
        return

    def send_body(self, payload, code=200, content_type="application/json"):
        data = (
            payload
            if isinstance(payload, bytes)
            else json.dumps(payload, ensure_ascii=False).encode()
        )
        self.send_response(code)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; media-src blob:; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def fail(self, code, reason):
        self.send_body({"error": reason}, code)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.fail(403, "로컬 주소로 접속하세요.")
        if self.path not in ASSETS:
            return self.fail(404, "파일을 찾을 수 없습니다.")
        name, mime = ASSETS[self.path]
        self.send_body(
            files("meeting_summary_tool").joinpath("web", name).read_bytes(),
            content_type=mime,
        )

    def receive(self, size):
        expected = size
        data = bytearray()
        while expected > 0:
            block = self.rfile.read(min(65536, expected))
            if not block:
                raise ValueError("업로드가 중단되었습니다.")
            expected -= len(block)
            data.extend(block)
        return data

    def do_POST(self):
        try:
            self.post()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return

    def post(self):
        if (
            self.headers.get("Host") != self.server.host
            or self.headers.get("Origin") != self.server.origin
            or not secrets.compare_digest(
                self.server.token.encode(), self.headers.get("X-Book-Key", "").encode()
            )
        ):
            return self.fail(403, "앱을 실행한 터미널의 주소로 다시 여세요.")
        collection = self.path == "/collection"
        if not collection and self.path not in ("/api", "/audio"):
            return self.fail(404, "지원하지 않는 요청입니다.")
        length = self.headers.get("Content-Length", "")
        audio = self.path == "/audio"
        if (
            not re.fullmatch("[0-9]{1,10}", length)
            or self.headers.get("Transfer-Encoding") is not None
        ):
            return self.fail(400, "파일 크기를 확인할 수 없습니다.")
        size = int(length)
        if collection and not 0 < size <= MAX_BACKUP:
            return self.fail(413, "64 MiB 이내의 전체 백업 파일을 선택하세요.")
        if not collection and not 0 < size <= (MAX_AUDIO if audio else MAX_JSON):
            return self.fail(
                413, "파일이 비었거나 너무 큽니다. 음성은 128 MiB까지 지원합니다."
            )
        try:
            if collection:
                if self.headers.get_content_type() != "application/octet-stream":
                    return self.fail(415, "회의첩 전체 백업 파일을 선택하세요.")
                result = restore_library(
                    self.server.library, self.receive(size), self.headers.get("X-Book-Review")
                )
            elif audio:
                result = self.upload(size)
            else:
                if self.headers.get_content_type() != "application/json":
                    return self.fail(415, "JSON 요청만 지원합니다.")
                params = json.loads(self.receive(size))
                if params == {"action": "export_library"}:
                    return self.send_body(
                        export_library(self.server.library), content_type="application/x-ndjson"
                    )
                result = self.server.call(params)
        except Conflict as exc:
            return self.fail(409, str(exc))
        except Missing as exc:
            return self.fail(404, str(exc))
        except TranscriptionError as exc:
            return self.fail(422, str(exc))
        except (UnicodeError, RecursionError, OverflowError, json.JSONDecodeError):
            return self.fail(400, "파일이 손상되었거나 형식이 잘못되었습니다.")
        except ValueError as exc:
            return self.fail(400, str(exc))
        except (OSError, sqlite3.Error):
            return self.fail(503, "저장 공간과 데이터 폴더 권한을 확인하세요.")
        except Exception:
            return self.fail(
                500, "회의를 처리하지 못했습니다. 원본과 입력 형식을 확인하세요."
            )
        self.send_body(result)

    def upload(self, size):
        ext = self.headers.get("X-Media-Suffix", "").lower()
        if ext not in AUDIO_TYPES:
            raise ValueError("지원하는 녹음 파일을 사용하세요.")
        language = self.headers.get("X-Language", self.server.language)
        if language not in ("ko", "en", "auto"):
            raise ValueError("언어를 다시 선택하세요.")
        metadata = json.loads(unquote(self.headers.get("X-Metadata", "{}")))
        if not isinstance(metadata, dict):
            raise ValueError("회의 정보를 확인하세요.")
        meta = parse_metadata(metadata)
        if not self.server.audio.acquire(blocking=False):
            raise TranscriptionError(
                "다른 녹음을 전사하고 있습니다. 잠시 후 다시 시도하세요."
            )
        try:
            with tempfile.TemporaryDirectory(prefix="meetingbook-") as tmp:
                path = Path(tmp) / ("input" + ext)
                with path.open("xb") as out:
                    while size > 0:
                        block = self.receive(min(size, 65536))
                        out.write(block)
                        size -= len(block)
                doc = transcribe_audio(
                    path,
                    model_name=self.server.model,
                    offline=self.server.offline,
                    language=language,
                )
            return self.server.library.create(
                extract(meta, doc, ollama=self.server.ollama)
            )
        finally:
            self.server.audio.release()


def serve(args):
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    if args.offline:
        os.environ["HF_HUB_OFFLINE"] = "1"
    with Book(args) as http:
        url = f"{http.origin}/#{http.token}"
        print(
            f"회의첩을 이 PC에서 열었습니다.\n{url}\n종료는 Ctrl+C입니다. 이 주소를 공유하지 마세요.",
            flush=True,
        )
        if not args.no_browser:
            webbrowser.open(url)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0
