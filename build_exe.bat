@echo off
chcp 65001 >nul
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
    set "PY=.venv\Scripts\python.exe"
) else (
    set "PY=python"
)

echo [1/2] Сборка локальной версии: dist\Указатели.exe ...
"%PY%" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --noconsole ^
    --name "Указатели" ^
    --add-data "static;static" ^
    --collect-submodules uvicorn ^
    --hidden-import app.server ^
    --hidden-import app.arrows ^
    --hidden-import app.renderer ^
    --hidden-import app.docx_builder ^
    --hidden-import app.pdf_builder ^
    --hidden-import app.models ^
    main.py

if %errorlevel% neq 0 (
    echo Ошибка сборки Указатели.exe!
    pause
    exit /b 1
)

echo.
echo [2/2] Сборка сетевой версии: dist\Указатели_Сеть.exe ...
"%PY%" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --console ^
    --name "Указатели_Сеть" ^
    --add-data "static;static" ^
    --collect-submodules uvicorn ^
    --hidden-import app.server ^
    --hidden-import app.arrows ^
    --hidden-import app.renderer ^
    --hidden-import app.docx_builder ^
    --hidden-import app.pdf_builder ^
    --hidden-import app.models ^
    --hidden-import main ^
    main_lan.py

if %errorlevel% neq 0 (
    echo Ошибка сборки Указатели_Сеть.exe!
    pause
    exit /b 1
)

echo.
echo Готово! Собраны файлы:
echo   - dist\Указатели.exe
echo   - dist\Указатели_Сеть.exe
pause
