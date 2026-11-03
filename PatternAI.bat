@echo off
title PatternAI
cd /d "%~dp0"
if not exist .cm-venv\Scripts\python.exe (echo Run setup.bat first. & pause & exit /b 1)
.cm-venv\Scripts\python.exe -m cardmatcher live
echo.
echo The matcher stopped. Scroll up for the error.
pause
