@echo off
REM Environment A — model conversion
REM Creates a "convert" venv at the project root, installs ultralytics + Luxonis tools CLI
REM Run from anywhere — uses %~dp0 to resolve paths relative to this script's location

setlocal
set ROOT=%~dp0..
set CONVERT=%ROOT%\convert
set TOOLS=%ROOT%\tools

echo === Setting up conversion environment (Environment A) ===
echo Project root: %ROOT%

python -m venv "%CONVERT%"
if errorlevel 1 (echo [ERROR] python -m venv failed & exit /b 1)

call "%CONVERT%\Scripts\activate.bat"

python -m pip install --upgrade pip
pip install ultralytics
if errorlevel 1 (echo [ERROR] ultralytics install failed & exit /b 1)

echo.
echo --- Cloning Luxonis tools CLI ---
if not exist "%TOOLS%" (
    git clone --recursive https://github.com/luxonis/tools.git "%TOOLS%"
    if errorlevel 1 (echo [ERROR] git clone failed & exit /b 1)
) else (
    echo tools already exists at %TOOLS%, skipping clone.
)

cd /d "%TOOLS%"
pip install --constraint constraints.txt .
if errorlevel 1 (
    echo.
    echo [WARN] pip install failed ^(dependency hell is common here^).
    echo Docker fallback — put yolo26n.pt in shared_with_container\models\ then run:
    echo   docker build -t tools_cli .
    echo   docker run -v "%TOOLS%\shared_with_container:/app/shared_with_container" ^
    echo     tools_cli shared_with_container/models/yolo26n.pt --imgsz 416 --version yolo26 --use-rvc2
    cd /d "%ROOT%"
    exit /b 1
)
cd /d "%ROOT%"

echo.
echo === Step A1: Download yolo26n.pt (COCO, 80 classes, ~6 MB) ===
python -c "from ultralytics import YOLO; YOLO('yolo26n.pt')"
if errorlevel 1 (echo [ERROR] model download failed & exit /b 1)

echo.
echo === Step A2: Convert to NN Archive for RVC2 (Myriad X) ===
cd /d "%TOOLS%"
tools "%ROOT%\yolo26n.pt" --imgsz 416 --version yolo26 --use-rvc2
if errorlevel 1 (
    echo.
    echo [ERROR] Conversion failed.
    echo - If "unsupported version": tools doesn't know yolo26 yet ^(fall back to v8n^).
    echo - If dependency errors: use the Docker path shown above.
    cd /d "%ROOT%"
    exit /b 1
)
cd /d "%ROOT%"

echo.
echo === Conversion complete ===
echo Archive is in: %TOOLS%\shared-component\output\
echo Next step: copy the .tar.xz here, then run:
echo   vision\setup_oak_v3.bat          ^(install depthai v3^)
echo   vision\check_archive.py          ^(verify blob type^)
echo   vision\run_yolo26.py             ^(run on OAK-1^)
endlocal
