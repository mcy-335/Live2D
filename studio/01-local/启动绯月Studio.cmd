@echo off
cd /d "%~dp0"
node "studio.cjs" %*
if errorlevel 1 pause
