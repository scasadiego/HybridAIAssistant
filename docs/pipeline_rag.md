# Pipeline RAG: Extracción, Segmentación Normativa y Recuperación Vectorial

**Responsable:** Juan José Arias Maestre  
**Proyecto:** Agente inteligente híbrido (RAG y sistema experto) para reglamentos y trámites académicos de ASI  
**Alcance (sección 6 de la propuesta):** Pipeline RAG, limpieza y segmentación de documentos, base vectorial y pruebas de recuperación. Enfoque de sustentación: estrategia de división por artículos, selección de embeddings en español, precisión de citas y control de errores en las respuestas.

---

## 1. Arquitectura del módulo RAG (`asistente/rag/`)

El módulo implementa la interfaz [`Recuperador`](../asistente/rag/interfaz.py) consumida por el agente orquestador, manteniendo compatibilidad con el recuperador léxico BM25 de respaldo ([`lexico.py`](../asistente/rag/lexico.py)) cuando falta `faiss` o el recuperador vectorial no está disponible.

```mermaid
flowchart LR
    PDFs[("Documentos RAG/\n(6 PDFs oficiales)")] --> EXT["extraccion.py\npypdf + tabla VRA\n+ RapidOCR y limpieza"]
    EXT --> SEG["segmentador.py\nCapítulos, artículos, parágrafos,\ntrámite VRA y secciones PEP"]
    SEG --> FRAGS["307 Fragmentos\n(documento, página, artículo/trámite)"]
    FRAGS --> EMB["embeddings.py\nmultilingual-e5-small\n(384 dims, L2 norm)"]
    EMB --> IDX["vectorial.py\nFAISS IndexFlatIP\n+ índice BM25"]
    IDX --> DISC[("asistente/rag/indice/\nindex.faiss · fragmentos.json\nmanifiesto.json (SHA-256 PDFs + código)")]
    Q["Consulta + expansión siglas"] --> BUS["RecuperadorVectorial.buscar()"]
    DISC --> BUS
    BUS -->|"puntaje_control < 0.840\n(sin bypass por cita)"| VACIO["[] · rechazo fuera de dominio"]
    BUS -->|"0.85·FAISS_norm + 0.15·BM25_norm\n+ bono post-filtro + dedup"| TOP["Top-k Fragmentos con cita exacta"]
```

| Archivo | Responsabilidad |
|---|---|
| `interfaz.py` | Contrato `Fragmento` (texto, documento, página, artículo, puntaje, `cita()`) y protocolo `Recuperador`. |
| `extraccion.py` | Extracción por página (`pypdf`), extracción tabular por filas en la guía VRA (`_extraer_tabla_tramites_pagina`), normalización `NFKC`, reparación de guiones, eliminación de bordes repetidos (desde 2 páginas), respaldo OCR local (`pypdfium2` + `rapidocr-onnxruntime`) y limpieza pos-OCR (`limpiar_texto_ocr`). |
| `segmentador.py` | Concatenación continua con mapa de páginas y segmentación adaptativa: propagación de encabezados de capítulo/subcapítulo, separación de `Nota de vigencia`, subdivisión por parágrafos, secciones PEP y etiquetado `Trámite: ...` en solicitudes VRA. |
| `embeddings.py` | Codificador `CodificadorEmbeddings` sobre `intfloat/multilingual-e5-small` con carga local prioritaria (`local_files_only=True` antes de descargar), prefijos asimétricos `query: ` / `passage: ` y caché `@lru_cache`. |
| `vectorial.py` | `RecuperadorVectorial` híbrido (`0.85·FAISS_norm + 0.15·BM25_norm + bono`), control fuera de dominio sin bypass por cita, diversificación Top-k por `(documento, artículo)` y persistencia verificada por SHA-256 de PDFs y de código del pipeline. |
| `indexar.py` | CLI (`python -m asistente.rag.indexar`) para construir, verificar y consultar el índice desde terminal sin re-ejecutar OCR al imprimir el resumen cuando el manifiesto está vigente. |
| `lexico.py` | Recuperador léxico BM25 con expansión contextual de siglas UNAL/ASI (`expandir_siglas_consulta`), reutilizado tanto como respaldo autónomo como en la puntuación híbrida. |

---

## 2. Extracción, limpieza y manejo de PDFs escaneados

Los seis documentos oficiales presentan heterogeneidad técnica que se resolvió en [`extraccion.py`](../asistente/rag/extraccion.py):

1. **Normalización de ligaduras y cortes de línea:** Los acuerdos descargados de Régimen Legal (`Acuerdo 008`, `Acuerdo 026`, `Acuerdo 004`) contienen ligaduras tipográficas (`ﬁ`, `ﬂ`), espacios duros (`\xa0`) y palabras partidas por guion al salto de línea. `limpiar_texto_pagina()` aplica `unicodedata.normalize("NFKC")` y recompone cortes con `([A-Za-zÁÉÍÓÚÜÑáéíóúüñ])-\s*\n\s*([a-záéíóúüñ])`.
2. **Eliminación de bordes repetidos:** `eliminar_bordes_repetidos()` detecta líneas no estructurales repetidas en las primeras o últimas 3 líneas (en al menos 1/3 de las páginas si hay 4 o más, o en todas las páginas para documentos de 2–3 páginas) junto con numeraciones sueltas (`[Página 1 de 2]`), sin tocar encabezados normativos (`ARTÍCULO`, `CAPÍTULO`, `PARÁGRAFO`).
3. **Extracción tabular en la guía de trámites VRA (`tramitespregrado_24mar26.pdf`):** El PDF está organizado como una tabla de 5 columnas (*Tipo de solicitud*, *Asunto*, *Trámite*, *Documentación*, *Normativa*). `_extraer_tabla_tramites_pagina()` utiliza `visitor_text` de `pypdf` para reconstruir las 27 filas reales respetando la jerarquía de celdas y anteponiendo `TRÁMITE: <tipo de solicitud>` a cada registro.
4. **Respaldo OCR local y limpieza pos-OCR (`mz.fad.1.004-269cronogramasesionescfa2026-2.pdf` y páginas imagen del PEP):** Cuando una página tiene menos de 40 caracteres alfanuméricos extraíbles con `pypdf`, se renderiza a 200 DPI con `pypdfium2` y se procesa con `rapidocr-onnxruntime`. `_agrupar_cajas_ocr()` une cajas dentro de la misma celda con espacio (`brecha < 35 px`) y columnas distintas con `" | "`; posteriormente `limpiar_texto_ocr()` separa palabras y fechas pegadas (*"SecretariadeFacultad"* → *"Secretaria de Facultad"*, *"09dejuliode2026"* → *"09 de julio de 2026"*), limpia artefactos de bordes de tabla (*"Miércoles,z"* → *"Miércoles,"*) y corrige confusiones comunes de OCR (*"acord6"* → *"acordó"*, *"D0CENTES"* → *"DOCENTES"*).

| Archivo | Nombre oficial asignado | Páginas (`pypdf` / `ocr`) | Fragmentos generados |
|---|---|---|---|
| `Reglamento.pdf` | Acuerdo 008 de 2008 (CSU) – Estatuto Estudiantil | 15 (`15` / `0`) | 91 |
| `Trabajo de grado.pdf` | Acuerdo 026 de 2012 (CA) – Trabajo de Grado | 4 (`4` / `0`) | 25 |
| `calendario.pdf` | Acuerdo 004 de 2026 (Consejo de Sede Manizales) – Calendario 2026 | 6 (`6` / `0`) | 15 |
| `pep_administracionsistemasinformaticos.pdf` | PEP – Administración de Sistemas Informáticos | 51 (`49` / `2`) | 125 |
| `tramitespregrado_24mar26.pdf` | Solicitudes estudiantiles de pregrado (VRA, 24/03/2026) | 4 (`4` / `0`) | 46 |
| `mz.fad.1.004-269cronogramasesionescfa2026-2.pdf` | Cronograma de sesiones del CFA 2026-2 | 2 (`0` / `2`) | 5 |
| **Total** | **6 documentos oficiales** | **82 (`78` / `4`)** | **307** |

---

## 3. Estrategia de segmentación por artículos, capítulos y trámites

En [`segmentador.py`](../asistente/rag/segmentador.py) se implementó una segmentación estructural en dos fases:

1. **Continuidad inter-página:** Las páginas limpias de cada PDF se concatenan conservando un mapa de rangos `(inicio_char, fin_char, num_pagina)`, evitando partir artículos que cruzan de una página a otra y preservando su página inicial real.
2. **Detección automática de estructura:**
   - **Documentos articulados** (`Acuerdo 008`, `Acuerdo 026`, `Acuerdo 004`): se mantiene el capítulo y subcapítulo vigente (`capitulo_actual`, `seccion_actual`) a lo largo de **todos** los artículos de cada sección (por ejemplo `[CAPÍTULO I · DE LA INSCRIPCIÓN]` en los Arts. 8–11 o `[CAPÍTULO I · DE LAS HOMOLOGACIONES, CONVALIDACIONES Y EQUIVALENCIAS]` en los Arts. 35–38), en lugar de adjuntarlo solo al primer artículo. Además, cuando un artículo supera `max_chars = 1100` debido a bloques extensos de `Nota de vigencia`, la parte normativa se conserva íntegra (`Art. N`) y las notas se indexan aparte (`Art. N, Nota de vigencia`); los artículos extensos con `PARÁGRAFO` se subdividen por parágrafo anteponiendo `[Art. N: ...]`.
   - **Guía de trámites VRA** (`tramitespregrado_24mar26.pdf`): `_encontrar_secciones()` detecta cada encabezado `TRÁMITE: ...` y etiqueta los **46 fragmentos** con `Trámite: <tipo de solicitud>`, de modo que la cita al usuario identifica el trámite exacto (por ejemplo `Solicitudes estudiantiles de pregrado (VRA, 24/03/2026), Trámite: Cancelación de período académico, pág. 1`) en lugar de mostrar solo `"pág. 1"`.
   - **PEP y Cronograma CFA:** El PEP se divide por sus códigos jerárquicos (`Secc. A`, `Secc. B.2`, `Secc. C.2.4`, excluyendo líneas de tabla de contenido); el cronograma del CFA conserva la etiqueta `Sesiones CFA 2026-2` con ventana máxima de `1100` caracteres y solapamiento de `150`.

---

## 4. Selección de embeddings en español y base vectorial

- **Modelo elegido:** `intfloat/multilingual-e5-small` (384 dimensiones), ejecutado en local vía `sentence-transformers` (la primera ejecución requiere internet para descargarlo de Hugging Face; en ejecuciones posteriores carga directamente desde caché con `local_files_only=True`).
  - Utiliza prefijos asimétricos (`query: ` y `passage: `) apropiados para alinear consultas breves con normativa extensa.
- **Expansión contextual de siglas (`expandir_siglas_consulta`):** En los 6 PDFs oficiales la sigla `"PAPA"` nunca aparece literal (siempre figura como *"Promedio Aritmético Ponderado Acumulado"*), lo que hacía fallar consultas aisladas como *"¿qué es el PAPA?"*. Ahora se expanden siglas institucionales (`PAPA`, `PAE`, `CFA`, `PEP`, `SIA`, `PEAMA`, `UAB`, `VRA`, `CSU`, `ASI`, `DRE`, `TG`) respetando contexto para no expandir homónimos ajenos (*"papa rellena"*, *"papá"*).
- **Índice vectorial y puntuación híbrida:** Los pasajes se indexan concatenando `"{documento} | {articulo} | {texto}"` en `faiss.IndexFlatIP` sobre vectores L2-normalizados. Como la similitud coseno de `multilingual-e5-small` varía en una banda estrecha (`~0.76–0.92`) mientras `BM25_norm` varía en `[0, 1]`, se aplica normalización min-max a la similitud densa dentro del conjunto de fragmentos antes de combinarla:
  $$\text{puntaje} = 0.85 \cdot \text{sim}_{\text{norm}} + 0.15 \cdot \text{BM25}_{\text{norm}} + \text{bono}_{\text{cita}}$$
  y en el Top-k se prioriza diversidad por `(documento, artículo)` antes de incluir sub-fragmentos solapados de un mismo trámite o artículo.
- **Persistencia e invalidación automática:** `manifiesto.json` registra las huellas SHA-256 de los PDFs, el `hash_codigo` del pipeline (`extraccion.py`, `segmentador.py`, `lexico.py`, `embeddings.py` y `_texto_indexado`) y `resumen_documentos`. Si cambia un PDF o el segmentador/extractor, el índice se reconstruye automáticamente; si está vigente, `indexar.py` lee el resumen sin re-ejecutar OCR.

---

## 5. Precisión de citas, calibración y control fuera de dominio

1. **Calibración sobre conjunto independiente (`evaluacion/calibrar_umbral.py`):** Para evitar calibrar sobre los mismos casos de prueba, se construyó un conjunto independiente de **60 consultas nuevas** (`evaluacion/calibracion_umbral.json`: 30 del dominio y 30 ajenas, disjuntas de `casos_rag.json` y `casos.json`). Con el umbral anterior (`0.815`), 7 de las 30 consultas ajenas pasaban como falsos positivos (ej. `"recomiéndame una película"`, `"¿cuál es el mejor celular calidad precio en 2026?"`). El análisis mostró una separación completa en `[0.836, 0.844]` (mínimo en dominio `0.8441`, máximo fuera de dominio `0.8351`), fijando el punto medio **`umbral_rag = 0.840`**.
2. **Bloqueo de bypass por citas falsas:** Se eliminó el salto del umbral por mencionar artículos o acuerdos. Además, `puntaje_control_dominio()` penaliza consultas sin coincidencia léxica en el corpus (`-0.025`) y, cuando la consulta menciona un artículo o acuerdo junto con términos temáticos ajenos (p. ej. `"acuerdo 8 receta de arepas"` o `"artículo 10 receta de arepas"`), evalúa también la consulta sin la cita y toma el mínimo de ambos puntajes, rechazando el truco (`[]`).
3. **Trazabilidad y degradación:** Cada `Fragmento` conserva `documento`, `pagina` y `articulo` (o `Trámite: ...`). Si el RAG retorna `[]` y no hay reglas aplicables, el redactor responde que no halló evidencia suficiente y remite a la Secretaría de Facultad.

---

## 6. Métricas de evaluación (`evaluacion/evaluar_rag.py`)

Evaluación sobre **28 consultas** (`evaluacion/casos_rag.json`): 18 consultas normativas distribuidas en los 6 PDFs oficiales y 10 consultas fuera de dominio (ampliadas respecto a las 4 iniciales e independientes del conjunto de calibración).

| Recuperador | Fragmentos | Hit@1 | Recall@4 | MRR | Cita exacta@4 | Rechazo fuera de dominio (n=10) | Latencia media |
|---|---|---|---|---|---|---|---|
| BM25 léxico por página (base) | 266 | 72.2 % | 77.8 % | 0.736 | 38.9 % | 2/10 (20.0 %) | 0.3 ms |
| **FAISS híbrido · `multilingual-e5-small`** | **307** | **72.2 %** | **100.0 %** | **0.829** | **100.0 %** | **10/10 (100.0 %)** | **18.3 ms** |

Observaciones clave:
- **Resolución de `R04` y `R05`:** En versiones previas estos dos casos no entraban al Top-4; la causa real no era falta de lematización, sino: (a) pérdida del encabezado de capítulo en artículos cortos posteriores al primero (`Art. 10` sin `DE LA INSCRIPCIÓN`, `Art. 38` sin `DE LAS HOMOLOGACIONES...`), (b) brecha de vocabulario en `R04` entre *"carga académica mínima"* y la redacción del Estatuto (*"inscribir… diez (10) créditos como mínimo"*), (c) sub-fragmentos repetidos de la guía de trámites VRA desplazando al Estatuto y (d) dominancia relativa de BM25 sin normalización min-max de similitud coseno. Al propagar los capítulos, normalizar el rango coseno (`0.85`/`0.15`) y diversificar el Top-k, **ambos (`R04` → `Art. 10` y `R05` → `Art. 38`) y los 18 casos normativos entran en Top-4 (`Recall@4 = 100.0 %`, `Cita exacta@4 = 100.0 %`)**.
- En consultas formuladas en lenguaje de estudiante (`R03`, `R04`, `R07`, `R08`), la guía de trámites VRA suele aparecer en el puesto `#1` (porque resume trámite y norma en términos directos) y el artículo respectivo del Acuerdo en los puestos `#2`–`#3`.
- **Alcance del filtro fuera de dominio:** El `10/10` en `casos_rag.json` (y `30/30` en `calibracion_umbral.json`) valida el filtro sobre las muestras evaluadas, pero no debe interpretarse como una garantía universal del 100 % frente a cualquier consulta abierta arbitraria con vocabulario cercano al ámbito universitario.
