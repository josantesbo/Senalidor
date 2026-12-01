<#
S100 (sección 44): firma Authenticode de Señalidor, preparada pero sin certificado.

Uso:
  powershell -NoProfile -ExecutionPolicy Bypass -File tools\firmar_authenticode.ps1 -Archivos a.exe,b.exe -SoloComprobar -Informe estado.json
  powershell -NoProfile -ExecutionPolicy Bypass -File tools\firmar_authenticode.ps1 -Archivos a.exe -Huella <SHA1 del certificado> -Informe estado.json

Reglas:
- No crea certificados (tampoco autofirmados) ni finge una firma: el estado de cada archivo es el que devuelve
  Windows (Get-AuthenticodeSignature) después de firmar.
- El certificado se toma del almacén de certificados del usuario o del equipo por su huella (o de un token
  hardware). No se aceptan contraseñas en la línea de órdenes ni archivos .pfx dentro del repositorio.
- Sin signtool o sin certificado, el informe dice «NO FIRMADO» con el motivo y el código de salida es 3.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string[]]$Archivos,
    [string]$Huella = "",
    [string]$ServidorSello = "http://timestamp.digicert.com",
    [switch]$SoloComprobar,
    [string]$Informe = ""
)
$ErrorActionPreference = "Stop"

function Get-EstadoFirma([string]$ruta) {
    $s = Get-AuthenticodeSignature -FilePath $ruta
    # sin rutas locales ni nombre de usuario en el informe (va al paquete de entrega)
    $completa = (Resolve-Path -LiteralPath $ruta).Path
    $msg = ([string]$s.StatusMessage).Replace($completa, [System.IO.Path]::GetFileName($ruta))
    if ($env:USERPROFILE) { $msg = $msg.Replace($env:USERPROFILE, "%USERPROFILE%") }
    [ordered]@{
        archivo   = [System.IO.Path]::GetFileName($ruta)
        sha256    = (Get-FileHash -Algorithm SHA256 -LiteralPath $ruta).Hash.ToLower()
        estado    = [string]$s.Status
        firmante  = $(if ($s.SignerCertificate) { $s.SignerCertificate.Subject } else { "" })
        sello     = $(if ($s.TimeStamperCertificate) { $s.TimeStamperCertificate.Subject } else { "" })
        mensaje   = $msg
    }
}

function Find-SignTool {
    $cmd = Get-Command signtool.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $raices = @("${env:ProgramFiles(x86)}\Windows Kits\10\bin", "$env:ProgramFiles\Windows Kits\10\bin")
    foreach ($r in $raices) {
        if (Test-Path $r) {
            $c = Get-ChildItem -Path $r -Recurse -Filter signtool.exe -ErrorAction SilentlyContinue |
                 Where-Object { $_.FullName -match "\\x64\\" } | Sort-Object FullName -Descending | Select-Object -First 1
            if ($c) { return $c.FullName }
        }
    }
    return $null
}

$resultado = [ordered]@{ fecha = (Get-Date).ToString("s"); accion = ""; motivo = ""; archivos = @() }
foreach ($a in $Archivos) {
    if (-not (Test-Path -LiteralPath $a)) { throw "No existe: $a" }
}

$codigo = 0
if ($SoloComprobar) {
    $resultado.accion = "comprobar"
} else {
    $signtool = Find-SignTool
    $cert = $null
    if ($Huella) {
        $cert = Get-ChildItem -Path Cert:\CurrentUser\My, Cert:\LocalMachine\My -ErrorAction SilentlyContinue |
                Where-Object { $_.Thumbprint -eq $Huella.ToUpper() -and $_.HasPrivateKey -and
                               ($_.EnhancedKeyUsageList.ObjectId -contains "1.3.6.1.5.5.7.3.3") } | Select-Object -First 1
    }
    if (-not $signtool) {
        $resultado.accion = "NO FIRMADO"; $resultado.motivo = "signtool.exe no está instalado (Windows SDK)"; $codigo = 3
    } elseif (-not $cert) {
        $resultado.accion = "NO FIRMADO"
        $resultado.motivo = "no hay un certificado de firma de código con clave privada para la huella indicada"
        $codigo = 3
    } else {
        $resultado.accion = "firmar"
        & $signtool sign /sha1 $cert.Thumbprint /fd SHA256 /tr $ServidorSello /td SHA256 /d "Señalidor" @Archivos
        if ($LASTEXITCODE -ne 0) { $resultado.motivo = "signtool devolvió $LASTEXITCODE"; $codigo = 4 }
    }
}
foreach ($a in $Archivos) { $resultado.archivos += (Get-EstadoFirma $a) }
if ($codigo -eq 0 -and -not $SoloComprobar) {
    if (@($resultado.archivos | Where-Object { $_.estado -ne "Valid" }).Count -gt 0) {
        $resultado.motivo = "Windows no valida la firma de todos los archivos"; $codigo = 5
    }
}
$json = $resultado | ConvertTo-Json -Depth 4
if ($Informe) { Set-Content -LiteralPath $Informe -Value $json -Encoding UTF8 }
$json
exit $codigo
