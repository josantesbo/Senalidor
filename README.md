<p align="center">
  <img src="assets/banner.png" alt="Señalidor: análisis de señales electrofisiológicas">
</p>

<h1 align="center">Señalidor</h1>

<p align="center">
  <b>Programa de escritorio para analizar ECG, presión arterial y respuestas evocadas</b><br>
  Humano, rata y ratón · En español · Cada valor conserva su procedencia
</p>

<p align="center">
  <img src="https://img.shields.io/badge/versi%C3%B3n-1.2.1-0f6b78" alt="Versión 1.2.1">
  <img src="https://img.shields.io/badge/Windows-x64-0f3d5e" alt="Windows x64">
  <img src="https://img.shields.io/badge/Python-3.11-0f3d5e" alt="Python 3.11">
  <img src="https://img.shields.io/badge/interfaz-Qt%20(PySide6)-0f3d5e" alt="Qt (PySide6)">
  <img src="https://img.shields.io/badge/licencia-MIT-0f6b78" alt="Licencia MIT">
  <img src="https://img.shields.io/badge/uso-investigaci%C3%B3n-b7791f" alt="Uso en investigación">
</p>

<p align="center">
  <a href="https://github.com/josantesbo/Senalidor/releases/latest"><b>Descargar para Windows</b></a> ·
  <a href="docs/guias/GUIA_COMPLETA.md">Guía completa</a> ·
  <a href="docs/MANUAL_CIENTIFICO.md">Manual científico</a> ·
  <a href="docs/LIMITACIONES.md">Limitaciones</a>
</p>

> [!IMPORTANT]
> Señalidor es software de investigación. No es un dispositivo médico ni una herramienta de diagnóstico, y no está autorizado para uso clínico.

![Análisis de un ECG sintético en Señalidor](docs/guias/img/g03_ecg_analizado.png)

## Cómo nació

Señalidor nació en el Laboratorio de Farmacia Clínica del Dr. Jose Gustavo Lopez y Lopez, para apoyar al M.C. Fausto Atonal Flores, el Dr. Fausto: la idea era ayudarlo a leer mejor y más rápido los electrocardiogramas.

El laboratorio exporta sus registros de LabChart 7 como texto y anota las mediciones en hojas de Excel, donde no quedan guardados los eventos ni los límites con los que se obtuvo cada número. Señalidor mantiene unidos el número y la señal. Guarda qué canal se midió, con qué parámetros, qué se corrigió a mano y qué falta por revisar. Si algo no se puede medir, la celda queda vacía.

El primer commit es del 22 de octubre de 2026. Esa versión ya importaba registros, medía respuestas evocadas y detectaba latidos. La 1.0.0 llegó el 20 de noviembre. Al usar la 1.1.1, Isac encontró que un marcador puesto a mano aparecía en la gráfica sin entrar en la medición; la 1.2.0 corrigió las tres causas.

### Primeras experiencias

Aunque Señalidor no está autorizado para uso clínico, el Dr. Fausto ya lo ha usado junto con Isac para analizar electrocardiogramas con fines de investigación. Los resultados fueron los que esperaban, y ambos están encantados y sorprendidos con el programa.

Es su experiencia de uso, contada por el autor. No sustituye la validación formal, que sigue pendiente.

### El logotipo

<img src="assets/logo.svg" width="110" align="left" alt="Logotipo de Señalidor">

Un solo trazo dibuja dos cosas: un latido, con su onda P y su complejo QRS, y la silueta de una rata de laboratorio. El lomo, el hocico y el vientre continúan la línea del ECG. Es un diseño original del proyecto.

<br clear="left">

## El autor

Señalidor es obra de **Jose Antonio Espinosa Bolaños**, químico farmacobiólogo y autor también de [Fructosita](https://github.com/josantesbo/Fructosita-Chess-Engine), un motor de ajedrez. El M.C. Fausto Atonal Flores revisó el programa. El código y la documentación se escribieron con Claude (Anthropic) como asistente de programación, bajo la dirección del autor. Los detalles están en [Créditos](CREDITOS.md).

## Qué hace

| Espacio | Para qué sirve |
|---|---|
| **Datos** | Importa texto de LabChart 7, CSV y XLSX. Los proyectos guardan una copia de los originales con su SHA-256 |
| **Señal** | Filtros, derivada, integral, corrección de basal y espectro. Las transformaciones van en canales nuevos y el original no cambia |
| **ECG** | Detecta R y propone P, QRS y T. Mide RR, FC, PR, QRS, QT, QTc, Tp-Te, TQ y HRV, con parámetros por especie |
| **Presión** | PAS, PAD, PAM, presión de pulso, frecuencia, tiempos, dP/dt y área de cada pulso |
| **Evocados** | Amplitud, latencia, duración y área por evento, además de promedios y curvas de entrada-salida |
| **Multicanal** | Canales apilados o superpuestos y registros sincronizados |
| **Resultados** | Tabla con filtros, bitácora de acciones y procedencia |
| **Comparación** | Medición manual frente a Señalidor, con Bland y Altman por sujeto |
| **Estadística** | t, Mann-Whitney, Wilcoxon, ANOVA, Kruskal-Wallis y Friedman, con comparaciones múltiples y gráficas |
| **Exportación** | XLSX, CSV, texto, informes y figuras PNG, TIFF, SVG o PDF |

También procesa carpetas completas por lotes e incluye recorridos guiados dentro de la ventana.

<table>
  <tr>
    <td width="50%"><img src="docs/guias/img/c04_presion.png" alt="Espacio Presión"><br><b>Presión arterial, pulso a pulso</b></td>
    <td width="50%"><img src="docs/guias/img/g14_estadistica_grafica.png" alt="Espacio Estadística"><br><b>Estadística y gráficas</b></td>
  </tr>
  <tr>
    <td><img src="docs/img/03_evocados.png" alt="Espacio Evocados"><br><b>Respuestas evocadas</b></td>
    <td><img src="docs/guias/img/c05_multicanal.png" alt="Espacio Multicanal"><br><b>Varios canales a la vez</b></td>
  </tr>
</table>

<p align="center"><sub>Las capturas usan registros sintéticos; los valores de la gráfica de estadística son inventados.</sub></p>

## Del registro al resultado

```mermaid
flowchart LR
  A["Registro<br/>TXT, CSV o XLSX"] --> B["Calidad<br/>de la señal"]
  B --> C["Detección<br/>y medición"]
  C --> D["Revisión y<br/>corrección manual"]
  D --> E["Estadística"]
  D --> F["Exportación<br/>e informes"]
```

Cada resultado lleva uno de estos estados: automático, revisado, corregido manualmente, requiere revisión, no evaluable o no disponible. «Automático» no significa validado.

## Instalación

1. Descargue `Senalidor-1.2.1-instalador-x64.exe` de [Releases](https://github.com/josantesbo/Senalidor/releases/latest).
2. Ábralo. No pide permisos de administrador ni requiere Python, LabChart o conexión a Internet.
3. El instalador no está firmado. Si Windows muestra el aviso de SmartScreen, elija «Más información» y «Ejecutar de todas formas».
4. En la pantalla de inicio, pulse **Datos sintéticos de demostración** o **Recorrido guiado**.

Para comprobar la descarga en PowerShell:

```powershell
Get-FileHash .\Senalidor-1.2.1-instalador-x64.exe
# 522F9C904643DA458FEDFC1CB71AE2E6950F856F7D52B2FA83E46945E6805026
```

Se probó en Windows 11 de 64 bits. Windows 10 x64 (1809 o posterior) está admitido, pero no se ha probado en un equipo con ese sistema.

## Qué está comprobado

| Función | Datos | Resultado |
|---|---|---|
| Detección de R en humano | QT Database (PhysioNet), 105 registros | Sensibilidad de 98 a 99 %, VPP de 97,6 a 99,8 % |
| Control de calidad del ECG | 510 registros sintéticos de validación | RR erróneos entregados como automáticos: de 3812 a 64 frente a la versión anterior |
| Control de calidad con ruido real | MIT-BIH Noise Stress Test, 12 registros | En los tramos con ruido, de 1940 a 447 RR erróneos |
| Presión arterial | Señales sintéticas limpias de validación | Error de PAS, PAD y PAM: 0,69, 0,02 y 0,04 mmHg |
| Programa completo | Pruebas automáticas | 1194 de 1194 en la compilación 1.2.1 |

Las filas de calidad y presión corresponden a la evaluación de la versión 1.0.

**Lo que falta:**

- Comparar con mediciones manuales en registros del laboratorio.
- Una referencia anotada para el ECG de rata y ratón.
- Mejorar la delimitación asistida de P, QRS y T, que no alcanza las tolerancias CSE y siempre requiere revisión.
- Corregir el inicio de P con ruido: en el peor caso sintético se aparta 67 ms.

El detalle está en [Validación](docs/SEÑALIDOR_VALIDACION.md) y [Limitaciones](docs/LIMITACIONES.md).

## Historia de versiones

| Versión | Fecha (2026) | Qué trajo |
|---|---|---|
| 0.1 | 22 de octubre | Importación, canales derivados, evocados, primer ECG y proyectos |
| 0.2 | 22 y 23 de octubre | Derivada e integral con las convenciones de LabChart, ejecutable e instalador |
| 0.9.0a1 | 12 de noviembre | HRV por especie y alcance exacto de cada exportación |
| 1.0.0 | 20 de noviembre | Calidad de señal, presión arterial, comparación con Bland y Altman y libro de Excel científico |
| 1.1.0 | 24 de noviembre | Interfaz rediseñada, figuras por animal y calibración de presión |
| 1.2.0 | 25 de noviembre | Espacio Estadística y corrección de los marcadores manuales |
| 1.2.1 | 25 de noviembre | Correcciones y guía completa con imágenes. Primera versión publicada en GitHub, el 30 de noviembre |

Todas las versiones están en el [registro de cambios](CHANGELOG.md).

## Documentación

| Para empezar | Método | Desarrollo |
|---|---|---|
| [Guía paso a paso](docs/guias/GUIA_PASO_A_PASO.md) | [Manual científico](docs/MANUAL_CIENTIFICO.md) | [Arquitectura](docs/ARQUITECTURA.md) |
| [Guía completa](docs/guias/GUIA_COMPLETA.md) | [Metodología](docs/SEÑALIDOR_METODOLOGIA.md) | [Manual técnico](docs/MANUAL_TECNICO.md) |
| [Manual de usuario](docs/MANUAL_DE_USUARIO.md) | [ECG por especie](docs/guias/GUIA_ECG_ESPECIES.md) | [Cómo contribuir](CONTRIBUTING.md) |
| [Preguntas frecuentes](docs/PREGUNTAS_FRECUENTES.md) | [Variabilidad (HRV)](docs/guias/GUIA_HRV.md) | [Licencias de terceros](LICENCIAS_TERCEROS.md) |

Algunos documentos citan informes internos o resultados del laboratorio que no se publican aquí.

## Ejecutar desde el código

Requiere Windows y Python 3.11.

```powershell
git clone https://github.com/josantesbo/Senalidor.git
cd Senalidor
powershell -ExecutionPolicy Bypass -File tools\crear_entorno.ps1
$py = "$env:USERPROFILE\.venvs\analizador-ef\Scripts\python.exe"
& $py -m efanalyzer datos_sinteticos\SINTETICO_demo.efproj
& $py -m pytest -q
```

El paquete de Python se llama `efanalyzer` por compatibilidad con proyectos anteriores. El repositorio no contiene registros de personas ni de animales: los archivos de `datos_sinteticos` están generados por el programa.

## Errores y sugerencias

Abra un [issue](https://github.com/josantesbo/Senalidor/issues) con la versión, los pasos y lo que esperaba ver. **No adjunte registros de pacientes ni datos que identifiquen a una persona.** Si puede, reproduzca el problema con un ejemplo sintético.

## Licencia

[MIT](LICENSE). © 2026 Jose Antonio Espinosa Bolaños. Las bibliotecas de terceros conservan sus [licencias](LICENCIAS_TERCEROS.md). LabChart y ADInstruments son marcas de sus titulares; este proyecto no está afiliado a ellos.
