"""Pruebas de integración, persistencia, citas y control de errores del RAG vectorial."""

from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path

import numpy as np
import pytest

faiss = pytest.importorskip("faiss")

from asistente import Configuracion, EstadoConversacion, crear_sistema
from asistente.conocimiento import cargar_base
from asistente.orquestador import AgenteOrquestador
from asistente.rag import Fragmento, Recuperador
from asistente.rag.indexar import main as indexar_main
from asistente.rag.vectorial import (
    ARCHIVO_MANIFIESTO,
    RecuperadorVectorial,
    _indice_vigente,
    crear_recuperador,
)
from asistente.sistema_experto import MotorInferencia, construir_reglas


class _CodificadorSintetico:
    """Codificador determinista sin descargas ni red para pruebas unitarias rápidas."""

    modelo_corto = "sintetico"
    dimension = 4

    def codificar_consulta(self, texto: str) -> np.ndarray:
        t = texto.lower()
        if "arepa" in t or "pelicula" in t:
            vec = np.array([[0.1, 0.9, 0.1, 0.1]], dtype=np.float32)
        else:
            vec = np.array([[0.95, 0.05, 0.1, 0.1]], dtype=np.float32)
        vec /= np.linalg.norm(vec, axis=1, keepdims=True)
        return vec


def _recuperador_sintetico() -> RecuperadorVectorial:
    frags = [
        Fragmento(
            "ARTÍCULO 3. Modalidades de admisión especial.",
            "Acuerdo 008 de 2008 (CSU) – Estatuto Estudiantil",
            2,
            "Art. 3",
        ),
        Fragmento(
            "ARTÍCULO 10. En cada período académico inscribir diez (10) créditos como mínimo.",
            "Acuerdo 008 de 2008 (CSU) – Estatuto Estudiantil",
            3,
            "Art. 10",
        ),
    ]
    base = np.array([[0.95, 0.05, 0.1, 0.1], [0.90, 0.10, 0.1, 0.1]], dtype=np.float32)
    base /= np.linalg.norm(base, axis=1, keepdims=True)
    idx = faiss.IndexFlatIP(4)
    idx.add(base)
    return RecuperadorVectorial(frags, idx, _CodificadorSintetico(), umbral_semantico=0.840)


def test_mencion_acuerdo_o_articulo_no_salta_filtro_de_dominio():
    rec = _recuperador_sintetico()
    assert rec.buscar("acuerdo 8 receta de arepas", k=4) == []
    assert rec.buscar("artículo 10 receta de arepas", k=4) == []
    assert rec.buscar("¿Qué dice el artículo 10 sobre créditos?", k=4) != []


def test_indice_vigente_detecta_cambio_de_codigo_del_segmentador(tmp_path, monkeypatch):
    idx_dir = tmp_path / "indice"
    docs_dir = tmp_path / "docs"
    idx_dir.mkdir()
    docs_dir.mkdir()

    (idx_dir / "index.faiss").write_bytes(b"fake")
    (idx_dir / "fragmentos.json").write_text("[]", encoding="utf-8")
    (idx_dir / ARCHIVO_MANIFIESTO).write_text(
        json.dumps(
            {
                "version": 2,
                "modelo": "intfloat/multilingual-e5-small",
                "hash_codigo": "hash-actual",
                "num_fragmentos": 1,
                "archivos": {},
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr("asistente.rag.vectorial._hash_codigo_pipeline", lambda: "hash-actual")
    assert _indice_vigente(idx_dir, docs_dir, "intfloat/multilingual-e5-small") is True

    monkeypatch.setattr("asistente.rag.vectorial._hash_codigo_pipeline", lambda: "hash-nuevo")
    assert _indice_vigente(idx_dir, docs_dir, "intfloat/multilingual-e5-small") is False


def test_indexar_sin_forzar_no_re_ejecuta_extraccion_ni_ocr(tmp_path, monkeypatch, capsys):
    idx_dir = tmp_path / "indice"
    idx_dir.mkdir()
    (idx_dir / ARCHIVO_MANIFIESTO).write_text(
        json.dumps(
            {
                "resumen_documentos": [
                    {
                        "archivo": "Reglamento.pdf",
                        "documento": "Acuerdo 008 de 2008 (CSU) – Estatuto Estudiantil",
                        "paginas": 15,
                        "pypdf": 15,
                        "ocr": 0,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    rec = _recuperador_sintetico()

    def _no_extraer(*_args, **_kwargs):
        raise AssertionError("indexar.py sin --forzar no debe ejecutar extracción ni OCR")

    monkeypatch.setattr("asistente.rag.indexar.extraer_directorio", _no_extraer)
    monkeypatch.setattr("asistente.rag.indexar.crear_recuperador", lambda cfg, forzar_reindexar=False: rec)
    monkeypatch.setattr(
        "asistente.rag.indexar.Configuracion",
        lambda: Configuracion(directorio_indice=idx_dir, directorio_documentos=tmp_path / "docs"),
    )
    monkeypatch.setattr("sys.argv", ["indexar.py"])

    indexar_main()
    salida = capsys.readouterr().out
    assert "Reglamento.pdf" in salida
    assert "pypdf=15, ocr=0" in salida


@pytest.mark.slow
def test_crear_sistema_usa_recuperador_vectorial_faiss():
    pytest.importorskip("sentence_transformers")
    sistema = crear_sistema()
    assert isinstance(sistema.agente.recuperador, Recuperador)
    assert isinstance(sistema.agente.recuperador, RecuperadorVectorial)
    assert "FAISS" in sistema.descripcion_recuperador
    assert len(sistema.agente.recuperador.fragmentos) >= 250


@pytest.mark.slow
def test_carga_indice_persistido_sin_reconstruir(monkeypatch):
    pytest.importorskip("sentence_transformers")

    def _no_debe_reconstruir(*_args, **_kwargs):
        raise AssertionError("No debía reconstruir el índice cuando los hashes coinciden")

    monkeypatch.setattr("asistente.rag.vectorial.construir_indice", _no_debe_reconstruir)
    rec = crear_recuperador(Configuracion())
    assert isinstance(rec, RecuperadorVectorial)


@pytest.mark.slow
def test_reindexacion_automatica_al_agregar_pdf(tmp_path):
    pytest.importorskip("sentence_transformers")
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


@pytest.mark.slow
def test_precision_de_citas_en_documentos_oficiales():
    pytest.importorskip("sentence_transformers")
    rec = crear_recuperador(Configuracion())

    r_sup = rec.buscar("¿Qué dice el estatuto sobre las evaluaciones supletorias?", k=4)
    assert any("008" in f.documento and f.articulo in {"Art. 26", "Art. 28"} for f in r_sup)

    r_papa = rec.buscar("causal de pérdida de la calidad de estudiante por PAPA", k=4)
    assert any("008" in f.documento and (f.articulo or "").startswith("Art. 44") for f in r_papa)

    r_papa_directo = rec.buscar("¿qué es el PAPA?", k=4)
    assert any("008" in f.documento and f.articulo in {"Art. 42", "Art. 44"} for f in r_papa_directo)

    r_carga = rec.buscar("¿Cuál es la carga académica mínima de créditos por semestre en pregrado?", k=4)
    assert any("008" in f.documento and f.articulo == "Art. 10" for f in r_carga)

    r_homolog = rec.buscar("¿Cuántos créditos se pueden homologar o convalidar como máximo en el plan de estudios?", k=4)
    assert any("008" in f.documento and f.articulo == "Art. 38" for f in r_homolog)

    r_tg = rec.buscar("modalidades de trabajo de grado en pregrado", k=4)
    assert any(("026" in f.documento or "PEP" in f.documento) for f in r_tg)

    r_tras = rec.buscar("fecha límite para solicitar traslado en el calendario académico 2026", k=4)
    assert any("004" in f.documento for f in r_tras)

    r_cfa = rec.buscar("fechas de sesiones del Consejo de Facultad de Administración 2026-2", k=4)
    assert any("CFA" in f.documento for f in r_cfa)


@pytest.mark.slow
def test_control_fuera_de_dominio_no_inyecta_ruido():
    pytest.importorskip("sentence_transformers")
    rec = crear_recuperador(Configuracion())
    assert rec.buscar("¿Cómo preparar una bandeja paisa tradicional con chicharrón?", k=4) == []
    assert rec.buscar("recomiéndame una película", k=4) == []
    assert rec.buscar("acuerdo 8 receta de arepas", k=4) == []
    assert rec.buscar("artículo 10 receta de arepas", k=4) == []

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
