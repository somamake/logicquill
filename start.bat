@echo off
rem Starts LogicQuill and opens it in the browser. Stop it with Ctrl+C.
rem Options go to server.py, e.g. start.bat --port 9000 --projects %USERPROFILE%\work\rtl (--no-open: no browser).
setlocal
set "here=%~dp0"
rem Python 3.9 or later: the launcher py (python.org), else python.
set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>&1 && set "PY=python"
if not defined PY goto unprepared
if not exist "%here%drawio\index.html" if not defined RTL_DRAWIO_DIR goto unprepared
%PY% "%here%server.py" --open %*
exit /b %errorlevel%
:unprepared
echo LogicQuill is not prepared yet: run install.bat first. 1>&2
exit /b 1
