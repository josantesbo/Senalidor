@echo off
rem Inicia el Analizador Electrofisiologico con el entorno virtual del proyecto.
rem Si el entorno no existe, ejecute primero tools\crear_entorno.ps1
set "VENV=%USERPROFILE%\.venvs\analizador-ef"
if not exist "%VENV%\Scripts\pythonw.exe" (
  echo No se encontro el entorno virtual en %VENV%
  echo Ejecute: powershell -ExecutionPolicy Bypass -File "%~dp0tools\crear_entorno.ps1"
  pause
  exit /b 1
)
cd /d "%~dp0"
start "" "%VENV%\Scripts\pythonw.exe" -m efanalyzer %*
