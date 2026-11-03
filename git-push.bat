@echo off
rem Commits everything (respecting .gitignore) and pushes to main using your own Git login.
cd /d "%~dp0"
git add -A
git commit -m "Add blurred-card matcher for the Roblox card quiz" -m "pixel-thumbnail matching + RapidOCR + draggable overlay, self-learning from the reveal screen, wiki scraper, installer/launcher. Earlier uv prototype kept in patternai/." -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
git pull --rebase origin main
git push origin main
echo.
echo Done. You can delete git-push.bat now.
pause
