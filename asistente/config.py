"""Configuración central. Todo valor puede sobrescribirse con variables de entorno."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

NOMBRES_DOCUMENTOS = {
    "Reglamento.pdf": "Acuerdo 008 de 2008 (CSU) – Estatuto Estudiantil",
    "Trabajo de grado.pdf": "Acuerdo 026 de 2012 (CA) – Trabajo de Grado",
    "calendario.pdf": "Acuerdo 004 de 2026 (Consejo de Sede Manizales) – Calendario 2026",
    "pep_administracionsistemasinformaticos.pdf": "PEP – Administración de Sistemas Informáticos",
    "tramitespregrado_24mar26.pdf": "Solicitudes estudiantiles de pregrado (VRA, 24/03/2026)",
    "mz.fad.1.004-269cronogramasesionescfa2026-2.pdf": "Cronograma de sesiones del CFA 2026-2",
}


def _fecha_entorno() -> date | None:
    valor = os.getenv("ASISTENTE_FECHA")
    return date.fromisoformat(valor) if valor else None


@dataclass(frozen=True)
class Configuracion:
    ollama_url: str = field(default_factory=lambda: os.getenv("OLLAMA_URL", "http://localhost:11434"))
    modelo: str = field(default_factory=lambda: os.getenv("ASISTENTE_MODELO", "qwen2.5:7b"))
    temperatura: float = field(default_factory=lambda: float(os.getenv("ASISTENTE_TEMPERATURA", "0.1")))
    timeout_llm: float = field(default_factory=lambda: float(os.getenv("ASISTENTE_TIMEOUT", "120")))
    usar_llm: bool = field(default_factory=lambda: os.getenv("ASISTENTE_USAR_LLM", "1") != "0")
    keep_alive: str = field(default_factory=lambda: os.getenv("ASISTENTE_KEEP_ALIVE", "30m"))
    max_tokens: int = field(default_factory=lambda: int(os.getenv("ASISTENTE_MAX_TOKENS", "450")))
    directorio_documentos: Path = field(
        default_factory=lambda: Path(os.getenv("ASISTENTE_DOCUMENTOS", RAIZ / "Documentos RAG"))
    )
    modulo_rag: str = field(
        default_factory=lambda: os.getenv("ASISTENTE_RAG", "asistente.rag.vectorial:crear_recuperador")
    )
    fragmentos_k: int = field(default_factory=lambda: int(os.getenv("ASISTENTE_K", "4")))
    modelo_embeddings: str = field(
        default_factory=lambda: os.getenv("ASISTENTE_EMBEDDINGS", "intfloat/multilingual-e5-small")
    )
    directorio_indice: Path = field(
        default_factory=lambda: Path(os.getenv("ASISTENTE_INDICE", RAIZ / "asistente" / "rag" / "indice"))
    )
    umbral_rag: float = field(default_factory=lambda: float(os.getenv("ASISTENTE_UMBRAL_RAG", "0.840")))
    fecha_fija: date | None = field(default_factory=_fecha_entorno)

    def fecha_consulta(self) -> date:
        return self.fecha_fija or date.today()
