@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

set "NO_PAUSE=0"
if /i "%~1"=="--no-pause" set "NO_PAUSE=1"
if /i "%~1"=="--ci" set "NO_PAUSE=1"

echo ============================================================
echo   Автосборка программы «Указатели.exe» (PyQt6)
echo   PyCharm не требуется — всё установится автоматически.
echo ============================================================
echo.

set "BASE_PY="

rem 1) Если уже есть готовое окружение .venv — проверим его
if not exist ".venv\Scripts\python.exe" goto :try_py_launcher
".venv\Scripts\python.exe" -c "import sys; raise SystemExit(0 if sys.hexversion >= 0x30A0000 else 1)" >nul 2>&1
if errorlevel 1 goto :try_py_launcher
set "BASE_PY=.venv\Scripts\python.exe"
goto :python_found

:try_py_launcher
for /f "delims=" %%P in ('py -3 -c "import sys; print(sys.executable) if sys.hexversion >= 0x30A0000 else None" 2^>nul') do (
    if exist "%%~P" set "BASE_PY=%%~P"
)
if defined BASE_PY goto :python_found

:try_path_python
for /f "delims=" %%P in ('python -c "import sys; print(sys.executable) if sys.hexversion >= 0x30A0000 else None" 2^>nul') do (
    if exist "%%~P" set "BASE_PY=%%~P"
)
if defined BASE_PY goto :python_found

:try_known_dirs
for %%D in ("%LocalAppData%\Programs\Python" "C:\Program Files" "C:\Python314" "C:\Python313" "C:\Python312" "C:\Python311" "C:\Python310") do (
    if exist "%%~D\python.exe" (
        "%%~D\python.exe" -c "import sys; raise SystemExit(0 if sys.hexversion >= 0x30A0000 else 1)" >nul 2>&1
        if !errorlevel! equ 0 if not defined BASE_PY set "BASE_PY=%%~D\python.exe"
    )
    for /d %%S in ("%%~D\Python3*") do (
        if exist "%%~S\python.exe" (
            "%%~S\python.exe" -c "import sys; raise SystemExit(0 if sys.hexversion >= 0x30A0000 else 1)" >nul 2>&1
            if !errorlevel! equ 0 if not defined BASE_PY set "BASE_PY=%%~S\python.exe"
        )
    )
)
if defined BASE_PY goto :python_found

rem 5) Если Python 3.10+ не найден — устанавливаем автоматически (winget или python.org)
echo [1/4] Python 3.10+ не найден. Устанавливаю Python 3.13 автоматически...
where winget >nul 2>&1
if %errorlevel% equ 0 (
    winget install -e --id Python.Python.3.13 --scope user --silent --accept-package-agreements --accept-source-agreements
)

for /d %%S in ("%LocalAppData%\Programs\Python\Python3*") do (
    if exist "%%~S\python.exe" if not defined BASE_PY set "BASE_PY=%%~S\python.exe"
)
if defined BASE_PY goto :python_found

echo Загружаю официальный установщик Python 3.13 с python.org...
set "PY_INSTALLER=%TEMP%\python-3.13.3-amd64.exe"
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.13.3/python-3.13.3-amd64.exe' -OutFile '%TEMP%\python-3.13.3-amd64.exe'"
if exist "%PY_INSTALLER%" (
    echo Запускаю тихую установку Python...
    "%PY_INSTALLER%" /quiet InstallAllUsers=0 PrependPath=1 Include_test=0 Include_doc=0
    del /f /q "%PY_INSTALLER%" >nul 2>&1
)

for /d %%S in ("%LocalAppData%\Programs\Python\Python3*") do (
    if exist "%%~S\python.exe" if not defined BASE_PY set "BASE_PY=%%~S\python.exe"
)
if defined BASE_PY goto :python_found

echo.
echo [ОШИБКА] Не удалось найти или установить Python 3.10+.
echo Установите Python с https://www.python.org/downloads/ (отметьте Add Python to PATH)
echo и запустите этот скрипт снова.
if "%NO_PAUSE%"=="0" pause
exit /b 1

:python_found
echo [1/4] Найден Python: %BASE_PY%

if not exist ".venv\Scripts\python.exe" (
    echo [2/4] Создание изолированного окружения .venv ...
    "%BASE_PY%" -m venv .venv
    if errorlevel 1 (
        echo Ошибка создания .venv!
        if "%NO_PAUSE%"=="0" pause
        exit /b 1
    )
) else (
    echo [2/4] Используется существующее окружение .venv.
)

set "VENV_PY=.venv\Scripts\python.exe"

echo [3/4] Проверка и установка зависимостей...
"%VENV_PY%" -c "import PyQt6, PIL, docx, pydantic, PyInstaller" >nul 2>&1
if errorlevel 1 (
    "%VENV_PY%" -m pip install --upgrade pip
    "%VENV_PY%" -m pip install -r requirements.txt pyinstaller
    if errorlevel 1 (
        echo Ошибка установки зависимостей! Проверьте подключение к интернету.
        if "%NO_PAUSE%"=="0" pause
        exit /b 1
    )
)

echo.
echo [4/4] Сборка Указатели.exe ...
"%VENV_PY%" -m PyInstaller --noconfirm --clean --onefile --noconsole --name "Указатели" --icon "assets\logo.ico" --add-data "assets;assets" --hidden-import app.qt_app --hidden-import app.arrows --hidden-import app.renderer --hidden-import app.docx_builder --hidden-import app.pdf_builder --hidden-import app.models --hidden-import app.templates --hidden-import app.logo --exclude-module PyQt6.QtWebEngineCore --exclude-module PyQt6.QtWebEngineWidgets --exclude-module PyQt6.QtQml --exclude-module PyQt6.QtQuick --exclude-module PyQt6.QtNetwork --exclude-module PyQt6.QtMultimedia --exclude-module PyQt6.QtMultimediaWidgets --exclude-module PyQt6.QtPdf --exclude-module PyQt6.QtPdfWidgets --exclude-module PyQt6.QtOpenGL --exclude-module PyQt6.QtOpenGLWidgets --exclude-module PyQt6.QtSql --exclude-module PyQt6.QtTest --exclude-module PyQt6.QtSvg --exclude-module PyQt6.QtSvgWidgets --exclude-module uvicorn --exclude-module fastapi --exclude-module starlette main_qt.py
if errorlevel 1 (
    echo Ошибка сборки Указатели.exe!
    if "%NO_PAUSE%"=="0" pause
    exit /b 1
)

if exist "dist\Указатели.exe" (
    copy /y "dist\Указатели.exe" "Указатели.exe" >nul
)

echo.
echo ============================================================
echo   Готово! Приложение собрано:
echo     - %~dp0Указатели.exe
echo     - %~dp0dist\Указатели.exe
echo ============================================================
if "%NO_PAUSE%"=="0" pause
