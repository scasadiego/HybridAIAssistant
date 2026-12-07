"""Carga de la base de conocimiento estructurada (calendario, sesiones CFA y parámetros normativos)."""

from __future__ import annotations

import json
import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

DIRECTORIO = Path(__file__).parent


def _norm(texto: str) -> str:
    texto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


@dataclass(frozen=True)
class SesionCFA:
    limite_documentos: date
    sesion: date


@dataclass(frozen=True)
class Asignatura:
    codigo: str
    nombre: str
    semestre: int
    creditos: int
    componente: str
    agrupacion: str
    prerrequisitos: tuple[str, ...] = ()
    porcentaje_profesional: float | None = None
    alias: tuple[str, ...] = ()

    def nombres_busqueda(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys((_norm(self.nombre), *(_norm(a) for a in self.alias), self.codigo)))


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
    asignaturas: tuple[Asignatura, ...] = ()
    fuente_malla: str = ""

    def proxima_sesion(self, fecha: date) -> SesionCFA | None:
        return next((s for s in self.sesiones_cfa if s.limite_documentos >= fecha), None)

    def asignatura_por_codigo(self, codigo: str) -> Asignatura | None:
        return next((a for a in self.asignaturas if a.codigo == codigo), None)

    def buscar_asignaturas(self, texto: str) -> list[Asignatura]:
        """Devuelve las asignaturas de la malla ASI mencionadas en `texto`, evitando solapamientos."""
        t = _norm(texto)
        candidatos: list[tuple[int, int, Asignatura]] = []
        for a in self.asignaturas:
            for nombre in a.nombres_busqueda():
                m = re.search(rf"(?<!\w){re.escape(nombre)}(?!\w)", t)
                if m:
                    candidatos.append((m.start(), m.end(), a))
        # Priorizar coincidencias más largas para evitar que "Ingeniería de Software I" opaque a "II".
        candidatos.sort(key=lambda x: (-(x[1] - x[0]), x[0]))
        elegidas: list[Asignatura] = []
        usados: list[tuple[int, int]] = []
        for ini, fin, asig in candidatos:
            if any(not (fin <= u_ini or ini >= u_fin) for u_ini, u_fin in usados):
                continue
            if asig not in elegidas:
                elegidas.append(asig)
                usados.append((ini, fin))
        return elegidas

    def cadena_prerrequisitos(self, codigo: str) -> list[Asignatura]:
        """Devuelve todos los prerrequisitos (directos e indirectos) ordenados del más temprano al más directo."""
        visitados: list[Asignatura] = []
        vistos: set[str] = {codigo}

        def recorrer(cod: str) -> None:
            asig = self.asignatura_por_codigo(cod)
            if not asig:
                return
            for pre in asig.prerrequisitos:
                if pre in vistos:
                    continue
                vistos.add(pre)
                recorrer(pre)
                pre_asig = self.asignatura_por_codigo(pre)
                if pre_asig:
                    visitados.append(pre_asig)

        recorrer(codigo)
        return visitados

    def resumen_prerrequisitos(self, asig: Asignatura) -> list[str]:
        """Genera hechos normativos estructurados sobre los prerrequisitos de una asignatura de la malla ASI."""
        cred_prof = self.plan["creditos_profesional"]
        fuente = self.fuente_malla or self.fuente_plan
        lineas = [
            f"{asig.nombre} (código {asig.codigo}): semestre {asig.semestre}, {asig.creditos} créditos, "
            f"componente {asig.componente} (agrupación {asig.agrupacion}) ({fuente})."
        ]
        directos = [self.asignatura_por_codigo(c) for c in asig.prerrequisitos]
        directos = [a for a in directos if a is not None]
        if directos:
            desc_dir = ", ".join(f"{a.nombre} ({a.codigo}, semestre {a.semestre})" for a in directos)
            lineas.append(f"Prerrequisito(s) directo(s) de {asig.nombre}: {desc_dir} ({fuente}).")
            cadena = self.cadena_prerrequisitos(asig.codigo)
            if len(cadena) > len(directos):
                ruta = " → ".join(f"{a.nombre} ({a.codigo})" for a in cadena) + f" → {asig.nombre} ({asig.codigo})"
                lineas.append(f"Cadena completa de prerrequisitos: {ruta} ({fuente}).")
        else:
            lineas.append(f"{asig.nombre} no tiene asignaturas prerrequisito directas en la malla curricular ({fuente}).")

        if asig.porcentaje_profesional is not None:
            pct = int(round(asig.porcentaje_profesional * 100))
            min_cred = math.ceil(asig.porcentaje_profesional * cred_prof)
            lineas.append(
                f"Requisito de avance para {asig.nombre}: haber aprobado al menos el {pct} % de los créditos "
                f"del componente profesional ({min_cred} de {cred_prof} créditos) ({fuente})."
            )
        else:
            lineas.append(
                f"{asig.nombre} no exige un porcentaje mínimo de créditos aprobados en la malla curricular; "
                f"las únicas asignaturas con requisito de porcentaje del componente profesional son "
                f"{self.requisitos_porcentaje()} ({fuente})."
            )
        return lineas

    def requisitos_porcentaje(self) -> str:
        """Describe, a partir de malla_asi.json, las asignaturas que exigen un % del componente profesional."""
        cred_prof = self.plan["creditos_profesional"]
        partes = []
        for a in self.asignaturas:
            if a.porcentaje_profesional is None:
                continue
            pct = int(round(a.porcentaje_profesional * 100))
            min_cred = math.ceil(a.porcentaje_profesional * cred_prof)
            otros = [p.nombre for c in a.prerrequisitos if (p := self.asignatura_por_codigo(c))]
            extra = f", más {_enumerar(otros)}" if otros else ""
            partes.append(f"{a.nombre} ({pct} %, {min_cred} créditos{extra})")
        return _enumerar(partes)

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


def _enumerar(elementos: list[str]) -> str:
    if len(elementos) <= 1:
        return "".join(elementos)
    return ", ".join(elementos[:-1]) + " y " + elementos[-1]


def _fecha(texto: str) -> date:
    return date.fromisoformat(texto)


@lru_cache(maxsize=1)
def cargar_base(directorio: Path = DIRECTORIO) -> BaseConocimiento:
    cal = json.loads((directorio / "calendario_2026_2.json").read_text(encoding="utf-8"))
    norma = json.loads((directorio / "normativa.json").read_text(encoding="utf-8"))
    malla_path = directorio / "malla_asi.json"
    malla = json.loads(malla_path.read_text(encoding="utf-8")) if malla_path.exists() else {}
    asignaturas = tuple(
        Asignatura(
            codigo=a["codigo"],
            nombre=a["nombre"],
            semestre=a["semestre"],
            creditos=a["creditos"],
            componente=a["componente"],
            agrupacion=a["agrupacion"],
            prerrequisitos=tuple(a.get("prerrequisitos", ())),
            porcentaje_profesional=a.get("porcentaje_profesional"),
            alias=tuple(a.get("alias", ())),
        )
        for a in malla.get("asignaturas", ())
    )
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
        asignaturas=asignaturas,
        fuente_malla=malla.get("fuente", ""),
    )
