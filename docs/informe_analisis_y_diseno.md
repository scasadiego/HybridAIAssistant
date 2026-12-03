# Documento de Análisis y Diseño — Asistente ASI (Opción 9)

**Asignatura:** Sistemas Inteligentes Computacionales — Proyecto Final 2026  
**Institución:** Universidad Nacional de Colombia, Sede Manizales — Facultad de Administración  
**Programa:** Administración de Sistemas Informáticos (ASI)  
**Integrantes:** Juan José Arias Maestre y Simón Alberto Casadiego Chacón  

---

## 1. Planteamiento del problema y objetivos

Los estudiantes de Administración de Sistemas Informáticos (ASI) enfrentan dudas recurrentes sobre permanencia académica, requisitos de Trabajo de Grado y Práctica Profesional, fechas del calendario académico, cancelaciones, carga mínima y radicación de solicitudes ante el Comité Asesor o el Consejo de Facultad (CFA). La dificultad radica en que la normativa se encuentra dispersa en múltiples acuerdos extensos, guías administrativas y cronogramas semestrales. Al consultar modelos de lenguaje genéricos, estos tienden a inventar fechas, mezclar reglamentos o calcular erróneamente porcentajes de créditos.

**Objetivo general:** Desarrollar un agente conversacional híbrido 100 % reproducible en entorno local que integre recuperación de información (RAG), un sistema experto basado en reglas `SI–ENTONCES` y un modelo de lenguaje local (Ollama) para responder dudas normativas y validar requisitos estudiantiles con respaldo documental exacto.

**Objetivos específicos cumplidos:**
1. Implementar un módulo RAG capaz de extraer, limpiar y segmentar los documentos oficiales respetando artículos, parágrafos y secciones, recuperando fragmentos con su cita exacta.
2. Construir un sistema experto con reglas declarativas `SI–ENTONCES` y encadenamiento hacia adelante capaz de explicar la traza de inferencia.
3. Integrar ambos componentes mediante un agente orquestador conectado a un modelo de lenguaje local en Ollama (`qwen2.5:7b`) con control estricto de evidencia y fechas.
4. Evaluar cuantitativamente el sistema sobre casos normativos, trámites y verificación estudiantil, entregando código modular, índice documental persistido y guía de instalación local.

---

## 2. Repositorio normativo base

El sistema parte de seis documentos oficiales alojados en `Documentos RAG/`, preparados para indexar nuevos PDFs automáticamente mediante verificación SHA-256 sin modificar la arquitectura:

| Archivo | Documento oficial | Aporte principal |
|---|---|---|
| `Reglamento.pdf` | Acuerdo 008 de 2008 (CSU) – Estatuto Estudiantil | Permanencia (PAPA), reingresos, carga mínima, cancelaciones, reservas de cupo y homologaciones. |
| `Trabajo de grado.pdf` | Acuerdo 026 de 2012 (CA) – Trabajo de Grado | Lineamientos, modalidades e inscripción de Trabajo de Grado en pregrado. |
| `pep_administracionsistemasinformaticos.pdf` | PEP – Administración de Sistemas Informáticos | Estructura del plan de estudios (167 créditos) y prerrequisitos de Trabajo de Grado y Práctica. |
| `calendario.pdf` | Acuerdo 004 de 2026 (Consejo de Sede Manizales) – Calendario 2026 | Fechas oficiales de adiciones, cancelaciones, traslados, reingresos y cierre de semestre 2026-2. |
| `tramitespregrado_24mar26.pdf` | Solicitudes estudiantiles de pregrado (VRA, 24/03/2026) | Procedimientos, requisitos documentales y normativas aplicables ante Secretaría y Consejo. |
| `mz.fad.1.004-269cronogramasesionescfa2026-2.pdf` | Cronograma de sesiones del CFA 2026-2 | Fechas límite de recepción de documentos y sesiones del Consejo de Facultad (PDF escaneado procesado con OCR). |

---

## 3. Arquitectura general del sistema híbrido

```mermaid
flowchart TD
    U[Estudiante] --> UI[Interfaz Web Streamlit<br/>app.py]
    UI --> ORQ[Agente Orquestador<br/>asistente/orquestador/]
    ORQ --> EXT[Extractor de datos<br/>y clasificador de temas]
    EXT -->|faltan datos personales| ACL[Solicitud de aclaración<br/>máx. 2 rondas]
    EXT -->|hechos del estudiante| SE[Sistema Experto<br/>47 reglas · Forward Chaining]
    BC[(Base de conocimiento JSON<br/>calendario_2026_2 · normativa)] --> SE
    ORQ -->|consulta + términos del tema| RAG[Módulo RAG FAISS Híbrido<br/>multilingual-e5-small + BM25 + OCR]
    IDX[(Índice persistido<br/>asistente/rag/indice/)] --> RAG
    SE -->|conclusiones + traza| RED[Redactor restringido<br/>y control de fechas]
    RAG -->|fragmentos con cita| RED
    RED -->|prompt EVIDENCE-ONLY| LLM[Ollama Local<br/>qwen2.5:7b]
    LLM -->|respaldo por plantilla si falla| UI
```

El agente opera bajo cuatro rutas explícitas visibles en la interfaz:
- **`hibrido`:** Combina conclusiones exactas del sistema experto con fragmentos recuperados del RAG.
- **`rag`:** Consultas normativas o de fechas generales sin verificación personal (ej. evaluaciones supletorias, traslados).
- **`reglas`:** Evaluación pura mediante reglas cuando no hay recuperador documental activo.
- **`aclaracion`:** Diálogo multiturno cuando faltan datos del estudiante necesarios para evaluar una regla.

---

## 4. Diseño de los módulos principales

### 4.1 Pipeline RAG (`asistente/rag/`) — Juan José Arias Maestre
El diseño completo y métricas se detallan en [docs/pipeline_rag.md](pipeline_rag.md):
- **Extracción y limpieza (`extraccion.py`):** Normalización Unicode `NFKC`, reconstrucción de palabras divididas por guion, supresión de encabezados/pies repetidos y respaldo OCR automático por filas (`pypdfium2` + `rapidocr-onnxruntime`) para las 2 páginas escaneadas del cronograma CFA y las 2 páginas imagen del PEP.
- **Segmentación normativa (`segmentador.py`):** Unión continua de páginas con mapa de offsets para no cortar artículos entre páginas, separación de artículos y subdivisión por `PARÁGRAFO` con contexto heredado en acuerdos; división por códigos jerárquicos en el PEP (`Secc. A`..`D`). Genera **297 fragmentos** con metadatos exactos (`documento`, `pagina`, `articulo`).
- **Indexación y recuperación (`embeddings.py`, `vectorial.py`, `indexar.py`):** Vectores L2-normalizados con `intfloat/multilingual-e5-small` (384 dims) en `faiss.IndexFlatIP`, combinados mediante fusión híbrida (`0.78 * sim_FAISS + 0.22 * BM25_norm + bono_cita`), control fuera de dominio (`umbral_rag = 0.815`) y detección automática de cambios en PDFs por SHA-256. Índice persistido en `asistente/rag/indice/` (`0.71 MB`).

### 4.2 Sistema Experto, Orquestador, LLM e Interfaz (`asistente/`) — Simón Alberto Casadiego Chacón
El diseño detallado y catálogo completo de reglas se documentan en [docs/sistema_experto_y_orquestador.md](sistema_experto_y_orquestador.md):
- **Base de conocimiento estructurada (`conocimiento/`):** `calendario_2026_2.json` (32 fechas del Acuerdo 004 y 24 sesiones del CFA) y `normativa.json` (créditos del plan ASI = 167 totales, 82 profesionales, umbrales del Estatuto y notas de vigencia 2026-2).
- **Motor de reglas (`sistema_experto/`):** **47 reglas** declarativas `SI–ENTONCES` distribuidas en 10 temas (`permanencia`, `reingreso`, `trabajo_grado`, `practica`, `cancelacion`, `cancelacion_periodo`, `carga_minima`, `homologacion`, `reserva_cupo`, `consejo`) con encadenamiento hacia adelante, resolución de conflictos por prioridad, refracción, mundo abierto y traza paso a paso.
- **Orquestador y LLM local (`orquestador/`, `llm/`):** Extracción determinista de datos del estudiante, enrutamiento por tema, diálogo multiturno con seguimiento dirigido por metas y redacción con Ollama (`qwen2.5:7b`, temperatura `0.1`) restringida a la evidencia y protegida por validación automática de fechas y degradación a plantillas verificadas.
- **Interfaz web (`app.py`):** Aplicación en Streamlit con chat, panel lateral de estado, selector de fecha de consulta, formulario sincronizado de perfil del estudiante, panel de evidencia con 4 pestañas (*Conclusiones*, *Traza*, *Fuentes*, *Datos*), catálogo filtrable de reglas y vista del Calendario 2026-2.

---

## 5. Resultados de pruebas y evaluación

### 5.1 Pruebas automatizadas (`pytest`)
Las **82 pruebas automatizadas** distribuidas en `tests/` (`test_motor.py`, `test_reglas_institucionales.py`, `test_orquestador.py`, `test_ollama.py`, `test_segmentador.py`, `test_rag_vectorial.py`) pasan al 100 %, cubriendo inferencia, reglas límite, diálogo multiturno, cliente Ollama simulado, limpieza/segmentación PDF, OCR, persistencia, reindexación incremental, precisión de citas y rechazo fuera de dominio.

### 5.2 Evaluación comparativa del módulo RAG (`evaluacion/evaluar_rag.py`)
Sobre 22 consultas (18 normativas en los 6 documentos y 4 fuera de dominio):

| Recuperador | Fragmentos | Hit@1 | Recall@4 | MRR | Cita exacta@4 | Rechazo fuera de dominio | Latencia media |
|---|---|---|---|---|---|---|---|
| BM25 léxico por página (base) | 266 | 66.7 % | 77.8 % | 0.708 | 50.0 % | 50.0 % | 0.2 ms |
| **FAISS híbrido · `multilingual-e5-small`** | **297** | **77.8 %** | **88.9 %** | **0.819** | **81.2 %** | **100.0 %** | **13.6 ms** |

### 5.3 Evaluación integral extremo a extremo con Ollama (`evaluacion/evaluar.py --llm`)
Ejecutada con el recuperador **FAISS híbrido** y redacción mediante **Ollama local (`qwen2.5:7b`)** sobre los 22 casos representativos (incluidos 4 con aclaración multiturno):

- **Enrutamiento correcto (tema):** `100 %`
- **Ruta correcta (`rag` / `reglas` / `hibrido`):** `100 %`
- **Reglas esperadas activadas:** `100 %`
- **Casos completamente correctos:** `22/22`
- **Tiempo medio por caso:** `17763 ms`

---

## 6. Reproducibilidad y trabajo futuro

La guía completa de instalación, indexación, pruebas y ejecución local se encuentra en [README.md](../README.md). Como líneas de mejora futura identificadas durante la validación se destacan: incorporar lematización en el componente léxico del recuperador híbrido, ampliar los casos de evaluación con redacciones recogidas directamente de estudiantes del programa y actualizar `calendario_2026_2.json` al iniciar el siguiente periodo académico.
