# Instalación de Señalidor

Software de investigación; no es un dispositivo médico. Uso interno del laboratorio: no publicar.

Requisitos: Windows 11 de 64 bits (único sistema probado), unos 250 MB de disco, usuario normal (no hace falta administrador). No necesita Python ni LabChart.

## Opción 1: instalador (recomendada)

Doble clic en `Senalidor-<versión>-instalador-x64.exe`.

1. Si Windows muestra «Windows protegió su PC» (el instalador no está firmado), compruebe primero la huella del archivo con la que figura en `SHA256SUMS.txt` del paquete:
   `Get-FileHash .\Senalidor-<versión>-instalador-x64.exe` en PowerShell. Si coincide, elija «Más información» > «Ejecutar de todas formas».
2. Lea y acepte el aviso de uso.
3. Elija la carpeta (por defecto `%LOCALAPPDATA%\Programs\Senalidor`) y, si quiere, el acceso en el escritorio.
4. Al terminar puede abrir Señalidor.

Actualizar: ejecute el instalador de la versión nueva; detecta la instalación anterior y la sustituye en la misma carpeta. Los proyectos y la configuración no se tocan.

Desinstalar: Configuración de Windows > Aplicaciones > Aplicaciones instaladas > Señalidor > Desinstalar, o «Desinstalar Señalidor» en el menú Inicio.

## Opción 2: instalador de PowerShell

En la carpeta `programa` del paquete:

```powershell
powershell -ExecutionPolicy Bypass -File instalar.ps1              # acceso en el menú Inicio
powershell -ExecutionPolicy Bypass -File instalar.ps1 -Escritorio  # y en el escritorio
```

Comprueba la huella SHA-256 de cada archivo antes y después de copiar e instala en `%LOCALAPPDATA%\Programs\Senalidor`. Si una huella no coincide, no instala nada. Desinstalar:

```powershell
powershell -ExecutionPolicy Bypass -File "%LOCALAPPDATA%\Programs\Senalidor\desinstalar.ps1"
```

Opciones: `-BorrarConfiguracion` y `-BorrarCache`.

## Usar sin instalar

Abra `Senalidor\Senalidor.exe` directamente.

## Comprobar una instalación

```powershell
powershell -ExecutionPolicy Bypass -File "%LOCALAPPDATA%\Programs\Senalidor\verificar_instalacion.ps1"
```

Compara cada archivo con su huella en `SHA256SUMS.txt`. Salida 0 = correcto.

## Qué se conserva al desinstalar

Proyectos `.efproj` (donde usted los guardó), configuración y perfiles (`%APPDATA%\efanalyzer`), caché (`%LOCALAPPDATA%\efanalyzer\cache`) y copias de recuperación (`%LOCALAPPDATA%\efanalyzer\recuperacion`).

## Solución de problemas

| Problema | Qué hacer |
|---|---|
| SmartScreen bloquea el instalador | Compruebe la huella; «Más información» > «Ejecutar de todas formas». No desactive SmartScreen. |
| «No se puede ejecutar scripts» con `instalar.ps1` | Use la línea completa con `-ExecutionPolicy Bypass`, que solo afecta a esa ejecución. |
| `instalar.ps1` dice que una huella no coincide | El paquete está incompleto o alterado: vuelva a copiarlo desde el original. |
| El programa no abre tras instalar | Ejecute `verificar_instalacion.ps1`; revise `%APPDATA%\efanalyzer\errores.log`. |
| Existe la versión anterior «Analizador Electrofisiológico» | Señalidor se instala aparte. Quite la anterior con su `desinstalar.ps1`; los proyectos se conservan y se abren en Señalidor. |
| Antivirus que retiene `Senalidor.exe` | Programas empaquetados con PyInstaller a veces generan falsos positivos. Compruebe la huella y consulte con el responsable de informática; no desactive el antivirus. |

## Estado

Probado solo en el equipo de desarrollo (Windows 11 Home x64, build 26300): los dos instaladores instalan, ejecutan un flujo completo con el programa instalado, actualizan, desinstalan conservando los datos del usuario y reinstalan; el de PowerShell además rechaza un paquete alterado. No se ha probado en otro equipo.
