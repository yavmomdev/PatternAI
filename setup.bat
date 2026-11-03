@echo off
title PatternAI setup
rem One-time setup. Uses its own environment (.cm-venv) and writes everything to setup.log
cd /d "%~dp0"
set LOG=setup.log
echo Setup started > %LOG%

echo [1/6] Creating environment...
if exist .cm-venv\Scripts\python.exe goto :haveenv

rem --- find a Python 3.10-3.13 on this PC ---
where py >nul 2>&1 && (py -3 -m venv .cm-venv >> %LOG% 2>&1 & goto :checkenv)
where python >nul 2>&1 && (python -m venv .cm-venv >> %LOG% 2>&1 & goto :checkenv)
if exist "%USERPROFILE%\Python312\python.exe" ("%USERPROFILE%\Python312\python.exe" -m venv .cm-venv >> %LOG% 2>&1 & goto :checkenv)
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" ("%LOCALAPPDATA%\Programs\Python\Python312\python.exe" -m venv .cm-venv >> %LOG% 2>&1 & goto :checkenv)
if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" ("%LOCALAPPDATA%\Programs\Python\Python313\python.exe" -m venv .cm-venv >> %LOG% 2>&1 & goto :checkenv)
echo Could not find Python on this PC. >> %LOG%
goto :fail

:checkenv
if not exist .cm-venv\Scripts\python.exe goto :fail

:haveenv
set PY=.cm-venv\Scripts\python.exe

echo [2/6] Installing dependencies - this takes a minute or two...
%PY% -m pip install --upgrade pip >> %LOG% 2>&1
%PY% -m pip install -r requirements.txt >> %LOG% 2>&1 || goto :fail

echo [3/6] Downloading every card and skin from the wiki (about 1,200 images)...
%PY% -m cardmatcher scrape --index >> %LOG% 2>&1 || goto :fail

echo [4/6] Building the card index - about 20 seconds...
%PY% -m cardmatcher build >> %LOG% 2>&1 || goto :fail

echo [5/6] Building PatternAI.exe (the app with the PatternAI icon)...
set CSC=
for %%D in ("%WINDIR%\Microsoft.NET\Framework64\v4.0.30319" "%WINDIR%\Microsoft.NET\Framework\v4.0.30319") do if exist "%%~D\csc.exe" if not defined CSC set "CSC=%%~D\csc.exe"
if defined CSC "%CSC%" /nologo /target:winexe /win32icon:assets\patternai.ico /out:PatternAI.exe launcher.cs >> %LOG% 2>&1
if not exist PatternAI.exe echo Could not build PatternAI.exe - PatternAI.bat still works. (see setup.log)

echo [6/6] Shortcuts
echo.
choice /c YN /n /m "Add PatternAI shortcuts (with the logo) to the Desktop and Start menu? [Y/N] "
if errorlevel 2 goto :noshortcuts
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0make_shortcuts.ps1" >> %LOG% 2>&1
echo Shortcuts added.
echo.
echo Setup finished. Open the quiz in Roblox, then start "PatternAI" from your Desktop or Start menu (or PatternAI.bat).
goto :done

:noshortcuts
echo Skipped. You can add them later by double-clicking make_shortcuts.ps1 (right-click ^> Run with PowerShell).
echo.
echo Setup finished. Open the quiz in Roblox, then double-click PatternAI.bat.

:done
pause
exit /b 0

:fail
echo.
echo FAILED. The error is at the end of setup.log - tell Claude, or paste the last lines of it.
echo.
powershell -NoProfile -Command "Get-Content setup.log -Tail 15"
echo.
pause
exit /b 1
