@echo off
setlocal
chcp 65001 >nul

cd /d "%~dp0"

echo ==================================================
echo   ReportFlow - Compilacion de ejecutable Windows
echo ==================================================
echo.

echo [1/3] Generando iconos de la aplicacion...
python utils\generate_icon.py
if errorlevel 1 (
    echo [ERROR] No se pudieron generar los iconos. Verifica que Pillow este instalado.
    pause
    exit /b 1
)

echo.
echo [2/3] Limpiando compilaciones anteriores...
if exist "build" rmdir /s /q "build"
if exist "dist\ReportFlow" rmdir /s /q "dist\ReportFlow"

echo.
echo [3/3] Compilando ReportFlow con PyInstaller...
pyinstaller --noconfirm --onedir --windowed --collect-all customtkinter --hidden-import babel.numbers --icon="assets/app_icon.ico" --add-data "assets;assets" --name "ReportFlow" main.py
if errorlevel 1 (
    echo.
    echo [ERROR] La compilacion con PyInstaller fallo.
    pause
    exit /b 1
)

echo.
echo ==================================================
echo   Compilacion completada con exito
echo   Ejecutable: dist\ReportFlow\ReportFlow.exe
echo ==================================================
echo.
pause
endlocal
