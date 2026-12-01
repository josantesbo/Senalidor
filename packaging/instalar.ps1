# Instalador de usuario de Señalidor (sin privilegios). Alternativa al instalador de Inno Setup.
# Uso: powershell -ExecutionPolicy Bypass -File instalar.ps1 [-Origen carpeta] [-Destino carpeta] [-SinAccesos] [-Escritorio]
param(
    [string]$Origen = (Join-Path $PSScriptRoot "Senalidor"),
    [string]$Destino = (Join-Path $env:LOCALAPPDATA "Programs\Senalidor"),
    [switch]$SinAccesos,
    [switch]$Escritorio
)
$ErrorActionPreference = "Stop"
$sums = Join-Path $Origen "SHA256SUMS.txt"
if (-not (Test-Path $sums)) { throw "No se encuentra SHA256SUMS.txt en $Origen" }

function Test-Sums($dir) {
    $bad = 0
    foreach ($ln in Get-Content $sums -Encoding UTF8) {
        if (-not $ln.Trim()) { continue }
        $h, $rel = $ln -split "  ", 2
        $f = Join-Path $dir $rel.Trim()
        if (-not (Test-Path -LiteralPath $f) -or (Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash.ToLower() -ne $h.Trim().TrimStart([char]0xFEFF)) {
            $bad++; Write-Host "Huella incorrecta o archivo ausente: $rel"
        }
    }
    return $bad
}

Write-Host "Verificando el paquete de origen..."
if ((Test-Sums $Origen) -gt 0) { throw "El paquete de origen no coincide con su manifiesto. Instalación cancelada." }
$old = Join-Path $env:LOCALAPPDATA "Programs\AnalizadorElectrofisiologico"
if (Test-Path $old) {
    Write-Host "Aviso: existe la instalación anterior «Analizador Electrofisiológico» en $old. Señalidor se instala aparte;"
    Write-Host "       puede quitarla con su desinstalar.ps1 (los proyectos y la configuración se conservan)."
}
if (Test-Path $Destino) {
    if (-not (Test-Path (Join-Path $Destino "BUILD_INFO.json"))) { throw "El destino existe y no es una instalación de Señalidor: $Destino" }
    $prev = (Get-Content (Join-Path $Destino "BUILD_INFO.json") -Raw | ConvertFrom-Json).version
    Write-Host "Actualizando la instalación anterior ($prev) en $Destino"
    Remove-Item -Recurse -Force $Destino
}
New-Item -ItemType Directory -Force $Destino | Out-Null
Copy-Item -Recurse -Force (Join-Path $Origen "*") $Destino
Write-Host "Verificando la copia..."
if ((Test-Sums $Destino) -gt 0) { throw "La copia instalada no coincide con el manifiesto." }
Copy-Item (Join-Path $PSScriptRoot "desinstalar.ps1") $Destino -Force
$exe = Join-Path $Destino "Senalidor.exe"
if (-not $SinAccesos) {
    $ws = New-Object -ComObject WScript.Shell
    $targets = @((Join-Path ([Environment]::GetFolderPath("Programs")) "Señalidor.lnk"))
    if ($Escritorio) { $targets += (Join-Path ([Environment]::GetFolderPath("Desktop")) "Señalidor.lnk") }
    foreach ($lnk in $targets) {
        $s = $ws.CreateShortcut($lnk)
        $s.TargetPath = $exe
        $s.WorkingDirectory = $Destino
        $s.IconLocation = "$exe,0"
        $s.Description = "Señalidor: analizador electrofisiológico (software de investigación)"
        $s.Save()
        Write-Host "Acceso creado: $lnk"
    }
}
Write-Host "Instalado en $Destino"
