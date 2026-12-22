@echo off
rem pushd, not cd: cmd cannot use a network path as its folder
pushd "%~dp0"
python -c "import flask, waitress" 2>nul || python -m pip install -r requirements.txt
start "" http://127.0.0.1:8095
python serve.py
popd
pause
