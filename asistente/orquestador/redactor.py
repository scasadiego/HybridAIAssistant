"""Redacción de la respuesta final: LLM local restringido a la evidencia o plantilla determinista."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from ..llm import ClienteOllama, ErrorLLM
from ..llm.prompts import bloque_evidencia, mensajes_redaccion
from ..rag import Fragmento
from ..sistema_experto import ConclusionEmitida
from ..sistema_experto.reglas import MESES
from .extractor import normalizar

log = logging.getLogger(__name__)

ORDEN_TIPOS = {"alerta": 0, "no_cumple": 1, "cumple": 2, "tramite": 3, "info": 4}
ETIQUETAS = {"alerta": "Alerta", "no_cumple": "No cumple", "cumple": "Cumple", "tramite": "Trámite", "info": "Información"}
PATRON_FECHA = re.compile(r"\b(\d{1,2})\s+de\s+(" + "|".join(MESES) + r")\b")
PATRON_FECHA_NUM = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/\d{2,4})?\b")


@dataclass
class Redaccion:
    texto: str
    redactor: str
    advertencias: list[str] = field(default_factory=list)


def ordenar(conclusiones: list[ConclusionEmitida]) -> list[ConclusionEmitida]:
    return sorted(conclusiones, key=lambda c: ORDEN_TIPOS[c.tipo])


def fechas_mencionadas(texto: str) -> set[tuple[int, int]]:
    t = normalizar(texto)
    fechas = {(int(d), MESES.index(m) + 1) for d, m in PATRON_FECHA.findall(t)}
    fechas |= {(int(d), int(m)) for d, m in PATRON_FECHA_NUM.findall(t) if 1 <= int(m) <= 12}
    return fechas


class Redactor:
    def __init__(self, llm: ClienteOllama | None, usar_llm: bool = True):
        self.llm = llm
        self.usar_llm = usar_llm

    def redactar(
        self,
        pregunta: str,
        conclusiones: list[ConclusionEmitida],
        fragmentos: list[Fragmento],
        datos: list[str],
        historial: list[dict] | None = None,
    ) -> Redaccion:
        conclusiones = ordenar(conclusiones)
        if self.usar_llm and self.llm and self.llm.disponible() and (conclusiones or fragmentos or datos):
            evidencia = bloque_evidencia(
                [{"regla": c.regla_id, "tipo": c.tipo, "mensaje": c.mensaje, "fuente": c.fuente} for c in conclusiones],
                [{"cita": f.cita(), "texto": f.texto[:1500]} for f in fragmentos],
                datos,
            )
            try:
                texto = self.llm.chat(mensajes_redaccion(pregunta, evidencia, historial))
                inventadas = fechas_mencionadas(texto) - fechas_mencionadas(f"{evidencia}\n{pregunta}")
                if not inventadas:
                    return Redaccion(texto, f"LLM local ({self.llm.estado().modelo})")
                aviso = ("La redacción del LLM incluía fechas que no aparecen en la evidencia "
                         f"({', '.join(f'{d}/{m}' for d, m in sorted(inventadas))}); se muestra la respuesta verificada.")
                return Redaccion(self.plantilla(conclusiones, fragmentos, datos), "plantilla (control de fechas)", [aviso])
            except ErrorLLM as e:
                log.warning("%s", e)
                return Redaccion(self.plantilla(conclusiones, fragmentos, datos), "plantilla",
                                 ["El LLM no respondió; se muestra la respuesta generada por plantilla."])
        return Redaccion(self.plantilla(conclusiones, fragmentos, datos), "plantilla")

    @staticmethod
    def plantilla(conclusiones: list[ConclusionEmitida], fragmentos: list[Fragmento], datos: list[str]) -> str:
        partes = []
        if conclusiones:
            partes.append("**Resultado de la verificación**")
            partes += [f"- **{ETIQUETAS[c.tipo]}:** {c.mensaje} *(regla {c.regla_id})*" for c in ordenar(conclusiones)]
        if datos:
            partes.append("\n**Datos de referencia**")
            partes += [f"- {d}" for d in datos]
        if fragmentos:
            partes.append("\n**Normativa relacionada**")
            for i, f in enumerate(fragmentos[:3], start=1):
                extracto = re.sub(r"\s+", " ", f.texto).strip()
                extracto = extracto[:320] + ("…" if len(extracto) > 320 else "")
                partes.append(f"- [{i}] *{f.cita()}*: «{extracto}»")
        if not partes:
            return ("No encontré evidencia suficiente en los documentos oficiales indexados para responder con "
                    "certeza. Te recomiendo consultar a la Secretaría de la Facultad de Administración.")
        return "\n".join(partes)
