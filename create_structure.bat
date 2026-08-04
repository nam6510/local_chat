@echo off
setlocal enabledelayedexpansion

REM ============================================================
REM  create_structure.bat
REM  สร้างโครงสร้างโฟลเดอร์ทั้งหมดของโปรเจกต์ local_chat
REM  ใช้งาน: ดับเบิลคลิก หรือรันจาก cmd ในตำแหน่งที่ต้องการสร้างโปรเจกต์
REM ============================================================

set ROOT=local_chat

echo ============================================
echo   Creating project structure: %ROOT%
echo ============================================

if exist "%ROOT%" (
    echo [WARNING] Folder "%ROOT%" already exists.
    choice /M "Continue and merge into existing folder?"
    if errorlevel 2 (
        echo Aborted by user.
        goto :END
    )
)

REM ---------------- backend ----------------
mkdir "%ROOT%\backend\data\raw_documents" 2>nul
mkdir "%ROOT%\backend\data\processed" 2>nul
mkdir "%ROOT%\backend\data\vector_db" 2>nul

mkdir "%ROOT%\backend\models\llm" 2>nul
mkdir "%ROOT%\backend\models\embeddings" 2>nul

mkdir "%ROOT%\backend\src\mcp" 2>nul

mkdir "%ROOT%\backend\logs" 2>nul
mkdir "%ROOT%\backend\tests" 2>nul

REM ---------------- frontend ----------------
mkdir "%ROOT%\frontend\assets" 2>nul
mkdir "%ROOT%\frontend\ui" 2>nul

REM ---------------- scripts ----------------
mkdir "%ROOT%\scripts" 2>nul

echo.
echo [OK] Folders created. Creating placeholder files...
echo.

REM ---------------- backend files ----------------
type nul > "%ROOT%\backend\src\__init__.py"
type nul > "%ROOT%\backend\src\api.py"
type nul > "%ROOT%\backend\src\config.py"
type nul > "%ROOT%\backend\src\llm_engine.py"
type nul > "%ROOT%\backend\src\rag_pipeline.py"

type nul > "%ROOT%\backend\src\mcp\__init__.py"
type nul > "%ROOT%\backend\src\mcp\db_tool.py"
type nul > "%ROOT%\backend\src\mcp\registry.py"

type nul > "%ROOT%\backend\.env"
type nul > "%ROOT%\backend\main_api.py"
type nul > "%ROOT%\backend\requirements.txt"

REM models manifest with basic JSON skeleton
if not exist "%ROOT%\backend\models\manifest.json" (
    (
        echo {
        echo   "llm_models": [],
        echo   "embedding_models": []
        echo }
    ) > "%ROOT%\backend\models\manifest.json"
)

REM .gitkeep เพื่อให้ git เก็บโฟลเดอร์ว่างไว้ ^(เผื่อใช้ git^)
type nul > "%ROOT%\backend\data\raw_documents\.gitkeep"
type nul > "%ROOT%\backend\data\processed\.gitkeep"
type nul > "%ROOT%\backend\data\vector_db\.gitkeep"
type nul > "%ROOT%\backend\models\llm\.gitkeep"
type nul > "%ROOT%\backend\models\embeddings\.gitkeep"
type nul > "%ROOT%\backend\logs\.gitkeep"
type nul > "%ROOT%\backend\tests\.gitkeep"
type nul > "%ROOT%\backend\tests\__init__.py"

REM ---------------- frontend files ----------------
type nul > "%ROOT%\frontend\ui\chat_app.py"
type nul > "%ROOT%\frontend\.env"
type nul > "%ROOT%\frontend\requirements.txt"
type nul > "%ROOT%\frontend\assets\.gitkeep"

REM ---------------- scripts files ----------------
type nul > "%ROOT%\scripts\install_deps.bat"
type nul > "%ROOT%\scripts\start_system.bat"
type nul > "%ROOT%\scripts\check_health.bat"
type nul > "%ROOT%\scripts\verify_models.bat"

REM ---------------- root files ----------------
if not exist "%ROOT%\.gitignore" (
    (
        echo # Python
        echo venv/
        echo __pycache__/
        echo *.pyc
        echo.
        echo # Env files
        echo *.env
        echo.
        echo # Data / Models ^(ห้าม commit ไฟล์ใหญ่^)
        echo backend/data/raw_documents/*
        echo backend/data/processed/*
        echo backend/data/vector_db/*
        echo backend/models/llm/*
        echo backend/models/embeddings/*
        echo !backend/data/raw_documents/.gitkeep
        echo !backend/data/processed/.gitkeep
        echo !backend/data/vector_db/.gitkeep
        echo !backend/models/llm/.gitkeep
        echo !backend/models/embeddings/.gitkeep
        echo.
        echo # Logs
        echo backend/logs/*
        echo !backend/logs/.gitkeep
        echo.
        echo # Wheelhouse ^(ไฟล์ offline install^)
        echo backend/wheelhouse/
    ) > "%ROOT%\.gitignore"
)

if not exist "%ROOT%\README.md" (
    (
        echo # Local Chat ^(Offline RAG + MCP^)
        echo.
        echo โปรเจกต์ chatbot แบบ local ทั้งหมด ไม่ต้องต่อเน็ต
        echo.
        echo ## โครงสร้างโปรเจกต์
        echo - backend/  : FastAPI + LLM + RAG + MCP tools
        echo - frontend/ : Streamlit/Gradio UI
        echo - scripts/  : ติดตั้งและรันระบบบน Windows
        echo.
        echo ## เริ่มต้นใช้งาน
        echo 1. รัน scripts\install_deps.bat
        echo 2. วางไฟล์โมเดล .gguf ไว้ที่ backend\models\llm\
        echo 3. รัน scripts\verify_models.bat
        echo 4. รัน scripts\start_system.bat
    ) > "%ROOT%\README.md"
)

echo.
echo ============================================
echo   [DONE] Project structure created successfully.
echo ============================================
echo.

:END
endlocal
pause