"""Carga de la base de conocimiento estructurada (calendario, sesiones CFA y parámetros normativos)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

DIRECTORIO = Path(__file__).parent


@dataclass(frozen=True)
class SesionCFA:
    limite_documentos: date
    sesion: date


@dataclass(frozen=True)
class BaseConocimiento:
    periodo: str
    fechas: dict[str, date]
    descripciones: dict[str, str]
    sesiones_cfa: tuple[SesionCFA, ...]
    plan: dict
    estatuto: dict
    notas_vigencia: dict[str, str]
    fuente_calendario: str
    fuente_sesiones: str
    fuente_plan: str

    def proxima_sesion(self, fecha: date) -> SesionCFA | None:
        return next((s for s in self.sesiones_cfa if s.limite_documentos >= fecha), None)

    def plazos_abiertos(self, fecha: date) -> list[tuple[str, date, date]]:
        """Ventanas (descripción, inicio, fin) vigentes en la fecha dada."""
        abiertos = []
        for clave, fin in self.fechas.items():
            if not clave.endswith("_fin"):
                continue
            base = clave[: -len("_fin")]
            inicio = self.fechas.get(f"{base}_inicio", self.fechas["inicio_clases"])
            if inicio <= fecha <= fin:
                desc = self.descripciones.get(clave, base).replace(" (fin)", "")
                abiertos.append((desc, inicio, fin))
        return sorted(abiertos, key=lambda x: x[2])

    def hechos(self) -> dict:
        """Proyecta la base de conocimiento como hechos iniciales de la memoria de trabajo."""
        h: dict = {f"cal_{k}": v for k, v in self.fechas.items()}
        h.update({f"plan_{k}": v for k, v in self.plan.items() if isinstance(v, (int, float))})
        h.update({f"est_{k}": v for k, v in self.estatuto.items()})
        h.update({f"vig_{k}": v for k, v in self.notas_vigencia.items()})
        h["cfa_ultimo_limite"] = self.sesiones_cfa[-1].limite_documentos
        return h


def _fecha(texto: str) -> date:
    return date.fromisoformat(texto)


@lru_cache(maxsize=1)
def cargar_base(directorio: Path = DIRECTORIO) -> BaseConocimiento:
    cal = json.loads((directorio / "calendario_2026_2.json").read_text(encoding="utf-8"))
    norma = json.loads((directorio / "normativa.json").read_text(encoding="utf-8"))
    sesiones = tuple(
        SesionCFA(_fecha(s["limite_documentos"]), _fecha(s["sesion"]))
        for s in cal["sesiones_cfa"]["sesiones"]
    )
    return BaseConocimiento(
        periodo=cal["periodo"],
        fechas={k: _fecha(v) for k, v in cal["fechas"].items()},
        descripciones=cal["descripciones"],
        sesiones_cfa=tuple(sorted(sesiones, key=lambda s: s.sesion)),
        plan=norma["plan_asi"],
        estatuto=norma["estatuto"],
        notas_vigencia=norma["notas_vigencia"],
        fuente_calendario=cal["fuente"],
        fuente_sesiones=cal["sesiones_cfa"]["fuente"],
        fuente_plan=norma["plan_asi"]["fuente"],
    )
