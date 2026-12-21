@echo off
rem Windows launcher: brain.cmd add "want to explore Inkscape plugins"
setlocal
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 "%~dp0brain" %*
) else (
  python "%~dp0brain" %*
)
exit /b %errorlevel%
