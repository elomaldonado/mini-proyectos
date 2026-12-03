@echo off
title Instalar Susurro
if not exist "%~dp0instalador\instalar.ps1" (
  echo Primero descomprime el ZIP: clic derecho en el archivo ZIP, "Extraer todo", y abre INSTALAR.bat desde la carpeta extraida.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalador\instalar.ps1"
