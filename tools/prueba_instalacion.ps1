# Ciclo completo de instalación de Señalidor con el instalador de usuario (instalar.ps1), en este equipo.
# Instalar → verificar → ejecutar la autoprueba del programa instalado (importar TXT, procesar, medir, guardar,
# exportar, reabrir) → crear datos de usuario → desinstalar → comprobar que los datos siguen → reinstalar →
# verificar y ejecutar de nuevo → desinstalar (estado final limpio).
# Usa una carpeta APPDATA temporal para no tocar la configuración real del usuario.
# Uso: powershell -ExecutionPolicy Bypass -File tools\prueba_instalacion.ps1 [-Dist carpeta_dist] [-Informe ruta.json]
param(
    [string]$Dist = "$env:USERPROFILE\efanalyzer_build\dist",
    [string]$Informe = "$env:USERPROFILE\efanalyzer_build\prueba_instalacion\informe.json"
)
$ErrorActionPreference = "Stop"
$work = Split-Path -Parent $Informe
if (Test-Path $work) { Remove-Item -Recurse -Force $work }
New-Item -ItemType Directory -Force $work | Out-Null
$destino = Join-Path $env:LOCALAPPDATA "Programs\Senalidor"
if (Test-Path $destino) { throw "Ya hay una instalación en ${destino}: desinstálela antes de la prueba." }
$pasos = New-Object System.Collections.ArrayList
function Paso($nombre, [scriptblock]$b) {
    $t = Get-Date
    try { $info = & $b; [void]$pasos.Add([ordered]@{paso = $nombre; ok = $true; info = $info; s = [math]::Round(((Get-Date) - $t).TotalSeconds, 1)}) }
    catch { [void]$pasos.Add([ordered]@{paso = $nombre; ok = $false; error = "$_"; s = [math]::Round(((Get-Date) - $t).TotalSeconds, 1)}); throw }
}
function Autoprueba($sub) {
    $d = Join-Path $work $sub
    New-Item -ItemType Directory -Force $d | Out-Null
    $env:APPDATA = Join-Path $work "appdata"
    $env:EF_AUTOPRUEBA = Join-Path $d "autoprueba.json"
    $env:EF_SIN_PRESENTACION = "1"
    $p = Start-Process (Join-Path $destino "Senalidor.exe") -PassThru -Wait
    Remove-Item Env:\EF_AUTOPRUEBA
    if (-not (Test-Path (Join-Path $d "autoprueba.json"))) { throw "El programa no escribió el informe de autoprueba (salida $($p.ExitCode))" }
    $r = Get-Content (Join-Path $d "autoprueba.json") -Raw -Encoding UTF8 | ConvertFrom-Json
    if (-not $r.ok) { throw "Autoprueba fallida: $(($r.pasos | Where-Object { -not $_.ok } | ForEach-Object { $_.paso + ': ' + $_.error }) -join '; ')" }
    return [ordered]@{salida = $p.ExitCode; congelado = $r.congelado; segundos = $r.segundos; pasos = @($r.pasos | ForEach-Object { $_.paso })}
}
try {
    Paso "instalar" { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Dist "instalar.ps1") -Origen (Join-Path $Dist "Senalidor") | Out-String }
    Paso "acceso_menu_inicio" { $l = Join-Path ([Environment]::GetFolderPath("Programs")) "Señalidor.lnk"; if (-not (Test-Path $l)) { throw "falta $l" }; $l }
    Paso "verificar_integridad" { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $destino "verificar_instalacion.ps1"); if ($LASTEXITCODE) { throw "integridad: $LASTEXITCODE" }; "ok" }
    Paso "version_instalada" { (Get-Content (Join-Path $destino "BUILD_INFO.json") -Raw -Encoding UTF8 | ConvertFrom-Json) }
    Paso "ejecutar_flujo_completo" { Autoprueba "uso1" }
    Paso "crear_datos_de_usuario" {
        $proj = Join-Path $work "uso1\autoprueba.efproj"
        $cfg = Join-Path $work "appdata\efanalyzer\efanalyzer.ini"
        if (-not (Test-Path $proj)) { throw "no hay proyecto del usuario" }
        [ordered]@{proyecto = (Get-FileHash $proj).Hash; configuracion = (Test-Path $cfg)}
    }
    Paso "desinstalar" { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $destino "desinstalar.ps1") | Out-String }
    Paso "programa_eliminado" { if (Test-Path $destino) { throw "sigue $destino" }; if (Test-Path (Join-Path ([Environment]::GetFolderPath("Programs")) "Señalidor.lnk")) { throw "sigue el acceso" }; "ok" }
    Paso "datos_de_usuario_conservados" {
        $proj = Join-Path $work "uso1\autoprueba.efproj"
        $antes = ($pasos | Where-Object { $_.paso -eq "crear_datos_de_usuario" }).info.proyecto
        if ((Get-FileHash $proj).Hash -ne $antes) { throw "el proyecto cambió" }
        if (-not (Test-Path (Join-Path $work "appdata\efanalyzer\efanalyzer.ini"))) { throw "se borró la configuración" }
        "proyecto y configuración intactos"
    }
    Paso "reinstalar" { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Dist "instalar.ps1") -Origen (Join-Path $Dist "Senalidor") -SinAccesos | Out-String }
    Paso "verificar_integridad_2" { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $destino "verificar_instalacion.ps1"); if ($LASTEXITCODE) { throw "integridad: $LASTEXITCODE" }; "ok" }
    Paso "abrir_proyecto_anterior_y_flujo" { Autoprueba "uso2" }
    Paso "rechazo_de_paquete_alterado" {
        $copia = Join-Path $work "paquete_alterado"
        Copy-Item -Recurse (Join-Path $Dist "Senalidor") $copia
        Add-Content (Join-Path $copia "documentacion\LIMITACIONES.md") "alteración"
        $ErrorActionPreference = "Continue"  # el instalador debe fallar: su mensaje llega por el flujo de errores
        $out = & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Dist "instalar.ps1") -Origen $copia -Destino (Join-Path $work "no_instalar") -SinAccesos 2>&1 | Out-String
        $code = $LASTEXITCODE
        $ErrorActionPreference = "Stop"
        if (Test-Path (Join-Path $work "no_instalar")) { throw "instaló un paquete alterado" }
        if ($out -notmatch "no coincide con su manifiesto") { throw "no se rechazó por la huella: $out" }
        "rechazado (salida $code): huella de documentacion\LIMITACIONES.md"
    }
} finally {
    if (Test-Path $destino) { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $destino "desinstalar.ps1") | Out-Null }
    $res = [ordered]@{fecha = (Get-Date -Format s); equipo = $env:COMPUTERNAME; windows = [Environment]::OSVersion.VersionString
                      ok = (@($pasos | Where-Object { -not $_.ok }).Count -eq 0); pasos = $pasos}
    $res | ConvertTo-Json -Depth 6 | Out-File -Encoding utf8 $Informe
    $pasos | ForEach-Object { "{0,-34} {1}  {2}s" -f $_.paso, $(if ($_.ok) { "ok" } else { "FALLO: " + $_.error }), $_.s }
}
