# Pipeline RAG: Extracción, Segmentación Normativa y Recuperación Vectorial

**Responsable:** Juan José Arias Maestre  
**Proyecto:** Agente inteligente híbrido (RAG y sistema experto) para reglamentos y trámites académicos de ASI  
**Alcance (sección 6 de la propuesta):** Pipeline RAG, limpieza y segmentación de documentos, base vectorial y pruebas de recuperación. Enfoque de sustentación: estrategia de división por artículos, selección de embeddings en español, precisión de citas y control de errores en las respuestas.

---

## 1. Arquitectura del módulo RAG (`asistente/rag/`)

El módulo implementa la interfaz [`Recuperador`](../asistente/rag/interfaz.py) consumida por el agente orquestador, manteniendo compatibilidad con el recuperador léxico BM25 de respaldo ([`lexico.py`](../asistente/rag/lexico.py)) si el módulo vectorial no estuviera disponible.

```mermaid
flowchart LR
    PDFs[("Documentos RAG/\n(6 PDFs oficiales)")] --> EXT["extraccion.py\npypdf + limpieza NFKC\n+ respaldo RapidOCR"]
    EXT --> SEG["segmentador.py\nArtículos, parágrafos\ny secciones PEP"]
    SEG --> FRAGS["297 Fragmentos\n(documento, página, artículo)"]
    FRAGS --> EMB["embeddings.py\nmultilingual-e5-small\n(384 dims, L2 norm)"]
    EMB --> IDX["vectorial.py\nFAISS IndexFlatIP\n+ índice BM25"]
    IDX --> DISC[("asistente/rag/indice/\nindex.faiss · fragmentos.json\nmanifiesto.json (SHA-256)")]
    Q["Consulta del estudiante"] --> BUS["RecuperadorVectorial.buscar()"]
    DISC --> BUS
    BUS -->|"sim_max < 0.815\n(sin cita explícita)"| VACIO["[] · rechazo fuera de dominio"]
    BUS -->|"0.78·FAISS + 0.22·BM25\n+ bono de cita"| TOP["Top-k Fragmentos con cita exacta"]
```

| Archivo | Responsabilidad |
|---|---|
| `interfaz.py` | Contrato `Fragmento` (texto, documento, página, artículo, puntaje, `cita()`) y protocolo `Recuperador`. |
| `extraccion.py` | Extracción por página (`pypdf`), normalización Unicode `NFKC`, reparación de guiones de fin de línea, eliminación de encabezados/pies repetidos y respaldo OCR local (`pypdfium2` + `rapidocr-onnxruntime`) ordenado por filas. |
| `segmentador.py` | Concatenación continua con mapa de páginas y segmentación adaptativa por artículos/parágrafos o secciones PEP. |
| `embeddings.py` | Codificador `CodificadorEmbeddings` sobre `intfloat/multilingual-e5-small` con prefijos asimétricos `query: ` / `passage: ` y caché `@lru_cache`. |
| `vectorial.py` | `RecuperadorVectorial` híbrido (FAISS `IndexFlatIP` + BM25 + bono por coincidencia exacta de artículo/acuerdo), control de umbral fuera de dominio y persistencia verificada por SHA-256. |
| `indexar.py` | CLI (`python -m asistente.rag.indexar`) para construir, verificar y consultar el índice desde terminal. |
| `lexico.py` | Recuperador léxico BM25 reutilizado tanto como respaldo autónomo como componente léxico dentro de la puntuación híbrida. |

---

## 2. Extracción, limpieza y manejo de PDFs escaneados

Los seis documentos oficiales presentan heterogeneidad técnica que se resolvió en [`extraccion.py`](../asistente/rag/extraccion.py):

1. **Normalización de ligaduras y cortes de línea:** Los acuerdos descargados de Régimen Legal (`Acuerdo 008`, `Acuerdo 026`, `Acuerdo 004`) contienen ligaduras tipográficas (`ﬁ`, `ﬂ`), espacios duros (`\xa0`) y palabras partidas por guion al salto de línea. `limpiar_texto_pagina()` aplica `unicodedata.normalize("NFKC")` y recompone cortes con `([A-Za-zÁÉÍÓÚÜÑáéíóúüñ])-\s*\n\s*([a-záéíóúüñ])`.
2. **Eliminación de bordes repetidos:** En PDFs multipágina como el PEP (51 páginas), `eliminar_bordes_repetidos()` detecta líneas repetidas en las primeras o últimas 3 líneas de al menos un tercio de las páginas (como encabezados institucionales repetidos y numeración de página) sin tocar encabezados estructurales (`ARTÍCULO`, `CAPÍTULO`, `PARÁGRAFO`).
3. **Respaldo OCR local para documentos escaneados:** Cuando una página tiene menos de 40 caracteres alfanuméricos extraíbles con `pypdf`, se renderiza a 200 DPI con `pypdfium2` y se procesa localmente con `rapidocr-onnxruntime` (sin requerir binarios externos como Tesseract). Las cajas detectadas se agrupan por coordenada vertical (`tolerancia_y = 16 px`) y se ordenan de izquierda a derecha para conservar las filas de las tablas.

| Archivo | Nombre oficial asignado | Páginas (`pypdf` / `ocr`) | Fragmentos generados |
|---|---|---|---|
| `Reglamento.pdf` | Acuerdo 008 de 2008 (CSU) – Estatuto Estudiantil | 15 (`15` / `0`) | 92 |
| `Trabajo de grado.pdf` | Acuerdo 026 de 2012 (CA) – Trabajo de Grado | 4 (`4` / `0`) | 25 |
| `calendario.pdf` | Acuerdo 004 de 2026 (Consejo de Sede Manizales) – Calendario 2026 | 6 (`6` / `0`) | 15 |
| `pep_administracionsistemasinformaticos.pdf` | PEP – Administración de Sistemas Informáticos | 51 (`49` / `2`) | 125 |
| `tramitespregrado_24mar26.pdf` | Solicitudes estudiantiles de pregrado (VRA, 24/03/2026) | 4 (`4` / `0`) | 35 |
| `mz.fad.1.004-269cronogramasesionescfa2026-2.pdf` | Cronograma de sesiones del CFA 2026-2 | 2 (`0` / `2`) | 5 |
| **Total** | **6 documentos oficiales** | **82 (`78` / `4`)** | **297** |

---

## 3. Estrategia de segmentación por artículos y secciones

El recuperador de respaldo inicial troceaba página por página, partiendo por la mitad artículos que cruzaban de una página a otra. En [`segmentador.py`](../asistente/rag/segmentador.py) se implementó una estrategia estructural en dos fases:

1. **Continuidad inter-página:** Las páginas limpias de cada PDF se concatenan conservando un mapa de rangos `(inicio_char, fin_char, num_pagina)`. Así, un artículo que inicia al final de una página y termina en la siguiente se mantiene íntegro y conserva como metadato su página inicial real.
2. **Detección automática de estructura:**
   - **Documentos articulados** (`Acuerdo 008`, `Acuerdo 026`, `Acuerdo 004` — verificando aparición temprana y numeración secuencial desde el Art. 1): se separa el encabezado `CAPÍTULO`/`TÍTULO` del final del artículo previo para adherirlo al artículo siguiente. Si un artículo completo mide `<= 1100` caracteres se conserva en un solo fragmento (`Art. N`); si excede ese límite, se subdivide primero por `PARÁGRAFO` (`Art. N, Par. M`) anteponiendo un encabezado contextual breve `[Art. N: ...]` para que cada parágrafo conserve su contexto normativo al ser recuperado de forma aislada.
   - **Documentos por secciones y tablas** (`PEP ASI`, `Solicitudes estudiantiles VRA`, `Cronograma CFA`): el PEP se divide por sus códigos jerárquicos (`Secc. A`, `Secc. B.2`, `Secc. C.2.4`, excluyendo líneas de tabla de contenido con número de página final); los documentos sin numeración de secciones (`Solicitudes estudiantiles`, `Cronograma CFA`) se dividen respetando saltos de párrafo/fila con ventana máxima de `1100` caracteres y solapamiento de `150` caracteres.

---

## 4. Selección de embeddings en español y base vectorial

- **Modelo elegido:** `intfloat/multilingual-e5-small` (384 dimensiones), ejecutado 100 % en local vía `sentence-transformers`.
  - Soporta español jurídico-académico de forma nativa con tamaño compacto y baja latencia (`13.6 ms` promedio por consulta en CPU).
  - Utiliza prefijos asimétricos (`query: ` para preguntas y `passage: ` para fragmentos), alineando consultas cortas de estudiantes con artículos normativos extensos.
- **Índice vectorial y enriquecimiento de contexto:** Los pasajes se indexan concatenando temporalmente `"{documento} | {articulo} | {texto}"` en un índice `faiss.IndexFlatIP` sobre vectores L2-normalizados (equivalente a similitud coseno exacta). El texto almacenado en `fragmentos.json` permanece limpio para mostrarse al usuario y al LLM.
- **Puntuación híbrida y refuerzo de citas:** Para combinar comprensión semántica con exactitud en números de artículos, siglas (`PAPA`, `CFA`, `PEP`) y acuerdos, la puntuación final es:
  $$\text{puntaje} = 0.78 \cdot \text{sim}_{\text{FAISS}} + 0.22 \cdot \text{BM25}_{\text{norm}} + \text{bono}_{\text{cita}}$$
  donde $\text{bono}_{\text{cita}}$ suma `+0.05` si el número de artículo consultado coincide exactamente con `fragmento.articulo` y `+0.03` si el número de acuerdo coincide con `fragmento.documento`.
- **Persistencia e indexación incremental:** El índice ya construido reside en `asistente/rag/indice/` (`index.faiss`, `fragmentos.json`, `manifiesto.json`, `0.71 MB` en total). Al iniciar, `crear_recuperador()` compara las huellas SHA-256 de los PDFs en `Documentos RAG/` contra `manifiesto.json`: si coinciden, carga el índice desde disco; si se añade o modifica un PDF, reconstruye y persiste el índice automáticamente sin tocar código.

---

## 5. Precisión de citas y control de errores

El pipeline controla alucinaciones y errores de recuperación en tres capas:

1. **Filtro de consultas fuera de dominio:** Antes de mezclar con BM25, `RecuperadorVectorial.buscar()` verifica la similitud coseno máxima (`sim_densa`). Mediante calibración empírica sobre los 22 casos del proyecto (`min = 0.8358` en consultas crudas y `0.8419` en consultas enriquecidas) frente a consultas ajenas como cocina, deportes o geografía (`max = 0.8028`), se fijó `umbral_rag = 0.815`. Si ninguna similitud supera este umbral (y no hay mención explícita a un artículo/acuerdo), retorna `[]` para evitar inyectar normativa irrelevante al prompt del LLM.
2. **Trazabilidad exacta de cita:** Cada `Fragmento` conserva `documento`, `pagina` y `articulo` verificables en la pestaña **Fuentes** de Streamlit y en las referencias `[n]` del LLM.
3. **Acoplamiento con el redactor restringido:** Cuando el RAG retorna `[]` y no hay reglas activadas, el redactor responde explícitamente que no encontró evidencia suficiente en los documentos indexados y sugiere consultar a la Secretaría de Facultad.

---

## 6. Métricas de evaluación (`evaluacion/evaluar_rag.py`)

Evaluación sobre 22 consultas (`evaluacion/casos_rag.json`): 18 consultas normativas distribuidas en los 6 PDFs oficiales y 4 consultas fuera de dominio.

| Recuperador | Fragmentos | Hit@1 | Recall@4 | MRR | Cita exacta@4 | Rechazo fuera de dominio | Latencia media |
|---|---|---|---|---|---|---|---|
| BM25 léxico por página (base) | 266 | 66.7 % | 77.8 % | 0.708 | 50.0 % | 50.0 % | 0.2 ms |
| **FAISS híbrido · `multilingual-e5-small`** | **297** | **77.8 %** | **88.9 %** | **0.819** | **81.2 %** | **100.0 %** | **13.6 ms** |

Observaciones clave de la comparativa:
- La combinación de segmentación por artículos/secciones + embeddings multilingües elevó la **Cita exacta@4** de `50.0 %` a `81.2 %` (+31.2 puntos porcentuales) y el **MRR** de `0.708` a `0.819`.
- El umbral calibrado (`0.815`) alcanzó **100.0 %** de rechazo en consultas fuera de dominio frente al `50.0 %` de BM25 (que devolvía coincidencias accidentales por palabras comunes como *"como"* o *"cuál"*).
- Los dos casos no cubiertos en Top-4 de FAISS (`R04` y `R05`) muestran oportunidades concretas de mejora futura: lematización en el componente léxico (para unir *"homologar"* con *"homologaciones"* en el Art. 38) y mayor granularidad en filas de la guía de trámites VRA.
