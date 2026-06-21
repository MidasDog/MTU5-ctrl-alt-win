@echo off
REM Environment B — OAK-1 runtime
REM Upgrades the existing "oak\" venv at the project root to depthai v3 + opencv
REM Run from anywhere — uses %~dp0 to resolve paths relative to this script's location

setlocal
set ROOT=%~dp0..
set OAK=%ROOT%\oak
set VISION=%~dp0

echo === Setting up OAK-1 runtime environment (Environment B) ===
echo Project root: %ROOT%
echo OAK venv:     %OAK%

if not exist "%OAK%\Scripts\activate.bat" (
    echo [INFO] oak\ venv not found, creating it now...
    python -m venv "%OAK%"
    if errorlevel 1 (echo [ERROR] python -m venv failed & exit /b 1)
)

call "%OAK%\Scripts\activate.bat"

python -m pip install --upgrade pip
pip install opencv-python

echo.
echo --- Installing depthai v3 ^(pre-release channel^) ---
pip install --pre depthai
if errorlevel 1 (echo [ERROR] pip install depthai failed & exit /b 1)

echo.
echo --- Verifying depthai version ^(must be 3.x^) ---
python -c "import depthai as dai; v=dai.__version__; major=int(v.split('.')[0]); print(f'depthai {v}'); exit(0 if major>=3 else 1)"
if errorlevel 1 (
    echo.
    echo [WARN] pip --pre still gave depthai v2.
    echo Try installing from source:
    echo   git clone https://github.com/luxonis/depthai-core.git
    echo   cd depthai-core
    echo   python examples\python\install_requirements.py
    echo After that, re-run this script to verify.
    exit /b 1
)

echo.
echo === Environment B ready ===
echo.
echo Next steps:
echo  1. Plug in the OAK-1 via USB3 ^(blue port preferred^)
echo  2. Check Device Manager — should appear as "OAK-1" or "Myriad X"
echo     If shown as "Unknown Device", install WinUSB via Zadig ^(see guidance^)
echo  3. Copy your .tar.xz archive to the project root, then:
echo       python "%VISION%check_archive.py" yolo26n.tar.xz
echo       python "%VISION%run_yolo26.py" --archive yolo26n.tar.xz
endlocal
