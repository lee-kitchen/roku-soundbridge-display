@echo off
rem pushd, not cd: cmd cannot use a network path as its folder
pushd "%~dp0"
python -c "import flask" 2>nul || python -m pip install "flask>=3.0,<4"
start "" http://127.0.0.1:8095
python app.py
popd
pause
