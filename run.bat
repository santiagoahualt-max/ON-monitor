@echo off
title ON Monitor - Panel de Bonos Argentinos
chcp 65001 > nul
cls

:menu
cls
echo =======================================================
echo           ON MONITOR - MENU DE INICIO
echo =======================================================
echo [1] Iniciar Dashboard Web (Recomendado)
echo [2] Ejecutar Analizador CLI interactivo (consola)
echo [3] Actualizar Base de Datos (parser.py)
echo [4] Ejecutar Tests Unitarios
echo [5] Salir
echo =======================================================
echo.
set /p op="Seleccione una opcion (1-5): "

if "%op%"=="1" goto dashboard
if "%op%"=="2" goto cli
if "%op%"=="3" goto update_db
if "%op%"=="4" goto tests
if "%op%"=="5" goto exit
echo Opcion invalida. Intente de nuevo.
pause
goto menu

:dashboard
echo.
echo Iniciando Dashboard Web...
python run_server.py
pause
goto menu

:cli
echo.
echo Iniciando Analizador CLI...
python main.py
pause
goto menu

:update_db
echo.
echo Actualizando base de datos JSON desde las planillas Excel...
python fixed_income/parser.py
pause
goto menu

:tests
echo.
echo Ejecutando tests unitarios...
python -m unittest fixed_income/test_calculations.py
pause
goto menu

:exit
echo.
echo Saliendo del Monitor de ONs. ¡Hasta luego!
timeout /t 3 > nul
exit
