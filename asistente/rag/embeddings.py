"""Codificador de embeddings multilingües en español usando SentenceTransformers."""

from __future__ import annotations

from functools import lru_cache

import numpy as np


class CodificadorEmbeddings:
    """Envuelve un modelo SentenceTransformer con prefijos asimétricos para E5 y caché."""

    def __init__(self, modelo: str = "intfloat/multilingual-e5-small"):
        from sentence_transformers import SentenceTransformer

        self.modelo = modelo
        self._es_e5 = "e5" in modelo.lower()
        try:
            self._st = SentenceTransformer(modelo, local_files_only=True)
        except Exception:
            self._st = SentenceTransformer(modelo)

    @property
    def modelo_corto(self) -> str:
        return self.modelo.rsplit("/", 1)[-1]

    @property
    def dimension(self) -> int:
        fn = getattr(self._st, "get_embedding_dimension", None) or self._st.get_sentence_embedding_dimension
        return int(fn())

    def codificar_pasajes(self, textos: list[str], batch_size: int = 32) -> np.ndarray:
        """Genera matriz float32 L2-normalizada para pasajes del índice."""
        if not textos:
            return np.zeros((0, self.dimension), dtype=np.float32)
        entradas = [f"passage: {t}" for t in textos] if self._es_e5 else list(textos)
        vectores = self._st.encode(
            entradas,
            batch_size=batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.ascontiguousarray(vectores, dtype=np.float32)

    def codificar_consulta(self, texto: str) -> np.ndarray:
        """Genera vector float32 L2-normalizado de forma (1, dim) para una consulta."""
        entrada = f"query: {texto}" if self._es_e5 else texto
        vector = self._st.encode(
            [entrada],
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.ascontiguousarray(vector, dtype=np.float32)


@lru_cache(maxsize=4)
def obtener_codificador(modelo: str = "intfloat/multilingual-e5-small") -> CodificadorEmbeddings:
    """Retorna una instancia en caché del codificador para evitar recargar pesos."""
    return CodificadorEmbeddings(modelo)
