# Informe de avance — Sistema experto, orquestador, LLM e interfaz

**Responsable:** Simón Alberto Casadiego Chacón
**Proyecto:** Asistente ASI — agente híbrido (RAG + sistema experto), Opción 9
**Fecha del informe:** 7 de diciembre de 2026
**Estado del repositorio revisado:** `main` en `ffd4aa0`; la sección 6 describe los ajustes posteriores en la rama `docs/informe-avance-simon`

---

## 1. Alcance de mi parte

Según la división de trabajo del proyecto (README y sección 4.2 del documento de análisis y diseño), mi parte
comprende:

| Módulo | Ubicación |
|---|---|
| Base de conocimiento estructurada | `asistente/conocimiento/` |
| Motor de reglas del sistema experto | `asistente/sistema_experto/` |
| Agente orquestador | `asistente/orquestador/` |
| Conexión con el LLM local (Ollama) | `asistente/llm/` |
| Interfaz web en Streamlit | `app.py` |
| Contrato de integración con el RAG y recuperador léxico de respaldo | `asistente/rag/interfaz.py`, `asistente/rag/lexico.py` |

Juan José Arias se encargó del pipeline RAG (`asistente/rag/`: extracción, OCR, segmentación, embeddings,
FAISS e indexación).

---

## 2. Lo que se construyó en mi parte (commit inicial `cfd9a30`, 2 de diciembre)

### 2.1 Base de conocimiento estructurada
- `calendario_2026_2.json`: 32 fechas del periodo 2026-2 (Acuerdo 004 de 2026) y las 24 sesiones del
  Consejo de Facultad con su fecha límite de documentos (transcritas del cronograma escaneado).
- `normativa.json`: créditos del plan ASI (167 totales; 82 del componente profesional, con la justificación de
  por qué no 76), umbrales del Estatuto (PAPA 3.0 y 2.7, carga mínima 10 y 9, tope de homologación 50 %,
  2 reservas de cupo) y notas de vigencia de 2026-2.
- Las cifras exactas que necesitan las reglas no dependen del RAG: se cargan como hechos de la memoria de
  trabajo con su origen.

### 2.2 Sistema experto
- Representación declarativa `SI–ENTONCES` (`Cond`, `Ref`, `Afirmar`, `Calculo`, `Conclusion`) donde los umbrales
  se referencian desde la base de conocimiento y no quedan escritos dentro de las reglas.
- Motor de **encadenamiento hacia adelante** con resolución de conflictos por prioridad, refracción, lógica de
  **mundo abierto** (un dato desconocido nunca produce "no cumple"), detección de reglas pendientes y **traza**
  completa por ciclo (condiciones con valores, hechos afirmados, conjunto de conflicto).
- **47 reglas institucionales** en 10 temas: permanencia, reingreso, trabajo de grado, práctica, cancelación de
  asignaturas, cancelación del periodo, carga mínima, homologación, reserva de cupo y Consejo de Facultad. Cada
  regla cita su norma (Acuerdo 008/2008, 026/2012, 004/2026, PEP, guía de trámites VRA, cronograma CFA).
- Cubre los cuatro ejemplos de la propuesta (PAPA < 3.0, % de créditos para Trabajo de Grado, vencimiento de la
  cancelación libre y carga mínima sin aval).

### 2.3 Agente orquestador
- `extractor.py`: extracción determinista de datos del estudiante (PAPA, créditos, reingresos, aval, fecha de
  referencia) con manejo de negaciones y respuestas cortas.
- `temas.py`: catálogo de temas con patrones, reglas que activan, datos requeridos y términos para el RAG.
- `agente.py`: distinción caso personal / pregunta general, resolución de conflictos entre temas, diálogo
  multiturno (máx. 2 aclaraciones), seguimiento dirigido por metas y cuatro rutas: `hibrido`, `reglas`, `rag` y
  `aclaracion`.
- `redactor.py`: redacción con el LLM o con plantilla determinista y **control de fechas** (si el LLM menciona
  una fecha que no está en la evidencia, se descarta su texto).

### 2.4 Conexión con el LLM local
- `ClienteOllama` sobre la API HTTP (`/api/tags`, `/api/chat`), caché de estado de 30 s, `qwen2.5:7b` a
  temperatura 0.1.
- Prompt restringido a la evidencia (conclusiones `[R:ID]`, datos verificados y fragmentos `[n]`) y
  clasificador de temas en JSON como respaldo.
- Degradación elegante: sin Ollama el sistema sigue respondiendo con plantillas verificadas.

### 2.5 Interfaz Streamlit (`app.py`)
- Chat con historial y panel de evidencia con 4 pestañas (*Conclusiones*, *Traza*, *Fuentes*, *Datos*).
- Panel lateral con estado del LLM y del recuperador, selector de fecha de consulta y perfil del estudiante
  sincronizado con el chat.
- Catálogo filtrable de reglas y vista del calendario 2026-2.

### 2.6 Integración, pruebas y evaluación
- Contrato `Recuperador` / `Fragmento` (`rag/interfaz.py`) para que el pipeline de Juan José se conectara sin
  tocar el orquestador, y recuperador BM25 de respaldo (`rag/lexico.py`) para probar de extremo a extremo antes
  de tener el RAG vectorial.
- 71 pruebas automatizadas propias (`test_motor.py`, `test_reglas_institucionales.py`, `test_orquestador.py`,
  `test_ollama.py`).
- Evaluación de 22 casos representativos (4 multiturno) en `evaluacion/`.
- Documentación técnica en `docs/sistema_experto_y_orquestador.md`.

---

## 3. Lo que hizo mi compañero (3 al 5 de diciembre) y cómo se relaciona con mi parte

### 3.1 Pipeline RAG (su módulo) — se conectó a través de mi contrato
Entre el 3 y el 4 de diciembre (commits `68523fb` a `6a7c47b`) Juan José implementó el RAG vectorial:
extracción con OCR, segmentación por artículos/parágrafos (307 fragmentos), embeddings `multilingual-e5-small`,
índice FAISS persistido, búsqueda híbrida FAISS + BM25, umbral de fuera de dominio calibrado (0.840), pruebas y
benchmark.

Impacto en mi parte:
- `asistente/rag/vectorial.py` expone `crear_recuperador()` tal como lo definía el contrato de integración, así
  que el orquestador lo usa sin cambios. Juan José ajustó `rag/__init__.py` para que la fábrica reciba la
  configuración y use la descripción del recuperador en la interfaz.
- Añadió a `config.py` los parámetros del RAG (`ASISTENTE_EMBEDDINGS`, `ASISTENTE_INDICE`,
  `ASISTENTE_UMBRAL_RAG`).
- **Ejecutó la evaluación integral con el modelo real**, pendiente que figuraba en mi documentación: con FAISS
  híbrido y Ollama `qwen2.5:7b` los 22 casos siguen **22/22 correctos** (tema 100 %, ruta 100 %, reglas
  esperadas 100 %), con un tiempo medio de **17,8 s por caso** (antes ≈ 1 ms solo con plantillas).

### 3.2 Cambios directos sobre mis módulos (5 de diciembre)

**a) Nueva base de la malla curricular** (`558e581`, `asistente/conocimiento/`)
- `malla_asi.json` con las **36 asignaturas** del PEP (código, semestre, créditos, componente, agrupación,
  prerrequisitos, % del componente profesional exigido y alias).
- `BaseConocimiento` ahora tiene la clase `Asignatura` y los métodos `buscar_asignaturas()` (búsqueda por
  nombre/alias/código sin tildes, priorizando la coincidencia más larga), `cadena_prerrequisitos()` (recorrido
  recursivo de prerrequisitos indirectos) y `resumen_prerrequisitos()` (genera los hechos citables).
- Se carga de forma opcional: si el JSON no existe, el sistema funciona como antes.

**b) Correcciones en el orquestador y el prompt** (`537895d`, `asistente/orquestador/`, `asistente/llm/`)
- **Nuevo tema `malla`** (12 temas en total): responde prerrequisitos, correquisitos y "a qué porcentaje puedo
  ver X". Si no hay patrón de tema pero el mensaje nombra una asignatura de la malla, se enruta a `malla` sin
  llamar al LLM. Si la pregunta también es de Trabajo de Grado o Práctica, prevalecen esos temas (que sí tienen
  reglas).
- **Clasificador LLM más estricto:** el prompt describe cada tema y pide `"temas": []` cuando la pregunta no
  corresponde claramente a ninguno (p. ej. supletorias), para no forzar temas.
- **Detección de pregunta general ampliada** (`prerrequisitos`, `materias`, `asignaturas`, `porcentaje`), para que
  "¿qué materias tengo que pasar…?" no se trate como caso personal ni pida datos.
- **Abandono de aclaraciones corregido:** se añadió `_es_nueva_pregunta()` (signos de interrogación o inicio
  interrogativo). Antes, si el agente esperaba un dato y el estudiante hacía otra pregunta que contenía un número
  o un "no", ese valor se capturaba como respuesta y contaminaba el perfil; ahora la aclaración se abandona y el
  perfil queda intacto.
- En el bloque de evidencia del prompt, la sección "DATOS DEL CALENDARIO 2026-2" pasó a llamarse "DATOS DE
  REFERENCIA VERIFICADOS (BASE DE CONOCIMIENTO)", porque ahora incluye también datos de la malla.

**c) Pruebas nuevas** (`ffd4aa0`, `tests/test_orquestador.py`): 5 pruebas que cubren prerrequisitos de
Formulación y Evaluación de Proyectos, el porcentaje de Metodología de la Investigación y de Teoría de la
Decisión y Aprendizaje (20 %, 17 de 82 créditos) y el abandono de una aclaración sin contaminar el perfil.

**No se modificaron:** el motor y las 47 reglas (`sistema_experto/`), el extractor, el redactor, el cliente de
Ollama ni `app.py`.

---

## 4. Estado verificado al revisar los cambios del compañero

| Verificación | Resultado |
|---|---|
| Pruebas rápidas (`python -m pytest -m "not slow"`) | **89 aprobadas**, 6 lentas excluidas, 7,9 s |
| Pruebas totales del repositorio | 95 (76 corresponden a mis módulos: 71 originales + 5 nuevas) |
| Temas del orquestador | 12 (10 con reglas + `calendario` + `malla`) |
| Reglas del sistema experto | 47 |
| Asignaturas en la base de conocimiento | 36 |
| Evaluación integral con FAISS + Ollama (reportada en `evaluacion/resultados.md`) | 22/22 |

No volví a ejecutar en esta revisión las 6 pruebas lentas (OCR y embeddings) ni la evaluación con Ollama; los
resultados de esas dos son los que dejó registrados mi compañero.

---

## 5. Observaciones de la revisión

1. **Documentación desactualizada.** `docs/sistema_experto_y_orquestador.md` decía 10 temas, 71 pruebas, dos
   archivos JSON y que faltaba medir la redacción con Ollama real. Se actualizó con el tema `malla`,
   `malla_asi.json`, el abandono de aclaraciones, el prompt del clasificador, la integración con el RAG
   vectorial y los resultados con Ollama. *Resuelto (sección 6).*
2. **El tema `malla` no pasa por el sistema experto.** Se responde con datos de referencia de la base de
   conocimiento y no con reglas `SI–ENTONCES`, así que no genera traza ni conclusiones. **Se mantiene así por
   decisión de arquitectura**; hay que poder explicarlo en la sustentación (la malla es información de consulta,
   no una decisión sobre la situación del estudiante).
3. **Datos duplicados.** El texto de referencia del tema `malla` en `temas.py` escribía a mano qué asignaturas
   exigen porcentaje, `resumen_prerrequisitos()` lo repetía y los 82 créditos estaban en `malla_asi.json` y en
   `normativa.json`. *Resuelto (sección 6).*
4. **La evaluación integral no incluía casos de malla.** *Resuelto (sección 6).*
5. **Tiempo de respuesta con LLM.** 17,8 s de media por caso con `qwen2.5:7b` es alto para una demostración en
   vivo. *Mitigado (sección 6), falta medir.*

---

## 6. Ajustes posteriores a la revisión (7 de diciembre)

| Pendiente | Qué se hizo |
|---|---|
| Documentación | `sistema_experto_y_orquestador.md`, `README.md` e `informe_analisis_y_diseno.md` quedan con 97 pruebas (91 rápidas), 25 casos de evaluación y las nuevas variables de entorno. |
| Datos duplicados | Nuevo método `BaseConocimiento.requisitos_porcentaje()`, que arma la lista de asignaturas con requisito de porcentaje desde `malla_asi.json`; lo usan `resumen_prerrequisitos()` y `temas.py`. Se quitó `creditos_profesional` de `malla_asi.json`: la única fuente es `normativa.json`. La prueba `test_malla_consistente_con_normativa` falla si el 80 % de Trabajo de Grado o Práctica en la malla deja de coincidir con el de `normativa.json`. |
| Casos de malla en la evaluación | 3 casos nuevos (C23–C25): prerrequisitos de Formulación y Evaluación de Proyectos, porcentaje de Teoría de la Decisión y una aclaración abandonada por una pregunta de malla. `evaluar.py` admite un campo `"evidencia"` con textos que deben aparecer en los datos de referencia y una opción `--salida`. Con plantillas + FAISS: **25/25**, 15 ms por caso. |
| Latencia | `ClienteOllama` envía `keep_alive` (30 min, `ASISTENTE_KEEP_ALIVE`) para que el modelo no se descargue entre preguntas y limita la generación a 450 tokens (`ASISTENTE_MAX_TOKENS`; el prompt ya pide máximo 200 palabras). Nuevo `precalentar()`: `app.py` carga el modelo al iniciar y `evaluar.py --llm` lo hace antes de medir. |

**Estado tras los ajustes:** 91 pruebas rápidas aprobadas (97 en total; 78 de mis módulos). El tema `malla` no
se modificó en su diseño.

**Sigue pendiente:**
- Repetir `python -m evaluacion.evaluar --llm` con los 25 casos en un equipo con Ollama, para medir el efecto
  real de los cambios de latencia (en el equipo de esta revisión Ollama no está instalado). Si sigue alta, usar
  `qwen2.5:3b` o plantillas en la demostración.
- `evaluacion/resultados.md` sigue mostrando la corrida de 22 casos con Ollama hasta que se repita.
