"""Recuperador vectorial persistente con FAISS, búsqueda híbrida y control fuera de dominio."""

from __future__ import annotations

import hashlib
import inspect
import json
import logging
import re
from dataclasses import asdict
from pathlib import Path

import faiss
import numpy as np

from ..config import NOMBRES_DOCUMENTOS, Configuracion
from .embeddings import CodificadorEmbeddings, obtener_codificador
from .extraccion import DocumentoExtraido, calcular_sha256, extraer_directorio
from .interfaz import Fragmento
from .lexico import RecuperadorLexico, expandir_siglas_consulta, normalizar, tokenizar
from .segmentador import segmentar_documentos

log = logging.getLogger(__name__)

VERSION_INDICE = 2
ARCHIVO_FAISS = "index.faiss"
ARCHIVO_FRAGMENTOS = "fragmentos.json"
ARCHIVO_MANIFIESTO = "manifiesto.json"
PENALIZACION_SIN_LEXICO = 0.025

PATRON_MENCION_ARTICULO = re.compile(r"\bart(?:iculo)?\.?\s*(\d+)\b")
PATRON_MENCION_ACUERDO = re.compile(r"\bacuerdo\s*(?:no\.?|n[°º])?\s*0*(\d+)\b")
PATRON_REMOVER_CITA = re.compile(
    r"\b(?:art(?:iculo)?\.?\s*\d+|acuerdo\s*(?:no\.?|n[°º])?\s*0*\d+(?:\s+de\s+\d{4})?|paragrafo\s*\d*)\b"
)
PALABRAS_CONSULTA_NORMATIVA = frozenset(
    {
        "dice",
        "establece",
        "trata",
        "consiste",
        "habla",
        "explica",
        "regula",
        "define",
        "contiene",
        "menciona",
        "indica",
        "segun",
        "estatuto",
        "reglamento",
        "norma",
        "normativa",
        "universidad",
        "unal",
        "nacional",
        "sede",
        "manizales",
        "consejo",
        "superior",
        "academico",
    }
)


def _texto_indexado(fragmento: Fragmento) -> str:
    if fragmento.articulo:
        return f"{fragmento.documento} | {fragmento.articulo} | {fragmento.texto}"
    return f"{fragmento.documento} | {fragmento.texto}"


class RecuperadorVectorial:
    """Recuperador híbrido (similitud coseno en FAISS + BM25 + refuerzo de citas)."""

    def __init__(
        self,
        fragmentos: list[Fragmento],
        indice: faiss.Index,
        codificador: CodificadorEmbeddings,
        umbral_semantico: float = 0.840,
        peso_vectorial: float = 0.85,
        peso_lexico: float = 0.15,
    ):
        self.fragmentos = fragmentos
        self.indice = indice
        self.codificador = codificador
        self.umbral_semantico = umbral_semantico
        self.peso_vectorial = peso_vectorial
        self.peso_lexico = peso_lexico
        self._lexico = RecuperadorLexico(fragmentos)

    @property
    def modelo_corto(self) -> str:
        return self.codificador.modelo_corto

    @property
    def descripcion(self) -> str:
        return f"FAISS híbrido · {self.modelo_corto} ({len(self.fragmentos)} fragmentos)"

    def _similitudes_densas(self, consulta: str) -> np.ndarray:
        vector_consulta = self.codificador.codificar_consulta(consulta)
        total = len(self.fragmentos)
        puntajes_faiss, indices_faiss = self.indice.search(vector_consulta, total)

        sim_densa = np.zeros(total, dtype=np.float32)
        for idx, sim in zip(indices_faiss[0], puntajes_faiss[0]):
            if idx >= 0:
                sim_densa[idx] = float(sim)
        return sim_densa

    def _bonos_y_citas(self, consulta_norm: str) -> tuple[np.ndarray, bool, bool]:
        arts_mencionados = set(PATRON_MENCION_ARTICULO.findall(consulta_norm))
        acuerdos_mencionados = {str(int(n)) for n in PATRON_MENCION_ACUERDO.findall(consulta_norm)}
        tiene_mencion = bool(arts_mencionados or acuerdos_mencionados)

        bonos = np.zeros(len(self.fragmentos), dtype=np.float32)
        hay_cita_exacta = False
        if tiene_mencion:
            for i, frag in enumerate(self.fragmentos):
                if arts_mencionados and frag.articulo:
                    m_art = re.search(r"Art\.\s*(\d+)", frag.articulo)
                    if m_art and m_art.group(1) in arts_mencionados:
                        bonos[i] += 0.05
                        hay_cita_exacta = True
                if acuerdos_mencionados:
                    doc_norm = normalizar(frag.documento)
                    if any(re.search(rf"\bacuerdo\s+0*{num}\b", doc_norm) for num in acuerdos_mencionados):
                        bonos[i] += 0.02
                        hay_cita_exacta = True
        return bonos, hay_cita_exacta, tiene_mencion

    def _puntaje_control(
        self,
        consulta_exp: str,
        consulta_norm: str,
        sim_densa: np.ndarray,
        bm25_crudo: np.ndarray,
        hay_cita_exacta: bool,
        tiene_mencion: bool,
    ) -> float:
        max_sim = float(np.max(sim_densa))
        bm25_max = float(np.max(bm25_crudo)) if bm25_crudo.size else 0.0
        puntaje = max_sim - (PENALIZACION_SIN_LEXICO if bm25_max <= 0.0 else 0.0)

        if tiene_mencion:
            sin_cita = re.sub(r"\s+", " ", PATRON_REMOVER_CITA.sub(" ", consulta_norm)).strip()
            tokens_tema = [t for t in tokenizar(sin_cita) if t not in PALABRAS_CONSULTA_NORMATIVA]
            if tokens_tema:
                vec_sc = self.codificador.codificar_consulta(sin_cita)
                sims_sc, _ = self.indice.search(vec_sc, 1)
                max_sim_sc = float(sims_sc[0][0]) if sims_sc.size else 0.0
                bm25_sc = self._lexico.puntuar_todos(sin_cita)
                bm25_max_sc = max(bm25_sc) if bm25_sc else 0.0
                puntaje_sc = max_sim_sc - (PENALIZACION_SIN_LEXICO if bm25_max_sc <= 0.0 else 0.0)
                puntaje = min(puntaje, puntaje_sc)
            elif not hay_cita_exacta:
                puntaje -= PENALIZACION_SIN_LEXICO
        return puntaje

    def puntaje_control_dominio(self, consulta: str) -> float:
        """Retorna el puntaje efectivo usado para aceptar o rechazar una consulta."""
        if not self.fragmentos or not consulta.strip():
            return 0.0
        consulta_exp = expandir_siglas_consulta(consulta)
        consulta_norm = normalizar(consulta_exp)
        sim_densa = self._similitudes_densas(consulta_exp)
        bm25_crudo = np.array(self._lexico.puntuar_todos(consulta_exp), dtype=np.float32)
        _, hay_cita_exacta, tiene_mencion = self._bonos_y_citas(consulta_norm)
        return self._puntaje_control(
            consulta_exp, consulta_norm, sim_densa, bm25_crudo, hay_cita_exacta, tiene_mencion
        )

    def buscar(self, consulta: str, k: int = 4) -> list[Fragmento]:
        if not self.fragmentos or not consulta.strip() or k <= 0:
            return []

        consulta_exp = expandir_siglas_consulta(consulta)
        consulta_norm = normalizar(consulta_exp)
        sim_densa = self._similitudes_densas(consulta_exp)
        bm25_crudo = np.array(self._lexico.puntuar_todos(consulta_exp), dtype=np.float32)
        bonos, hay_cita_exacta, tiene_mencion = self._bonos_y_citas(consulta_norm)

        puntaje_control = self._puntaje_control(
            consulta_exp, consulta_norm, sim_densa, bm25_crudo, hay_cita_exacta, tiene_mencion
        )
        if puntaje_control < self.umbral_semantico:
            return []

        max_sim = float(np.max(sim_densa))
        min_sim = float(np.min(sim_densa))
        rango_sim = max_sim - min_sim
        sim_norm = (sim_densa - min_sim) / rango_sim if rango_sim > 1e-6 else np.ones_like(sim_densa)

        bm25_max = float(np.max(bm25_crudo)) if bm25_crudo.size else 0.0
        bm25_norm = bm25_crudo / bm25_max if bm25_max > 0 else bm25_crudo

        combinado = self.peso_vectorial * sim_norm + self.peso_lexico * bm25_norm + bonos
        ordenados = np.argsort(-combinado)
        limite = min(k, len(self.fragmentos))

        vistos: set[tuple[str, str]] = set()
        unicos: list[int] = []
        repetidos: list[int] = []
        for idx in ordenados:
            i = int(idx)
            frag = self.fragmentos[i]
            clave = (frag.documento, frag.articulo) if frag.articulo else None
            if clave and clave in vistos:
                repetidos.append(i)
            else:
                if clave:
                    vistos.add(clave)
                unicos.append(i)
            if len(unicos) >= limite:
                break

        seleccionados = (unicos + repetidos)[:limite]
        resultados: list[Fragmento] = []
        for idx in seleccionados:
            frag = self.fragmentos[idx]
            resultados.append(
                Fragmento(
                    texto=frag.texto,
                    documento=frag.documento,
                    pagina=frag.pagina,
                    articulo=frag.articulo,
                    puntaje=round(float(combinado[idx]), 4),
                )
            )
        return resultados


def _hash_codigo_pipeline() -> str:
    """Huella del código de extracción, segmentación, léxico y codificación que afecta el índice."""
    raiz_rag = Path(__file__).resolve().parent
    h = hashlib.sha256()
    for nombre in ("extraccion.py", "segmentador.py", "lexico.py", "embeddings.py"):
        ruta = raiz_rag / nombre
        contenido = ruta.read_text(encoding="utf-8").replace("\r\n", "\n")
        h.update(nombre.encode("utf-8"))
        h.update(contenido.encode("utf-8"))
    h.update(inspect.getsource(_texto_indexado).replace("\r\n", "\n").encode("utf-8"))
    return h.hexdigest()


def _hashes_actuales(directorio_documentos: Path) -> dict[str, str]:
    if not Path(directorio_documentos).exists():
        return {}
    return {
        ruta.name: calcular_sha256(ruta)
        for ruta in sorted(Path(directorio_documentos).glob("*.pdf"))
    }


def _indice_vigente(directorio_indice: Path, directorio_documentos: Path, modelo_embeddings: str) -> bool:
    ruta_manifiesto = directorio_indice / ARCHIVO_MANIFIESTO
    if not (
        ruta_manifiesto.exists()
        and (directorio_indice / ARCHIVO_FAISS).exists()
        and (directorio_indice / ARCHIVO_FRAGMENTOS).exists()
    ):
        return False
    try:
        manifiesto = json.loads(ruta_manifiesto.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False

    if manifiesto.get("version") != VERSION_INDICE or manifiesto.get("modelo") != modelo_embeddings:
        return False
    if manifiesto.get("hash_codigo") != _hash_codigo_pipeline():
        return False

    hashes_disco = _hashes_actuales(directorio_documentos)
    # Si hay PDFs presentes en la carpeta, deben coincidir exactamente con el manifiesto
    if hashes_disco:
        return manifiesto.get("archivos") == hashes_disco
    return manifiesto.get("num_fragmentos", 0) > 0


def cargar_indice(
    directorio_indice: Path,
    modelo_embeddings: str = "intfloat/multilingual-e5-small",
    umbral_semantico: float = 0.840,
) -> RecuperadorVectorial:
    """Carga el índice FAISS y los fragmentos ya persistidos desde disco."""
    directorio_indice = Path(directorio_indice)
    indice = faiss.read_index(str(directorio_indice / ARCHIVO_FAISS))
    datos_frags = json.loads((directorio_indice / ARCHIVO_FRAGMENTOS).read_text(encoding="utf-8"))
    fragmentos = [Fragmento(**item) for item in datos_frags]
    codificador = obtener_codificador(modelo_embeddings)
    return RecuperadorVectorial(fragmentos, indice, codificador, umbral_semantico=umbral_semantico)


def construir_indice(
    directorio_documentos: Path,
    directorio_indice: Path,
    modelo_embeddings: str = "intfloat/multilingual-e5-small",
    umbral_semantico: float = 0.840,
    nombres: dict[str, str] | None = None,
) -> tuple[RecuperadorVectorial, list[DocumentoExtraido]]:
    """Extrae PDFs, segmenta normativamente, genera embeddings y guarda el índice en disco."""
    directorio_documentos = Path(directorio_documentos)
    directorio_indice = Path(directorio_indice)
    directorio_indice.mkdir(parents=True, exist_ok=True)

    mapa_nombres = NOMBRES_DOCUMENTOS if nombres is None else nombres
    documentos = extraer_directorio(directorio_documentos, mapa_nombres)
    fragmentos = segmentar_documentos(documentos)
    if not fragmentos:
        raise ValueError(f"No se extrajeron fragmentos de {directorio_documentos}")

    codificador = obtener_codificador(modelo_embeddings)
    vectores = codificador.codificar_pasajes([_texto_indexado(f) for f in fragmentos])
    indice = faiss.IndexFlatIP(vectores.shape[1])
    indice.add(vectores)

    faiss.write_index(indice, str(directorio_indice / ARCHIVO_FAISS))
    (directorio_indice / ARCHIVO_FRAGMENTOS).write_text(
        json.dumps([asdict(f) for f in fragmentos], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    manifiesto = {
        "version": VERSION_INDICE,
        "modelo": modelo_embeddings,
        "dimension": codificador.dimension,
        "num_fragmentos": len(fragmentos),
        "hash_codigo": _hash_codigo_pipeline(),
        "archivos": {d.archivo: d.sha256 for d in documentos},
        "resumen_documentos": [
            {
                "archivo": d.archivo,
                "documento": d.documento,
                "paginas": len(d.paginas),
                "pypdf": sum(1 for p in d.paginas if p.metodo == "pypdf"),
                "ocr": sum(1 for p in d.paginas if p.metodo == "ocr"),
            }
            for d in documentos
        ],
    }
    (directorio_indice / ARCHIVO_MANIFIESTO).write_text(
        json.dumps(manifiesto, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    recuperador = RecuperadorVectorial(fragmentos, indice, codificador, umbral_semantico=umbral_semantico)
    return recuperador, documentos


def crear_recuperador(config: Configuracion | None = None, forzar_reindexar: bool = False) -> RecuperadorVectorial:
    """Punto de integración oficial: carga el índice vigente o lo construye automáticamente."""
    config = config or Configuracion()
    if not forzar_reindexar and _indice_vigente(
        config.directorio_indice, config.directorio_documentos, config.modelo_embeddings
    ):
        log.info("Cargando índice FAISS desde %s", config.directorio_indice)
        return cargar_indice(
            config.directorio_indice,
            modelo_embeddings=config.modelo_embeddings,
            umbral_semantico=config.umbral_rag,
        )

    log.info("Construyendo índice FAISS en %s", config.directorio_indice)
    recuperador, _ = construir_indice(
        config.directorio_documentos,
        config.directorio_indice,
        modelo_embeddings=config.modelo_embeddings,
        umbral_semantico=config.umbral_rag,
    )
    return recuperador
