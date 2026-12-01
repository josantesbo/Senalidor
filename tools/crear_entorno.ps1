# Crea el entorno virtual del proyecto FUERA de OneDrive (evita sincronizar ~600 MB)
# e instala las versiones fijadas en requirements-lock.txt. No requiere privilegios.
param([string]$Venv = "$env:USERPROFILE\.venvs\analizador-ef")
$root = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path "$Venv\Scripts\python.exe")) {
    python -m venv $Venv
}
& "$Venv\Scripts\python.exe" -m pip install --upgrade pip
& "$Venv\Scripts\python.exe" -m pip install -r "$root\requirements-lock.txt"
Write-Host "Entorno listo en $Venv. Inicie la aplicacion con Iniciar_Analizador.bat"
