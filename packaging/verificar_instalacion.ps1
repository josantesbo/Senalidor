# Comprueba la integridad de una instalación de Señalidor contra su manifiesto SHA256SUMS.txt.
# Uso: powershell -ExecutionPolicy Bypass -File verificar_instalacion.ps1 [-Carpeta ruta]
# Devuelve 0 si todo coincide, 1 si falta o cambió algún archivo, 2 si no hay manifiesto.
param([string]$Carpeta = $PSScriptRoot)
$sums = Join-Path $Carpeta "SHA256SUMS.txt"
if (-not (Test-Path $sums)) { Write-Host "No se encuentra SHA256SUMS.txt en $Carpeta"; exit 2 }
$bad = 0; $n = 0
foreach ($ln in Get-Content $sums -Encoding UTF8) {
    if (-not $ln.Trim()) { continue }
    $h, $rel = $ln -split "  ", 2
    $n++
    $f = Join-Path $Carpeta $rel.Trim()
    if (-not (Test-Path -LiteralPath $f) -or (Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash.ToLower() -ne $h.Trim().TrimStart([char]0xFEFF)) {
        $bad++; Write-Host "Huella incorrecta o archivo ausente: $rel"
    }
}
if ($bad) { Write-Host "$bad de $n archivos no coinciden."; exit 1 }
Write-Host "Integridad correcta: $n archivos coinciden con el manifiesto."
exit 0
