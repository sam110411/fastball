@echo off
rem Downloads MLB The Show 26's public equipment, unlockable, sponsorship and stadium lists and their pictures
rem from mlb26.theshow.com into packages\content\cosmetics\ (fetch_cosmetics.py). Safe to run again.
cd /d "%~dp0"
set PY=python\python.exe
if not exist "%PY%" (
  echo python\python.exe not found: install Fastball with the "Diamond Dynasty" option first.
  pause
  exit /b 1
)
"%PY%" fetch_cosmetics.py
"%PY%" get_pillow.py
"%PY%" match_cosmetics.py "..\game\romfs"
pause
