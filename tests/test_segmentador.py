"""Pruebas unitarias de limpieza, extracción y segmentación estructural normativa."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("pypdf")

from asistente.config import NOMBRES_DOCUMENTOS
from asistente.rag.extraccion import (
    DocumentoExtraido,
    PaginaExtraida,
    eliminar_bordes_repetidos,
    extraer_directorio,
    limpiar_texto_ocr,
    limpiar_texto_pagina,
)
from asistente.rag.segmentador import segmentar_documento, segmentar_documentos


def _doc_sintetico(paginas: list[str], archivo: str = "Acuerdo_prueba.pdf",
                   documento: str = "Acuerdo de Prueba") -> DocumentoExtraido:
    return DocumentoExtraido(
        archivo=archivo,
        documento=documento,
        sha256="abc123",
        paginas=[PaginaExtraida(i + 1, txt, "pypdf") for i, txt in enumerate(paginas)],
    )


def test_limpiar_texto_repara_guiones_y_ligaduras():
    crudo = "La canc-\nelación de asig-\nnaturas modiﬁca la inscrip-\nción académica."
    limpio = limpiar_texto_pagina(crudo)
    assert "cancelación" in limpio
    assert "asignaturas" in limpio
    assert "modifica" in limpio
    assert "inscripción" in limpio


def test_eliminar_bordes_repetidos_quita_encabezados_y_pies():
    paginas = [
        "SISTEMA NORMATIVO UNAL\nContenido de la página 1 sobre matrícula.\nPágina 1 de 4",
        "SISTEMA NORMATIVO UNAL\nContenido de la página 2 sobre cancelación.\nPágina 2 de 4",
        "SISTEMA NORMATIVO UNAL\nContenido de la página 3 sobre reingreso.\nPágina 3 de 4",
        "SISTEMA NORMATIVO UNAL\nContenido de la página 4 sobre traslado.\nPágina 4 de 4",
    ]
    limpias = eliminar_bordes_repetidos(paginas)
    assert all("SISTEMA NORMATIVO UNAL" not in p for p in limpias)
    assert all("Página" not in p for p in limpias)
    assert "matrícula" in limpias[0]
    assert "traslado" in limpias[3]


def test_articulo_que_cruza_paginas_no_se_parte():
    p1 = (
        "ARTÍCULO 1. Disposición inicial del reglamento estudiantil universitario.\n"
        "ARTÍCULO 2. Regla general de inscripción y carga académica mínima del estudiante.\n"
        "ARTÍCULO 15. Cancelación de asignaturas. El estudiante podrá cancelar asignaturas "
        "libremente antes de completar el cincuenta por ciento del periodo"
    )
    p2 = (
        "académico sin pérdida de créditos cuando exista causa justificada ante el Consejo.\n"
        "ARTÍCULO 16. Reintegro de créditos cancelados durante las dos primeras semanas del periodo."
    )
    doc = _doc_sintetico([p1, p2])
    frags = segmentar_documento(doc, max_chars=1100, min_chars=20)
    art15 = [f for f in frags if f.articulo == "Art. 15"]
    assert len(art15) == 1
    assert art15[0].pagina == 1
    assert "cincuenta por ciento del periodo" in art15[0].texto
    assert "causa justificada ante el Consejo" in art15[0].texto


def test_articulo_extenso_se_subdivide_por_paragrafo_con_contexto():
    cuerpo = " ".join(["Disposición general de permanencia y promedio académico."] * 14)
    par1 = "PARÁGRAFO 1. " + " ".join(["Regla específica sobre reingreso por única vez con PAPA."] * 12)
    par2 = "PARÁGRAFO 2. " + " ".join(["Excepción para estudiantes con causal de cupo de créditos."] * 10)
    p1 = (
        "ARTÍCULO 1. Alcance del estatuto estudiantil en la Universidad.\n"
        "ARTÍCULO 2. Calidad de estudiante y matrícula en pregrado.\n"
        f"ARTÍCULO 44. Pérdida de la calidad de estudiante.\n{cuerpo}\n{par1}\n{par2}\n"
        "ARTÍCULO 45. Disposición posterior sobre evaluación académica."
    )
    doc = _doc_sintetico([p1])
    frags = segmentar_documento(doc, max_chars=550, solapamiento=80, min_chars=30)
    etiquetas = [f.articulo for f in frags]
    assert "Art. 44" in etiquetas
    assert "Art. 44, Par. 1" in etiquetas
    assert "Art. 44, Par. 2" in etiquetas
    par1_frag = next(f for f in frags if f.articulo == "Art. 44, Par. 1")
    assert "[Art. 44:" in par1_frag.texto


def test_segmentacion_por_secciones_para_pep():
    p1 = (
        "A. IDENTIDAD DEL PROGRAMA\n"
        "Administración de Sistemas Informáticos pertenece a la Facultad de Administración de la Sede Manizales.\n\n"
        "C.2 Estructura curricular y créditos\n"
        "El plan de estudios exige 167 créditos totales distribuidos en fundamentación, profesional y libre elección."
    )
    doc = _doc_sintetico([p1], archivo="pep_test.pdf", documento="PEP ASI")
    frags = segmentar_documento(doc, max_chars=1100, min_chars=25)
    etiquetas = [f.articulo for f in frags]
    assert "Secc. A" in etiquetas
    assert "Secc. C.2" in etiquetas


def test_limpiar_texto_ocr_separa_palabras_y_corrige_ruido():
    crudo = (
        "SecretariadeFacultad | FacultaddeAdministracion | SedeManizales\n"
        "Manizales,09dejuliode2026\n"
        "El Consejo de Administracion acord6 las fechas.\n"
        "Miercoles, 15 de julio | Miércoles,z 22 de julio | JULIO16 | D0CENTES DE NAC1ON"
    )
    limpio = limpiar_texto_ocr(crudo)
    assert "SecretariadeFacultad" not in limpio
    assert "Secretaria de Facultad" in limpio
    assert "Facultad de Administracion" in limpio
    assert "Sede Manizales" in limpio
    assert "09 de julio de 2026" in limpio
    assert "acordó" in limpio
    assert "Miércoles,z" not in limpio
    assert "Miércoles, 22 de julio" in limpio
    assert "JULIO 16" in limpio
    assert "DOCENTES DE NACION" in limpio


def test_capitulo_se_propaga_a_articulos_cortos_y_separa_vigencia():
    nota = "Nota de vigencia:\n" + "\n".join(
        f"La Resolución {i} de 202{i % 6} exceptuó el artículo 10 para el periodo correspondiente."
        for i in range(1, 14)
    )
    p1 = (
        "ARTÍCULO 1. Disposición inicial del estatuto estudiantil universitario.\n"
        "CAPÍTULO I\n"
        "DE LA INSCRIPCIÓN\n"
        "ARTÍCULO 8. Definición de inscripción académica del estudiante.\n"
        "ARTÍCULO 10. En cada período académico los estudiantes de pregrado deberán inscribir diez (10) créditos como mínimo.\n"
        "PARÁGRAFO. Los Consejos de Facultad podrán autorizar menos créditos.\n"
        f"{nota}\n"
        "ARTÍCULO 11. Cupo adicional de créditos para inscripción de asignaturas."
    )
    doc = _doc_sintetico([p1])
    frags = segmentar_documento(doc, max_chars=700, min_chars=20)
    art10 = [f for f in frags if f.articulo == "Art. 10"]
    assert len(art10) == 1
    assert "DE LA INSCRIPCIÓN" in art10[0].texto
    assert "diez (10) créditos como mínimo" in art10[0].texto
    assert "PARÁGRAFO" in art10[0].texto
    assert any(f.articulo == "Art. 10, Nota de vigencia" for f in frags)


def test_etiquetado_de_tramites_por_tipo_de_solicitud():
    p1 = (
        "TRÁMITE: Autorización para cursar menos de la carga mínima\n"
        "Asunto: Permitir inscribir menos de diez créditos.\n"
        "Trámite: Solicitud por el SIA.\n"
        "Normativa: Acuerdo 008 de 2008, Art. 10.\n\n"
        "TRÁMITE: Reingreso\n"
        "Asunto: Proceso para continuar estudios tras pérdida de calidad.\n"
        "Trámite: Solicitud por el SIA opción Reingreso.\n"
        "Normativa: Acuerdo 008 de 2008, Art. 46."
    )
    doc = _doc_sintetico([p1], archivo="tramites.pdf", documento="Solicitudes estudiantiles")
    frags = segmentar_documento(doc, max_chars=1100, min_chars=25)
    etiquetas = [f.articulo for f in frags]
    assert "Trámite: Autorización para cursar menos de la carga mínima" in etiquetas
    assert "Trámite: Reingreso" in etiquetas


@pytest.mark.slow
def test_extraccion_y_segmentacion_documentos_oficiales():
    pytest.importorskip("pypdfium2")
    pytest.importorskip("rapidocr_onnxruntime")

    ruta_docs = Path(__file__).resolve().parent.parent / "Documentos RAG"
    docs = extraer_directorio(ruta_docs, NOMBRES_DOCUMENTOS)
    assert len(docs) == 6
    cfa = next(d for d in docs if "cfa" in d.archivo.lower())
    assert any(p.metodo == "ocr" and len(p.texto) > 100 for p in cfa.paginas)

    frags = segmentar_documentos(docs)
    assert len(frags) >= 150
    nombres_esperados = set(NOMBRES_DOCUMENTOS.values())
    assert {f.documento for f in frags} == nombres_esperados
    assert all(f.texto.strip() and f.pagina is not None and f.cita() for f in frags)

    tram_frags = [f for f in frags if "Solicitudes" in f.documento]
    assert tram_frags and all((f.articulo or "").startswith("Trámite: ") for f in tram_frags)

    cfa_texto = "\n".join(f.texto for f in frags if "CFA" in f.documento)
    assert "SecretariadeFacultad" not in cfa_texto
    assert "Miércoles,z" not in cfa_texto
