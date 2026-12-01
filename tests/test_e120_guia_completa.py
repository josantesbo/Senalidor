"""1.2.0: guía completa sección por sección (docs/guias/GUIA_COMPLETA.md): está en Ayuda, sus imágenes existen y cubre
cada espacio de trabajo y cada menú."""
import os
import re

from efanalyzer.gui.help_page import GUIDES, docs_dir

PATH = os.path.join(docs_dir(), "guias", "GUIA_COMPLETA.md")


def _txt():
    return open(PATH, encoding="utf-8").read()


def test_registrada_en_ayuda():
    rels = [r for _, r in GUIDES]
    assert "guias/GUIA_COMPLETA.md" in rels
    assert rels.index("guias/GUIA_COMPLETA.md") == 1  # justo después de la guía paso a paso


def test_imagenes_existen():
    imgs = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", _txt())
    assert len(imgs) >= 25
    for img in imgs:
        assert os.path.isfile(os.path.normpath(os.path.join(os.path.dirname(PATH), img))), img


def test_cubre_todos_los_espacios_y_menus():
    from efanalyzer.gui.main_window import WORKSPACES
    t = _txt()
    for _, label, _ in WORKSPACES:
        assert f"**{label}**" in t, label
    for menu in ("Archivo", "Editar", "Señal", "Análisis", "Vista", "Ayuda", "Espacios"):
        assert menu in t
    for term in ("Metadatos experimentales", "Detectar R", "Sugerir canal", "Detectar eventos", "Calcular concordancia",
                 "Traer de Señalidor", "Informe integrado", "Bandeja de revisión", "Ctrl+Shift+T"):
        assert term in t, term


def test_sin_rayas_ni_enlaces_internos():
    t = _txt()
    assert not re.search("[–—]", t)
    assert "](#" not in t  # el visor de Ayuda no sigue anclas de estilo GitHub
