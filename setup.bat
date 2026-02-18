@echo off
REM ═══════════════════════════════════════════════════════════════════════════════
REM AI Menu Extractor & Visualizer - Windows Setup Script
REM ═══════════════════════════════════════════════════════════════════════════════

echo.
echo ╔═══════════════════════════════════════════════════════════════════════════════╗
echo ║                                                                               ║
echo ║              🍽️  AI Menu Extractor & Visualizer                              ║
echo ║              Windows Setup Script                                             ║
echo ║                                                                               ║
echo ╚═══════════════════════════════════════════════════════════════════════════════╝
echo.

REM Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo ❌ Python is not installed or not in PATH
    echo Please install Python 3.8+ from https://www.python.org/
    pause
    exit /b 1
)

echo ✅ Python found: 
python --version
echo.

REM Create virtual environment
echo 📦 Creating virtual environment...
if not exist venv (
    python -m venv venv
    if errorlevel 1 (
        echo ❌ Failed to create virtual environment
        pause
        exit /b 1
    )
    echo ✅ Virtual environment created
) else (
    echo ℹ️  Virtual environment already exists
)
echo.

REM Activate virtual environment
echo 🔌 Activating virtual environment...
call venv\Scripts\activate.bat
if errorlevel 1 (
    echo ❌ Failed to activate virtual environment
    pause
    exit /b 1
)
echo ✅ Virtual environment activated
echo.

REM Upgrade pip
echo 🚀 Upgrading pip...
python -m pip install --upgrade pip --quiet
if errorlevel 1 (
    echo ⚠️  Failed to upgrade pip (continuing anyway)
)
echo.

REM Install dependencies
echo 📥 Installing dependencies...
echo This may take a few minutes on first run...
pip install -r requirements.txt
if errorlevel 1 (
    echo ❌ Failed to install dependencies
    pause
    exit /b 1
)
echo ✅ Dependencies installed successfully
echo.

REM Launch the application
echo 🚀 Starting AI Menu Extractor...
echo.
echo ╔═══════════════════════════════════════════════════════════════════════════════╗
echo ║                                                                               ║
echo ║              ✅ Application is starting...                                   ║
echo ║                                                                               ║
echo ║              📍 Open: http://localhost:8000                                  ║
echo ║              📊 Docs: http://localhost:8000/docs                             ║
echo ║              🛑 Stop: Press Ctrl+C in terminal                               ║
echo ║                                                                               ║
echo ╚═══════════════════════════════════════════════════════════════════════════════╝
echo.

python app.py

pause
