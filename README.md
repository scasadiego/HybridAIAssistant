# Asistente ASI — Agente híbrido (RAG + sistema experto)

Agente conversacional para resolver dudas sobre reglamentos, trámites y calendario académico del programa
**Administración de Sistemas Informáticos (ASI)** de la Universidad Nacional de Colombia, Sede Manizales.
Combina recuperación documental híbrida (FAISS + embeddings multilingües + BM25 + respaldo OCR), un sistema
experto con 47 reglas `SI–ENTONCES` y un modelo de lenguaje local servido con Ollama.

Proyecto final de *Sistemas Inteligentes Computacionales* — Opción 9.  
Integrantes: Juan José Arias Maestre y Simón Alberto Casadiego Chacón.

| Módulo | Responsable | Ubicación |
|---|---|---|
| Pipeline RAG (extracción, OCR, segmentación, embeddings, FAISS) | Juan José Arias | `asistente/rag/` |
| Motor de reglas del sistema experto | Simón Casadiego | `asistente/sistema_experto/` |
| Agente orquestador | Simón Casadiego | `asistente/orquestador/` |
| Conexión con el LLM local (Ollama) | Simón Casadiego | `asistente/llm/` |
| Interfaz web en Streamlit | Simón Casadiego | `app.py` |

Documentación técnica y entregables:
- [Documento de análisis, diseño y ventajas frente a LLM (Word)](docs/Documento_Analisis_Diseno_y_Ventajas_LLM_Asistente_ASI.docx)
- [Documento unificado de análisis y diseño (Markdown)](docs/informe_analisis_y_diseno.md)
- [Diseño y métricas del pipeline RAG](docs/pipeline_rag.md)
- [Diseño del sistema experto, orquestador, LLM e interfaz](docs/sistema_experto_y_orquestador.md)

---

## Guía de instalación y ejecución local

### 1. Requisitos

- **Python 3.10 a 3.12** (probado con Python 3.12.13 en Windows; recomendado usar `uv` o `py -3.12` para
  garantizar compatibilidad de *wheels* con `faiss-cpu`, `torch` y `onnxruntime`).
- [Ollama](https://ollama.com/download) para la redacción con el LLM local (opcional: sin Ollama el sistema
  funciona y redacta con plantillas verificadas).
- Unos 6 GB libres de disco para el modelo `qwen2.5:7b` (o 2 GB para `qwen2.5:3b` en equipos modestos) y
  ~500 MB para el modelo de embeddings `intfloat/multilingual-e5-small`.
- **Conexión a internet en la primera ejecución:** necesaria únicamente la primera vez para descargar los pesos
  de `intfloat/multilingual-e5-small` desde Hugging Face; a partir de entonces el codificador carga desde la
  caché local sin requerir acceso a red.

### 2. Entorno de Python

Con [`uv`](https://docs.astral.sh/uv/) (recomendado):

```powershell
uv venv .venv --python 3.12
.venv\Scripts\Activate.ps1
uv pip install -r requirements.txt
```

O con `venv` estándar (usando Python 3.12):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Documentos normativos e índice vectorial

Los 6 PDFs oficiales se incluyen en `Documentos RAG/` (y como respaldo en `Documentos RAG.zip`). Además, el
repositorio ya incluye el índice vectorial persistido en `asistente/rag/indice/` (**307 fragmentos**,
`0.73 MB`), incluyendo las páginas escaneadas procesadas por OCR y las etiquetas de cada trámite VRA.

Si agregas o actualizas PDFs en `Documentos RAG/`, o modificas el código de extracción o segmentación, el
índice se reconstruye automáticamente al iniciar el sistema (verificando hashes SHA-256 de archivos y del
código del pipeline), o puedes regenerarlo y probar consultas desde la CLI (sin `--forzar` lee el resumen
desde `manifiesto.json` sin volver a ejecutar OCR):

```powershell
python -m asistente.rag.indexar --forzar
python -m asistente.rag.indexar --consulta "¿Qué dice el estatuto sobre las evaluaciones supletorias?"
```

### 4. Modelo de lenguaje con Ollama

Instala Ollama, descarga el modelo y verifica que el servicio esté activo (escucha en `http://localhost:11434`):

```powershell
ollama pull qwen2.5:7b
ollama list
```

Para usar otro modelo (por ejemplo `gemma2:9b`, `llama3.1:8b` o `qwen2.5:3b`) define la variable
`ASISTENTE_MODELO` antes de iniciar la aplicación:

```powershell
$env:ASISTENTE_MODELO = "qwen2.5:3b"
```

### 5. Ejecutar la interfaz

```powershell
streamlit run app.py
```

Se abre en `http://localhost:8501`. El panel lateral muestra si el LLM y el recuperador FAISS están activos, la
fecha de la consulta (se puede cambiar para simular otros momentos del semestre) y el perfil del estudiante.

### 6. Pruebas y evaluación

```powershell
# Pruebas rápidas sin OCR ni descarga/carga de modelos (~7 s, 91 pruebas)
python -m pytest -m "not slow"

# Suite completa de pruebas automatizadas incluyendo OCR y embeddings (97 pruebas)
python -m pytest

# Calibración independiente del umbral fuera de dominio (30 + 30 consultas) -> evaluacion/calibracion_umbral.md
python -m evaluacion.calibrar_umbral

# Benchmark comparativo del RAG (BM25 base vs. FAISS híbrido) -> evaluacion/resultados_rag.md
python -m evaluacion.evaluar_rag

# Evaluación integral extremo a extremo (25 casos; con --llm usa Ollama) -> evaluacion/resultados.md
python -m evaluacion.evaluar --llm
```

### Variables de entorno

| Variable | Valor por defecto | Uso |
|---|---|---|
| `OLLAMA_URL` | `http://localhost:11434` | Dirección del servidor Ollama |
| `ASISTENTE_MODELO` | `qwen2.5:7b` | Modelo para redactar respuestas |
| `ASISTENTE_TEMPERATURA` | `0.1` | Temperatura del LLM |
| `ASISTENTE_TIMEOUT` | `120` | Segundos máximos por llamada al LLM |
| `ASISTENTE_USAR_LLM` | `1` | `0` desactiva el LLM y usa plantillas |
| `ASISTENTE_KEEP_ALIVE` | `30m` | Tiempo que Ollama mantiene el modelo en memoria entre preguntas |
| `ASISTENTE_MAX_TOKENS` | `450` | Tope de tokens generados por respuesta (el prompt pide máximo 200 palabras) |
| `ASISTENTE_RAG` | `asistente.rag.vectorial:crear_recuperador` | Fábrica del recuperador RAG |
| `ASISTENTE_EMBEDDINGS` | `intfloat/multilingual-e5-small` | Modelo de embeddings multilingües |
| `ASISTENTE_INDICE` | `asistente/rag/indice` | Directorio del índice FAISS persistido |
| `ASISTENTE_UMBRAL_RAG` | `0.840` | Puntaje de control mínimo para filtrar consultas fuera de dominio |
| `ASISTENTE_DOCUMENTOS` | `Documentos RAG` | Carpeta con los PDF |
| `ASISTENTE_K` | `4` | Fragmentos recuperados por consulta |
| `ASISTENTE_FECHA` | fecha del sistema | Fecha fija (AAAA-MM-DD) para demostraciones |

---

## Estructura del proyecto

```
app.py                         Interfaz Streamlit
asistente/
  __init__.py                  crear_sistema(): ensambla todos los componentes
  config.py                    Configuración por variables de entorno
  conocimiento/                Base de conocimiento estructurada (JSON) y su cargador
  sistema_experto/             Reglas declarativas, motor de inferencia y catálogo institucional
  orquestador/                 Agente: temas, extracción de datos, enrutamiento y redacción
  llm/                         Cliente de Ollama y prompts
  rag/                         Pipeline RAG oficial (extracción/OCR, segmentador, embeddings, FAISS, CLI)
    indice/                    Índice FAISS y manifiesto SHA-256 preconstruidos
evaluacion/                    Casos de prueba y scripts de evaluación (integral y RAG)
tests/                         Pruebas automatizadas (pytest, 97 pruebas)
docs/                          Documentos de análisis, diseño y arquitectura de módulos
Documentos RAG/                PDF oficiales
```
