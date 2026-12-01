# Ciclo completo del instalador de Inno Setup de Señalidor en este equipo (instalación por usuario, en silencio).
# Instalar → accesos, entrada de desinstalación, integridad → autoprueba del programa instalado → datos de usuario →
# actualizar encima (misma versión) → desinstalar → programa eliminado y datos conservados → reinstalar → autoprueba
# abriendo el proyecto anterior → desinstalar (estado final limpio).
# Usa una carpeta APPDATA temporal para el programa, de modo que no toca la configuración real del usuario.
# Uso: powershell -ExecutionPolicy Bypass -File tools\prueba_instalador_inno.ps1 -Instalador ruta.exe [-Informe ruta.json]
#      [-Anterior instalador_previo.exe]: N05; instala antes la versión previa, la usa y actualiza encima
param(
    [Parameter(Mandatory = $true)][string]$Instalador,
    [string]$Anterior = "",
    [string]$Informe = "$env:USERPROFILE\efanalyzer_build\prueba_instalador_inno\informe.json",
    # L01: identidad de la instalación que se prueba (por defecto, la de siempre)
    [string]$Carpeta = "Senalidor",
    [string]$AppId = "{6E1B3B6C-4C5E-4F0E-9B6A-5E6A1D2C9F31}",
    [string]$Grupo = "Señalidor",
    [string]$Acceso = "Señalidor"
)
$ErrorActionPreference = "Stop"
$work = Split-Path -Parent $Informe
if (Test-Path $work) { Remove-Item -Recurse -Force $work }
New-Item -ItemType Directory -Force $work | Out-Null
$destino = Join-Path $env:LOCALAPPDATA "Programs\$Carpeta"
$uninstKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\${AppId}_is1"
$grupo = Join-Path ([Environment]::GetFolderPath("Programs")) $Grupo
if (Test-Path $destino) { throw "Ya hay una instalación en ${destino}: desinstálela antes de la prueba." }
$pasos = New-Object System.Collections.ArrayList
function Paso($nombre, [scriptblock]$b) {
    $t = Get-Date
    try { $info = & $b; [void]$pasos.Add([ordered]@{paso = $nombre; ok = $true; info = $info; s = [math]::Round(((Get-Date) - $t).TotalSeconds, 1)}) }
    catch { [void]$pasos.Add([ordered]@{paso = $nombre; ok = $false; error = "$_"; s = [math]::Round(((Get-Date) - $t).TotalSeconds, 1)}); throw }
}
function Instalar($tag, $exe = $Instalador) {
    $log = Join-Path $work "instalar_$tag.log"
    $p = Start-Process $exe -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER", "/LOG=`"$log`"" -Wait -PassThru
    if ($p.ExitCode -ne 0) { throw "el instalador devolvió $($p.ExitCode)" }
    if (-not (Test-Path (Join-Path $destino "Senalidor.exe"))) { throw "no se instaló Senalidor.exe" }
    "salida 0"
}
function Desinstalar($tag) {
    $u = Join-Path $destino "unins000.exe"
    if (-not (Test-Path $u)) { throw "falta $u" }
    $p = Start-Process $u -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=`"$(Join-Path $work "desinstalar_$tag.log")`"" -Wait -PassThru
    # el desinstalador de Inno termina copiándose a una carpeta temporal: esperar a que se borre la carpeta
    for ($i = 0; $i -lt 60 -and (Test-Path (Join-Path $destino "Senalidor.exe")); $i++) { Start-Sleep -Milliseconds 500 }
    "salida $($p.ExitCode)"
}
function Autoprueba($sub) {
    $d = Join-Path $work $sub
    New-Item -ItemType Directory -Force $d | Out-Null
    $env:APPDATA = Join-Path $work "appdata"
    $env:EF_AUTOPRUEBA = Join-Path $d "autoprueba.json"
    $env:EF_SIN_PRESENTACION = "1"
    $p = Start-Process (Join-Path $destino "Senalidor.exe") -PassThru -Wait
    Remove-Item Env:\EF_AUTOPRUEBA
    $r = Get-Content (Join-Path $d "autoprueba.json") -Raw -Encoding UTF8 | ConvertFrom-Json
    if (-not $r.ok -or -not $r.congelado) { throw "autoprueba fallida o no congelada" }
    [ordered]@{salida = $p.ExitCode; segundos = $r.segundos; pasos = @($r.pasos | ForEach-Object { $_.paso })}
}
try {
    Paso "firma_y_huella_del_instalador" { [ordered]@{sha256 = (Get-FileHash $Instalador).Hash.ToLower(); firma = "$((Get-AuthenticodeSignature $Instalador).Status)"} }
    if ($Anterior) {
        Paso "instalar_version_anterior" { Instalar "0" $Anterior | Out-Null; (Get-ItemProperty $uninstKey).DisplayVersion }
        Paso "flujo_completo_version_anterior" { Autoprueba "uso0" }
        Paso "datos_de_la_version_anterior" {
            [ordered]@{proyecto = (Get-FileHash (Join-Path $work "uso0\autoprueba.efproj")).Hash
                       configuracion = (Test-Path (Join-Path $work "appdata\efanalyzer\efanalyzer.ini"))}
        }
    }
    Paso "instalar" { Instalar "1" }
    if ($Anterior) {
        Paso "actualizado_desde_la_version_anterior" {
            $k = Get-ItemProperty $uninstKey
            $antes = ($pasos | Where-Object { $_.paso -eq "datos_de_la_version_anterior" }).info
            if ((Get-FileHash (Join-Path $work "uso0\autoprueba.efproj")).Hash -ne $antes.proyecto) { throw "el proyecto de la versión anterior cambió" }
            if (-not (Test-Path (Join-Path $work "appdata\efanalyzer\efanalyzer.ini"))) { throw "se perdió la configuración" }
            $n = @(Get-ChildItem "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall" | Where-Object { $_.PSChildName -eq "${AppId}_is1" }).Count
            if ($n -ne 1) { throw "hay $n entradas de desinstalación" }
            [ordered]@{version = $k.DisplayVersion; editor = $k.Publisher}
        }
    }
    Paso "acceso_menu_inicio" { $l = Join-Path $grupo "$Acceso.lnk"; if (-not (Test-Path $l)) { throw "falta $l" }; (Get-ChildItem $grupo).Name }
    Paso "sin_acceso_escritorio_por_defecto" { if (Test-Path (Join-Path ([Environment]::GetFolderPath("Desktop")) "$Acceso.lnk")) { throw "creó acceso en el escritorio sin pedirlo" }; "ok" }
    Paso "entrada_de_desinstalacion" { $k = Get-ItemProperty $uninstKey; [ordered]@{nombre = $k.DisplayName; version = $k.DisplayVersion; editor = $k.Publisher} }
    Paso "verificar_integridad" { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $destino "verificar_instalacion.ps1"); if ($LASTEXITCODE) { throw "integridad: $LASTEXITCODE" }; "ok" }
    Paso "flujo_completo_instalado" { Autoprueba "uso1" }
    Paso "crear_datos_de_usuario" {
        $proj = Join-Path $work "uso1\autoprueba.efproj"
        [ordered]@{proyecto = (Get-FileHash $proj).Hash; configuracion = (Test-Path (Join-Path $work "appdata\efanalyzer\efanalyzer.ini"))}
    }
    Paso "actualizar_encima" { Instalar "2"; & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $destino "verificar_instalacion.ps1") | Out-Null; if ($LASTEXITCODE) { throw "integridad tras actualizar" }; "ok" }
    Paso "desinstalar" { Desinstalar "1" }
    Paso "programa_y_accesos_eliminados" {
        if (Test-Path (Join-Path $destino "Senalidor.exe")) { throw "sigue el programa" }
        if (Test-Path $grupo) { throw "sigue el grupo del menú Inicio" }
        if (Test-Path $uninstKey) { throw "sigue la entrada de desinstalación" }
        "ok"
    }
    Paso "datos_de_usuario_conservados" {
        $antes = ($pasos | Where-Object { $_.paso -eq "crear_datos_de_usuario" }).info.proyecto
        if ((Get-FileHash (Join-Path $work "uso1\autoprueba.efproj")).Hash -ne $antes) { throw "el proyecto cambió" }
        if (-not (Test-Path (Join-Path $work "appdata\efanalyzer\efanalyzer.ini"))) { throw "se borró la configuración" }
        "ok"
    }
    Paso "reinstalar" { Instalar "3" }
    Paso "flujo_completo_reinstalado" { Autoprueba "uso2" }
} finally {
    if (Test-Path (Join-Path $destino "unins000.exe")) { Desinstalar "final" | Out-Null }
    $res = [ordered]@{fecha = (Get-Date -Format s); equipo = $env:COMPUTERNAME; windows = [Environment]::OSVersion.VersionString
                      instalador = $Instalador; ok = (@($pasos | Where-Object { -not $_.ok }).Count -eq 0); pasos = $pasos}
    $res | ConvertTo-Json -Depth 6 | Out-File -Encoding utf8 $Informe
    $pasos | ForEach-Object { "{0,-36} {1}  {2}s" -f $_.paso, $(if ($_.ok) { "ok" } else { "FALLO: " + $_.error }), $_.s }
}
