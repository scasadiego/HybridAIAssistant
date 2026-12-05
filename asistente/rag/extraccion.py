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
    r"^[\[\(\-\s]*(?:p[áa]gina|p[áa]g\.?)?\s*\d{1,3}(?:\s*(?:de|/)\s*\d{1,3})?[\]\)\-\s]*$",
    re.IGNORECASE,
)
PATRON_ENCABEZADO_ESTRUCTURAL = re.compile(
    r"^(?:ART[IÍ]CULO|CAP[IÍ]TULO|PAR[ÁA]GRAFO|T[IÍ]TULO|ACUERDA|CONSIDERANDO)\b",
    re.IGNORECASE,
)
PATRON_GUION_CORTE = re.compile(r"([A-Za-zÁÉÍÓÚÜÑáéíóúüñ])-\s*\n\s*([a-záéíóúüñ])")
PATRON_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\xad]")

_MESES_OCR = (
    r"(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)"
)
_DIAS_OCR = r"(?:Lunes|Martes|Mi[ée]rcoles|Jueves|Viernes|S[áa]bado|Domingo)"
_PREP_ENLACE_OCR = r"(?:de|del|en|la|las|los|el|al|por|para|con|y)"
_REEMPLAZOS_OCR_EXACTOS = (
    ("DECOLOMBIA", "DE COLOMBIA"),
    ("FECHASESIONES", "FECHA SESIONES"),
    ("SESIONESCUABY", "SESIONES CUAB Y"),
    ("SESIONESCFA", "SESIONES CFA"),
    ("CUABY", "CUAB Y"),
    ("ACTASEN", "ACTAS EN"),
    ("ENSISTEMA", "EN SISTEMA"),
    ("HASTALAS", "HASTA LAS"),
    ("SECRETARIAFA", "SECRETARIA FA"),
    ("VACACIONESDOCENTESY", "VACACIONES DOCENTES Y"),
    ("VACACIONESADMINISTRATIVOS", "VACACIONES ADMINISTRATIVOS"),
    ("YCOLECTIVO", "Y COLECTIVO"),
)
_ENCABEZADO_TRAMITES = ["tipo de solicitud", "asunto", "tramite", "documentacion", "normativa"]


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
    if len(paginas) >= 2:
        umbral = len(paginas) if len(paginas) < 4 else max(3, len(paginas) // 3)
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


def limpiar_texto_ocr(texto: str) -> str:
    """Corrige artefactos típicos de OCR en documentos institucionales en español."""
    if not texto:
        return ""
    texto = texto.replace("，", ",").replace("：", ":").replace("；", ";")
    texto = re.sub(r"(?<=[a-záéíóúüñ])6(?=(?:n\b|\s|$|[.,;:]))", "ó", texto)
    texto = re.sub(r"(?<=[A-ZÁÉÍÓÚÜÑ])0(?=[A-ZÁÉÍÓÚÜÑ])", "O", texto)
    texto = re.sub(r"(?<=[A-ZÁÉÍÓÚÜÑ])1(?=[A-ZÁÉÍÓÚÜÑ])", "I", texto)
    texto = re.sub(r"(\d:)0[oO]\b", r"\g<1>00", texto)
    texto = re.sub(rf"\b({_DIAS_OCR}),\s*[zZ]\b", r"\1,", texto)
    texto = re.sub(r"\s*[)\]]\s*\bde\b", " de", texto)
    texto = re.sub(r"\b0?(\d)(?:\s*\|\s*|\s+)\1\s*de\b", r"0\1 de", texto)
    texto = re.sub(r"([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]),(?=[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9])", r"\1, ", texto)
    for _ in range(2):
        texto = re.sub(
            rf"([a-záéíóúüñ]{{2,}}?)({_PREP_ENLACE_OCR})([A-ZÁÉÍÓÚÜÑ][a-záéíóúüñ])",
            r"\1 \2 \3",
            texto,
        )
    texto = re.sub(r"\b(de|del|en|al|por|para)([A-ZÁÉÍÓÚÜÑ][a-záéíóúüñ]{2,})", r"\1 \2", texto)
    texto = re.sub(r"([a-záéíóúüñ])([A-ZÁÉÍÓÚÜÑ])", r"\1 \2", texto)
    for pegado, separado in _REEMPLAZOS_OCR_EXACTOS:
        texto = texto.replace(pegado, separado)
    texto = re.sub(r"([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{2,})(\d)", r"\1 \2", texto)
    texto = re.sub(r"(\d)([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{2,})", r"\1 \2", texto)
    texto = re.sub(rf"(?i)\b([Aa])({_MESES_OCR})\b", r"\1 \2", texto)
    texto = re.sub(rf"(?i)\bde({_MESES_OCR})(?=de\b|\b)", r"de \1", texto)
    texto = re.sub(rf"(?i)\b({_MESES_OCR})de\b", r"\1 de", texto)
    texto = re.sub(r"[ \t]+", " ", texto)
    return texto


def _agrupar_cajas_ocr(detecciones: list, tolerancia_y: float = 16.0, brecha_columna: float = 35.0) -> str:
    items: list[tuple[float, float, float, str]] = []
    for box, texto, puntaje in detecciones:
        if float(puntaje) < 0.5:
            continue
        limpio = str(texto).strip()
        if not limpio:
            continue
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        items.append((sum(ys) / 4.0, min(xs), max(xs), limpio))

    items.sort(key=lambda t: t[0])
    filas: list[list] = []
    for yc, xl, xr, txt in items:
        if filas and abs(yc - filas[-1][0]) <= tolerancia_y:
            filas[-1][1].append((xl, xr, txt))
        else:
            filas.append([yc, [(xl, xr, txt)]])

    lineas: list[str] = []
    for _, celdas in filas:
        celdas.sort(key=lambda c: c[0])
        partes = [celdas[0][2]]
        max_prev = celdas[0][1]
        for xl, xr, txt in celdas[1:]:
            sep = " | " if (xl - max_prev) >= brecha_columna else " "
            partes.append(sep + txt)
            max_prev = max(max_prev, xr)
        lineas.append("".join(partes))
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


def _norm_encabezado_tabla(texto: str) -> str:
    s = unicodedata.normalize("NFD", texto.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s).strip()


def _extraer_tabla_tramites_pagina(pagina) -> str | None:
    """Extrae filas estructuradas cuando una página corresponde a la tabla de trámites VRA."""
    bloques: list[tuple[float, float, list[str]]] = []

    def visitor(text, cm, _tm, _font_dict, _font_size):
        t = re.sub(r"\s+", " ", text or "").strip()
        if not t:
            return
        cx, cy = round(float(cm[4]), 1), round(float(cm[5]), 1)
        if bloques and bloques[-1][0] == cx and bloques[-1][1] == cy:
            bloques[-1][2].append(t)
        else:
            bloques.append((cx, cy, [t]))

    pagina.extract_text(visitor_text=visitor)
    if len(bloques) < 6:
        return None

    celdas = [(cx, cy, limpiar_texto_pagina(" ".join(lineas))) for cx, cy, lineas in bloques]
    inicio_tabla = None
    x_tipo = 0.0
    for idx in range(len(celdas) - len(_ENCABEZADO_TRAMITES) + 1):
        ventana = [_norm_encabezado_tabla(celdas[idx + j][2]) for j in range(len(_ENCABEZADO_TRAMITES))]
        if ventana == _ENCABEZADO_TRAMITES:
            inicio_tabla = idx + len(_ENCABEZADO_TRAMITES)
            x_tipo = celdas[idx][0]
            break

    if inicio_tabla is None:
        return None

    filas_crudo: list[list[str]] = []
    observaciones: list[str] = []
    for cx, _cy, txt in celdas[inicio_tabla:]:
        if not txt:
            continue
        low = txt.lower()
        if low.startswith("vicerrectoría académica") or low.startswith("actualizado:"):
            continue
        if low.startswith("observación:"):
            observaciones.append(txt)
            continue
        es_inicio_fila = (abs(cx - x_tipo) <= 3.0) if x_tipo > 0 else (cx < -1.0)
        if es_inicio_fila or not filas_crudo:
            filas_crudo.append([txt])
        else:
            filas_crudo[-1].append(txt)

    if not filas_crudo:
        return None

    salida: list[str] = []
    for fila in filas_crudo:
        tipo = re.sub(r"\s+", " ", fila[0]).strip()
        resto = fila[1:]
        partes = [f"TRÁMITE: {tipo}"]
        if len(resto) >= 4:
            etiquetas = ("Asunto", "Trámite", "Documentación", "Normativa")
            valores = resto[:3] + ["\n".join(resto[3:])]
        elif len(resto) == 3:
            etiquetas = ("Asunto", "Trámite", "Normativa")
            valores = resto
        else:
            etiquetas = ("Detalle",) * len(resto)
            valores = resto
        for etiq, val in zip(etiquetas, valores):
            partes.append(f"{etiq}: {val}")
        salida.append("\n".join(partes))

    if observaciones:
        salida.extend(observaciones)
    return "\n\n".join(salida).strip() or None


def extraer_pdf(ruta: Path, nombres: dict[str, str] | None = None) -> DocumentoExtraido:
    """Extrae y limpia todas las páginas de un PDF, aplicando OCR cuando falta capa de texto."""
    ruta = Path(ruta)
    mapa_nombres = NOMBRES_DOCUMENTOS if nombres is None else nombres
    nombre_doc = mapa_nombres.get(ruta.name, ruta.stem)
    lector = PdfReader(str(ruta))

    textos_crudos: list[str] = []
    metodos: list[str] = []
    for idx, pagina in enumerate(lector.pages):
        texto_tabla = _extraer_tabla_tramites_pagina(pagina)
        texto = texto_tabla if texto_tabla else limpiar_texto_pagina(pagina.extract_text() or "")
        metodo = "pypdf"
        if _contar_alfanum(texto) < MIN_CARACTERES_ALFANUM:
            texto_ocr = limpiar_texto_pagina(limpiar_texto_ocr(_extraer_pagina_ocr(ruta, idx)))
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
