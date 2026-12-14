# 회의첩

녹음, 자막, 회의 메모를 이 PC에서 회의록과 할 일로 정리합니다. 브라우저를 열어 **예제 채우기 → 초안 만들기**를 누르면 회원 가입, 녹음, 모델 다운로드 없이 발언별 근거와 담당자, 기한을 확인할 수 있습니다.

## 시작

| 준비한 파일 | 실행 |
| --- | --- |
| Windows 64비트 시험용 묶음 | 압축을 풀고 `run_meetingbook.bat` 실행. 종료할 때 열린 터미널에서 Ctrl+C |
| `meeting-book.pyz` | Python 3.11 이상에서 `python meeting-book.pyz` 실행 |
| 소스 | 아래 명령을 `meeting-summary-tool` 폴더에서 실행 |

~~~sh
python -m venv .venv
# Windows PowerShell
.venv\Scripts\python.exe -m pip install .
.venv\Scripts\python.exe -m meeting_summary_tool --serve
# Linux / macOS
.venv/bin/python -m pip install .
.venv/bin/python -m meeting_summary_tool --serve
~~~

웹 화면은 `127.0.0.1`에서 실행됩니다. 브라우저가 열리지 않으면 실행한 터미널의 주소 전체를 같은 PC의 브라우저에 붙여 넣으세요. 주소에는 실행할 때마다 달라지는 접근 키가 포함됩니다. 공유하거나 외부에 포트를 공개하지 마세요. 브라우저 탭을 닫아도 서버는 터미널에서 종료할 때까지 실행됩니다.

## 회의록 작성

1. 회의 제목과 날짜를 입력하고 발언 원문을 붙여 넣거나 파일을 선택합니다. `[01:05] 소라: 내일까지 초안을 보낼게요.`처럼 한 줄에 한 발언을 쓰면 시각과 화자도 들어갑니다. [텍스트 예제](./samples/launch.txt)를 열어 볼 수 있습니다.
2. **초안 만들기**를 누르면 SQLite에 새 회의를 만듭니다. 원문에서 핵심 문장을 최대 네 개 고르고, 결정 표현과 후속 작업을 찾아 근거 번호를 붙입니다. 질문과 보류 표현은 제외합니다. 한국어와 영어의 일부 표현을 인식하며 문맥에 따라 누락 또는 오분류가 생길 수 있습니다.
3. 각 항목 아래 **발언 번호**를 누르면 해당 발언이 보입니다. 원문과 요약을 수정하고 담당자와 기한을 확인하세요. 기한은 회의 날짜가 기준입니다. ‘금요일까지’는 당일을 포함한 가장 가까운 금요일, ‘다음 주 금요일’은 다음 월요일에 시작하는 주의 금요일입니다.
4. 화자 이름 일괄 수정은 일치하는 참석자와 담당자도 바꿉니다. 자동 화자 분리나 실명 추론은 하지 않습니다. 원문을 고친 뒤 **원문으로 다시 정리**를 실행하면 기존 항목과 완료 상태를 새로 생성합니다. 직전 편집본은 같은 화면에서 되돌릴 수 있으므로 큰 변경 전 JSON 백업을 권합니다.
5. 변경 사항은 자동 저장됩니다. ‘저장됨’을 확인한 뒤 닫으세요. 동시에 편집한 두 탭 중 나중에 저장한 탭은 충돌 안내가 표시됩니다. **내 편집본 백업**으로 사본을 받은 뒤 다시 열거나 새 회의로 복원하세요.
6. 검토를 마치면 **검토 완료**로 표시합니다. **할 일**에서 기한 지남, 완료, 미완료로 구분하고 담당자 이름을 검색할 수 있습니다. 보관한 회의는 할 일에서 빠지며 보관함에서 복원하거나 영구 삭제할 수 있습니다.

### 현재 발언으로 근거 대조하기

회의 요약 아래의 **근거 대조**를 누르면 현재 편집본의 요약 각 줄, 결정, 할 일을 발언과 비교합니다. 로컬에서 실행하며 원문을 외부로 보내지 않습니다. 결과는 편집하면 접히고 다시 검사할 때 새로 계산합니다.

- **문장 일치**는 공백을 정리한 문장 전체가 원문에 있다는 뜻입니다. 결정의 유효성이나 발언 내용의 진위는 사람이 판단합니다. 직접 줄여 쓴 문장도 확인 대상으로 표시됩니다.
- 같은 문장이 여러 발언에 있고 연결을 확정할 수 없으면 앞 5곳을 표시합니다. 기존 발언과 문장이 달라졌다면 전체 Markdown에서도 오래된 연결을 빼고 **확인 필요**를 남깁니다.
- 담당자, 기한과 발언 번호는 원문 옆의 제안을 보고 **반영**을 눌러 하나씩 수정합니다. 완료 체크와 다른 입력은 유지합니다. 직전 수정은 **되돌리기**로 복구할 수 있습니다. 검토 완료 표시도 다시 확인하세요.
- 한 문장에 날짜가 두 개이거나 담당자가 여러 명이면 자동 제안을 비워 둘 수 있습니다. 로컬 모델이 문장 일부만 인용하거나 담당자와 날짜를 다른 문장에서 가져왔을 때 해당 항목 또는 값을 제외합니다. 요약이 원문과 다르면 문장을 발췌한 초안으로 대체합니다.

## 파일과 모델

- 텍스트는 UTF-8 TXT, MD, SRT, WebVTT, Voicepad 자막 JSON을 지원합니다. 입력은 최대 2 MiB, 10,000개 발언, 발언당 12,000자입니다. 회의 JSON 본문은 최대 6 MiB이고 결정과 할 일은 각각 최대 200개를 추출합니다.
- Windows 시험용 실행 파일에는 음성 처리 라이브러리가 들어 있습니다. 소스와 pyz에서 음성을 쓰려면 실행에 사용할 가상환경에서 `python -m pip install ".[audio]"` 또는 `python -m pip install faster-whisper numpy`로 준비하세요.
- WAV, MP3, M4A, FLAC, AAC, OGG, OPUS, MP4, MOV, WebM의 첫 오디오 트랙을 처리합니다. 웹 업로드는 128 MiB, 녹음은 최대 2시간입니다. CPU에서 기본 `small` 모델로 약 5분씩 나누며 경계나 무음 부근에서 인식 오류가 생길 수 있습니다.
- 처음에는 모델을 다운로드합니다. 이미 받은 모델을 쓰려면 `--offline`과 `--whisper-model`에 모델 이름이나 CTranslate2 폴더를 지정하세요. 향후 전사에도 같은 시작 옵션을 사용하세요.
- 기본값은 인터넷이 필요 없는 원문 발췌입니다. `--summary-provider ollama --summary-model 모델명`을 명시한 경우에만 회의 제목, 날짜, 발언과 언어를 `http://127.0.0.1:11434/api/chat`으로 보냅니다. Ollama 측의 모델 설정과 처리 방식을 별도로 확인하세요. 24,000자를 넘는 요청, 연결 오류와 잘못된 응답은 원문 발췌로 전환합니다. 이 경우 화면에 사유가 표시됩니다. `--offline`은 Whisper 다운로드를 막는 옵션입니다. 외부 요약 API를 호출하는 옵션은 없습니다.

## 보관과 내보내기

웹 회의록은 사용자 홈의 `MeetingBook/meetings.sqlite3`에 평문으로 저장됩니다. `--workspace`로 전용 폴더를 지정할 수 있습니다. 해당 폴더와 브라우저를 다른 사용자와 공유하지 마세요. 업로드한 음성은 임시 파일로 처리하고 전사 후 정리합니다. 비정상 종료 시 임시 사본이 남을 수 있습니다. 녹음 원본은 변경하지 않습니다.

- 공유용 Markdown에는 요약, 참석자, 메모, 결정 사항과 할 일이 들어갑니다. 인용된 발언과 개인정보가 남을 수 있으므로 직접 검토한 뒤 공유하세요.
- 전체 Markdown에는 발언 원문과 근거 링크가 추가됩니다.
- JSON 백업에는 다시 편집할 수 있는 회의 한 건을 담습니다. **백업 불러오기**는 원본을 유지하고 새 항목을 만듭니다. 전체 저장소를 보존하려면 앱을 종료한 뒤 저장소 폴더를 별도 위치에 복사하세요.

## 터미널로 파일 처리

~~~sh
python -m meeting_summary_tool --input samples/launch.txt --title "첫 공개 준비" --date 2026-12-14 --output-dir ./outputs --json
python -m meeting_summary_tool --input meeting.wav --language ko --whisper-model small --offline --json
python -m meeting_summary_tool --serve --no-browser --workspace ./private --port 0
~~~

터미널 처리 결과는 기본적으로 사용자 홈의 `MeetingBook/exports`에 저장됩니다. 같은 이름이 있으면 번호를 붙입니다. 터미널에서 만든 JSON을 화면의 **백업 불러오기**로 가져올 수 있습니다. `--summary-provider mock`은 개발 중 응답 모양만 확인하는 테스트 옵션입니다.

## 빌드와 검증

~~~sh
python -m pip install -e .
python -m unittest discover -v
python scripts/package.py
# Windows Python 3.12 x64에서 음성 포함 단일 실행 파일
python -m pip install ".[audio]" pyinstaller
python scripts/package.py --windows
# 선택 사항. Node.js가 있는 환경에서 pyz 브라우저 회귀 검사
npm install --no-save --no-package-lock playwright@1.66.0
npx playwright install chromium
node tests/browser.cjs
~~~

`PYTHON` 환경 변수로 테스트용 Python 경로를, `CHROME_CHANNEL=chrome`으로 이미 설치된 Chrome을 선택할 수 있습니다. Windows 빌드는 서명하지 않은 시험판입니다. Wine에서 Windows용 Python, 패키징된 실행 파일, 브라우저, 합성 음성으로 검증했습니다. 실제 Windows 설치와 새 모델 다운로드, 실제 Ollama 응답 품질은 별도 확인이 필요합니다. [초기 기획](./docs/initial-plan.md)과 기존 설계 문서는 이전 단계의 기록입니다.

### Windows 실행본과 함께 보관할 고지문

음성 기능을 포함한 빌드에서는 `dist/notices` 폴더와 `build-environment.json`에 빌드 환경의 고지문과 패키지 목록을 모읍니다. 실행 파일과 함께 배포하세요. 원문이 없는 Windows 패키지 두 개는 [CTranslate2 4.9.2](https://github.com/OpenNMT/CTranslate2/blob/v4.9.2/LICENSE)와 [tokenizers 0.23.3](https://github.com/huggingface/tokenizers/blob/v0.23.3/LICENSE)의 배포 태그를 사용했습니다. 다른 버전으로 빌드할 때는 출력 목록과 해당 버전의 고지문을 다시 확인하세요. 전용 가상환경을 사용하고 기존 목록이 달라졌다면 이전 폴더를 보관한 뒤 새 경로에 `python scripts/release_notices.py dist/notices`로 수집합니다. 음성 모델, 네이티브 라이브러리와 외부 배포 권한은 별도 확인이 필요합니다.
