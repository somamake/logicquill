@echo off
rem Prepares LogicQuill: checks Python, puts draw.io into drawio\, says whether Icarus Verilog is missing.
rem Installs nothing outside this folder (except logicquill.cmd of --command) and never asks for administrator rights. Options: install.bat --help
setlocal
set "here=%~dp0"
rem Python 3.9 or later: the launcher py (python.org), else python.
set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>&1 && set "PY=python"
if not defined PY goto nopython
%PY% "%here%install.py" %*
exit /b %errorlevel%
:nopython
echo Python 3.9 or later is needed. Install it with: 1>&2
echo   winget install Python.Python.3.13   (or from https://www.python.org/downloads/) 1>&2
echo and open a new terminal. 1>&2
exit /b 1
