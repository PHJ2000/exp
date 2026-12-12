@echo off
setlocal
cd /d "%~dp0"
if exist "dist\MeetingBook.exe" (
  "dist\MeetingBook.exe" %*
) else (
  if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m meeting_summary_tool --serve %*
  ) else (
    echo Please install the Python package or unpack the Windows build.
    pause
    exit /b 1
  )
)
