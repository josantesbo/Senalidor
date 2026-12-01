# Desinstala Señalidor instalado por instalar.ps1 (el instalador de Inno Setup trae su propio desinstalador).
# No toca proyectos (.efproj) ni datos del usuario. La configuración (%APPDATA%\efanalyzer) y la caché
# (%LOCALAPPDATA%\efanalyzer) se conservan salvo que se indique -BorrarConfiguracion o -BorrarCache.
param(
    [string]$Destino = (Join-Path $env:LOCALAPPDATA "Programs\Senalidor"),
    [switch]$BorrarConfiguracion,
    [switch]$BorrarCache
)
$ErrorActionPreference = "Stop"
if (-not (Test-Path (Join-Path $Destino "BUILD_INFO.json"))) { throw "No parece una instalación de Señalidor: $Destino" }
foreach ($lnk in (Join-Path ([Environment]::GetFolderPath("Programs")) "Señalidor.lnk"),
                 (Join-Path ([Environment]::GetFolderPath("Desktop")) "Señalidor.lnk")) {
    if (Test-Path $lnk) { Remove-Item $lnk -Force; Write-Host "Acceso eliminado: $lnk" }
}
Set-Location $env:TEMP
Remove-Item -Recurse -Force $Destino
Write-Host "Programa eliminado de $Destino"
if ($BorrarConfiguracion) {
    $cfg = Join-Path $env:APPDATA "efanalyzer"
    if (Test-Path $cfg) { Remove-Item -Recurse -Force $cfg; Write-Host "Configuración eliminada" }
}
if ($BorrarCache) {
    $c = Join-Path $env:LOCALAPPDATA "efanalyzer\cache"
    if (Test-Path $c) { Remove-Item -Recurse -Force $c; Write-Host "Caché eliminada" }
}
