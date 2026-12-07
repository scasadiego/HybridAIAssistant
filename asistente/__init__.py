"""Agente híbrido (RAG + sistema experto) para reglamentos y trámites académicos de ASI."""

from __future__ import annotations

from dataclasses import dataclass

from .config import Configuracion
from .conocimiento import BaseConocimiento, cargar_base
from .llm import ClienteOllama
from .orquestador import AgenteOrquestador, EstadoConversacion, Respuesta
from .rag import crear_recuperador
from .sistema_experto import MotorInferencia, construir_reglas


@dataclass
class Sistema:
    agente: AgenteOrquestador
    config: Configuracion
    descripcion_recuperador: str


def crear_sistema(config: Configuracion | None = None, con_rag: bool = True) -> Sistema:
    config = config or Configuracion()
    base = cargar_base()
    motor = MotorInferencia(construir_reglas(base))
    recuperador, descripcion = crear_recuperador(config) if con_rag else (None, "desactivado")
    llm = ClienteOllama(config.ollama_url, config.modelo, config.temperatura, config.timeout_llm,
                        keep_alive=config.keep_alive, max_tokens=config.max_tokens)
    agente = AgenteOrquestador(base, motor, recuperador, llm, config.usar_llm, config.fragmentos_k)
    return Sistema(agente, config, descripcion)


__all__ = ["AgenteOrquestador", "BaseConocimiento", "Configuracion", "EstadoConversacion", "Respuesta",
           "Sistema", "cargar_base", "crear_sistema"]
