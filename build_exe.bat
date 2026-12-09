@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"

set "NO_PAUSE=0"
if /i "%~1"=="--no-pause" set "NO_PAUSE=1"

if exist ".venv\Scripts\python.exe" (
    set "PY=.venv\Scripts\python.exe"
) else (
    set "PY=python"
)

echo [1/3] Сборка PyQt6-приложения: dist\Указатели.exe ...
"%PY%" -m PyInstaller --noconfirm --clean --onefile --noconsole --name "Указатели" --icon "assets\logo.ico" --add-data "assets;assets" --hidden-import app.qt_app --hidden-import app.arrows --hidden-import app.renderer --hidden-import app.docx_builder --hidden-import app.pdf_builder --hidden-import app.models --hidden-import app.templates --hidden-import app.logo --exclude-module PyQt6.QtWebEngineCore --exclude-module PyQt6.QtWebEngineWidgets --exclude-module PyQt6.QtQml --exclude-module PyQt6.QtQuick --exclude-module PyQt6.QtNetwork --exclude-module PyQt6.QtMultimedia --exclude-module PyQt6.QtMultimediaWidgets --exclude-module PyQt6.QtPdf --exclude-module PyQt6.QtPdfWidgets --exclude-module PyQt6.QtOpenGL --exclude-module PyQt6.QtOpenGLWidgets --exclude-module PyQt6.QtSql --exclude-module PyQt6.QtTest --exclude-module PyQt6.QtSvg --exclude-module PyQt6.QtSvgWidgets --exclude-module uvicorn --exclude-module fastapi --exclude-module starlette main_qt.py
if %errorlevel% neq 0 (
    echo Ошибка сборки Указатели.exe!
    if "%NO_PAUSE%"=="0" pause
    exit /b 1
)

echo.
echo [2/3] Сборка локальной веб-версии: dist\Указатели_Веб.exe ...
"%PY%" -m PyInstaller --noconfirm --clean --onefile --noconsole --name "Указатели_Веб" --icon "assets\logo.ico" --add-data "static;static" --collect-submodules uvicorn --hidden-import app.server --hidden-import app.arrows --hidden-import app.renderer --hidden-import app.docx_builder --hidden-import app.pdf_builder --hidden-import app.models --hidden-import app.templates --exclude-module PyQt6 main.py
if %errorlevel% neq 0 (
    echo Ошибка сборки Указатели_Веб.exe!
    if "%NO_PAUSE%"=="0" pause
    exit /b 1
)

echo.
echo [3/3] Сборка сетевой веб-версии: dist\Указатели_Сеть.exe ...
"%PY%" -m PyInstaller --noconfirm --clean --onefile --console --name "Указатели_Сеть" --icon "assets\logo.ico" --add-data "static;static" --collect-submodules uvicorn --hidden-import app.server --hidden-import app.arrows --hidden-import app.renderer --hidden-import app.docx_builder --hidden-import app.pdf_builder --hidden-import app.models --hidden-import app.templates --hidden-import main --exclude-module PyQt6 main_lan.py
if %errorlevel% neq 0 (
    echo Ошибка сборки Указатели_Сеть.exe!
    if "%NO_PAUSE%"=="0" pause
    exit /b 1
)

echo.
echo Готово! Собраны файлы:
echo   - dist\Указатели.exe      (PyQt6 настольное приложение)
echo   - dist\Указатели_Веб.exe  (веб-версия в браузере)
echo   - dist\Указатели_Сеть.exe (сетевая веб-версия с IP в консоли)
if "%NO_PAUSE%"=="0" pause
