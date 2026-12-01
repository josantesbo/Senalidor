# Concordancia manual–automática (herramienta de P0-02, corregida en P0-05)

Herramienta local para comparar mediciones manuales de ECG con las de Señalidor. Está separada de los algoritmos: no
cambia ninguna medición y no necesita red ni dependencias nuevas (numpy; scipy para el cuantil t). Código:
`efanalyzer/validation/concordance.py`; línea de comandos: `tools/concordancia.py`; plantilla Excel:
`tools/plantilla_medico.py`; pruebas: `tests/test_p002_concordancia.py`, `test_p003_concordancia_auditoria.py`,
`test_p004_estadistica.py` y `test_p005_integridad.py` (solo datos sintéticos).

**Uso con registros reales:** solo con autorización del investigador, con seudónimos y siguiendo el protocolo piloto
(`docs/PROTOCOLO_CONCORDANCIA_PILOTO.md` y su revisión 1.1 en borrador de D01). Los registros de validación no se
usan para ajustar el programa.

## Uso

```powershell
$py = "$env:USERPROFILE\.venvs\analizador-ef\Scripts\python.exe"
& $py tools\concordancia.py --plantilla mediciones_manuales.csv             # plantilla CSV vacía
& $py tools\plantilla_medico.py plantilla.xlsx                             # plantilla Excel del médico
& $py tools\concordancia.py --demo C:\ruta\demo                            # ensayo sintético (un grupo)
& $py tools\concordancia.py --demo-integridad C:\ruta\demo2                # ensayo sintético de P0-05
& $py tools\concordancia.py --manual m1.xlsx --manual m2.xlsx --proyecto ECG-V01.efproj --derivacion "Canal 1=II" --metodo A --salida informe
& $py tools\concordancia.py --manual manual.csv --auto auto.csv --salida informe
```

- `--manual`, `--auto` y `--proyecto` se pueden repetir. Las identidades se comprueban también **entre archivos**.
- Del proyecto `.efproj` solo se lee `manifest.json` (tabla de resultados y marcadores), nunca la señal. La derivación
  es el nombre del canal en el proyecto, o la que se declare con `--derivacion "canal del proyecto=derivación"`.
  Nunca se deduce: si no coincide con la de la referencia, el latido queda «derivación sin correspondencia».
- `--metodo` etiqueta el método comparado (A, B0, B1…) en el informe y en `pares.csv`.

## Plantilla

Una fila por latido medido, evaluador y sesión. Columnas: `registro, sujeto, canal, condicion, conjunto, evaluador,
sesion, latido, t_R_s, estado, P_inicio_s, QRS_inicio_s, QRS_fin_s, T_pico_s, T_fin_s, QRS_inicio_siguiente_s,
RR_ms, PR_ms, QRS_ms, QT_ms, TQ_ms, TpTe_ms, confianza, notas`.

| Campo | Regla |
|---|---|
| registro | seudónimo, nunca nombres; un registro pertenece a **un solo** sujeto |
| sujeto | seudónimo, **obligatorio** en la referencia (P0-05: ya no se sustituye por el registro); escrito siempre igual |
| canal | derivación, **obligatoria**; no se deduce ni se inventa |
| condicion | **obligatoria en la referencia** (C01); con una sola condición se escribe igualmente (p. ej. basal) |
| conjunto | **obligatorio en la referencia** (C01): piloto, validacion o desarrollo; nunca se mezclan en un resultado |
| t_R_s | tiempo aproximado del R en segundos, en la base de tiempo del registro; obligatorio; **solo sirve para emparejar** |
| latido | número de latido, único dentro del registro, la derivación, el evaluador y la sesión |
| puntos `_s` | segundos; intervalos `_ms`: milisegundos |
| QRS_inicio_siguiente_s | inicio del QRS del latido **real** inmediatamente siguiente (aunque no esté seleccionado), en s |
| RR_ms | R de este latido − R del latido anterior (misma definición que la tabla de Señalidor) |
| TQ_ms | medición directa; puede ser negativa (ver TQ) |
| celda vacía | no medido |
| `NM` | no medible (cuenta aparte, no entra en los estadísticos) |
| estado | `medido`, `no_medible` (todo el latido) o `ambiguo` (se empareja pero no se compara) |

Validación (niveles en `validacion_entrada.csv`):

- **error** (fila o identidad bloqueada): sin `t_R_s`, `canal` o `sujeto`; estado desconocido; texto en un campo
  numérico; condición ausente cuando otras filas la tienen; fila duplicada (mismo registro, derivación, evaluador,
  sesión y latido, o R a menos de 1 ms: se conserva la primera); registro con varios sujetos; sujetos, registros o
  derivaciones que solo difieren en mayúsculas o espacios (p. ej. «S01» y «s01»).
- **rechazado** (valor fuera de la comparación): intervalo fuera de `LIMITS_MS` (probable unidad equivocada); punto
  a más de 1 s de su R; `QRS_inicio_siguiente_s` que no está entre el R y 3 s después; TQ directo y derivado
  contradictorios.
- **revision** (valor admitido, a revisar): TQ negativo; `QRS_inicio_siguiente_s` presente (consecutividad no
  verificada: la ventana de 3 s no demuestra que sea el latido inmediatamente siguiente).
- **aviso**: columnas desconocidas, puntos fuera de orden.

La plantilla Excel valida cada columna de intervalo con los mismos límites (`LIMITS_MS`), de modo que lo que el
médico puede escribir es exactamente lo que la herramienta no rechaza por unidad.

## Reglas

- **Grupos (P0-05).** Los resultados se calculan por **derivación, condición y conjunto**, por evaluador y sesión, y
  por método. Nunca se combinan derivaciones, condiciones ni conjuntos. Si hay más de un grupo, el resultado no
  tiene un «estadístico global»: cada grupo trae sus estadísticos y sus denominadores (latidos, sujetos y registros
  de referencia).
- **Sujeto.** Es la unidad estadística. Varios registros del mismo sujeto cuentan como un sujeto; las mediciones
  repetidas y los evaluadores no aumentan el número de sujetos. Cinco registros de dos personas son dos sujetos:
  sin IC del sesgo.
- **Intervalos:** de su columna si está; si no, derivados de los puntos del mismo latido. RR solo de `RR_ms`. Nunca
  se inventan puntos a partir de un intervalo.
- **TQ = QRS_inicio del latido real inmediatamente siguiente − T_fin de este latido.**
  - Fuentes de puntos: `QRS_inicio_siguiente_s`; o el latido siguiente medido por el mismo evaluador y sesión con
    número de latido consecutivo. Nunca el siguiente *seleccionado* si hay latidos intermedios, ni un punto
    estimado a partir de t_R ni una medida automática.
  - Si falta T_fin o el QRS siguiente, el TQ derivado no está disponible.
  - Si hay `TQ_ms` y también puntos, deben coincidir con una diferencia ≤ `TQ_TOL_MS` (2 ms); si no, el TQ de ese
    latido se rechaza y se avisa. No se elige un valor. **Esta tolerancia solo está justificada si `TQ_ms` se calculó
    de los mismos puntos escritos con al menos 3 decimales** (discrepancia máxima de redondeo: 1 ms). No sirve para
    comparar dos mediciones independientes (C01).
  - **Piloto inicial:** medir TQ directamente en `TQ_ms` y no rellenar `QRS_inicio_siguiente_s` hasta que la
    derivación desde puntos esté verificada (C01).
  - **Valores negativos:** representables (el fin de T queda después del inicio del QRS siguiente); se admiten desde
    −1000 ms con un aviso de revisión y se cuentan aparte (`n_ref_tq_negativo`). No se asumen fisiológicos: pueden
    reflejar un solapamiento real o un error de delimitación o de captura. **−1000 ms es un límite de captura
    (unidades), no un límite fisiológico demostrado.**
- **Derivación:** solo se empareja con la misma derivación. Si no coincide: «derivación sin correspondencia».
- **Emparejamiento por t_R:** tolerancia = `--tol-ms` o min(50 ms, 0,4 × RR mediano del automático en ese registro).
  Un candidato: emparejado. Dos o más: «ambiguo», no se empareja. Dos latidos manuales sobre el mismo automático:
  «conflicto», ninguno se empareja. Ninguno: «sin pareja». Cada latido queda con su estado y su grupo en
  `pares.csv`.
- **Diferencia:** método − manual (o evaluador A − evaluador B). Puntos en ms.
- **Varios evaluadores o sesiones:** cada uno se compara por separado con el método (una carpeta por evaluador) y,
  además, entre sí, también por grupos.
- **Un método por comparación (C01):** si la serie comparada contiene varios métodos o evaluadores, o latidos
  duplicados del mismo registro (p. ej. dos proyectos), la comparación se detiene con un error explícito.

## Estadística (auditada en P0-03 y P0-04)

Los latidos de un mismo sujeto están correlacionados. Cada resultado estima una cantidad distinta:

| Resultado | Qué estima | Cómo |
|---|---|---|
| Sesgo por sujeto | media, entre sujetos, del sesgo de cada sujeto (cada sujeto pesa igual) | media de las medias por sujeto; es el principal para interpretar |
| IC 95 % del sesgo por sujeto | intervalo para esa media | t de Student sobre las medias por sujeto (k − 1 g.l.); con al menos `--min-sujetos` (5 por defecto, nunca menos de 3) |
| Sesgo por latido | media de las diferencias ponderada por el número de latidos de cada sujeto | media de todas las diferencias; centro de los límites de acuerdo (Bland y Altman 2007). Difiere del anterior si los sujetos con más latidos tienen otro sesgo |
| Límites de acuerdo | intervalo donde caería el 95 % de las diferencias de un latido nuevo de un sujeto nuevo | Bland y Altman (2007), pares emparejados latido a latido, valor verdadero variable; estimación puntual, sin IC |
| Mediana, P10–P90, mediana y P90 de \|dif\| | distribución de las diferencias de los latidos medidos | descriptivos agrupados: los sujetos con más latidos pesan más |
| IC de la mediana de \|dif\| | intervalo para la mediana agrupada de \|dif\| | bootstrap percentil por sujeto, solo con 10 o más sujetos |

Cobertura observada en simulación (P0-04, 400 repeticiones por celda; `p0_04_evidencia\simulacion_ic_p004.md`):

- IC t: 0,94–0,97 con latidos desiguales por sujeto, heterogeneidad entre sujetos, varianzas distintas dentro de
  cada sujeto, autocorrelación AR(1) φ = 0,8, extremos y tamaño de grupo informativo; **0,91–0,93 con efectos de
  sujeto asimétricos**. No se garantiza la cobertura nominal: depende de que las medias por sujeto sean
  aproximadamente simétricas. Con 3 sujetos el intervalo es muy ancho (≈ 4 veces la DE entre sujetos).
- Bootstrap de la mediana de |dif|: 0,85–0,94; por debajo del 95 % incluso con 20 sujetos.
- Límites de acuerdo: proporción media de diferencias nuevas dentro de los límites 0,84–0,92 con 3–5 sujetos (en el
  10 % peor de las repeticiones, hasta 0,64) y 0,93–0,95 con 20 sujetos. Con menos de `--min-sujetos` se marcan
  «orientativos».
- Diseño: la herramienta solo compara pares emparejados por latido. El caso de Bland y Altman de «valor estable»
  (mediciones repetidas no emparejadas del mismo valor) no se aplica.
- Supuestos no verificables sin datos reales: varianza dentro del sujeto constante e independencia dentro del sujeto
  para los límites; la autocorrelación entre latidos consecutivos los hace algo más estrechos.

Otras reglas: no medibles, rechazados, ambiguos y valores automáticos no disponibles se cuentan aparte; discordantes
con umbral por variable (`--umbral-ms` o los del protocolo), listados latido a latido; métricas separadas por
procedencia de los marcadores automáticos cuando la fuente es un proyecto.

Una medición manual es una referencia con error propio, no la verdad.

## Salida

`INFORME_CONCORDANCIA.md`, `pares.csv`, `estadisticos.csv`, `discordantes.csv`, `validacion_entrada.csv`,
`resultado.json` y gráficas SVG de diferencia frente a media por intervalo.
