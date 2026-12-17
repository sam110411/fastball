@echo off
rem Repacks the downloaded card pictures for the game, without downloading anything.
rem   repack-card-art.bat        512 x 512 (sharper, the default)
rem   repack-card-art.bat 256    256 x 256 (show26-pc's size, a quarter of the memory)
rem It also writes content\PPSA30630\card-art\sizes.txt: the shapes of the downloaded pictures.
cd /d "%~dp0"
set PY=python\python.exe
set SIZE=%1
if "%SIZE%"=="" set SIZE=512
"%PY%" get_pillow.py
if errorlevel 1 (
  echo Pillow could not be installed.
  pause
  exit /b 1
)
"%PY%" pack_card_art.py "..\game\romfs\FRONTEND\STATS" --size %SIZE%
echo Done. Start the game: the server puts the repacked pictures into the game's cache.
pause
