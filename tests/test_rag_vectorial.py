"""Pruebas de integración, persistencia, citas y control de errores del RAG vectorial."""

from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path

from asistente import Configuracion, EstadoConversacion, crear_sistema
from asistente.conocimiento import cargar_base
from asistente.orquestador import AgenteOrquestador
from asistente.rag import Recuperador
from asistente.rag.vectorial import ARCHIVO_MANIFIESTO, RecuperadorVectorial, crear_recuperador
from asistente.sistema_experto import MotorInferencia, construir_reglas


def test_crear_sistema_usa_recuperador_vectorial_faiss():
    sistema = crear_sistema()
    assert isinstance(sistema.agente.recuperador, Recuperador)
    assert isinstance(sistema.agente.recuperador, RecuperadorVectorial)
    assert "FAISS" in sistema.descripcion_recuperador
    assert len(sistema.agente.recuperador.fragmentos) >= 250


def test_carga_indice_persistido_sin_reconstruir(monkeypatch):
    def _no_debe_reconstruir(*_args, **_kwargs):
        raise AssertionError("No debía reconstruir el índice cuando los hashes SHA-256 coinciden")

    monkeypatch.setattr("asistente.rag.vectorial.construir_indice", _no_debe_reconstruir)
    rec = crear_recuperador(Configuracion())
    assert isinstance(rec, RecuperadorVectorial)


def test_reindexacion_automatica_al_agregar_pdf(tmp_path):
    docs_dir = tmp_path / "docs"
    idx_dir = tmp_path / "indice"
    docs_dir.mkdir()

    # Copiar un PDF oficial pequeño inicial
    origen = Path(__file__).resolve().parent.parent / "Documentos RAG" / "Trabajo de grado.pdf"
    shutil.copy2(origen, docs_dir / "Trabajo de grado.pdf")

    cfg = Configuracion(directorio_documentos=docs_dir, directorio_indice=idx_dir)
    rec1 = crear_recuperador(cfg)
    man1 = json.loads((idx_dir / ARCHIVO_MANIFIESTO).read_text(encoding="utf-8"))
    assert list(man1["archivos"].keys()) == ["Trabajo de grado.pdf"]
    n1 = len(rec1.fragmentos)

    # Agregar un segundo PDF sin tocar código -> debe detectar cambio y reindexar
    origen2 = Path(__file__).resolve().parent.parent / "Documentos RAG" / "calendario.pdf"
    shutil.copy2(origen2, docs_dir / "calendario.pdf")

    rec2 = crear_recuperador(cfg)
    man2 = json.loads((idx_dir / ARCHIVO_MANIFIESTO).read_text(encoding="utf-8"))
    assert sorted(man2["archivos"].keys()) == ["Trabajo de grado.pdf", "calendario.pdf"]
    assert len(rec2.fragmentos) > n1
    res = rec2.buscar("¿Cuándo es el plazo de traslado en el calendario 2026?", k=3)
    assert any("calendario" in f.documento.lower() or "004" in f.documento for f in res)


def test_precision_de_citas_en_documentos_oficiales():
    rec = crear_recuperador(Configuracion())

    r_sup = rec.buscar("¿Qué dice el estatuto sobre las evaluaciones supletorias?", k=4)
    assert any("008" in f.documento and f.articulo in {"Art. 26", "Art. 28"} for f in r_sup)

    r_papa = rec.buscar("causal de pérdida de la calidad de estudiante por PAPA", k=4)
    assert any("008" in f.documento and (f.articulo or "").startswith("Art. 44") for f in r_papa)

    r_tg = rec.buscar("modalidades de trabajo de grado en pregrado", k=4)
    assert any(("026" in f.documento or "PEP" in f.documento) for f in r_tg)

    r_tras = rec.buscar("fecha límite para solicitar traslado en el calendario académico 2026", k=4)
    assert any("004" in f.documento for f in r_tras)

    r_cfa = rec.buscar("fechas de sesiones del Consejo de Facultad de Administración 2026-2", k=4)
    assert any("CFA" in f.documento for f in r_cfa)


def test_control_fuera_de_dominio_no_inyecta_ruido():
    rec = crear_recuperador(Configuracion())
    assert rec.buscar("¿Cómo preparar una bandeja paisa tradicional con chicharrón?", k=4) == []

    base = cargar_base()
    motor = MotorInferencia(construir_reglas(base))
    agente = AgenteOrquestador(base, motor, rec, llm=None, usar_llm=False)
    resp = agente.responder(
        "¿Quién ganó el mundial de fútbol en 2022?",
        EstadoConversacion(),
        fecha=date(2026, 12, 2),
    )
    assert resp.fragmentos == []
    assert "No encontré evidencia suficiente" in resp.texto
