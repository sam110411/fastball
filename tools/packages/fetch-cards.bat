@echo off
rem Downloads MLB The Show 26's public card list (Legends, Flashbacks, programs...) and the card pictures
rem from mlb26.theshow.com / cards.theshow.com into packages\content\PPSA30630\ (show26-pc's card_import26.py
rem and card_art26.py, MIT). Run it from the packages folder with the game closed. Safe to run again: it
rem keeps what it already has and fetches only what is missing.
cd /d "%~dp0"
set PY=python\python.exe
if not exist "%PY%" (
  echo python\python.exe not found: install Fastball with the "Diamond Dynasty" option first.
  pause
  exit /b 1
)
echo === 1/3 card list ===
"%PY%" card_import26.py
if errorlevel 1 (
  echo Card list download failed.
  pause
  exit /b 1
)
echo === 2/3 card pictures (this can take about half an hour; Ctrl+C stops it, run again to resume) ===
"%PY%" card_art26.py
echo === 3/3 packing the pictures for the game ===
"%PY%" get_pillow.py
if errorlevel 1 (
  echo Pillow could not be installed; the pictures are downloaded but not packed.
  pause
  exit /b 1
)
"%PY%" pack_card_art.py "..\game\romfs\FRONTEND\STATS"
echo Done. Start the game: the server puts the packed pictures into the game's cache.
pause
