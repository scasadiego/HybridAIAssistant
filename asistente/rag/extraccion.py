"""Extracción y limpieza de texto desde PDFs normativos con respaldo OCR local."""

from __future__ import annotations

import hashlib
import logging
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from pypdf import PdfReader

from ..config import NOMBRES_DOCUMENTOS

log = logging.getLogger(__name__)

MIN_CARACTERES_ALFANUM = 40
PATRON_NUMERO_PAGINA = re.compile(
    r"^(?:p[áa]gina|p[áa]g\.?)?\s*\d{1,3}(?:\s*(?:de|/)\s*\d{1,3})?$",
    re.IGNORECASE,
)
PATRON_ENCABEZADO_ESTRUCTURAL = re.compile(
    r"^(?:ART[IÍ]CULO|CAP[IÍ]TULO|PAR[ÁA]GRAFO|T[IÍ]TULO|ACUERDA|CONSIDERANDO)\b",
    re.IGNORECASE,
)
PATRON_GUION_CORTE = re.compile(r"([A-Za-zÁÉÍÓÚÜÑáéíóúüñ])-\s*\n\s*([a-záéíóúüñ])")
PATRON_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\xad]")


@dataclass(frozen=True)
class PaginaExtraida:
    """Representa una página extraída y limpia de un documento PDF."""

    numero: int
    texto: str
    metodo: str  # "pypdf" | "ocr"


@dataclass(frozen=True)
class DocumentoExtraido:
    """Contenido completo extraído de un PDF junto con su huella SHA-256."""

    archivo: str
    documento: str
    sha256: str
    paginas: list[PaginaExtraida]


def calcular_sha256(ruta: Path) -> str:
    """Calcula el hash SHA-256 en hexadecimal de un archivo."""
    h = hashlib.sha256()
    with Path(ruta).open("rb") as fh:
        for bloque in iter(lambda: fh.read(65536), b""):
            h.update(bloque)
    return h.hexdigest()


def limpiar_texto_pagina(texto: str) -> str:
    """Normaliza Unicode, repara palabras cortadas por guion y limpia espacios."""
    if not texto:
        return ""
    texto = unicodedata.normalize("NFKC", texto)
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    texto = PATRON_CONTROL.sub("", texto)
    texto = PATRON_GUION_CORTE.sub(r"\1\2", texto)
    lineas = [re.sub(r"[ \t]+", " ", linea).strip() for linea in texto.split("\n")]
    texto = "\n".join(lineas)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


def _es_linea_ruido_fija(linea_norm: str) -> bool:
    if not linea_norm:
        return False
    if PATRON_ENCABEZADO_ESTRUCTURAL.match(linea_norm):
        return False
    return bool(PATRON_NUMERO_PAGINA.match(linea_norm))


def eliminar_bordes_repetidos(paginas: list[str]) -> list[str]:
    """Elimina encabezados/pies repetidos en documentos multipágina y numeración suelta."""
    if not paginas:
        return []

    repetidas_top: set[str] = set()
    repetidas_bot: set[str] = set()
    if len(paginas) >= 4:
        umbral = max(3, len(paginas) // 3)
        conteo_top: Counter[str] = Counter()
        conteo_bot: Counter[str] = Counter()
        for pg in paginas:
            no_vacias = [l.strip() for l in pg.splitlines() if l.strip()]
            for l in dict.fromkeys(no_vacias[:3]):
                if not PATRON_ENCABEZADO_ESTRUCTURAL.match(l) and len(l) <= 100:
                    conteo_top[l.casefold()] += 1
            for l in dict.fromkeys(no_vacias[-3:]):
                if not PATRON_ENCABEZADO_ESTRUCTURAL.match(l) and len(l) <= 100:
                    conteo_bot[l.casefold()] += 1
        repetidas_top = {k for k, v in conteo_top.items() if v >= umbral}
        repetidas_bot = {k for k, v in conteo_bot.items() if v >= umbral}

    salida: list[str] = []
    for pg in paginas:
        lineas = pg.splitlines()
        while lineas:
            primera = lineas[0].strip()
            if not primera or primera.casefold() in repetidas_top or _es_linea_ruido_fija(primera):
                lineas.pop(0)
            else:
                break
        while lineas:
            ultima = lineas[-1].strip()
            if not ultima or ultima.casefold() in repetidas_bot or _es_linea_ruido_fija(ultima):
                lineas.pop()
            else:
                break
        salida.append("\n".join(lineas).strip())
    return salida


@lru_cache(maxsize=1)
def _obtener_ocr():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR()


def _agrupar_cajas_ocr(detecciones: list, tolerancia_y: float = 16.0) -> str:
    items: list[tuple[float, float, str]] = []
    for box, texto, puntaje in detecciones:
        if float(puntaje) < 0.5:
            continue
        limpio = str(texto).strip()
        if not limpio:
            continue
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        items.append((sum(ys) / 4.0, min(xs), limpio))

    items.sort(key=lambda t: t[0])
    filas: list[list] = []
    for yc, xl, txt in items:
        if filas and abs(yc - filas[-1][0]) <= tolerancia_y:
            filas[-1][1].append((xl, txt))
        else:
            filas.append([yc, [(xl, txt)]])

    lineas: list[str] = []
    for _, celdas in filas:
        celdas.sort(key=lambda c: c[0])
        lineas.append(" | ".join(c[1] for c in celdas) if len(celdas) > 1 else celdas[0][1])
    return "\n".join(lineas)


def _extraer_pagina_ocr(ruta: Path, indice_pagina: int) -> str:
    try:
        import pypdfium2 as pdfium

        ocr = _obtener_ocr()
    except ImportError:
        log.warning("OCR no disponible (instala pypdfium2 y rapidocr-onnxruntime) para %s pág. %d",
                    ruta.name, indice_pagina + 1)
        return ""

    pdf = pdfium.PdfDocument(str(ruta))
    try:
        imagen = pdf[indice_pagina].render(scale=200 / 72).to_numpy()
    finally:
        pdf.close()

    resultado, _ = ocr(imagen)
    if not resultado:
        return ""
    return _agrupar_cajas_ocr(resultado)


def _contar_alfanum(texto: str) -> int:
    return len(re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]", texto))


def extraer_pdf(ruta: Path, nombres: dict[str, str] | None = None) -> DocumentoExtraido:
    """Extrae y limpia todas las páginas de un PDF, aplicando OCR cuando falta capa de texto."""
    ruta = Path(ruta)
    mapa_nombres = NOMBRES_DOCUMENTOS if nombres is None else nombres
    nombre_doc = mapa_nombres.get(ruta.name, ruta.stem)
    lector = PdfReader(str(ruta))

    textos_crudos: list[str] = []
    metodos: list[str] = []
    for idx, pagina in enumerate(lector.pages):
        texto = limpiar_texto_pagina(pagina.extract_text() or "")
        metodo = "pypdf"
        if _contar_alfanum(texto) < MIN_CARACTERES_ALFANUM:
            texto_ocr = limpiar_texto_pagina(_extraer_pagina_ocr(ruta, idx))
            if _contar_alfanum(texto_ocr) > _contar_alfanum(texto):
                texto = texto_ocr
                metodo = "ocr"
        textos_crudos.append(texto)
        metodos.append(metodo)

    limpios = eliminar_bordes_repetidos(textos_crudos)
    paginas = [
        PaginaExtraida(numero=i + 1, texto=txt, metodo=met)
        for i, (txt, met) in enumerate(zip(limpios, metodos))
    ]
    return DocumentoExtraido(
        archivo=ruta.name,
        documento=nombre_doc,
        sha256=calcular_sha256(ruta),
        paginas=paginas,
    )


def extraer_directorio(directorio: Path, nombres: dict[str, str] | None = None) -> list[DocumentoExtraido]:
    """Extrae todos los archivos PDF de un directorio ordenados por nombre."""
    directorio = Path(directorio)
    return [extraer_pdf(ruta, nombres) for ruta in sorted(directorio.glob("*.pdf"))]
