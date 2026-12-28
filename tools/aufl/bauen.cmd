@echo off
cd /d "%~dp0"
set VS=%ProgramFiles%\Microsoft Visual Studio\2022\Community
if not exist "%VS%" set VS=%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools
call "%VS%\VC\Auxiliary\Build\vcvars32.bat" >nul || exit /b 1
cl /nologo /W3 /wd4244 /O1 /Oi- /GS- /Gs999999 /arch:IA32 /Zl /c /Foaufl.obj aufl.c || exit /b 1
link /nologo /NODEFAULTLIB /ENTRY:start /SUBSYSTEM:WINDOWS,5.01 /OSVERSION:5.1 /MANIFEST:NO /DYNAMICBASE:NO /OUT:..\..\term\aufl.exe aufl.obj kernel32.lib user32.lib gdi32.lib advapi32.lib || exit /b 1
del aufl.obj
echo Fertig.
