@echo off
setlocal
cd /d "%~dp0"
title OpenSTD Test - no cerrar / do not close / nao fechar
if not exist "datos" mkdir "datos"

rem ---- Python: el portable del pendrive o el instalado en la PC
set "PY="
if exist "python\python.exe" set "PY=python\python.exe"
if not defined PY where py >nul 2>&1 && set "PY=py -3"
if not defined PY where python >nul 2>&1 && set "PY=python"
if not defined PY goto sin_python

rem ---- Permisos de administrador: hacen falta para leer los discos
net session >nul 2>&1
if not errorlevel 1 goto con_permisos
echo Pidiendo permisos de administrador... / Asking for administrator rights... / Pedindo permissao de administrador...
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { Start-Process -FilePath '%~f0' -Verb RunAs -ErrorAction Stop; exit 0 } catch { exit 1 }"
if not errorlevel 1 exit /b 0
echo.
echo No se dieron permisos de administrador: la lectura de discos va a quedar sin hacer.
echo Administrator rights were not granted: the disk surface test will be skipped.
echo A permissao de administrador nao foi concedida: a leitura dos discos nao sera feita.
echo.

:con_permisos
%PY% -c "import psutil, reportlab, wgpu, glfw" >nul 2>&1
if not errorlevel 1 goto arrancar
echo Instalando las librerias que faltan... / Installing missing libraries... / Instalando as bibliotecas que faltam...
%PY% -m pip install --user -r requirements.txt
%PY% -c "import psutil, reportlab, wgpu, glfw" >nul 2>&1
if errorlevel 1 goto sin_librerias

:arrancar
%PY% -m openstd %*
if errorlevel 1 pause
exit /b 0

:sin_python
echo.
echo  No hay Python en esta PC. / Python is not installed. / Nao ha Python neste PC.
echo  1: PREPARAR_PENDRIVE.bat - una vez, con internet / once, with internet / uma vez, com internet
echo  2: https://www.python.org/downloads/
echo.
pause
exit /b 1

:sin_librerias
echo.
echo  No se pudieron instalar las librerias. Ejecuta PREPARAR_PENDRIVE.bat con internet.
echo  Could not install the libraries. Run PREPARAR_PENDRIVE.bat with internet.
echo  Nao foi possivel instalar as bibliotecas. Execute PREPARAR_PENDRIVE.bat com internet.
echo.
pause
exit /b 1
