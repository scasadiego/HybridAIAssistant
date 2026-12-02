"""Contrato entre el orquestador y el módulo RAG."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class Fragmento:
    texto: str
    documento: str
    pagina: int | None = None
    articulo: str | None = None
    puntaje: float = 0.0

    def cita(self) -> str:
        partes = [self.documento]
        if self.articulo:
            partes.append(self.articulo)
        if self.pagina is not None:
            partes.append(f"pág. {self.pagina}")
        return ", ".join(partes)


@runtime_checkable
class Recuperador(Protocol):
    """Cualquier implementación RAG (vectorial, léxica, híbrida) debe exponer este método."""

    def buscar(self, consulta: str, k: int = 4) -> list[Fragmento]: ...
