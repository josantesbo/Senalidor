"""Iconos de línea propios de Señalidor (cuadrícula de 24 × 24, trazo de 1,8).

Dibujados para este proyecto con geometría simple; no proceden de ninguna colección de iconos.
Se colorean con el color de texto del tema activo para mantener el contraste en claro y oscuro.
"""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtSvg

_P = {
    # archivo
    "nuevo": '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/><path d="M12 11v6M9 14h6"/>',
    "abrir": '<path d="M3 7h6l2 2h10v10H3z"/><path d="M3 7V5h6l2 2"/>',
    "guardar": '<path d="M4 4h13l3 3v13H4z"/><path d="M8 4v5h8V4"/><rect x="8" y="13" width="8" height="5"/>',
    "importar": '<path d="M12 3v11"/><path d="M8 10l4 4 4-4"/><path d="M4 16v4h16v-4"/>',
    "exportar": '<path d="M12 14V3"/><path d="M8 7l4-4 4 4"/><path d="M4 16v4h16v-4"/>',
    "deshacer": '<path d="M9 5L4 10l5 5"/><path d="M4 10h10a5 5 0 0 1 0 10h-3"/>',
    # vista
    "ajustar": '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
    "acercar": '<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5M10.5 8v5M8 10.5h5"/>',
    "alejar": '<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5M8 10.5h5"/>',
    "autoy": '<path d="M12 3v18M8 7l4-4 4 4M8 17l4 4 4-4"/>',
    "zoomrect": '<rect x="4" y="6" width="12" height="9" stroke-dasharray="2.5 2"/><path d="M16 15l4 4"/>',
    "cursores": '<path d="M8 3v18M16 3v18"/><path d="M8 12h8" stroke-dasharray="2 2"/>',
    "region": '<rect x="7" y="4" width="10" height="16" fill-opacity="0.18" fill="currentColor"/><path d="M2 14l3-3 3 4 3-7 3 9 3-5 5 2"/>',
    "basal": '<path d="M3 15h18" stroke-dasharray="3 2"/><path d="M3 12l4 1 3-7 3 11 2-5 6 1"/>',
    "marcador": '<path d="M12 21V8"/><path d="M8 3h8l-4 5z"/>',
    # espacios de trabajo
    "inicio": '<path d="M4 11l8-7 8 7"/><path d="M6 10v10h12V10"/><path d="M10 20v-5h4v5"/>',
    "exploracion": '<path d="M2 12h3l2-5 3 10 3-12 3 9 2-2h4"/>',
    "evocados": '<path d="M3 13h5l2-8 3 13 2-5h6"/><path d="M5 5v4" /><circle cx="5" cy="4" r="1"/>',
    "ecg": '<path d="M2 13h4l1.5-2 1.5 2h2l1.5 3L15 4l2 12 1-3h4"/>',
    "procesamiento": '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
    "resultados": '<rect x="3" y="4" width="18" height="16"/><path d="M3 9h18M3 14h18M9 4v16"/>',
    "informes": '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4"/><path d="M9 17v-3M12 17v-6M15 17v-4"/>',
    # S100: presión (pulsos con muesca dícrota), multicanal (tres trazos) y comparación (gráfico de Bland y Altman)
    "presion": '<path d="M2 17c1.5 0 2-10 4-10 1.5 0 1.5 4 2.5 4s.8-1.5 1.5-1.5c1 0 1.5 7.5 3 7.5 1.5 0 2-10 4-10 '
               '1.5 0 1.5 4 2.5 4 .8 0 .8-1.5 1.5-1.5"/><path d="M2 21h20" stroke-dasharray="2 2"/>',
    "multicanal": '<path d="M2 6h5l1.5-2.5 2 5 1.5-2.5H22"/><path d="M2 12h7l1.5-2.5 2 5 1.5-2.5H22"/>'
                  '<path d="M2 18h3l1.5-2.5 2 5 1.5-2.5H22"/>',
    "comparacion": '<path d="M3 12h18"/><path d="M3 6h18M3 18h18" stroke-dasharray="1.5 2.5"/>'
                   '<circle cx="6" cy="10" r="1.2"/><circle cx="10" cy="13.5" r="1.2"/><circle cx="14" cy="11" r="1.2"/>'
                   '<circle cx="18" cy="14" r="1.2"/>',
    # 1.2.0: estadística (barras con asterisco)
    "estadistica": '<path d="M4 20v-7h4v7M10 20V9h4v11M16 20v-4h4v4"/><path d="M3 20h18"/>'
                   '<path d="M12 2.5v4M10.3 3.5l3.4 2M13.7 3.5l-3.4 2"/>',
    # varios
    "ayuda": '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .8-1 1.5v.7"/><path d="M12 17h0"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5h0"/>',
    "aviso": '<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18h0"/>',
    "sintetico": '<path d="M4 18c3 0 3-12 6-12s3 12 6 12 3-6 4-6"/><path d="M3 21h18" stroke-dasharray="2 2"/>',
    "automatico": '<path d="M6 4l12 8-12 8z"/><path d="M19 3v4M17 5h4"/>',
    "lote": '<rect x="7" y="3" width="13" height="15"/><path d="M4 7v14h13"/><path d="M10 9l3 2-3 2z"/>',
    "capas": '<path d="M12 4l9 5-9 5-9-5z"/><path d="M3 14l9 5 9-5"/>',
}


def svg(name: str, color: str = "#1b2430", stroke: float = 1.8) -> bytes:
    body = _P.get(name, _P["info"]).replace("currentColor", color)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round">{body}</svg>').encode()


def icon(name: str, color: str | None = None, on_color: str | None = None) -> QtGui.QIcon:
    """QIcon a varios tamaños con el color indicado (por defecto, el del texto del tema). Con `on_color`, el estado
    «activo» (acción marcada, p. ej. el espacio de trabajo actual) se dibuja en ese color."""
    if color is None:
        from . import theme
        color = theme.current()["text"]
    ic = QtGui.QIcon()
    for col, state in ((color, QtGui.QIcon.State.Off), (on_color, QtGui.QIcon.State.On)):
        if col is None:
            continue
        r = QtSvg.QSvgRenderer(QtCore.QByteArray(svg(name, col)))
        for s in (16, 20, 24, 32, 48):
            img = QtGui.QImage(s, s, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(QtCore.Qt.GlobalColor.transparent)
            p = QtGui.QPainter(img)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            r.render(p)
            p.end()
            ic.addPixmap(QtGui.QPixmap.fromImage(img), QtGui.QIcon.Mode.Normal, state)
    return ic


def names() -> list[str]:
    return sorted(_P)
