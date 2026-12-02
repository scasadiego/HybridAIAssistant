"""Extracción de datos del estudiante (slots) a partir de lenguaje natural."""

from __future__ import annotations

import re
import unicodedata
from datetime import date

from ..sistema_experto.reglas import MESES
from .temas import DATOS

NUMEROS = {"cero": 0, "ninguna": 0, "ninguno": 0, "ningun": 0, "una": 1, "uno": 1, "un": 1, "dos": 2,
           "tres": 3, "cuatro": 4, "cinco": 5}
NUM = r"(\d{1,3}|cero|ninguna|ninguno|ningun|una|uno|un|dos|tres|cuatro|cinco)"
CRED = r"cr[e]?ditos?"

REFERENCIA_NORMATIVA = re.compile(r"minim|maxim|exig|requi|necesit|inferior|menor|mayor|superior|limite")
AFIRMATIVO = re.compile(r"\b(si|sip|claro|correcto|afirmativo|asi es|por supuesto)\b|^\s*ya\b")
NEGATIVO = re.compile(r"\b(no|nop|negativo|ninguno|ninguna|nunca)\b")
DUDA = re.compile(r"\bno\s+(se|recuerdo|estoy segur\w*|tengo idea)\b")


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


def _numero(valor: str) -> int:
    return NUMEROS[valor] if valor in NUMEROS else int(valor)


def _primero(patrones: list[str], texto: str) -> re.Match | None:
    for p in patrones:
        m = re.search(p, texto)
        if m:
            return m
    return None


PATRONES_NUMERICOS: dict[str, list[str]] = {
    "papa": [
        r"\b(?:papa|promedio(?: aritmetico)?(?: ponderado)?(?: acumulado)?)\b\D{0,25}?([0-5](?:[.,]\d{1,2})?)\b",
        r"\b([0-5][.,]\d{1,2})\s*(?:de\s+)?(?:papa|promedio)",
    ],
    "creditos_inscritos": [
        rf"\b(\d{{1,2}})\s*{CRED}\s*(?:inscrit|matriculad)",
        rf"\binscrib\w*\s*(?:solo\s+|solamente\s+|unicamente\s+)?(\d{{1,2}})\s*{CRED}",
        rf"\b(?:carga|matricul\w*)\s+(?:de\s+)?(\d{{1,2}})\s*{CRED}",
        rf"\btengo\s+(?:solo\s+|solamente\s+)?(\d{{1,2}})\s*{CRED}(?!\s*(?:aprobad|del|en el|homolog|profesional|disciplinar|pendient|disponib))",
    ],
    "creditos_a_cancelar": [
        rf"\bcancel\w*\D{{0,40}}?(\d{{1,2}})\s*{CRED}",
        rf"\b(\d{{1,2}})\s*{CRED}\D{{0,15}}cancel",
    ],
    "creditos_profesional_aprobados": [
        rf"\b(\d{{1,3}})\s*{CRED}\s*(?:aprobados\s+)?(?:del\s+|en\s+el\s+|de\s+)?(?:componente\s+)?(?:profesional|disciplinar)",
        rf"\b(?:profesional|disciplinar)\D{{0,25}}?(\d{{1,3}})\s*{CRED}",
    ],
    "creditos_homologados": [
        rf"\bhomolog\w*\D{{0,30}}?(\d{{1,3}})\s*{CRED}",
        rf"\b(\d{{1,3}})\s*{CRED}\s*(?:homolog|convalid|validad)",
        rf"\bconvalid\w*\D{{0,30}}?(\d{{1,3}})\s*{CRED}",
    ],
    "reservas_cupo_usadas": [
        rf"\b(?:he\s+)?(?:usado|tenido|tuve|hice|pedi|solicite|use|llevo)\s+{NUM}\s+reservas?",
        rf"\b{NUM}\s+reservas?\s+(?:de\s+cupo\s+)?(?:usadas|previas|anteriores)",
    ],
    "reingresos_previos": [
        rf"\b(?:ya\s+)?(?:he\s+)?(?:tuve|tenido|use|usado|me\s+dieron|me\s+otorgaron|solicite)\s+{NUM}\s+reingresos?",
    ],
    "cupo_creditos_disponible": [
        rf"\bcupo\D{{0,25}}?(\d{{1,3}})\s*{CRED}",
        rf"\b(\d{{1,3}})\s*{CRED}\s*(?:de\s+cupo|disponibles)",
    ],
    "creditos_pendientes": [
        rf"\b(?:me\s+)?faltan\s+(\d{{1,3}})\s*{CRED}\s*(?:del\s+plan|por\s+aprobar|para\s+graduarme|pendientes)",
        rf"\b(\d{{1,3}})\s*{CRED}\s*pendientes",
    ],
}

PATRONES_BOOLEANOS: dict[str, tuple[list[str], list[str]]] = {
    "metodologia_aprobada": (
        [r"\b(?:ya\s+)?(?:aprobe|vi|curse|pase|gane|tengo aprobada|tengo)\s+(?:la\s+)?(?:materia\s+)?(?:de\s+)?metodolog"],
        [r"\bno\s+(?:he\s+)?(?:aprobado|visto|cursado|pasado|ganado|aprobe|vi|curse|tengo)\s+(?:\w+\s+){0,3}metodolog",
         r"\b(?:me\s+falta|debo|pierdo|perdi|reprobe)\s+(?:\w+\s+){0,2}metodolog"],
    ),
    "aval_consejo": (
        [r"\bcon\s+(?:el\s+)?aval", r"\btengo\s+(?:el\s+)?aval", r"\b(?:me\s+)?(?:lo\s+)?(?:aprobo|autorizo|avalo)\s+el\s+consejo"],
        [r"\bsin\s+(?:el\s+)?aval", r"\bno\s+tengo\s+(?:el\s+)?aval", r"\bno\s+(?:me\s+)?(?:lo\s+)?(?:ha\s+)?(?:aprobado|autorizado|avalado)"],
    ),
    "reingresos_previos": (
        [r"\bya\s+(?:tuve|use|me dieron)\s+(?:el\s+)?reingreso"],
        [r"\bnunca\s+(?:he\s+)?(?:tenido|solicitado|pedido)\s+(?:un\s+)?reingreso", r"\bprimer\s+reingreso",
         r"reingres.*\bnunca\s+(?:he\s+)?(?:tenido|solicitado|pedido)\b",
         r"\bsin\s+reingresos?\s+previos", r"\bno\s+he\s+tenido\s+(?:ningun\s+)?reingreso"],
    ),
}

PATRON_FECHA_REF = re.compile(
    r"\b(?:hoy\s+es|estamos\s+a|a\s+fecha\s+(?:de|del)|si\s+(?:hoy\s+)?(?:es|fuera|estamos\s+en))\s+(?:el\s+)?"
    r"(\d{1,2})\s+de\s+(" + "|".join(MESES) + r")(?:\s+(?:de|del)\s+(\d{4}))?"
)
PATRON_FECHA_NUM = re.compile(r"\b(?:hoy\s+es|a\s+fecha\s+(?:de|del))\s+(?:el\s+)?(\d{1,2})/(\d{1,2})/(\d{4})")


def _fecha(texto: str, anio_defecto: int) -> date | None:
    m = PATRON_FECHA_REF.search(texto)
    try:
        if m:
            return date(int(m.group(3) or anio_defecto), MESES.index(m.group(2)) + 1, int(m.group(1)))
        m = PATRON_FECHA_NUM.search(texto)
        if m:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None
    return None


def _valido(nombre: str, valor) -> bool:
    d = DATOS.get(nombre)
    return d is None or isinstance(valor, bool) or d.minimo <= valor <= d.maximo


def extraer(mensaje: str, esperados: list[str] | None = None, anio: int = 2026) -> dict:
    """Devuelve los datos reconocidos en el mensaje. `esperados` habilita respuestas cortas ("sí", "3.2")."""
    texto = normalizar(mensaje)
    datos: dict = {}

    for nombre, patrones in PATRONES_NUMERICOS.items():
        m = _primero(patrones, texto)
        if m and not REFERENCIA_NORMATIVA.search(m.group(0)):
            bruto = m.group(1).replace(",", ".")
            valor = float(bruto) if DATOS[nombre].tipo is float else _numero(bruto)
            if _valido(nombre, valor):
                datos[nombre] = valor

    for nombre, (positivos, negativos) in PATRONES_BOOLEANOS.items():
        if _primero(negativos, texto):
            datos[nombre] = 0 if DATOS[nombre].tipo is int else False
        elif nombre not in datos and _primero(positivos, texto):
            datos[nombre] = 1 if DATOS[nombre].tipo is int else True

    fecha = _fecha(texto, anio)
    if fecha:
        datos["fecha_consulta"] = fecha

    if esperados:
        datos.update(_respuestas_cortas(texto, [e for e in esperados if e not in datos]))
    return datos


def _respuestas_cortas(texto: str, esperados: list[str]) -> dict:
    datos = {}
    numericos = [e for e in esperados if DATOS[e].tipo in (int, float) and e != "reingresos_previos"]
    booleanos = [e for e in esperados if DATOS[e].tipo is bool or e == "reingresos_previos"]

    if len(numericos) == 1:
        m = re.search(r"(?<![\w.,])(\d{1,3}(?:[.,]\d{1,2})?)(?![\w.,]*\s*%)", texto)
        if m:
            nombre = numericos[0]
            bruto = m.group(1).replace(",", ".")
            valor = float(bruto) if DATOS[nombre].tipo is float else int(float(bruto))
            if _valido(nombre, valor):
                datos[nombre] = valor

    if len(booleanos) == 1 and not DUDA.search(texto):
        nombre = booleanos[0]
        es_int = DATOS[nombre].tipo is int
        if NEGATIVO.search(texto):
            datos[nombre] = 0 if es_int else False
        elif AFIRMATIVO.search(texto):
            datos[nombre] = 1 if es_int else True
    return datos
