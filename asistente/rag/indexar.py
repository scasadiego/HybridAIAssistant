"""CLI para construir, inspeccionar y consultar el índice vectorial de los PDFs normativos."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from ..config import NOMBRES_DOCUMENTOS, Configuracion
from .extraccion import extraer_directorio
from .segmentador import segmentar_documentos
from .vectorial import ARCHIVO_FAISS, ARCHIVO_FRAGMENTOS, ARCHIVO_MANIFIESTO, construir_indice, crear_recuperador


def _tamano_indice(directorio: Path) -> float:
    total = 0
    for nombre in (ARCHIVO_FAISS, ARCHIVO_FRAGMENTOS, ARCHIVO_MANIFIESTO):
        ruta = directorio / nombre
        if ruta.exists():
            total += ruta.stat().st_size
    return total / (1024 * 1024)


def main() -> None:
    parser = argparse.ArgumentParser(description="Construye o consulta el índice RAG vectorial de ASI.")
    parser.add_argument("--forzar", action="store_true", help="Reconstruye el índice aunque los PDFs no hayan cambiado.")
    parser.add_argument("--consulta", type=str, default="", help="Consulta de prueba para ejecutar sobre el índice.")
    parser.add_argument("--k", type=int, default=4, help="Cantidad de fragmentos a recuperar.")
    args = parser.parse_args()

    config = Configuracion()
    if args.forzar or not (config.directorio_indice / ARCHIVO_MANIFIESTO).exists():
        recuperador, documentos = construir_indice(
            config.directorio_documentos,
            config.directorio_indice,
            modelo_embeddings=config.modelo_embeddings,
            umbral_semantico=config.umbral_rag,
            nombres=NOMBRES_DOCUMENTOS,
        )
    else:
        recuperador = crear_recuperador(config, forzar_reindexar=False)
        documentos = extraer_directorio(config.directorio_documentos, NOMBRES_DOCUMENTOS)

    conteo_frags = Counter(f.documento for f in recuperador.fragmentos)
    conteo_citas = Counter(f.documento for f in recuperador.fragmentos if f.articulo)
    print(f"Recuperador: {recuperador.descripcion}")
    print(f"Índice en:   {config.directorio_indice} ({_tamano_indice(config.directorio_indice):.2f} MB)")
    print("\nResumen por documento:")
    for doc in documentos:
        pypdf_n = sum(1 for p in doc.paginas if p.metodo == "pypdf")
        ocr_n = sum(1 for p in doc.paginas if p.metodo == "ocr")
        n_frags = conteo_frags[doc.documento]
        n_art = conteo_citas[doc.documento]
        ejemplo = next((f.cita() for f in recuperador.fragmentos if f.documento == doc.documento), "—")
        print(
            f"  - {doc.archivo} -> {doc.documento}\n"
            f"    Páginas: {len(doc.paginas)} (pypdf={pypdf_n}, ocr={ocr_n}) | "
            f"Fragmentos: {n_frags} (con artículo/sección={n_art}) | Ej.: {ejemplo}"
        )

    if args.consulta:
        print(f"\nResultados para: «{args.consulta}» (k={args.k})")
        resultados = recuperador.buscar(args.consulta, k=args.k)
        if not resultados:
            print("  (sin fragmentos por encima del umbral de relevancia)")
        for i, frag in enumerate(resultados, start=1):
            extracto = " ".join(frag.texto.split())[:180]
            print(f"  [{i}] ({frag.puntaje:.4f}) {frag.cita()}\n      {extracto}...")


if __name__ == "__main__":
    main()
