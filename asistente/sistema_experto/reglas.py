"""Representación declarativa de reglas SI–ENTONCES y de la memoria de trabajo."""

from __future__ import annotations

import operator
import string
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable

MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)

OPERADORES: dict[str, Callable[[Any, Any], bool]] = {
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
    "==": operator.eq,
    "!=": operator.ne,
}


def formatear_valor(valor: Any) -> str:
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if isinstance(valor, date):
        return f"{valor.day} de {MESES[valor.month - 1]} de {valor.year}"
    if isinstance(valor, float):
        texto = f"{valor:.2f}"
        return texto[:-1] if texto.endswith("0") else texto
    return str(valor)


@dataclass
class Hecho:
    valor: Any
    origen: str


class MemoriaTrabajo:
    """Hechos conocidos durante una inferencia, con el origen de cada uno (usuario, base o regla)."""

    def __init__(self, hechos: dict[str, Any] | None = None, origen: str = "entrada"):
        self._hechos: dict[str, Hecho] = {}
        for nombre, valor in (hechos or {}).items():
            if valor is not None:
                self.afirmar(nombre, valor, origen)

    def afirmar(self, nombre: str, valor: Any, origen: str) -> None:
        self._hechos[nombre] = Hecho(valor, origen)

    def __contains__(self, nombre: str) -> bool:
        return nombre in self._hechos

    def __getitem__(self, nombre: str) -> Any:
        return self._hechos[nombre].valor

    def get(self, nombre: str, defecto: Any = None) -> Any:
        h = self._hechos.get(nombre)
        return h.valor if h else defecto

    def origen(self, nombre: str) -> str | None:
        h = self._hechos.get(nombre)
        return h.origen if h else None

    def como_dict(self) -> dict[str, Any]:
        return {k: h.valor for k, h in self._hechos.items()}

    def derivados(self) -> dict[str, tuple[Any, str]]:
        return {
            k: (h.valor, h.origen)
            for k, h in self._hechos.items()
            if h.origen not in ("entrada", "usuario", "base")
        }

    def formatear(self, plantilla: str) -> str:
        return _Formateador(self).format(plantilla)


class _Formateador(string.Formatter):
    def __init__(self, memoria: MemoriaTrabajo):
        self.memoria = memoria

    def get_value(self, key, args, kwargs):
        return self.memoria.get(key, f"<{key}?>")

    def format_field(self, value, format_spec):
        return format(value, format_spec) if format_spec else formatear_valor(value)


@dataclass(frozen=True)
class Ref:
    """Referencia al valor de otro hecho dentro de una condición."""

    hecho: str


@dataclass(frozen=True)
class Cond:
    hecho: str
    op: str
    valor: Any

    def hechos_usados(self) -> set[str]:
        usados = {self.hecho}
        if isinstance(self.valor, Ref):
            usados.add(self.valor.hecho)
        return usados

    def evaluar(self, memoria: MemoriaTrabajo) -> bool | None:
        """True/False si puede evaluarse; None si falta algún hecho (mundo abierto)."""
        if self.hecho not in memoria:
            return None
        derecho = self.valor
        if isinstance(derecho, Ref):
            if derecho.hecho not in memoria:
                return None
            derecho = memoria[derecho.hecho]
        try:
            return OPERADORES[self.op](memoria[self.hecho], derecho)
        except TypeError:
            return False

    def describir(self, memoria: MemoriaTrabajo | None = None) -> str:
        der = self.valor.hecho if isinstance(self.valor, Ref) else formatear_valor(self.valor)
        if memoria is None:
            return f"{self.hecho} {self.op} {der}"
        izq_v = formatear_valor(memoria.get(self.hecho, "?"))
        if isinstance(self.valor, Ref):
            der = f"{der} [{formatear_valor(memoria.get(self.valor.hecho, '?'))}]"
        return f"{self.hecho} [{izq_v}] {self.op} {der}"


@dataclass(frozen=True)
class Calculo:
    """Valor derivado mediante una función de la memoria de trabajo."""

    descripcion: str
    funcion: Callable[[MemoriaTrabajo], Any]


@dataclass(frozen=True)
class Afirmar:
    hecho: str
    valor: Any

    def resolver(self, memoria: MemoriaTrabajo) -> Any:
        return self.valor.funcion(memoria) if isinstance(self.valor, Calculo) else self.valor

    def describir(self) -> str:
        v = self.valor.descripcion if isinstance(self.valor, Calculo) else formatear_valor(self.valor)
        return f"{self.hecho} := {v}"


TIPOS_CONCLUSION = ("alerta", "no_cumple", "cumple", "tramite", "info")


@dataclass(frozen=True)
class Conclusion:
    tipo: str
    mensaje: str

    def __post_init__(self):
        if self.tipo not in TIPOS_CONCLUSION:
            raise ValueError(f"Tipo de conclusión inválido: {self.tipo}")


@dataclass(frozen=True)
class Regla:
    id: str
    tema: str
    nombre: str
    si: tuple[Cond, ...]
    entonces: tuple[Afirmar, ...] = ()
    conclusion: Conclusion | None = None
    fuente: str = ""
    prioridad: int = 0

    def __post_init__(self):
        if not self.si:
            raise ValueError(f"La regla {self.id} no tiene condiciones")

    def hechos_condicion(self) -> set[str]:
        return set().union(*(c.hechos_usados() for c in self.si))

    def hechos_conclusion(self) -> set[str]:
        return {a.hecho for a in self.entonces}

    def evaluar(self, memoria: MemoriaTrabajo) -> bool | None:
        resultados = [c.evaluar(memoria) for c in self.si]
        if any(r is False for r in resultados):
            return False
        if any(r is None for r in resultados):
            return None
        return True

    def como_texto(self) -> str:
        si = " Y ".join(c.describir() for c in self.si)
        entonces = [a.describir() for a in self.entonces]
        if self.conclusion:
            entonces.append(f"concluir {self.conclusion.tipo.upper()}")
        return f"SI {si} ENTONCES {'; '.join(entonces)}"


@dataclass
class ConclusionEmitida:
    regla_id: str
    tema: str
    tipo: str
    mensaje: str
    fuente: str


@dataclass
class PasoInferencia:
    ciclo: int
    regla_id: str
    regla_nombre: str
    tema: str
    condiciones: list[str]
    afirmaciones: dict[str, Any]
    conclusion: ConclusionEmitida | None
    conjunto_conflicto: list[str] = field(default_factory=list)
