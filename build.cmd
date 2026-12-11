@echo off
cd /d "%~dp0"
python -m venv .build-env
if errorlevel 1 exit /b 1
.build-env\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
.build-env\Scripts\python.exe -m PyInstaller --onefile --windowed --noupx --name ZipStream --collect-all zstandard src\zipstream.py
if errorlevel 1 exit /b 1
echo Built: dist\ZipStream.exe
pause
