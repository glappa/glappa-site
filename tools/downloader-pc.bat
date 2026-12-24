@echo off
rem === YT.DL auf dem eigenen PC: Doppelklick, dann geht die Downloader-Seite im Browser auf ===
rem Am besten in einen eigenen Ordner legen. Daneben entstehen: app (die Seite, aus dem oeffentlichen Repo),
rem pakete (yt-dlp), dateien (Zwischenlager) und log.txt. Ordner loeschen = alles wieder weg.
setlocal
cd /d "%~dp0"
title YT.DL auf diesem PC
if not defined GLAPPA_REPO set "GLAPPA_REPO=https://github.com/glappa/glappa-site.git"

where git >nul 2>&1 || (echo Es fehlt Git. Einmal in PowerShell:  winget install Git.Git & pause & exit /b 1)

rem Python suchen: am liebsten eins, das Flask und Requests schon hat, sonst das erste brauchbare
rem (nie die abgeschottete Umgebung eines anderen Programms, darum der Vergleich der beiden prefix)
set "PY="
for /f "delims=" %%p in ('where python 2^>nul') do if not defined PY "%%p" -c "import sys,pip,flask,requests; sys.exit(sys.version_info<(3,10) or sys.prefix!=sys.base_prefix)" >nul 2>&1 && set "PY=%%p"
for /f "delims=" %%p in ('where python 2^>nul') do if not defined PY "%%p" -c "import sys,pip; sys.exit(sys.version_info<(3,10) or sys.prefix!=sys.base_prefix)" >nul 2>&1 && set "PY=%%p"
if not defined PY (echo Es fehlt Python 3.10 oder neuer. Einmal in PowerShell:  winget install Python.Python.3.12 & pause & exit /b 1)

if exist "app\.git" (
  git -C app pull -q --ff-only || echo Neueste Fassung nicht erreichbar, ich nehme die vorhandene.
) else (
  echo Hole die Downloader-Seite, nur beim ersten Mal ...
  git clone -q --depth 1 --filter=blob:none --sparse "%GLAPPA_REPO%" app || (echo Das hat nicht geklappt. Ist das Internet an? & pause & exit /b 1)
  git -C app sparse-checkout set --no-cone /home/app.py /home/pinterest.py /tools/downloader-pc.py
)
"%PY%" "app\tools\downloader-pc.py" "%CD%"
if errorlevel 1 pause
