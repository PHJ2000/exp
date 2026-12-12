"""파일로 실행하면 웹 화면을 열고 인수가 있으면 CLI를 실행한다."""

import multiprocessing
import sys

from meeting_summary_tool.cli import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main(sys.argv[1:] or ["--serve"]))
