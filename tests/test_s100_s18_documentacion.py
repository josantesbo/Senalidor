"""S100 (secciones 37, 77 y 79): las guías de Ayuda existen, se empaquetan y siguen las reglas de redacción."""
import os
import re

from efanalyzer.gui import help_page

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def test_cada_guia_de_ayuda_existe_en_docs():
    faltan = [rel for _, rel in help_page.GUIDES if not os.path.isfile(os.path.join(help_page.docs_dir(), rel))]
    assert not faltan, faltan


def test_el_ejecutable_empaqueta_las_guias():
    spec = open(os.path.join(ROOT, "packaging", "senalidor.spec"), encoding="utf-8").read()
    assert re.search(r'os\.path\.join\(ROOT, "docs", "guias"\)', spec)
    for _, rel in help_page.GUIDES:
        if "/" not in rel:
            assert f'"{rel}"' in spec, rel


def test_guias_sin_rayas_ni_rutas_locales():
    docs = [os.path.join(help_page.docs_dir(), rel) for _, rel in help_page.GUIDES if rel.startswith("guias/")]
    docs += [os.path.join(ROOT, "docs", n) for n in ("SEÑALIDOR_METODOLOGIA.md", "SEÑALIDOR_VALIDACION.md")]
    for p in docs:
        t = open(p, encoding="utf-8").read()
        assert "—" not in t and "–" not in t, os.path.basename(p)
        assert not re.search(r"[A-Za-z]:\\Users\\|/Users/", t), os.path.basename(p)


def test_documentos_para_isac_y_el_dr_sin_rayas_ni_rutas():
    for n in ("LEEME_ISAC.md", "PREGUNTAS_Y_GUIA_PARA_EL_DR.md", "PLANTILLA_INCIDENCIA.md"):
        t = open(os.path.join(ROOT, "docs", n), encoding="utf-8").read()
        assert "—" not in t and "–" not in t, n
        assert not re.search(r"[A-Za-z]:\\Users\\|/Users/", t), n
    leeme = open(os.path.join(ROOT, "docs", "LEEME_ISAC.md"), encoding="utf-8").read()
    for paso in ("Instalar", "ejemplo", "especie", "registro", "Analizar", "calidad", "tabla", "Exportar", "Comparar"):
        assert paso in leeme, paso


def test_preguntas_pendientes_del_dr_en_el_informe():
    from efanalyzer.io import report
    html = report._notes_html()
    for q in ("FC 0,9", "segundo «QT»", "Tp", "definición de QRS", "definición de TQ", "derivación utilizada",
              "criterios de aceptación"):
        assert q in html, q
    guia = open(os.path.join(ROOT, "docs", "PREGUNTAS_Y_GUIA_PARA_EL_DR.md"), encoding="utf-8").read()
    for q in ("FC 0,9", "segundo «QT»", "Tp-Te", "Definición de QRS", "Definición de TQ", "Derivación utilizada",
              "Criterios de aceptación"):
        assert q in guia, q


def test_estado_de_publicacion_visible():
    from efanalyzer import APP_RELEASE_STATE
    from efanalyzer.io import report
    assert APP_RELEASE_STATE == "Research/Laboratory Release"
    assert APP_RELEASE_STATE in report._version_html()
    for palabra in ("diagnóstico clínico validado", "clínicamente validado", "certificado médicamente"):
        assert palabra not in report._version_html()


def test_inventario_de_dependencias_y_sbom(tmp_path):
    import json
    import subprocess
    import sys
    r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "inventario_dependencias.py"), str(tmp_path)],
                       capture_output=True, text=True, timeout=240)
    assert r.returncode == 0, r.stderr[-500:]
    bom = json.load(open(tmp_path / "sbom_cyclonedx.json", encoding="utf-8"))
    names = {c["name"].lower() for c in bom["components"]}
    assert {"numpy", "scipy", "pyside6", "openpyxl", "pyqtgraph"} <= names
    assert bom["bomFormat"] == "CycloneDX" and bom["metadata"]["component"]["name"] == "Señalidor"
    for f in ("sbom_cyclonedx.json", "INVENTARIO_DEPENDENCIAS.md"):
        assert not re.search(r"[A-Za-z]:\\Users\\|/Users/", (tmp_path / f).read_text(encoding="utf-8")), f
