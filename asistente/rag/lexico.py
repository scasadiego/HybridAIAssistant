"""
Recuperador léxico BM25 de respaldo.

Permite ejecutar y probar el orquestador de extremo a extremo mientras se integra el
módulo vectorial (ChromaDB/FAISS + embeddings). No reemplaza al pipeline RAG oficial.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from pathlib import Path

from .interfaz import Fragmento

STOPWORDS = set(
    "a al algo ante antes como con contra cual cuales cuando de del desde donde durante e el ella ellos "
    "en entre era es esa ese eso esta este esto estos fue ha han hasta hay la las le les lo los mas me mi "
    "mis muy no nos o para pero por que se sea segun ser si sin sobre su sus te tiene tu tus un una uno "
    "unos y ya yo cual puedo debo como quiero tengo".split()
)
PATRON_ARTICULO = re.compile(r"(?=\bART[IÍ]CULO\s+\d+)")
PATRON_NOMBRE_ARTICULO = re.compile(r"ART[IÍ]CULO\s+(\d+)")


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


def tokenizar(texto: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", normalizar(texto)) if t not in STOPWORDS and len(t) > 1]


def _trocear(texto: str, maximo: int = 1200) -> list[str]:
    piezas = [p.strip() for p in PATRON_ARTICULO.split(texto) if p.strip()]
    salida = []
    for pieza in piezas:
        while len(pieza) > maximo:
            corte = pieza.rfind("\n", 0, maximo)
            corte = corte if corte > maximo // 2 else maximo
            salida.append(pieza[:corte].strip())
            pieza = pieza[corte:].strip()
        if len(pieza) > 40:
            salida.append(pieza)
    return salida


class RecuperadorLexico:
    def __init__(self, fragmentos: list[Fragmento], k1: float = 1.5, b: float = 0.75):
        self.fragmentos = fragmentos
        self.k1, self.b = k1, b
        self._tokens = [tokenizar(f.texto) for f in fragmentos]
        self._tf = [Counter(t) for t in self._tokens]
        n = len(fragmentos) or 1
        self._prom = sum(len(t) for t in self._tokens) / n
        df = Counter(term for toks in self._tokens for term in set(toks))
        self._idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    @classmethod
    def desde_pdfs(cls, directorio: Path, nombres: dict[str, str]) -> "RecuperadorLexico":
        from pypdf import PdfReader

        fragmentos = []
        for ruta in sorted(Path(directorio).glob("*.pdf")):
            documento = nombres.get(ruta.name, ruta.stem)
            for num, pagina in enumerate(PdfReader(str(ruta)).pages, start=1):
                for trozo in _trocear(pagina.extract_text() or ""):
                    m = PATRON_NOMBRE_ARTICULO.match(trozo)
                    fragmentos.append(
                        Fragmento(trozo, documento, num, f"Art. {m.group(1)}" if m else None)
                    )
        return cls(fragmentos)

    def puntuar_todos(self, consulta: str) -> list[float]:
        """Calcula el puntaje BM25 para cada fragmento manteniendo su orden original."""
        terminos = tokenizar(consulta)
        if not terminos or not self.fragmentos:
            return [0.0] * len(self.fragmentos)
        puntajes = [0.0] * len(self.fragmentos)
        for i, tf in enumerate(self._tf):
            largo = len(self._tokens[i])
            s = 0.0
            for t in terminos:
                if t in tf:
                    f = tf[t]
                    s += self._idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * largo / self._prom))
            puntajes[i] = s
        return puntajes

    def buscar(self, consulta: str, k: int = 4) -> list[Fragmento]:
        puntajes = [(s, i) for i, s in enumerate(self.puntuar_todos(consulta)) if s > 0]
        puntajes.sort(reverse=True)
        return [
            Fragmento(**{**self.fragmentos[i].__dict__, "puntaje": round(s, 3)}) for s, i in puntajes[:k]
        ]
