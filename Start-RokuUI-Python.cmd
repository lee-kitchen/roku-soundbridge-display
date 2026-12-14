@echo off
rem Starts the Python version of the Roku display web UI (http://localhost:8090/, and reachable from your phone on the same network).
rem The first time, it installs the packages the app needs (Pillow, tzdata, mutagen) with pip. Needs Python 3.9+ and an internet connection for that.
rem Any option can follow, e.g.  Start-RokuUI-Python.cmd --port 9000
rem Close this window or press Ctrl+C to stop; the display is released back to the normal Roku screen.
set "PYX=python"
where py >nul 2>nul
if %errorlevel%==0 set "PYX=py -3"
%PYX% -c "import PIL, tzdata, mutagen" >nul 2>nul
if errorlevel 1 (
  echo Installing the packages the app needs. This is only done the first time...
  %PYX% -m pip install -r "%~dp0bin\py\requirements.txt"
  if errorlevel 1 (
    echo.
    echo Could not install the packages. Check that Python 3.9 or newer is installed and that this computer is online,
    echo then try:  %PYX% -m pip install -r "%~dp0bin\py\requirements.txt"
    pause
    exit /b 1
  )
)
%PYX% "%~dp0bin\py\roku_ui.py" --lan %*
pause
