# Construye Señalidor (carpeta del programa) con PyInstaller FUERA de OneDrive y registra huellas.
# Uso: powershell -ExecutionPolicy Bypass -File tools\construir_ejecutable.ps1 [-Salida C:\ruta]
param([string]$Salida = "$env:USERPROFILE\efanalyzer_build")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = "$env:USERPROFILE\.venvs\analizador-ef\Scripts\python.exe"
# L01: trabajar desde la carpeta del repositorio. Antes, «python -c "import efanalyzer"» importaba el paquete de la
# carpeta desde la que se lanzaba el script (BUILD_INFO decía 0.6.0rc2 aunque el ejecutable llevaba 0.6.0rc3)
Push-Location $root
if ((git -C $root status --porcelain) -ne $null) { Write-Warning "Hay cambios sin confirmar: BUILD_INFO registrará el commit, no esos cambios." }
& $py -I -X utf8 "$root\packaging\generar_recursos.py"
if ($LASTEXITCODE -ne 0) { throw "No se generaron los recursos" }
# L01: sello de compilación dentro del ejecutable (commit, rama, fecha); se borra al terminar para que el código
# fuente siga consultando Git
$stamp = "$root\efanalyzer\_build_stamp.py"
$commit = (git -C $root rev-parse HEAD)
$rama = (git -C $root rev-parse --abbrev-ref HEAD)
$cambios = if ((git -C $root status --porcelain --untracked-files=no -- efanalyzer) -ne $null) { "True" } else { "False" }
$construido = (Get-Date -Format s)
"COMMIT = `"$commit`"`nRAMA = `"$rama`"`nCONSTRUIDO = `"$construido`"`nCAMBIOS_LOCALES = $cambios`n" |
    Out-File -Encoding utf8 $stamp
try {
    & $py -m PyInstaller --noconfirm --clean --distpath "$Salida\dist" --workpath "$Salida\work" "$root\packaging\senalidor.spec"
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller falló" }
} finally {
    Remove-Item $stamp -ErrorAction SilentlyContinue
}
$app = "$Salida\dist\Senalidor"
$exe = "$app\Senalidor.exe"
if (-not (Test-Path $exe)) { throw "No se generó el ejecutable" }
# documentos que acompañan al programa instalado (sin datos experimentales)
$docs = "$app\documentacion"
New-Item -ItemType Directory -Force $docs | Out-Null
foreach ($d in "MANUAL_DE_USUARIO.md", "MANUAL_DE_INSTALACION.md", "GUIA_RAPIDA.md", "MANUAL_CIENTIFICO.md", "LIMITACIONES.md", "REQUISITOS_DEL_SISTEMA.md",
               "PREGUNTAS_FRECUENTES.md", "RECUPERACION.md", "INTERVALO_TQ.md", "PERFILES_POR_ESPECIE.md",
               "EXPORTACIONES_N04.md", "COMPATIBILIDAD_WINDOWS.md", "VALIDACION_ECG_N05.md", "MANUAL_LABORATORIO_U01.md",
               "SEÑALIDOR_METODOLOGIA.md", "SEÑALIDOR_VALIDACION.md", "LEEME_ISAC.md", "PREGUNTAS_Y_GUIA_PARA_EL_DR.md",
               "PLANTILLA_INCIDENCIA.md") {
    if (Test-Path "$root\docs\$d") { Copy-Item "$root\docs\$d" $docs -Force }
}
Copy-Item -Recurse -Force "$root\docs\guias" "$docs\guias"  # S100: guías de Ayuda (también dentro del ejecutable)
Copy-Item -Recurse -Force "$root\docs\img" "$docs\img"  # los manuales enlazan sus capturas en la carpeta img
foreach ($d in "CHANGELOG.md", "LICENCIAS_TERCEROS.md", "CREDITOS.md") {
    if (Test-Path "$root\$d") { Copy-Item "$root\$d" $docs -Force }
}
Copy-Item "$root\packaging\verificar_instalacion.ps1" $app -Force
# ejemplos SINTÉTICOS de demostración (nunca datos experimentales)
$ej = "$app\ejemplos_sinteticos"
New-Item -ItemType Directory -Force $ej | Out-Null
Get-ChildItem "$root\datos_sinteticos" -File | Where-Object { $_.Name -like "SINTETICO_*" -and $_.Extension -ne ".bak" } |
    ForEach-Object { Copy-Item $_.FullName $ej -Force }
# L01: los proyectos de ejemplo guardan la ruta del archivo de origen del equipo de desarrollo; la copia empaquetada
# se queda solo con el nombre del archivo (las muestras no cambian). El de datos_sinteticos/ no se toca.
Get-ChildItem $ej -Filter *.efproj | ForEach-Object {
    & $py -I -X utf8 "$root\packaging\neutralizar_rutas_proyecto.py" $_.FullName
    if ($LASTEXITCODE -ne 0) { throw "quedan rutas absolutas en $($_.Name)" }
}
# manifiesto de huellas de todos los archivos de la carpeta del programa (BUILD_INFO y el propio manifiesto aparte)
$files = Get-ChildItem $app -Recurse -File | Where-Object { $_.Name -notin @("SHA256SUMS.txt", "BUILD_INFO.json") }
$lines = foreach ($f in $files) { "{0}  {1}" -f (Get-FileHash $f.FullName -Algorithm SHA256).Hash.ToLower(), $f.FullName.Substring($app.Length + 1) }
$lines | Out-File -Encoding utf8 "$app\SHA256SUMS.txt"
$info = [ordered]@{
    producto = "Señalidor"
    version = (& $py -c "import efanalyzer; print(efanalyzer.__version__)")
    candidata = (& $py -c "from efanalyzer.buildinfo import CANDIDATE; print(CANDIDATE)")
    cambios_locales = $cambios
    construido = (Get-Date -Format s)
    git_commit = (git -C $root rev-parse HEAD)
    git_rama = (git -C $root rev-parse --abbrev-ref HEAD)
    python = (& $py -c "import platform; print(platform.python_version())")
    pyinstaller = (& $py -c "import PyInstaller; print(PyInstaller.__version__)")
    archivos = $files.Count
    bytes = ($files | Measure-Object Length -Sum).Sum
    exe_sha256 = (Get-FileHash $exe -Algorithm SHA256).Hash.ToLower()
}
$info | ConvertTo-Json | Out-File -Encoding utf8 "$app\BUILD_INFO.json"
foreach ($f in "instalar.ps1", "desinstalar.ps1", "README_INSTALACION.md") {
    Copy-Item "$root\packaging\$f" "$Salida\dist\$f" -Force
}
$info | ConvertTo-Json
Pop-Location
