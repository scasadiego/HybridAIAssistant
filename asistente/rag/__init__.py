"""
Punto de integración con el módulo RAG.

El pipeline oficial (segmentación por artículos, embeddings y base vectorial) se conecta
exponiendo una función `crear_recuperador() -> Recuperador` en el módulo indicado por
ASISTENTE_RAG (por defecto `asistente.rag.vectorial:crear_recuperador`). Si no existe o
falla, se usa el recuperador léxico de respaldo.
"""

from __future__ import annotations

import importlib
import inspect
import logging

from ..config import NOMBRES_DOCUMENTOS, Configuracion
from .interfaz import Fragmento, Recuperador
from .lexico import RecuperadorLexico

log = logging.getLogger(__name__)


def crear_recuperador(config: Configuracion) -> tuple[Recuperador | None, str]:
    modulo, _, funcion = config.modulo_rag.partition(":")
    try:
        fabrica = getattr(importlib.import_module(modulo), funcion or "crear_recuperador")
        sig = inspect.signature(fabrica)
        recuperador = fabrica(config) if len(sig.parameters) >= 1 else fabrica()
        if isinstance(recuperador, Recuperador):
            descripcion = getattr(recuperador, "descripcion", f"RAG vectorial ({modulo})")
            return recuperador, descripcion
        log.warning("%s no cumple la interfaz Recuperador", config.modulo_rag)
    except ModuleNotFoundError:
        log.info("Módulo RAG %s no disponible; se usa el recuperador léxico", modulo)
    except Exception:
        log.exception("Error inicializando %s", config.modulo_rag)

    if config.directorio_documentos.exists():
        lexico = RecuperadorLexico.desde_pdfs(config.directorio_documentos, NOMBRES_DOCUMENTOS)
        return lexico, f"BM25 léxico de respaldo ({len(lexico.fragmentos)} fragmentos)"
    return None, "sin recuperador (no se encontraron documentos)"


__all__ = ["Fragmento", "Recuperador", "RecuperadorLexico", "crear_recuperador"]
