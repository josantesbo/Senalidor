; Instalador de Señalidor para Windows 11 x64 (Inno Setup 6.x o 7.x).
; Compilar:  ISCC.exe /DVersion=0.3.0 /DFuente=C:\Users\...\efanalyzer_build\dist\Senalidor packaging\senalidor.iss
; Instalación por usuario, sin permisos de administrador. No incluye datos experimentales.

#ifndef Version
  #define Version "0.0.0"
#endif
#ifndef VersionCompleta
  #define VersionCompleta Version
#endif
#ifndef Fuente
  #define Fuente "..\..\..\..\efanalyzer_build\dist\Senalidor"
#endif
#ifndef Salida
  #define Salida "..\..\..\..\efanalyzer_build\instalador"
#endif
; L01: identidad de la instalación. Los valores por defecto son los de siempre; una candidata se compila con otro
; AppId, otra carpeta y otro grupo para instalarse al lado de las versiones anteriores sin reemplazarlas.
#ifndef AppIdent
  #define AppIdent "{6E1B3B6C-4C5E-4F0E-9B6A-5E6A1D2C9F31}"
#endif
#ifndef Carpeta
  #define Carpeta "Senalidor"
#endif
#ifndef Grupo
  #define Grupo "Señalidor"
#endif
#ifndef NombreVisible
  #define NombreVisible "Señalidor"
#endif

[Setup]
; identificador fijo: permite detectar y actualizar instalaciones anteriores de Señalidor
AppId={#StringChange(AppIdent, '{', '{{')}
AppName={#NombreVisible}
AppVersion={#VersionCompleta}
AppVerName={#NombreVisible} {#VersionCompleta}
AppPublisher=Señalidor, proyecto de investigación (sin aval institucional)
AppComments=Analizador electrofisiológico desarrollado para el Laboratorio de Farmacia Clínica. Software de investigación; no es un dispositivo médico ni una herramienta de diagnóstico clínico.
VersionInfoVersion={#Version}
VersionInfoProductName=Señalidor
VersionInfoDescription=Instalador de Señalidor
DefaultDirName={autopf}\{#Carpeta}
DefaultGroupName={#Grupo}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
UsePreviousAppDir=yes
; S100: el grupo del menú Inicio es siempre el de esta versión (al actualizar desde el piloto no se queda el antiguo)
UsePreviousGroup=no
CloseApplications=yes
OutputDir={#Salida}
OutputBaseFilename=Senalidor-{#VersionCompleta}-instalador-x64
SetupIconFile=senalidor.ico
UninstallDisplayIcon={app}\Senalidor.exe
UninstallDisplayName={#NombreVisible} {#VersionCompleta}
WizardImageFile=instalador_lateral.bmp
WizardSmallImageFile=instalador_pequeno.bmp
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
LicenseFile=AVISO_INSTALACION.txt

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"; Flags: unchecked

[Files]
; programa completo (ejecutable, bibliotecas, recursos, documentación, manifiesto SHA256SUMS y BUILD_INFO)
Source: "{#Fuente}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "verificar_instalacion.ps1"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#NombreVisible}"; Filename: "{app}\Senalidor.exe"; Comment: "Analizador electrofisiológico desarrollado para el Laboratorio de Farmacia Clínica"
Name: "{group}\Documentación de {#NombreVisible}"; Filename: "{app}\documentacion"
Name: "{group}\Desinstalar {#NombreVisible}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#NombreVisible}"; Filename: "{app}\Senalidor.exe"; Tasks: escritorio

[Run]
Filename: "{app}\Senalidor.exe"; Description: "Abrir Señalidor"; Flags: nowait postinstall skipifsilent

[InstallDelete]
; S100: al actualizar desde el piloto (mismo AppId), se quitan sus accesos con el nombre antiguo; solo accesos, nunca datos
Type: filesandordirs; Name: "{autoprograms}\Señalidor (piloto de laboratorio)"
Type: files; Name: "{autodesktop}\Señalidor (piloto de laboratorio).lnk"

[UninstallDelete]
; solo lo que el propio programa genera junto al ejecutable; nunca proyectos, configuración ni caché del usuario
Type: filesandordirs; Name: "{app}\__pycache__"

[Code]
// Aviso si existe la versión anterior instalada con el script de PowerShell (AnalizadorElectrofisiologico).
function InitializeSetup(): Boolean;
var
  Old: String;
begin
  Result := True;
  Old := ExpandConstant('{localappdata}\Programs\AnalizadorElectrofisiologico');
  if DirExists(Old) then
    MsgBox('Se encontró una instalación anterior con el nombre «Analizador Electrofisiológico» en' + #13#10 + Old + #13#10#13#10 +
           'Señalidor se instala aparte. Puede desinstalar la anterior con su script desinstalar.ps1; los proyectos .efproj y la configuración se conservan.',
           mbInformation, MB_OK);
end;
