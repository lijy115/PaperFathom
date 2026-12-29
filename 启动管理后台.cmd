@echo off
setlocal
pushd "%~dp0" || exit /b 1
if exist ".venv\Scripts\python.exe" (
  set "PF_PY=.venv\Scripts\python.exe"
) else (
  set "PF_PY=python"
)
"%PF_PY%" -B -c "import sys; sys.exit(sys.version_info < (3,10))" 2>nul
if errorlevel 1 (
  echo PaperFathom Admin requires Python 3.10 or later.
  pause
  popd
  exit /b 1
)
"%PF_PY%" -B -m paperfathom board serve %*
set "PF_RC=%errorlevel%"
if not "%PF_RC%"=="0" pause
popd
exit /b %PF_RC%
