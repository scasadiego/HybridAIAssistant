"""Pruebas de degradación segura cuando falta faiss o el recuperador vectorial."""

from __future__ import annotations

import builtins

from asistente import Configuracion
from asistente.rag import RecuperadorLexico, crear_recuperador
from asistente.rag.lexico import expandir_siglas_consulta


def test_degradacion_a_bm25_si_falta_faiss(monkeypatch):
    import_orig = builtins.__import__

    def _import_sin_faiss(nombre, *args, **kwargs):
        if nombre == "faiss" or nombre.startswith("asistente.rag.vectorial"):
            raise ModuleNotFoundError("No module named 'faiss'")
        return import_orig(nombre, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _import_sin_faiss)
    monkeypatch.setattr("importlib.import_module", _import_sin_faiss)

    rec, desc = crear_recuperador(Configuracion())
    assert isinstance(rec, RecuperadorLexico)
    assert "BM25" in desc


def test_expansion_de_siglas_respeta_contexto():
    assert "Promedio Aritmético Ponderado Acumulado" in expandir_siglas_consulta("¿qué es el PAPA?")
    assert "Promedio Aritmético Ponderado Acumulado" not in expandir_siglas_consulta("¿cómo hacer una papa rellena?")
    assert "Promedio Aritmético Ponderado Acumulado" not in expandir_siglas_consulta("el papá de Simón")
    assert "Consejo de Facultad de Administración" in expandir_siglas_consulta("sesiones del CFA")
