# Asistente ASI — Agente híbrido (RAG + sistema experto)

Agente conversacional para resolver dudas sobre reglamentos, trámites y calendario académico del programa
**Administración de Sistemas Informáticos (ASI)** de la Universidad Nacional de Colombia, Sede Manizales.
Combina recuperación documental (RAG), un sistema experto con reglas SI–ENTONCES y un modelo de lenguaje
local servido con Ollama.

Proyecto final de *Sistemas Inteligentes Computacionales* — Opción 9.
Integrantes: Juan José Arias Maestre y Simón Alberto Casadiego Chacón.

| Módulo | Responsable | Ubicación |
|---|---|---|
| Pipeline RAG (segmentación, embeddings, base vectorial) | Juan José Arias | `asistente/rag/` (punto de integración) |
| Motor de reglas del sistema experto | Simón Casadiego | `asistente/sistema_experto/` |
| Agente orquestador | Simón Casadiego | `asistente/orquestador/` |
| Conexión con el LLM local (Ollama) | Simón Casadiego | `asistente/llm/` |
| Interfaz web en Streamlit | Simón Casadiego | `app.py` |

El diseño detallado del motor de reglas, el orquestador, la conexión con el LLM y la interfaz está en
[docs/sistema_experto_y_orquestador.md](docs/sistema_experto_y_orquestador.md).

---

## Guía de instalación y ejecución local

### 1. Requisitos

- Python 3.10 o superior (probado con 3.11).
- [Ollama](https://ollama.com/download) para la redacción con el LLM local (opcional: sin Ollama el sistema
  funciona y redacta con plantillas verificadas).
- Unos 6 GB libres de disco para el modelo `qwen2.5:7b` (o 2 GB para `qwen2.5:3b` en equipos modestos).

### 2. Entorno de Python

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\Activate.ps1
```

```powershell
pip install -r requirements.txt
```

### 3. Documentos normativos

Los PDF oficiales deben quedar en la carpeta `Documentos RAG/` en la raíz del proyecto. Si solo está el
comprimido, descomprímelo:

```powershell
Expand-Archive "Documentos RAG.zip" -DestinationPath .
```

### 4. Modelo de lenguaje con Ollama

Instala Ollama, descarga el modelo y verifica que el servicio esté activo (escucha en `http://localhost:11434`):

```powershell
ollama pull qwen2.5:7b
```

```powershell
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

Se abre en `http://localhost:8501`. El panel lateral muestra si el LLM y el recuperador están activos, la
fecha de la consulta (se puede cambiar para simular otros momentos del semestre) y el perfil del estudiante.

### 6. Pruebas y evaluación

```powershell
python -m pytest
```

```powershell
python -m evaluacion.evaluar
```

La evaluación ejecuta 22 casos de consulta (incluidos diálogos de varios turnos) y escribe la tabla de
resultados en `evaluacion/resultados.md`. Con `--llm` la redacción se hace con Ollama si está disponible.

### Variables de entorno

| Variable | Valor por defecto | Uso |
|---|---|---|
| `OLLAMA_URL` | `http://localhost:11434` | Dirección del servidor Ollama |
| `ASISTENTE_MODELO` | `qwen2.5:7b` | Modelo para redactar respuestas |
| `ASISTENTE_TEMPERATURA` | `0.1` | Temperatura del LLM |
| `ASISTENTE_TIMEOUT` | `120` | Segundos máximos por llamada al LLM |
| `ASISTENTE_USAR_LLM` | `1` | `0` desactiva el LLM y usa plantillas |
| `ASISTENTE_RAG` | `asistente.rag.vectorial:crear_recuperador` | Fábrica del recuperador RAG |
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
  rag/                         Contrato Recuperador + recuperador léxico de respaldo
evaluacion/                    Casos de prueba y script de evaluación
tests/                         Pruebas automatizadas (pytest)
docs/                          Documento de diseño del módulo
Documentos RAG/                PDF oficiales
```
