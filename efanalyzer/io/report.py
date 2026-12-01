"""Informe HTML autocontenido de un proyecto (procedencia, operaciones, configuraciones, resultados)."""
from __future__ import annotations

import base64
import html
import json

from .. import APP_CREDITS_LINE, APP_NAME, APP_NOTICE, APP_RELEASE_STATE, APP_SUBTITLE
from ..buildinfo import build_record, version_label
from ..analysis.nomenclature import display_name
from ..core.compute import describe_operations
from ..core.model import Project, now_iso
from .export import flatten_rows
from .shareable import file_label, strip_paths

STATUS_CSS = {"automatica": "", "corregida_manual": "background:#e3f2fd", "pendiente_revision": "background:#fff3cd",
              "no_disponible": "background:#eeeeee;color:#777"}


def _table(rows: list[dict], max_rows: int = 500) -> str:
    if not rows:
        return "<p>(sin filas)</p>"
    header, data = flatten_rows(rows[:max_rows])
    # mostrar valor con color de estado; la nota va en el atributo title
    out = ["<table><thead><tr>"]
    shown = [i for i, h in enumerate(header) if not h.endswith(" estado") and not h.endswith(" nota")]
    for i in shown:
        h = header[i]
        key, _, unit = h.partition(" (")
        out.append(f"<th title=\"{html.escape(key)}\">{html.escape(display_name(key) + (' (' + unit if unit else ''))}</th>")
    out.append("</tr></thead><tbody>")
    for row in data:
        out.append("<tr>")
        for i in shown:
            v = row[i]
            st = row[i + 1] if i + 1 < len(header) and header[i + 1].endswith(" estado") else ""
            nota = row[i + 2] if i + 2 < len(header) and header[i + 2].endswith(" nota") else ""
            txt = "—" if v is None else (f"{v:.6g}" if isinstance(v, float) else html.escape(str(v)))
            style = STATUS_CSS.get(st, "")
            title = html.escape(f"{st}: {nota}" if st else "")
            out.append(f'<td style="{style}" title="{title}">{txt}</td>')
        out.append("</tr>")
    out.append("</tbody></table>")
    if len(rows) > max_rows:
        out.append(f"<p>Se muestran {max_rows} de {len(rows)} filas; la exportación XLSX/CSV contiene todas.</p>")
    return "".join(out)


def _ecg_species_html(p: Project) -> str:
    """Especie y parámetros ajustados de cada ECG medido (N04)."""
    from ..analysis.ecg import ECGConfig, adjusted_parameters
    items = []
    for r in (p.results.get("ecg_por_registro") or {}).values():
        cfg = r.get("config") or {}
        try:
            adj = adjusted_parameters(ECGConfig(**cfg))
        except (TypeError, KeyError, ValueError):
            adj = {}
        txt = (f"ECG «{r.get('registro', '')} | {r.get('senal', '')}»: parámetros base de la especie "
               f"«{cfg.get('preset', '?')}»; " + ("; ".join(f"{k} {a:g} → {b:g}" for k, (a, b) in adj.items())
                                                    if adj else "sin ajustes") + ". QTc: "
               + str((r.get("resumen") or {}).get("QTc_formula", "ninguna")) + ".")
        items.append(f"<li>{html.escape(txt)}</li>")
    return "".join(items)


def _fmt(v, nd=1):
    return "—" if v is None else f"{v:.{nd}f}"


def _ecg_review_html(p: Project, key: str, r: dict) -> str:
    """L01: especie y preajuste, disponibilidad con n real por variable, automático frente a revisado y correcciones."""
    from ..analysis import availability as AV
    from ..analysis import review_trace as RT
    out = []
    if RT.results_stale(p, r):
        out.append("<p class='aviso'><b>⚠ PENDIENTE DE RECALCULAR.</b> Los marcadores de este ECG cambiaron después del "
                   "último cálculo: los valores de esta sección son los del cálculo anterior, no una medición revisada. "
                   "Recalcule en el panel ECG antes de usar este informe.</p>")
    sp = r.get("especie")
    if sp:
        warn = AV.species_warning(sp)
        out.append(f"<p><b>Especie:</b> {html.escape(AV.SPECIES_TEXT.get(sp.get('confirmada'), 'no confirmada'))}"
                   f" ({html.escape(str(sp.get('origen', '')))}) · <b>Preajuste usado:</b> "
                   f"{html.escape(AV.SPECIES_TEXT.get(sp.get('preajuste_usado'), str(sp.get('preajuste_usado'))))}</p>")
        if warn:
            out.append(f"<p class='aviso'>{html.escape(warn)}</p>")
    rows = r.get("filas") or []
    st = AV.summary_stats(rows)
    disp = r.get("disponibilidad") or AV.availability(rows)
    out.append("<h3>Disponibilidad y estadísticos por variable</h3><p><small>Cada media se calcula solo con los "
               "latidos que tienen valor y no están excluidos (TQ: también el latido siguiente incluido). "
               "«n» es ese número de latidos; los demás aparecen como no disponibles o excluidos con su motivo.</small></p>"
               "<table><tr><th>Variable</th><th>Media (ms)</th><th>DE (ms)</th><th>Mín</th><th>Máx</th><th>n</th>"
               "<th>Latidos</th><th>No disponibles</th><th>Pendientes de revisión</th><th>Excluidos</th>"
               "<th>Motivo principal de «no disponible»</th></tr>")
    for k in AV.INTERVALS:
        a, d = st[k], disp.get(k) or {}
        out.append(f"<tr><td>{html.escape(display_name(k))}</td><td>{_fmt(a['media'], 2)}</td><td>{_fmt(a['de'], 2)}</td>"
                   f"<td>{_fmt(a['min'])}</td><td>{_fmt(a['max'])}</td><td><b>{a['n']}</b></td>"
                   f"<td>{d.get('latidos', len(rows))}</td><td>{d.get('no_disponibles', '')}</td>"
                   f"<td>{d.get('pendientes', '')}</td><td>{d.get('excluidos', '')}</td>"
                   f"<td style='text-align:left'>{html.escape(AV.main_reason(d))}</td></tr>")
    out.append("</table>")
    snaps = (p.results.get("ecg_automatico_original") or {}).get(key) or []
    if snaps:
        auto = snaps[-1]
        corr = RT.corrections_after(p.log, r.get("recording_id"), auto.get("fecha"))
        cmp_ = RT.compare(auto, r, corr)
        estado = ("<b>revisados</b>: hubo correcciones de marcadores después del análisis automático"
                  if cmp_["revisado"] else "sin correcciones posteriores: coinciden con el automático")
        out.append(f"<h3>Resultado automático original frente a resultado actual</h3><p>Análisis automático del "
                   f"{html.escape(str(auto.get('fecha', '')))} (compilación "
                   f"{html.escape(str((auto.get('compilacion') or {}).get('commit') or 'desconocida')[:8])}"
                   f"{'; ' + str(len(snaps) - 1) + ' análisis automáticos anteriores conservados' if len(snaps) > 1 else ''})."
                   f" Resultados actuales {estado}. Una corrección manual no convierte por sí sola una medición no "
                   "interpretable en una medición fiable.</p><table><tr><th>Variable</th><th>Automático: media (ms)</th>"
                   "<th>Automático: n</th><th>Actual: media (ms)</th><th>Actual: n</th></tr>")
        for v in cmp_["variables"]:
            out.append(f"<tr><td>{html.escape(display_name(v['variable']))}</td><td>{_fmt(v['automatico_media_ms'], 2)}</td>"
                       f"<td>{v['automatico_n'] if v['automatico_n'] is not None else '—'}</td>"
                       f"<td>{_fmt(v['revisado_media_ms'], 2)}</td>"
                       f"<td>{v['revisado_n'] if v['revisado_n'] is not None else '—'}</td></tr>")
        out.append("</table>")
        if corr:
            out.append(f"<h3>Correcciones registradas ({len(corr)})</h3><table><tr><th>Fecha</th><th>Acción</th>"
                       "<th>Marcador</th><th>Latido</th><th>De (s)</th><th>A (s)</th><th>Origen anterior</th>"
                       "<th>Variables afectadas</th></tr>")
            for c in corr[:200]:
                out.append(f"<tr><td>{html.escape(str(c.get('fecha', '')))}</td><td>{html.escape(str(c.get('accion')))}</td>"
                           f"<td>{html.escape(str(c.get('kind') or c.get('tipo') or ''))}</td>"
                           f"<td>{c.get('latido') or ''}</td>"
                           f"<td>{_fmt(c.get('de'), 4) if isinstance(c.get('de'), (int, float)) else ''}</td>"
                           f"<td>{_fmt(c.get('a'), 4) if isinstance(c.get('a'), (int, float)) else ''}</td>"
                           f"<td>{html.escape(str(c.get('origen_anterior') or ''))}</td>"
                           f"<td>{html.escape(', '.join(c.get('variables') or []))}</td></tr>")
            out.append("</table>")
    adv = [v.get("advertencia_variabilidad") for v in (r.get("procedencia") or {}).get("variables", [])
           if v.get("advertencia_variabilidad")]
    if adv:
        out.append("<p class='aviso'><b>Procedencia de los marcadores:</b> " + html.escape(" ".join(adv)) + "</p>")
    return "".join(out)


def report_to_pdf(html_text: str, path: str, figure_png: bytes | None = None, extra_pngs=None,
                  image_width: int = 640, logo_png: bytes | None = None) -> str:
    """Convierte el informe HTML a PDF con QTextDocument + QPdfWriter (sin motor web).

    Las figuras incrustadas en base64 se registran como recursos del documento para que QTextDocument
    las dibuje. Requiere una QApplication (o QGuiApplication) creada.
    """
    from PySide6 import QtCore, QtGui
    doc = QtGui.QTextDocument()
    if logo_png:  # E101: la portada lleva el logotipo con su propio tamaño (atributos width y height del HTML)
        logo = QtGui.QImage.fromData(logo_png, "PNG")
        doc.addResource(QtGui.QTextDocument.ResourceType.ImageResource, QtCore.QUrl("logo.png"), logo)
        html_text = html_text.replace("data:image/png;base64," + base64.b64encode(logo_png).decode("ascii"), "logo.png")
    for i, png in enumerate([figure_png] + [png for _, png in (extra_pngs or [])]):
        if not png:
            continue
        name = "figura.png" if i == 0 else f"figura_{i}.png"
        img = QtGui.QImage.fromData(png, "PNG")
        # E101: con un ancho propio la escala va en la imagen (con el atributo width, QTextDocument reservaba el alto
        # original y dejaba un hueco bajo cada figura); conserva todos los píxeles
        size = f' width="{image_width}"'
        if image_width != 640:
            img.setDevicePixelRatio(img.width() / image_width)
            size = ""
        doc.addResource(QtGui.QTextDocument.ResourceType.ImageResource, QtCore.QUrl(name), img)
        b64 = base64.b64encode(png).decode("ascii")
        html_text = html_text.replace(f"data:image/png;base64,{b64}", name).replace(
            f'src="{name}"', f'src="{name}"{size}')
    doc.setHtml(html_text)
    w = QtGui.QPdfWriter(path)
    w.setPageSize(QtGui.QPageSize(QtGui.QPageSize.PageSizeId.A4))
    w.setResolution(150)
    w.setPageMargins(QtCore.QMarginsF(12, 12, 12, 12), QtGui.QPageLayout.Unit.Millimeter)
    w.setTitle("Informe de análisis")
    doc.setPageSize(QtCore.QSizeF(w.width(), w.height()))
    doc.print_(w)
    return path


def build_report(project: Project, figure_png: bytes | None = None, event_figures=None,
                 anonymize: bool = False, figure_caption: str | None = None) -> str:
    """event_figures: [(pie de figura, png)] con eventos representativos y sus anotaciones.
    figure_caption (P02-R1): de qué registro y canal es la figura de la vista.

    P02-R1 (PRIV-1): de las rutas solo se escribe el nombre del archivo (io/shareable.py); la procedencia queda con
    el nombre, el SHA-256 y el id de cada registro."""
    p = project
    known = [p.path] + [r.source.path for r in p.recordings]
    parts = [f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<title>Informe {html.escape(p.name)}</title>
<style>
body{{font-family:Segoe UI,Arial,sans-serif;margin:24px;color:#1a1a1a;background:#ffffff;max-width:1400px}}
h1{{font-size:22px}} h2{{font-size:18px;margin-top:28px;border-bottom:1px solid #ccc}}
table{{border-collapse:collapse;font-size:12px;margin:8px 0}} td,th{{border:1px solid #ccc;padding:3px 6px;text-align:right}}
th{{background:#f3f3f3}} .aviso{{background:#fff3cd;border:1px solid #e0c36b;padding:8px}}
code{{font-size:12px}} img{{max-width:100%;border:1px solid #ddd}}
.portada{{border-left:6px solid #17324d;padding:6px 18px;margin-bottom:18px}}
.portada .marca{{font-size:13px;color:#17324d;font-weight:600;letter-spacing:.5px}}
nav.indice{{background:#f5f7fa;border:1px solid #d8dee6;padding:8px 14px;margin:12px 0;font-size:13px}}
nav.indice ol{{margin:4px 0 4px 18px;padding:0}} nav.indice a{{color:#17324d;text-decoration:none}}
.calidad{{border:1px solid #ccc;padding:6px 10px;margin:6px 0}}
@media print{{nav.indice{{page-break-after:always}} h2{{page-break-after:avoid}} body{{margin:0}}}}
</style></head><body>
<section class="portada"><div class="marca">SEÑALIDOR · INFORME CIENTÍFICO COMPLETO</div>
<h1>Informe de análisis · {html.escape(p.name)}</h1>
<p>{APP_NAME} {version_label()} · {APP_SUBTITLE}<br>Commit: <code>{build_record().get("commit") or "desconocido"}</code>
({html.escape(str(build_record().get("origen")))}) · Generado: {now_iso()} · proyecto:
{html.escape(file_label(p.path))}</p>
<p class="aviso"><b>{APP_NOTICE}</b> Informe de investigación, no un certificado clínico. La mayoría de las mediciones
solo se han verificado con señales sintéticas (la derivada y la integral concuerdan con LabChart en dos registros);
no constituyen validación experimental. Las celdas en amarillo están pendientes de revisión, en azul fueron
corregidas a mano y «—» significa no disponible (pase el cursor para ver el criterio).</p></section>
<!--INDICE-->"""]
    parts.append(_identification_html(p))
    parts.append(_methods_html(p))
    perfil = p.results.get("perfil_activo")
    if perfil:
        parts.append(f"<p>Perfil de análisis aplicado: <b>{html.escape(perfil['nombre'])}</b> "
                     f"(versión {html.escape(str(perfil.get('version')))}, huella <code>{perfil['huella'][:16]}…</code>)."
                     f" Nomenclatura de las medidas: {html.escape(p.results.get('nomenclatura', 'morfologica'))}.</p>")
    parts.append("<h2>Registros y procedencia</h2><p><small>Archivo: solo el nombre; la carpeta de origen no se "
                 "escribe en el informe (consta en el proyecto, dentro del equipo). La identidad del contenido la da "
                 "el SHA-256.</small></p><table><tr><th>Registro</th><th>Archivo</th><th>SHA-256</th>"
                 "<th>fs (Hz)</th><th>Muestras</th><th>Canales</th><th>Sintético</th><th>Id</th></tr>")
    for r in p.recordings:
        chans = ", ".join(f"{c.name} [{c.unit}] ({c.role})" for c in r.channels)
        # el id también va en la seudonimizada (como en sus tablas): distingue registros con el mismo código REG-xx
        parts.append(f"<tr><td>{html.escape(r.name)}</td><td>{html.escape(file_label(r.source.path))}</td>"
                     f"<td><code>{r.source.sha256}</code></td><td>{r.fs:g}</td><td>{r.n_samples:,}</td>"
                     f"<td>{html.escape(chans)}</td><td>{'SÍ' if r.source.synthetic else 'no'}</td>"
                     f"<td><code>{html.escape(r.id)}</code></td></tr>")
    parts.append("</table>")
    # P02-R1: con el id, dos registros del mismo nombre no se confunden
    exp_rows = [(f"{r.name} [{r.id}]", r.experiment) for r in p.recordings
                if any(v for v in (r.experiment or {}).values())]
    if exp_rows:
        parts.append("<h2>Descripción experimental</h2>")
        for name, e in exp_rows:
            items = "".join(f"<li>{html.escape(str(k))}: {html.escape(strip_paths(str(v), known))}</li>"
                            for k, v in e.items() if v)
            parts.append(f"<p><b>{html.escape(name)}</b></p><ul>{items}</ul>")
    warns = [(f"{r.name} [{r.id}]", w) for r in p.recordings for w in r.source.warnings]
    if warns:
        parts.append("<p><b>Avisos de importación:</b></p><ul>" +
                     "".join(f"<li>{html.escape(n)}: {html.escape(strip_paths(w, known))}</li>"
                             for n, w in warns[:50]) + "</ul>")
    if p.derived:
        parts.append("<h2>Canales derivados</h2><ul>")
        for d in p.derived:
            parts.append(f"<li><b>{html.escape(d.name)}</b>: <code>{html.escape(describe_operations(d))}</code></li>")
        parts.append("</ul>")
    if figure_png:
        b64 = base64.b64encode(figure_png).decode("ascii")
        parts.append(f'<h2>Figura</h2><img alt="figura" src="data:image/png;base64,{b64}">'
                     + (f"<p><small>{html.escape(figure_caption)}</small></p>" if figure_caption else ""))
    for caption, png in (event_figures or []):
        b64 = base64.b64encode(png).decode("ascii")
        parts.append(f'<h2>Evento representativo</h2><img alt="evento" src="data:image/png;base64,{b64}">'
                     f"<p><small>{html.escape(caption)}</small></p>")
    res = p.results
    if not event_figures and (res.get("ecg_por_registro") or res.get("evocados_por_senal")):
        # P02-R1 (UX-FIG): la figura representativa se dibuja solo del registro y canal activos al exportar, si están
        # en el informe y tienen resultados; nunca se toma de otro registro
        parts.append("<p><small>Sin figura representativa de latido o evento: solo se dibuja la del registro y canal "
                     "activos al exportar, cuando están incluidos en el informe y tienen resultados. Las tablas de "
                     "cada registro están más abajo.</small></p>")
    parts.append(_quality_html(p))
    from ..analysis.review_trace import results_stale
    stale = [r.get("registro", k) for k, r in (res.get("ecg_por_registro") or {}).items() if results_stale(p, r)]
    if not stale and results_stale(p, res.get("ecg")):
        stale = [(res.get("ecg") or {}).get("senal", "ECG")]
    inval = [(r.get("registro", k), r["invalidado"]["motivo"]) for k, r in (res.get("ecg_por_registro") or {}).items()
             if r.get("invalidado")]
    for reg, why in inval:  # U01: especie cambiada después del cálculo
        parts.append(f"<p class='aviso'><b>⚠ Resultados ECG INVALIDADOS</b> en {html.escape(str(reg))}: "
                     f"{html.escape(why)}.</p>")
    if stale:
        parts.append("<p class='aviso'><b>⚠ Resultados ECG pendientes de recalcular</b> en: "
                     + html.escape(", ".join(map(str, stale))) + ". Los marcadores cambiaron después del último "
                     "cálculo y las tablas muestran los valores anteriores.</p>")
    sections = [("Evocados", res.get("evocados_por_senal") or ({"": res["evocados"]} if res.get("evocados") else {})),
                ("ECG", res.get("ecg_por_registro") or ({"": res["ecg"]} if res.get("ecg") else {}))]
    for title, per in sections:
        for sig, r in per.items():
            lab = f"{r['registro']} | {r.get('senal', '')}" if "registro" in r else (sig or r.get("senal", ""))
            parts.append(f"<h2>{title} · {html.escape(lab)}</h2>")
            parts.append(f"<p><b>Configuración:</b> <code>{html.escape(json.dumps(r.get('config', {}), ensure_ascii=False))}</code></p>")
            if title == "ECG":
                parts.append(_ecg_review_html(p, sig, r))
                from ..analysis.strict_reading import strict_html
                parts.append(strict_html(r.get("lectura_estricta"), html.escape))
                from ..analysis.hrv import report_html as hrv_html
                parts.append(hrv_html(r.get("hrv"), html.escape))
            summ = r.get("resumen", {})
            if summ:
                if title == "ECG":
                    parts.append("<h3>Resumen completo (todas las claves del cálculo)</h3>")
                parts.append("<table><tr><th>Medida</th><th>Valor</th></tr>")
                for k, v in summ.items():
                    if isinstance(v, dict):
                        val = "no disponible" if v.get("media") is None else (
                            f"{v['media']:.6g}" + (f" ± {v['de']:.4g}" if v.get("de") is not None else "") +
                            f" {v.get('unidad', '')} (n={v.get('n')}, no disp.={v.get('n_no_disponible')})")
                    else:
                        val = "—" if v is None else (f"{v:.6g}" if isinstance(v, float) else str(v))
                    parts.append(f"<tr><td title=\"{html.escape(k)}\">{html.escape(display_name(k))}</td><td>{html.escape(val)}</td></tr>")
                parts.append("</table>")
            parts.append(_table(r.get("filas", [])))
    auto = res.get("analisis_automatico") or {}
    if auto:
        from ..gui.automation import report_html as auto_html  # HTML puro, sin Qt
        for rid, rep in auto.items():
            body = auto_html(rep).replace("<h3>", "<h2>").replace("</h3>", "</h2>")
            body = body.replace("(doble clic en la tabla para ir a cada uno)", "")
            parts.append(body)
    if res.get("evocados_promedio"):
        r = res["evocados_promedio"]
        parts.append(f"<h2>Promedio de evocados · {html.escape(r.get('senal', ''))}</h2>"
                     f"<p>Respuestas incluidas: {r.get('eventos_incluidos')} · excluidas: {r.get('eventos_excluidos')}"
                     f" · rechazadas: {r.get('eventos_rechazados_n', [])}</p>" + _table(r.get("filas", [])))
    if res.get("regiones"):
        parts.append("<h2>Mediciones de región</h2>" + _table(res["regiones"]["filas"]))
    parts.append(_bp_html(p))
    adv = []
    for k, r in (res.get("ecg_por_registro") or {}).items():
        q = r.get("calidad_ecg") or {}
        if q.get("calidad") in ("Deficiente", "No evaluable"):
            adv.append(f"ECG {r.get('registro', k)} [{r.get('recording_id', '')}] · {r.get('senal', '')}: "
                       f"{q.get('texto', '')}")
    for k, r in (res.get("presion_por_senal") or {}).items():
        for a in r.get("avisos") or []:
            adv.append(f"Presión {r.get('registro', k)} [{r.get('recording_id', '')}] · {r.get('senal', '')}: {a}")
    for d_id, imp in (res.get("impacto_filtros") or {}).items():
        if abs(imp.get("cambio_rango_pct") or 0) > 10:
            adv.append(f"El canal «{imp['canal']}» ({imp['operacion']}) cambia el rango de la señal un "
                       f"{imp['cambio_rango_pct']:+.1f} %: las amplitudes, latencias, duraciones y áreas medidas sobre "
                       "él no son comparables con las del original.")
    for k, r in (res.get("ecg_por_registro") or {}).items():
        bim = [f for f, d in (r.get("coherencia") or {}).items() if d.get("bimodal")]
        if bim:
            adv.append(f"ECG {r.get('registro', k)}: las posiciones de {', '.join(bim)} forman dos grupos entre latidos; "
                       "el criterio asistido tomó rasgos distintos según el latido.")
    qc = res.get("control_calidad")
    if qc:
        for f in qc.get("hallazgos", []):
            if f.get("nivel") == "aviso":
                adv.append(f"Control de calidad ({f.get('canal', '')}): {f['descripcion']} Criterio: {f['criterio']}.")
    if adv:
        parts.append("<h2>Advertencias</h2><ul>" + "".join(f"<li>{html.escape(a)}</li>" for a in adv[:80]) + "</ul>")
    parts.append(f"<p><small>{html.escape(APP_CREDITS_LINE)}</small></p>")
    parts.append(_params_html(p))
    parts.append(_notes_html())
    parts.append(f"<h2>Bitácora y trazabilidad</h2><p>{len(p.log)} acciones registradas (cálculos, correcciones, "
                 "filtros y exportaciones, con fecha); últimas 40:</p><ul>")
    for e in p.log[-40:]:
        parts.append(f"<li><code>{html.escape(e.time)}</code> {html.escape(strip_paths(e.action, known))}</li>")
    parts.append("</ul>")
    parts.append(_version_html())
    parts.append("</body></html>")
    text = add_index("\n".join(parts))
    return _pseudonymize(p, text) if anonymize else text


def _pseudonymize(p: Project, text: str) -> str:
    """L01: informe seudonimizado con el anonimizador de N04 (registro -> REG-xx, sujeto -> SUJ-xx, proyecto,
    rutas y notas libres). Las figuras incrustadas se apartan antes de sustituir para no alterar sus bytes."""
    import re
    from .anonymize import AVISO, Anonymizer
    an = Anonymizer(p.name)
    notes = []
    an.path(p.path)
    if p.path:
        an.path(file_label(p.path))  # P02-R1: el informe ya solo lleva el nombre del archivo; también se quita
    for r in p.recordings:
        an.record(r.name)
        an.subject((r.experiment or {}).get("animal_id"))
        an.path(r.source.path)
        an.path(file_label(r.source.path))
        v = (r.experiment or {}).get("notas")
        if v:
            notes.append(str(v))
    imgs = []

    def keep(m):
        imgs.append(m.group(0))
        return f"@@IMG{len(imgs) - 1}@@"
    text = re.sub(r"data:image/[a-z]+;base64,[A-Za-z0-9+/=]+", keep, text)

    def clean(s: str) -> str:
        s = html.unescape(s)
        for v in sorted(notes, key=len, reverse=True):
            s = s.replace(v, "[nota libre eliminada]")
        return an.text(s)

    # M01 (B1): se sustituye solo dentro del texto y de los valores de atributo, nunca en las etiquetas: un nombre o
    # una ruta no pueden romper la estructura de las tablas
    parts = re.split(r"(<[^>]*>)", text)
    for i, part in enumerate(parts):
        if part.startswith("<"):
            parts[i] = re.sub(r'="([^"]*)"', lambda m: '="' + html.escape(clean(m.group(1))) + '"', part)
        elif part:
            parts[i] = html.escape(clean(part), quote=False)
    text = "".join(parts)
    for i, b in enumerate(imgs):
        text = text.replace(f"@@IMG{i}@@", b)
    return text.replace("<body>", f"<body><p class='aviso'><b>Informe seudonimizado (no anónimo).</b> "
                                  f"{html.escape(AVISO)}</p>", 1)


# ---------------------------------------------------------------- M02 (F1): informe breve
BRIEF_ECG_VARS = (("RR", "RR"), ("FC", "FC"), ("QRS", "QRS"), ("PR_PQ", "PR/PQ"), ("QT", "QT"), ("Tp_Te", "Tp–Te"),
                  ("TQ", "TQ"))
BRIEF_EVK_VARS = ("pico_a_pico", "latencia_pico_positivo", "latencia_pico_negativo", "duracion_respuesta",
                  "area_neta", "relacion_senal_ruido")
BRIEF_MAX_WARNINGS = 8


def brief_stats(rows: list[dict], key: str) -> dict:
    """Estadísticos de una variable con la misma regla que el resumen del programa: solo latidos o eventos incluidos
    (sin exclusión), sin valores no disponibles; TQ con `tq_summary_values`. Disponibilidad = medidos / incluidos."""
    import numpy as np
    included = [r for r in rows if r.get("excluido") is None and isinstance(r.get(key), dict)]
    if key == "TQ":
        from ..analysis.ecg import tq_summary_values
        vals = [float(v) for v in tq_summary_values(rows)]
    else:
        vals = [float(r[key]["valor"]) for r in included if r[key].get("valor") is not None]
    unit = next((r[key].get("unidad", "") for r in included), "")
    states = {}
    for r in included:
        st = r[key].get("estado", "")
        states[st] = states.get(st, 0) + 1
    out = {"n": len(vals), "n_incluidos": len(included), "unidad": unit, "estados": states,
           "disponibilidad_pct": 100.0 * len(vals) / len(included) if included else None,
           "media": None, "de": None, "mediana": None}
    if vals:
        a = np.asarray(vals)
        de = float(a.std(ddof=1)) if a.size > 1 else None
        if de is not None and de < 1e-9 * max(abs(float(a.mean())), 1e-300):
            de = 0.0  # valores idénticos: la DE de coma flotante sale ~1e-13
        out.update(media=float(a.mean()), de=de, mediana=float(np.median(a)))
    return out


def _brief_row(label: str, s: dict) -> str:
    def f(v):
        return "—" if v is None else f"{v:.4g}"
    disp = "—" if s["disponibilidad_pct"] is None else f"{s['disponibilidad_pct']:.0f} %"
    pend = s["estados"].get("pendiente_revision", 0)
    man = s["estados"].get("corregida_manual", 0)
    return (f"<tr><td style='text-align:left'>{html.escape(label)}</td><td>{html.escape(s['unidad'])}</td>"
            f"<td>{f(s['media'])}</td><td>{f(s['de'])}</td><td>{f(s['mediana'])}</td><td>{s['n']}</td>"
            f"<td>{s['n_incluidos']}</td><td>{disp}</td><td>{pend}</td><td>{man}</td></tr>")


_BRIEF_HEAD = ("<table><tr><th style='text-align:left'>Medida</th><th>Unidad</th><th>Media</th><th>DE</th>"
               "<th>Mediana</th><th>n medidos</th><th>n incluidos</th><th>Disponib.</th><th>Pendientes</th>"
               "<th>Corregidos</th></tr>")


def build_brief_report(project: Project, figure_png: bytes | None = None, anonymize: bool = True) -> str:
    """M02 (F1): informe breve de una o dos páginas. Seudonimizado por defecto. Las cifras se calculan con la misma
    regla que el resumen del programa (`brief_stats`); el informe completo contiene el detalle por latido o evento,
    los métodos y la bitácora."""
    from ..analysis.review_trace import results_stale
    p = project
    res = p.results
    b = build_record()
    parts = [f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<title>Informe breve {html.escape(p.name)}</title>
<style>
body{{font-family:Segoe UI,Arial,sans-serif;margin:20px;color:#1a1a1a;background:#ffffff;max-width:960px;font-size:13px}}
h1{{font-size:20px;margin:0 0 4px 0}} h2{{font-size:15px;margin:16px 0 4px 0;border-bottom:1px solid #ccc}}
table{{border-collapse:collapse;font-size:12px;margin:6px 0}} td,th{{border:1px solid #ccc;padding:2px 6px;text-align:right}}
th{{background:#f3f3f3}} .aviso{{background:#fff3cd;border:1px solid #e0c36b;padding:6px}} .meta{{color:#444}}
img{{max-width:100%;border:1px solid #ddd}}
</style></head><body>
<h1>Informe breve · {html.escape(p.name)}</h1>
<p class="meta">{APP_NAME} {version_label()} · commit <code>{b.get("commit") or "desconocido"}</code> · generado
{now_iso()}</p>
<p class="aviso"><b>{APP_NOTICE}</b> Resumen de investigación, no un informe clínico. «n medidos» es el número real de
valores; los no disponibles no cuentan como cero. «Pendientes» siguen sin revisar. Detalle por latido o evento,
métodos, procedencia y bitácora: informe completo.</p>"""]
    rows_meta = []
    perfil = res.get("perfil_activo")
    for r in p.recordings:
        e = r.experiment or {}
        rows_meta.append(f"<tr><td style='text-align:left'>{html.escape(r.name)}</td>"
                         f"<td>{html.escape(str(e.get('especie') or 'no indicada'))}</td>"
                         f"<td>{html.escape(str(e.get('grupo') or '—'))}</td>"
                         f"<td>{html.escape(str(e.get('condicion') or '—'))}</td>"
                         f"<td>{r.duration:.1f} s · {r.fs:g} Hz</td></tr>")
    parts.append("<h2>Registro</h2><table><tr><th style='text-align:left'>Registro</th><th>Especie</th><th>Grupo</th>"
                 "<th>Condición</th><th>Duración · fs</th></tr>" + "".join(rows_meta) + "</table>")
    if perfil:
        parts.append(f"<p>Perfil: <b>{html.escape(perfil['nombre'])}</b> (versión {html.escape(str(perfil.get('version')))},"
                     f" huella <code>{perfil['huella'][:12]}…</code>).</p>")
    warns = []
    for key, r in (res.get("ecg_por_registro") or {}).items():
        cfg = r.get("config") or {}
        sp = r.get("especie") or {}
        conf = ""
        if sp:
            conf = " (especie confirmada)" if sp.get("confirmada") else " (especie NO confirmada)"
        summ = r.get("resumen") or {}
        parts.append(f"<h2>ECG · {html.escape(str(r.get('registro', '')))} | {html.escape(str(r.get('senal', '')))}</h2>"
                     f"<p>Preajuste: <b>{html.escape(str(cfg.get('preset', '?')))}</b>{conf}"
                     f" · latidos: {summ.get('n_latidos', len(r.get('filas', [])))}"
                     f" · excluidos: {summ.get('n_excluidos', 0)} · id <code>{html.escape(str(r.get('recording_id', '')))}</code></p>")
        q = r.get("calidad_ecg")
        if q:  # S100: la calidad se ve antes de los resultados
            parts.append(f"<p class='aviso'><b>{html.escape(q.get('texto', ''))}</b> ({q.get('porcentaje_utilizable')} % "
                         "utilizable)</p>" if q.get("calidad") in ("Deficiente", "No evaluable") else
                         f"<p><b>{html.escape(q.get('texto', ''))}</b> ({q.get('porcentaje_utilizable')} % utilizable)</p>")
        if results_stale(p, r):
            warns.append(f"ECG {r.get('registro', '')}: marcadores cambiados después del último cálculo "
                         "(resultados pendientes de recalcular).")
        if r.get("invalidado"):
            warns.insert(0, f"ECG {r.get('registro', '')}: RESULTADOS INVALIDADOS: {r['invalidado']['motivo']}.")
        rows = r.get("filas", [])
        body = "".join(_brief_row(lab, brief_stats(rows, k)) for k, lab in BRIEF_ECG_VARS
                       if any(isinstance(x.get(k), dict) for x in rows))
        parts.append(_BRIEF_HEAD + body + "</table>")
        from ..analysis.strict_reading import strict_html
        parts.append(strict_html(r.get("lectura_estricta"), html.escape))
        h = r.get("hrv")
        if h:  # U01: HRV en una línea, con denominadores
            from ..analysis.hrv import summary_text as hrv_text
            parts.append("<p>HRV: " + html.escape(hrv_text(h)) + "</p>")
        if summ.get("advertencia_variabilidad"):
            warns.append(f"ECG {r.get('registro', '')}: {summ['advertencia_variabilidad']}")
        if sp.get("aviso"):
            warns.append(f"ECG {r.get('registro', '')}: {sp['aviso']}")
    for key, r in (res.get("evocados_por_senal") or {}).items():
        parts.append(f"<h2>Evocados · {html.escape(str(r.get('registro', '')))} | "
                     f"{html.escape(str(r.get('senal', '')))}</h2>")
        rows = r.get("filas", [])
        n_ov = sum(1 for x in rows if "solapamiento" in x)
        ov_txt = (f" · respuestas superpuestas: {n_ov} (límites y áreas no disponibles salvo corrección manual)"
                  if n_ov else "")
        parts.append(f"<p>Eventos: {len(rows)}{ov_txt}</p>")
        body = "".join(_brief_row(display_name(k), brief_stats(rows, k)) for k in BRIEF_EVK_VARS
                       if any(isinstance(x.get(k), dict) for x in rows))
        parts.append(_BRIEF_HEAD + body + "</table>")
    for key, r in (res.get("presion_por_senal") or {}).items():  # S100 (S10)
        s_ = r.get("resumen") or {}
        u = s_.get("unidad", "")

        def fm(k, unit=None):
            v = s_.get(k)
            return "—" if v is None else f"{v:.1f} {u if unit is None else unit}".strip()
        parts.append(f"<h2>Presión arterial · {html.escape(str(r.get('registro', '')))} | "
                     f"{html.escape(str(r.get('senal', '')))}</h2><p>Pulsos válidos {s_.get('n_validos')} de "
                     f"{s_.get('n_pulsos')} · PAS {fm('PAS_media')} · PAD {fm('PAD_media')} · PAM {fm('PAM_media')} · "
                     f"FC de pulso {fm('FC_pulso_media', 'lpm')} · tipo {html.escape(str(s_.get('tipo_presion')))}</p>")
        warns += [f"Presión {r.get('registro', '')}: {a}" for a in r.get("avisos") or []]
    if figure_png:
        b64 = base64.b64encode(figure_png).decode("ascii")
        parts.append(f'<h2>Figura representativa</h2><p><img alt="figura" src="data:image/png;base64,{b64}"></p>')
    for rep in (res.get("analisis_automatico") or {}).values():
        warns += list(rep.get("avisos") or [])
        if rep.get("revisar"):
            warns.append(f"{len(rep['revisar'])} elemento(s) en la bandeja de revisión del análisis automático.")
    qc = res.get("control_calidad") or {}
    warns += [f"Calidad ({f.get('canal', '')}): {f['descripcion']}" for f in qc.get("hallazgos", [])
              if f.get("nivel") == "aviso"]
    if warns:
        shown = warns[:BRIEF_MAX_WARNINGS]
        more = f"<p>… y {len(warns) - len(shown)} más en el informe completo.</p>" if len(warns) > len(shown) else ""
        parts.append("<h2>Advertencias principales</h2><ul>" + "".join(f"<li>{html.escape(w)}</li>" for w in shown)
                     + "</ul>" + more)
    parts.append(f"<p class='meta'><small>{html.escape(APP_CREDITS_LINE)}</small></p></body></html>")
    text = "\n".join(parts)
    return _pseudonymize(p, text) if anonymize else text

# ====================================================================== S100 (S4): secciones del informe completo
def add_index(text: str) -> str:
    """Índice navegable: un ancla antes de cada <h2> (los títulos no cambian) y la lista de enlaces arriba."""
    import re
    titles = []

    def anchor(m):
        titles.append(re.sub(r"<[^>]+>", "", m.group(1)))
        n = len(titles)
        return f'<a name="s{n}" id="s{n}"></a><h2>{m.group(1)}</h2>'
    text = re.sub(r"<h2>(.*?)</h2>", anchor, text)
    items = "".join(f'<li><a href="#s{i}">{t}</a></li>' for i, t in enumerate(titles, start=1))
    nav = f'<nav class="indice"><b>Índice</b><ol>{items}</ol></nav>'
    return text.replace("<!--INDICE-->", nav, 1)


def _identification_html(p) -> str:
    from ..core.scope import manifest_of
    man = manifest_of(p) or {}
    items = []
    for r in p.recordings:
        sp = (r.experiment or {}).get("especie") or "especie no indicada"
        chans = ", ".join(f"{c.name} ({c.unit})" for c in r.channels)
        items.append(f"<li><b>{html.escape(r.name)}</b> · <code>{html.escape(r.id)}</code> · {html.escape(sp)} · "
                     f"{r.fs:g} Hz · {r.duration:.3f} s · {html.escape(chans)}</li>")
    out = [f"<h2>Identificación del análisis</h2><p>{len(p.recordings)} registro(s) en el informe"
           + (f" · huella del alcance <code>{man.get('huella_alcance', '')[:16]}…</code>" if man else "")
           + f" · generado {now_iso()}.</p><ul>" + "".join(items) + "</ul>"]
    # los registros excluidos no aparecen en el informe, ni siquiera por su id (contrato de P01: sin fugas)
    return "".join(out)


def _new_methods_html() -> str:
    return ("<li>Calidad del ECG (S100): por ventana (10 s humano, 5 s rata, 4 s ratón), muestras ausentes, tramos "
            "planos, mesetas en el extremo y picos recortados, ruido en banda y de alta frecuencia, deriva, red 50/60 Hz, "
            "curtosis, acuerdo con un segundo detector independiente (bSQI; Li, Mark y Clifford, Physiol Meas "
            "2008;29:15-32) y correlación con la plantilla. Umbrales fijados con un corpus sintético; no validados "
            "con registros reales del laboratorio.</li>"
            "<li>Control de resultados V-SQA: un latido con ruido que tapa el QRS o sin señal alrededor no entrega "
            "RR, FC ni intervalos (NO EVALUABLE) y no entra en resúmenes ni HRV; los de confianza baja quedan como "
            "REQUIERE REVISIÓN.</li>"
            "<li>Presión arterial: pies de onda por función de suma de pendientes (Zong W et al., Computers in "
            "Cardiology 2003;30:259-262) y método de las tangentes; PAS = máximo del pulso, PAD = mínimo antes de la "
            "subida, PAM = media de la onda en el pulso, PP = PAS − PAD; dP/dt por diferencias centradas.</li>")


def _quality_html(p) -> str:
    per = [r for r in (p.results.get("ecg_por_registro") or {}).values() if r.get("calidad_ecg")]
    if not per:
        return ""
    out = ["<h2>Calidad de señal</h2><p><small>Se evalúa antes de interpretar los resultados. Buena / Aceptable / "
           "Deficiente / No evaluable por ventana; el registro, por su porcentaje utilizable.</small></p>"]
    for r in per:
        q = r["calidad_ecg"]
        g = r.get("control_calidad_ecg") or {}
        out.append(f"<div class='calidad'><b>{html.escape(str(r.get('registro', '')))}</b> "
                   f"<code>{html.escape(str(r.get('recording_id', '')))}</code> · {html.escape(str(r.get('senal', '')))}"
                   f"<br><b>{html.escape(q.get('texto', ''))}</b><br>Utilizable: {q.get('porcentaje_utilizable')} % · "
                   f"duración {q.get('duracion_s')} s · {len(q.get('ventanas') or [])} ventanas, "
                   f"{q.get('n_ventanas_no_evaluables')} no evaluables · latidos dudosos: {q.get('n_dudosos')}"
                   + (f" · control: {g.get('n_valores_retenidos', 0)} valores retenidos, "
                      f"{g.get('n_degradados_a_revision', 0)} a revisión" if g else " · control desactivado")
                   + "</div>")
    return "".join(out)


def _bp_html(p) -> str:
    per = p.results.get("presion_por_senal") or {}
    if not per:
        return ""
    out = []
    for k, r in per.items():
        s = r.get("resumen") or {}
        u = s.get("unidad", "")

        def f(key, unit=None):
            v = s.get(key)
            return "—" if v is None else f"{v:.1f} {u if unit is None else unit}".strip()
        out.append(f"<h2>Presión arterial · {html.escape(str(r.get('registro', '')))} | "
                   f"{html.escape(str(r.get('senal', '')))}</h2>"
                   f"<p>Id <code>{html.escape(str(r.get('recording_id', '')))}</code> · especie "
                   f"{html.escape(str(r.get('especie', '')))} · tipo {html.escape(str(s.get('tipo_presion')))} · unidad "
                   f"{html.escape(str(u))} ({html.escape(str(s.get('estado_unidad')))})</p><ul>"
                   f"<li>Pulsos válidos: {s.get('n_validos')} de {s.get('n_pulsos')}"
                   f" ({s.get('pct_validos', 0):.0f} %)</li>"
                   f"<li>PAS {f('PAS_media')} (DE {f('PAS_de')}) · PAD {f('PAD_media')} (DE {f('PAD_de')}) · "
                   f"PAM {f('PAM_media')} · PP {f('PP_media')}</li>"
                   f"<li>FC de pulso {f('FC_pulso_media', 'lpm')} · intervalo {f('IBI_media', 'ms')} · RMSSD del "
                   f"intervalo {f('IBI_rmssd', 'ms')}</li></ul>"
                   + "".join(f"<p class='aviso'>{html.escape(a)}</p>" for a in r.get("avisos") or [])
                   + _table(r.get("filas", [])))
    return "".join(out)


def _params_html(p) -> str:
    rows = []
    for title, per in (("ECG", p.results.get("ecg_por_registro") or {}),
                       ("Evocados", p.results.get("evocados_por_senal") or {}),
                       ("Presión", p.results.get("presion_por_senal") or {})):
        for k, r in per.items():
            cfg = r.get("config") or {}
            if cfg:
                rows.append(f"<li><b>{title} · {html.escape(str(r.get('registro', k)))}</b> "
                            f"<code>{html.escape(str(r.get('recording_id', '')))}</code>: "
                            f"<code>{html.escape(json.dumps(cfg, ensure_ascii=False, default=str))}</code></li>")
            q = r.get("calidad_ecg")
            if q:
                rows.append(f"<li>Calidad ECG · umbrales: <code>{html.escape(json.dumps(q.get('config'), ensure_ascii=False))}"
                            "</code></li>")
    if not rows:
        return ""
    return "<h2>Parámetros</h2><ul>" + "".join(rows) + "</ul>"


PENDING_QUESTIONS = ("unidad de «FC 0,9» en la hoja del laboratorio (¿Hz o lpm?)", "qué es el segundo «QT»",
                     "definición de Tp–Te usada por el laboratorio", "definición de QRS", "definición de TQ",
                     "derivación utilizada", "criterios de aceptación de la comparación manual frente a programa")


def _notes_html() -> str:
    return ("<h2>Notas</h2><ul><li>FC en lpm = 60 000 / RR (ms). Una FC expresada en Hz (latidos por segundo) es "
            "FC (lpm) / 60: «FC 0,9» solo tiene sentido en Hz (54 lpm); el programa no supone ninguna de las dos "
            "lecturas para datos del laboratorio.</li><li>Los perfiles de rata y ratón no usan parámetros humanos; "
            "QTc no se calcula en roedores por defecto.</li><li>Preguntas pendientes con el laboratorio (sin "
            "respuesta inventada): " + "; ".join(html.escape(q) for q in PENDING_QUESTIONS) + ".</li></ul>")


def _version_html() -> str:
    import platform
    rec = build_record()
    deps = []
    for mod in ("numpy", "scipy", "PySide6", "pyqtgraph", "openpyxl"):
        try:
            m = __import__(mod)
            deps.append(f"{mod} {getattr(m, '__version__', '?')}")
        except Exception:  # noqa: BLE001
            deps.append(f"{mod} (no disponible)")
    return (f"<h2>Versión del software</h2><p>{APP_NAME} {version_label()} · {APP_RELEASE_STATE} · commit "
            f"<code>{html.escape(str(rec.get('commit') or 'desconocido'))}</code> · origen "
            f"{html.escape(str(rec.get('origen')))} · Python {platform.python_version()} · "
            + html.escape(", ".join(deps)) + "</p>")


def _methods_html(p) -> str:
    return ("<h2>Metodología computacional (Métodos y referencias)</h2><ul>"
                 "<li>Derivada por mínimos cuadrados en ventana impar (definición de la ayuda de LabChart 7, «Derivative "
                 "Calculation»); integral como suma de puntos × intervalo (Data Pad de LabChart 7) o por trapecios.</li>"
                 "<li>Filtros Butterworth en secciones de segundo orden aplicados en ida y vuelta (scipy.signal.sosfiltfilt); "
                 "notch IIR (scipy.signal.iirnotch).</li>"
                 "<li>Fin de la onda T e inicio de P: método del trapecio en ECG humano (Vázquez-Seisdedos CR et al., "
                 "Biomed Eng Online 2011;10:77) y de la tangente en rata y ratón, salvo que se elija otro; el método "
                 "usado consta en la nota de cada valor. Siempre pendientes de revisión.</li>"
                 "<li>QTc solo bajo elección explícita: Bazett HC, Heart 1920;7:353-370; Fridericia LS, Acta Med Scand "
                 "1920;53:469-486; Framingham (Sagie A et al., Am J Cardiol 1992;70:797-801); Hodges M et al., J Am Coll "
                 "Cardiol 1983;1:694; Mitchell GF et al., Am J Physiol 1998;274:H747-H751 (ratón). Ninguna es universal "
                 "ni está verificada para rata.</li>"
                 "<li>TQ = inicio del QRS del latido siguiente − fin de T, medido entre marcadores; no disponible en el "
                 "último latido; pendiente si el latido siguiente está excluido o su RR es atípico.</li>"
                 + _ecg_species_html(p) +
                 "<li>Análisis automático (si se usó): función de los canales por la forma de la señal, ventana de "
                 "respuesta desde el promedio, curva entrada-salida con el modelo de Boltzmann ajustado por mínimos "
                 "cuadrados (scipy.optimize.curve_fit), periodos delimitados por comentarios, pares y trenes de pulsos y "
                 "RMSSD; criterios en el manual científico, sección 8 bis.</li>"
                 "<li>Definiciones operacionales de cada medida: hoja «Diccionario» de la exportación de mediciones.</li>"
                 + _new_methods_html() + "</ul>")
