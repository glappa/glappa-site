@echo off
rem === YT.DL ueber die eigene Leitung: einmal einrichten (Windows 10/11, ohne Admin) ===
rem Bekommt man auf https://home.glappa.de:8080/ . Holt Python von nuget.org (geprueft), den Rest macht
rem tools/yt-dl-helfer.py aus https://github.com/glappa/glappa-site . Alles liegt in einem Ordner:
rem %LOCALAPPDATA%\GlappaDownloader . Entfernen: auf der Webseite, oder helfer.py --entfernen.
setlocal
title YT.DL einrichten
set "ORDNER=%LOCALAPPDATA%\GlappaDownloader"
set "SYS=%SystemRoot%\System32"
set "PYTHONHOME="
set "PYTHONPATH="
if not defined GLAPPA_QUELLE set "GLAPPA_QUELLE=https://raw.githubusercontent.com/glappa/glappa-site/main"
echo.
echo   YT.DL wird eingerichtet. Das dauert ein bis zwei Minuten.
echo   Dieses Fenster geht am Ende von selbst zu.
echo.
md "%ORDNER%" 2>nul
cd /d "%ORDNER%" || goto fehler

if exist python\tools\pythonw.exe goto helfer
echo [1/3] Python, etwa 15 MB ...
"%SYS%\curl.exe" -fsSL --retry 3 -o python.zip https://api.nuget.org/v3-flatcontainer/python/3.12.10/python.3.12.10.nupkg || goto fehler
"%SYS%\certutil.exe" -hashfile python.zip SHA256 | "%SYS%\findstr.exe" /i /x "0eb85c2dfccccf1b17352de4c397f69194035b7d37149eacc16f1147d93de3b8" >nul || goto fehler
rd /s /q python 2>nul
md python
"%SYS%\tar.exe" -xf python.zip -C python || goto fehler
del python.zip

:helfer
"%SYS%\curl.exe" -fsSL --retry 3 -o helfer.py "%GLAPPA_QUELLE%/tools/yt-dl-helfer.py" || goto fehler
python\tools\python.exe helfer.py --einrichten || goto fehler
"%SYS%\timeout.exe" /t 6 /nobreak >nul 2>&1
exit /b 0

:fehler
echo.
echo   Das hat nicht geklappt. Ist das Internet an? Dann die Datei einfach nochmal oeffnen.
echo   Schon Geladenes bleibt liegen.
pause
exit /b 1
