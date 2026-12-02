"""Motor de inferencia con encadenamiento hacia adelante (forward chaining) y traza explicativa."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from .reglas import ConclusionEmitida, MemoriaTrabajo, PasoInferencia, Regla


@dataclass
class ReglaPendiente:
    """Regla que no pudo evaluarse porque faltan hechos que nadie más puede derivar."""

    regla_id: str
    nombre: str
    faltantes: list[str]
    condiciones_cumplidas: int = 0


@dataclass
class ResultadoInferencia:
    memoria: MemoriaTrabajo
    traza: list[PasoInferencia]
    pendientes: list[ReglaPendiente] = field(default_factory=list)
    temas: tuple[str, ...] = ()

    @property
    def conclusiones(self) -> list[ConclusionEmitida]:
        return [p.conclusion for p in self.traza if p.conclusion]

    @property
    def reglas_disparadas(self) -> list[str]:
        return [p.regla_id for p in self.traza]

    def conclusiones_por_tipo(self, *tipos: str) -> list[ConclusionEmitida]:
        return [c for c in self.conclusiones if c.tipo in tipos]

    def hecho(self, nombre: str, defecto: Any = None) -> Any:
        return self.memoria.get(nombre, defecto)


class MotorInferencia:
    """
    Ciclo reconocer–actuar:
      1. Emparejar: reglas cuyas condiciones se cumplen y que aún no se han disparado (refracción).
      2. Resolver conflicto: mayor prioridad y, a igualdad, orden de declaración.
      3. Actuar: afirmar hechos nuevos y emitir la conclusión de la regla.
    Termina cuando el conjunto de conflicto queda vacío.
    """

    def __init__(self, reglas: Iterable[Regla], max_ciclos: int = 200):
        self.reglas: list[Regla] = list(reglas)
        ids = [r.id for r in self.reglas]
        if len(ids) != len(set(ids)):
            raise ValueError("Hay identificadores de regla duplicados")
        self._orden = {r.id: i for i, r in enumerate(self.reglas)}
        self.max_ciclos = max_ciclos

    def temas(self) -> list[str]:
        return sorted({r.tema for r in self.reglas})

    def reglas_de(self, temas: Iterable[str] | None) -> list[Regla]:
        if temas is None:
            return list(self.reglas)
        temas = set(temas)
        return [r for r in self.reglas if r.tema in temas]

    def inferir(
        self,
        hechos_usuario: dict[str, Any],
        hechos_base: dict[str, Any] | None = None,
        temas: Iterable[str] | None = None,
    ) -> ResultadoInferencia:
        memoria = MemoriaTrabajo(hechos_base or {}, origen="base")
        for nombre, valor in hechos_usuario.items():
            if valor is not None:
                memoria.afirmar(nombre, valor, "usuario")

        activas = self.reglas_de(temas)
        disparadas: set[str] = set()
        traza: list[PasoInferencia] = []

        for ciclo in range(1, self.max_ciclos + 1):
            conflicto = [r for r in activas if r.id not in disparadas and r.evaluar(memoria)]
            if not conflicto:
                break
            regla = max(conflicto, key=lambda r: (r.prioridad, -self._orden[r.id]))
            condiciones = [c.describir(memoria) for c in regla.si]
            afirmaciones = {}
            for accion in regla.entonces:
                valor = accion.resolver(memoria)
                memoria.afirmar(accion.hecho, valor, regla.id)
                afirmaciones[accion.hecho] = valor
            conclusion = None
            if regla.conclusion:
                conclusion = ConclusionEmitida(
                    regla_id=regla.id,
                    tema=regla.tema,
                    tipo=regla.conclusion.tipo,
                    mensaje=memoria.formatear(regla.conclusion.mensaje),
                    fuente=regla.fuente,
                )
            traza.append(
                PasoInferencia(
                    ciclo=ciclo,
                    regla_id=regla.id,
                    regla_nombre=regla.nombre,
                    tema=regla.tema,
                    condiciones=condiciones,
                    afirmaciones=afirmaciones,
                    conclusion=conclusion,
                    conjunto_conflicto=[r.id for r in conflicto],
                )
            )
            disparadas.add(regla.id)
        else:
            raise RuntimeError("Se alcanzó el máximo de ciclos de inferencia")

        return ResultadoInferencia(
            memoria=memoria,
            traza=traza,
            pendientes=self._pendientes(activas, disparadas, memoria),
            temas=tuple(sorted({r.tema for r in activas})),
        )

    def hechos_derivables(self, temas: Iterable[str] | None = None) -> set[str]:
        return set().union(*(r.hechos_conclusion() for r in self.reglas_de(temas)))

    def _pendientes(
        self, activas: list[Regla], disparadas: set[str], memoria: MemoriaTrabajo
    ) -> list[ReglaPendiente]:
        derivables = set().union(*(r.hechos_conclusion() for r in activas)) if activas else set()
        pendientes = []
        for regla in activas:
            if regla.id in disparadas or regla.evaluar(memoria) is not None:
                continue
            faltantes = sorted(
                h for h in regla.hechos_condicion() if h not in memoria and h not in derivables
            )
            if faltantes:
                cumplidas = sum(c.evaluar(memoria) is True for c in regla.si)
                pendientes.append(ReglaPendiente(regla.id, regla.nombre, faltantes, cumplidas))
        return pendientes
