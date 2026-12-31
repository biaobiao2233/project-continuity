@echo off
setlocal
if "%~1"=="" goto current
python -I -B -X utf8 "%USERPROFILE%\.agents\skills\project-workbench\scripts\continuity.py" resume "%~1"
exit /b %errorlevel%
:current
python -I -B -X utf8 "%USERPROFILE%\.agents\skills\project-workbench\scripts\continuity.py" resume
exit /b %errorlevel%
