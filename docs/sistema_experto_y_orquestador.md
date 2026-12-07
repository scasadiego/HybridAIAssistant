# Sistema experto, agente orquestador, LLM local e interfaz

**Responsable:** Simón Alberto Casadiego Chacón
**Proyecto:** Agente inteligente híbrido (RAG y sistema experto) para reglamentos y trámites académicos de ASI
**Alcance (sección 6 de la propuesta):** motor de reglas del sistema experto, agente orquestador, conexión con
el LLM local e interfaz en Streamlit. Enfoque de sustentación: diseño de reglas institucionales, trazabilidad de
la inferencia, enrutamiento entre módulos y funcionamiento de la interfaz.

---

## 1. Arquitectura

```mermaid
flowchart TD
    U[Estudiante] -->|pregunta| UI[Interfaz Streamlit]
    UI --> O[Agente orquestador]
    O --> X[Extractor de datos<br/>PAPA, créditos, fechas…]
    O --> C[Clasificador de temas<br/>patrones + LLM de respaldo]
    O -->|faltan datos| Q[Pregunta de aclaración]
    O -->|hechos| SE[Sistema experto<br/>motor forward chaining]
    BC[(Base de conocimiento<br/>calendario, sesiones CFA,<br/>parámetros normativos,<br/>malla curricular)] --> SE
    BC -->|prerrequisitos de asignaturas| R
    O -->|consulta| RAG[Módulo RAG<br/>FAISS híbrido · interfaz Recuperador]
    SE -->|conclusiones + traza| R[Redactor]
    RAG -->|fragmentos citados| R
    R -->|prompt restringido| LLM[LLM local - Ollama]
    LLM -->|control de fechas| R
    R --> UI
```

Flujo de una consulta:

1. **Extracción**: se leen del mensaje los datos del estudiante (PAPA, créditos inscritos, créditos del
   componente profesional, reingresos, reservas, aval, fecha de referencia) y se acumulan en su perfil.
2. **Clasificación**: se detectan los temas (permanencia, reingreso, trabajo de grado, práctica, cancelación,
   cancelación del periodo, carga mínima, homologación, reserva de cupo, Consejo de Facultad, calendario y
   malla curricular). Si ningún patrón coincide pero el mensaje nombra una asignatura del plan de estudios, se
   enruta al tema `malla`; si tampoco, y el LLM está disponible, se le pide una clasificación en JSON.
3. **Datos faltantes**: si la consulta es sobre el caso del estudiante y falta un dato requerido, el agente lo
   pide antes de responder (máximo dos rondas) y retoma la pregunta original cuando llega la respuesta.
4. **Inferencia**: el motor de reglas evalúa solo las reglas de los temas detectados con los hechos del
   estudiante, la fecha de consulta y la base de conocimiento.
5. **Recuperación**: el módulo RAG devuelve los fragmentos normativos con su cita.
6. **Redacción**: el LLM local redacta usando exclusivamente la evidencia; si no está disponible, o si su texto
   menciona fechas que no están en la evidencia, se usa una plantilla determinista.
7. **Seguimiento dirigido por metas**: si alguna regla quedó parcialmente satisfecha y solo la bloquea un dato
   que el estudiante puede dar, la respuesta termina pidiéndolo (por ejemplo, con PAPA 2.8 se confirma la
   pérdida de la calidad y se pregunta si ha tenido reingresos para evaluar la regla REI-01).

Rutas posibles, que se muestran en la interfaz:

| Ruta | Cuándo | Ejemplo |
|---|---|---|
| `hibrido` | El motor emitió conclusiones y hay fragmentos recuperados | "Tengo 8 créditos inscritos y no tengo aval…" |
| `reglas` | El motor emitió conclusiones y no hay recuperador | Ejecución sin documentos |
| `rag` | Pregunta normativa general o de malla curricular, sin reglas aplicables | "¿Qué dice el estatuto sobre las supletorias?", "¿Qué prerrequisitos tiene Estadística I?" |
| `aclaracion` | Faltan datos del estudiante para evaluar las reglas | "¿Puedo inscribir trabajo de grado?" |

---

## 2. Base de conocimiento estructurada

Los datos que las reglas y las respuestas necesitan con exactitud no se dejan al RAG: se cargan desde tres
archivos JSON (`asistente/conocimiento/`). Los dos primeros se proyectan como hechos iniciales de la memoria de
trabajo; la malla curricular la consulta directamente el orquestador.

| Archivo | Contenido | Prefijo de hecho |
|---|---|---|
| `calendario_2026_2.json` | 32 fechas del periodo 2026-2 (Acuerdo 004 de 2026, Art. 1 y 3) y las 24 sesiones del Consejo de Facultad con su fecha límite de documentos | `cal_*`, `cfa_ultimo_limite` |
| `normativa.json` | Créditos del plan ASI (PEP), umbrales del Estatuto (PAPA 3.0 y 2.7, carga mínima 10 y 9, tope 50 %, 2 reservas) y notas de vigencia de 2026-2 | `plan_*`, `est_*`, `vig_*` |
| `malla_asi.json` | Las 36 asignaturas de la malla curricular ASI (PEP, sección C.2.6, págs. 21-22): código, semestre, créditos, componente, agrupación, prerrequisitos, porcentaje del componente profesional exigido y alias de búsqueda | — (objetos `Asignatura`) |

La malla se carga de forma opcional (si el archivo no existe, el sistema funciona igual sin el tema `malla`).
`BaseConocimiento` ofrece tres operaciones sobre ella:

- `buscar_asignaturas(texto)`: encuentra las asignaturas mencionadas por nombre, alias o código, sin tildes ni
  mayúsculas, priorizando la coincidencia más larga para no confundir, por ejemplo, "Ingeniería de Software I"
  con "Ingeniería de Software II".
- `cadena_prerrequisitos(codigo)`: recorre recursivamente los prerrequisitos directos e indirectos y los ordena
  del más temprano al más directo.
- `resumen_prerrequisitos(asignatura)`: genera los datos citables (semestre, créditos, prerrequisitos directos,
  cadena completa y porcentaje mínimo del componente profesional, si aplica). En la malla solo Teoría de la
  Decisión y Aprendizaje (20 %, 17 créditos), Práctica Profesional (80 %, 66) y Trabajo de Grado (80 %, 66)
  exigen porcentaje.
- `requisitos_porcentaje()`: arma, a partir de `malla_asi.json`, la lista de asignaturas que exigen porcentaje.
  La usan tanto `resumen_prerrequisitos()` como el texto de referencia del tema `malla` en `temas.py`, así que
  ese dato ya no está escrito a mano en el código.

Cada dato tiene una sola fuente: los créditos del plan (incluidos los 82 del componente profesional) solo están
en `normativa.json`, y `malla_asi.json` solo describe asignaturas. Una prueba
(`test_malla_consistente_con_normativa`) verifica que el porcentaje de Trabajo de Grado y Práctica en la malla
coincida con el de `normativa.json`, que usan las reglas TG y PRA.

Decisiones tomadas al leer los documentos:

- **Componente profesional = 82 créditos.** El PEP lo rotula con 76, pero la suma de sus agrupaciones
  (incluidas Práctica y Trabajo de Grado) es 82 y es la única cifra consistente con el total del plan
  (52 + 82 + 33 = 167). El 80 % exigido para Trabajo de Grado y Práctica es entonces 66 créditos. La nota
  queda registrada en `normativa.json` y el valor se cambia en un solo lugar si la Coordinación indica otro.
- **Notas de vigencia de 2026-2.** El Estatuto publicado indica que para 2026-2 se exceptuaron el Art. 10
  (carga mínima, Res. 30 de 2026) y, en Manizales y Palmira, el Art. 15 y el parágrafo del Art. 16 (Res. 102
  de 2026). El texto de esas resoluciones no está en el repositorio, así que las reglas aplican el Estatuto y
  añaden la nota de vigencia para que el estudiante la confirme con la Secretaría.
- **Cronograma del CFA.** El PDF es una imagen escaneada sin texto extraíble; las fechas se transcribieron
  tal como están publicadas (dos filas tienen el día de la semana inconsistente con la fecha: 20 de octubre
  y 17 de noviembre).

---

## 3. Motor de reglas

### 3.1 Representación del conocimiento (`sistema_experto/reglas.py`)

Las reglas son cláusulas de Horn (conjunción de condiciones → acciones) escritas de forma declarativa:

```python
Regla(
    "CAR-01", "carga_minima", "Carga inferior a la mínima sin aval",
    si=(Cond("creditos_inscritos", "<", Ref("est_carga_minima_pregrado")),
        Cond("aval_consejo", "==", False)),
    entonces=(Afirmar("requiere_solicitud_carga_minima", True), Afirmar("requiere_consejo", True)),
    conclusion=Conclusion("alerta", "Tienes {creditos_inscritos} créditos inscritos, menos de los …"),
    fuente="Acuerdo 008 de 2008 (CSU), Art. 10 y par.",
    prioridad=10,
)
```

| Elemento | Función |
|---|---|
| `Cond(hecho, operador, valor)` | Condición atómica. Operadores `<, <=, >, >=, ==, !=`. |
| `Ref(hecho)` | Compara contra otro hecho (umbral normativo o fecha del calendario) en vez de un literal. Así las cifras viven en la base de conocimiento y no dentro de las reglas. |
| `Afirmar(hecho, valor)` | Agrega un hecho derivado a la memoria de trabajo. |
| `Calculo(descripción, función)` | Valor derivado (créditos faltantes, próxima sesión del CFA); la descripción aparece en la traza. |
| `Conclusion(tipo, plantilla)` | Mensaje para el estudiante: `alerta`, `no_cumple`, `cumple`, `tramite` o `info`. La plantilla se llena con los hechos de la memoria. |
| `fuente` | Norma que respalda la regla; se muestra junto a cada conclusión. |
| `prioridad` | Prioridad para resolver conflictos. |

La **memoria de trabajo** guarda cada hecho con su origen: `base` (base de conocimiento), `usuario` (dato del
estudiante) o el identificador de la regla que lo derivó. Esto permite explicar de dónde salió cada valor.

### 3.2 Algoritmo de inferencia (`sistema_experto/motor.py`)

Encadenamiento hacia adelante con el ciclo reconocer–actuar:

```
memoria ← hechos de la base ∪ hechos del estudiante
disparadas ← ∅
repetir
    conflicto ← { r ∈ reglas_activas | r ∉ disparadas ∧ todas las condiciones de r son verdaderas }
    si conflicto = ∅: terminar
    r ← la de mayor prioridad; a igualdad, la primera declarada
    ejecutar las acciones de r (afirmar hechos) y emitir su conclusión
    registrar en la traza: ciclo, regla, condiciones con sus valores, hechos afirmados, conjunto de conflicto
    disparadas ← disparadas ∪ {r}
```

Propiedades:

- **Refracción**: cada regla se dispara una sola vez, lo que garantiza terminación (además hay un tope de
  200 ciclos como salvaguarda).
- **Resolución de conflictos por prioridad**: las reglas de derivación de umbrales (prioridad 30) se ejecutan
  antes que las de verificación (20 y 10) y estas antes que las de plazos (0); la búsqueda de la sesión del
  Consejo de Facultad (−10) se ejecuta al final, cuando ya se sabe si algún trámite la requiere.
- **Mundo abierto**: si una condición usa un hecho desconocido, se evalúa como *desconocida* (no como falsa)
  y la regla no se dispara. Así nunca se concluye "no cumple" por falta de un dato.
- **Reglas pendientes**: al terminar, el motor informa qué reglas no se pudieron evaluar, qué hechos les
  faltan (excluyendo los que otra regla puede derivar) y cuántas de sus condiciones ya se cumplían. El
  orquestador usa esa información para preguntar solo lo necesario.
- **Activación por tema**: solo se evalúan las reglas de los temas detectados, lo que evita conclusiones
  ajenas a la pregunta.

### 3.3 Trazabilidad

Ejemplo real de traza para "Tengo 8 créditos inscritos y no tengo aval del consejo" con fecha 3 de agosto:

| Ciclo | Regla | Condiciones evaluadas | Hechos afirmados | Conclusión |
|---|---|---|---|---|
| 1 | CAR-01 | `creditos_inscritos [8] < est_carga_minima_pregrado [10]`, `aval_consejo [no] == no` | `requiere_solicitud_carga_minima = sí`, `requiere_consejo = sí` | Alerta |
| 2 | CAR-04 | `requiere_solicitud_carga_minima [sí] == sí`, `fecha_consulta [3 ago] <= cal_carga_minima_solicitud_fin [6 ago]` | — | Trámite |
| 3 | CFA-01 | `requiere_consejo [sí] == sí`, `fecha_consulta <= cfa_ultimo_limite` | `proxima_sesion_cfa = 6 ago`, `limite_documentos_cfa = 5 ago` | Trámite |

La interfaz muestra esta traza en la pestaña **Traza** del panel de evidencia, junto con el conjunto de
conflicto de cada ciclo y las reglas que quedaron sin evaluar por falta de datos.

---

## 4. Catálogo de reglas institucionales

47 reglas en 10 temas (`sistema_experto/base_reglas.py`). En la tabla, *(derivación)* indica que la regla solo
afirma hechos intermedios. Abreviaturas: Ac. 008/2008 = Estatuto Estudiantil; Ac. 004/2026 = calendario de la
Sede; Ac. 026/2012 = Trabajo de Grado; Trámites VRA = guía de solicitudes estudiantiles (24/03/2026).

| ID | Nombre | SI | ENTONCES | Conclusión | Prio. | Fuente |
|---|---|---|---|---|---|---|
| PER-01 | PAPA inferior al mínimo de permanencia | `papa < est_papa_minimo_pregrado` | `perdida_calidad_estudiante := sí`<br>`causal_perdida := PAPA` | alerta | 10 | Ac. 008/2008, Art. 44 num. 3; Ac. 004/2026, Art. 1 |
| PER-02 | PAPA suficiente para la permanencia | `papa >= est_papa_minimo_pregrado` | `conserva_calidad_por_papa := sí` | cumple | 10 | Ac. 008/2008, Art. 44 num. 3 |
| PER-03 | Cupo de créditos insuficiente | `cupo_creditos_disponible < creditos_pendientes` | `perdida_calidad_estudiante := sí`<br>`causal_perdida := cupo` | alerta | 10 | Ac. 008/2008, Art. 11 y Art. 44 num. 4 |
| REI-00 | El estudiante declara haber perdido la calidad | `solicita_reingreso == sí` | `perdida_calidad_estudiante := sí` | (derivación) | 20 | Ac. 008/2008, Art. 46 |
| REI-01 | Reingreso viable | `perdida_calidad_estudiante == sí` **Y** `papa >= est_papa_minimo_reingreso` **Y** `reingresos_previos < est_reingresos_maximos` | `reingreso_viable := sí` | info | 5 | Ac. 008/2008, Art. 46 |
| REI-02 | PAPA insuficiente para reingreso | `perdida_calidad_estudiante == sí` **Y** `papa < est_papa_minimo_reingreso` | `reingreso_viable := no` | alerta | 5 | Ac. 008/2008, Art. 46 |
| REI-03 | Reingreso ya utilizado | `perdida_calidad_estudiante == sí` **Y** `reingresos_previos >= est_reingresos_maximos` | `reingreso_viable := no` | alerta | 5 | Ac. 008/2008, Art. 46 |
| REI-04 | Ventana de reingreso abierta | `reingreso_viable == sí` **Y** `fecha_consulta >= cal_reingreso_inicio` **Y** `fecha_consulta <= cal_reingreso_fin` | — | tramite | 0 | Ac. 004/2026, Art. 3; Trámites VRA |
| REI-05 | Ventana de reingreso vencida | `reingreso_viable == sí` **Y** `fecha_consulta > cal_reingreso_fin` | — | info | 0 | Ac. 004/2026, Art. 3; Ac. 008/2008, Art. 46 par. 3 |
| REI-06 | Reingreso por falta de cupo | `reingreso_viable == sí` **Y** `causal_perdida == cupo` | — | info | 0 | Ac. 008/2008, Art. 46 par. 1 |
| TG-01 | Mínimo de créditos profesionales para Trabajo de Grado | `creditos_profesional_aprobados >= 0` | `creditos_minimos_tg := techo(80% × plan_creditos_profesional)` | (derivación) | 30 | PEP ASI, malla curricular (nota C) |
| TG-02 | Créditos profesionales insuficientes | `creditos_profesional_aprobados < creditos_minimos_tg` | `cumple_creditos_tg := no`<br>`creditos_faltantes_tg := creditos_minimos_tg − creditos_profesional_aprobados` | no_cumple | 20 | PEP ASI, malla curricular (nota C) |
| TG-03 | Créditos profesionales suficientes | `creditos_profesional_aprobados >= creditos_minimos_tg` | `cumple_creditos_tg := sí` | cumple | 20 | PEP ASI, malla curricular (nota C) |
| TG-04 | Falta Metodología de la Investigación | `metodologia_aprobada == no` | `cumple_metodologia := no` | no_cumple | 20 | PEP ASI, malla curricular (nota C) |
| TG-05 | Metodología de la Investigación aprobada | `metodologia_aprobada == sí` | `cumple_metodologia := sí` | (derivación) | 20 | PEP ASI, malla curricular (nota C) |
| TG-06 | Cumple prerrequisitos de Trabajo de Grado | `cumple_creditos_tg == sí` **Y** `cumple_metodologia == sí` | `puede_inscribir_tg := sí` | cumple | 10 | PEP ASI; Ac. 026/2012, Art. 8; Trámites VRA |
| TG-07 | No puede inscribir por créditos | `cumple_creditos_tg == no` | `puede_inscribir_tg := no` | (derivación) | 10 | PEP ASI, malla curricular (nota C) |
| TG-08 | No puede inscribir por Metodología | `cumple_metodologia == no` | `puede_inscribir_tg := no` | (derivación) | 10 | PEP ASI, malla curricular (nota C) |
| TG-09 | Aprobación de tema para 2027-1 abierta | `puede_inscribir_tg == sí` **Y** `fecha_consulta >= cal_tema_tg_2027_1_inicio` | — | tramite | 0 | Ac. 004/2026, Art. 3 |
| TG-10 | Plazo de tema para 2026-2 (otras modalidades) | `puede_inscribir_tg == sí` **Y** `fecha_consulta <= cal_tema_tg_otras_fin` | — | tramite | 0 | Ac. 004/2026, Art. 3 |
| PRA-01 | Mínimo de créditos profesionales para Práctica | `creditos_profesional_aprobados >= 0` | `creditos_minimos_practica := techo(80% × plan_creditos_profesional)` | (derivación) | 30 | PEP ASI, malla curricular (nota B) |
| PRA-02 | Créditos insuficientes para Práctica | `creditos_profesional_aprobados < creditos_minimos_practica` | `puede_inscribir_practica := no`<br>`creditos_faltantes_practica := creditos_minimos_practica − creditos_profesional_aprobados` | no_cumple | 20 | PEP ASI, malla curricular (nota B) |
| PRA-03 | Cumple requisito de Práctica | `creditos_profesional_aprobados >= creditos_minimos_practica` | `puede_inscribir_practica := sí` | cumple | 20 | PEP ASI, malla curricular (nota B) y sección D.2 |
| CAN-01 | Cancelación en las dos primeras semanas | `fecha_consulta >= cal_adicion_cancelacion_inicio` **Y** `fecha_consulta <= cal_adicion_cancelacion_fin` | `ventana_cancelacion := sin_perdida` | tramite | 0 | Ac. 004/2026, Art. 1; Ac. 008/2008, Art. 16 par. |
| CAN-02 | Cancelación libre con pérdida de créditos vigente | `fecha_consulta >= cal_cancelacion_libre_inicio` **Y** `fecha_consulta <= cal_cancelacion_libre_fin` | `ventana_cancelacion := libre_con_perdida` | tramite | 0 | Ac. 004/2026, Art. 3; Ac. 008/2008, Art. 15; Trámites VRA |
| CAN-03 | Vencimiento de la cancelación libre | `fecha_consulta > cal_cancelacion_libre_fin` | `cancelacion_libre_vencida := sí` | alerta | 5 | Ac. 004/2026, Art. 3 |
| CAN-04 | Cancelación justificada aún disponible | `cancelacion_libre_vencida == sí` **Y** `fecha_consulta <= cal_cancelacion_justificada_fin` | `ventana_cancelacion := justificada`<br>`requiere_consejo := sí` | tramite | 0 | Ac. 004/2026, Art. 3; Ac. 008/2008, Art. 15 par. 1; Trámites VRA |
| CAN-05 | Todos los plazos de cancelación vencidos | `fecha_consulta > cal_cancelacion_justificada_fin` | `ventana_cancelacion := cerrada` | alerta | 0 | Ac. 004/2026, Art. 3 |
| CAN-06 | Créditos que quedarían tras cancelar | `creditos_inscritos >= 0` **Y** `creditos_a_cancelar > 0` | `creditos_tras_cancelar := creditos_inscritos − creditos_a_cancelar` | (derivación) | 15 | Ac. 008/2008, Art. 15 par. 2 |
| CAN-07 | La cancelación deja la carga por debajo del mínimo | `creditos_tras_cancelar < est_carga_minima_pregrado` **Y** `creditos_tras_cancelar >= est_carga_minima_excepcional` | — | alerta | 0 | Ac. 008/2008, Art. 15 par. 2; Ac. 230/2016 |
| CAN-08 | La cancelación deja menos del mínimo excepcional | `creditos_tras_cancelar < est_carga_minima_excepcional` | — | alerta | 0 | Ac. 008/2008, Art. 15 par. 2; Ac. 230/2016 |
| CPE-01 | Cancelación del periodo vigente | `fecha_consulta >= cal_cancelacion_periodo_inicio` **Y** `fecha_consulta <= cal_cancelacion_periodo_fin` | `requiere_consejo := sí` | tramite | 0 | Ac. 004/2026, Art. 3; Ac. 008/2008, Art. 18; Trámites VRA |
| CPE-02 | Cancelación del periodo vencida | `fecha_consulta > cal_cancelacion_periodo_fin` | — | alerta | 0 | Ac. 004/2026, Art. 3 |
| CAR-01 | Carga inferior a la mínima sin aval | `creditos_inscritos < est_carga_minima_pregrado` **Y** `aval_consejo == no` | `requiere_solicitud_carga_minima := sí`<br>`requiere_consejo := sí` | alerta | 10 | Ac. 008/2008, Art. 10 y par.; Trámites VRA |
| CAR-02 | Carga inferior avalada | `creditos_inscritos < est_carga_minima_pregrado` **Y** `aval_consejo == sí` | — | cumple | 10 | Ac. 008/2008, Art. 10 par. |
| CAR-03 | Carga igual o superior a la mínima | `creditos_inscritos >= est_carga_minima_pregrado` | — | cumple | 10 | Ac. 008/2008, Art. 10 |
| CAR-04 | Solicitud de carga mínima dentro del plazo | `requiere_solicitud_carga_minima == sí` **Y** `fecha_consulta <= cal_carga_minima_solicitud_fin` | — | tramite | 0 | Ac. 004/2026, Art. 3 |
| CAR-05 | Solicitud de carga mínima fuera del plazo ordinario | `requiere_solicitud_carga_minima == sí` **Y** `fecha_consulta > cal_carga_minima_solicitud_fin` | — | alerta | 0 | Ac. 004/2026, Art. 3; Ac. 230/2016 |
| HOM-01 | Tope de homologaciones, convalidaciones y validaciones | `creditos_homologados >= 0` | `limite_homologacion := piso(est_porcentaje_maximo_homologacion × plan_creditos_totales)` | (derivación) | 20 | Ac. 008/2008, Art. 38; PEP ASI |
| HOM-02 | Supera el tope del 50 % | `creditos_homologados > limite_homologacion` | — | no_cumple | 10 | Ac. 008/2008, Art. 38 |
| HOM-03 | Dentro del tope del 50 % | `creditos_homologados <= limite_homologacion` | `creditos_homologables_restantes := limite_homologacion − creditos_homologados` | cumple | 10 | Ac. 008/2008, Art. 38 |
| HOM-04 | Ventana de homologación abierta | `fecha_consulta >= cal_homologacion_inicio` **Y** `fecha_consulta <= cal_homologacion_fin` | — | tramite | 0 | Ac. 004/2026, Art. 3; Trámites VRA |
| RES-01 | Reservas automáticas disponibles | `reservas_cupo_usadas < est_reservas_cupo_automaticas` | `reservas_restantes := est_reservas_cupo_automaticas − reservas_cupo_usadas` | cumple | 10 | Ac. 008/2008, Art. 19 y 20 |
| RES-02 | Reservas automáticas agotadas | `reservas_cupo_usadas >= est_reservas_cupo_automaticas` | `requiere_consejo := sí` | alerta | 10 | Ac. 008/2008, Art. 20 par.; Trámites VRA |
| RES-03 | Plazo de reserva adicional 2026-2 vencido | `reservas_cupo_usadas >= est_reservas_cupo_automaticas` **Y** `fecha_consulta > cal_reserva_cupo_adicional_fin` | — | info | 0 | Ac. 004/2026, Art. 3 |
| CFA-01 | Próxima sesión del Consejo de Facultad | `requiere_consejo == sí` **Y** `fecha_consulta <= cfa_ultimo_limite` | `proxima_sesion_cfa := primera sesión con límite ≥ fecha_consulta`<br>`limite_documentos_cfa := límite de recepción de esa sesión` | tramite | -10 | Cronograma CFA 2026-2 |
| CFA-02 | Sin sesiones publicadas | `requiere_consejo == sí` **Y** `fecha_consulta > cfa_ultimo_limite` | — | info | -10 | Cronograma CFA 2026-2 |

### 4.1 Correspondencia con los ejemplos de la propuesta (sección 5)

| Ejemplo de la propuesta | Reglas que lo implementan | Comportamiento verificado |
|---|---|---|
| SI PAPA < 3.0 ENTONCES causal de pérdida de la calidad | PER-01 → REI-01/02/03 → REI-04/05 | Alerta con el Art. 44, evalúa el reingreso (PAPA ≥ 2.7, única vez) y su ventana en el calendario |
| SI % de créditos < mínimo ENTONCES no puede inscribir TG | TG-01 → TG-02 → TG-07 | Calcula el mínimo (66) y los créditos que faltan |
| SI fecha > 16 de octubre ENTONCES venció la cancelación libre | CAN-03 → CAN-04 → CFA-01 | Informa el vencimiento y orienta a la cancelación justificada hasta el 11 de diciembre, con la próxima sesión del CFA |
| SI créditos inscritos < carga mínima y sin aval ENTONCES requiere solicitud | CAR-01 → CAR-04/05 → CFA-01 | Explica el trámite, su plazo y la próxima sesión del Consejo de Facultad |

---

## 5. Agente orquestador (`asistente/orquestador/`)

| Archivo | Responsabilidad |
|---|---|
| `temas.py` | Catálogo de 12 temas (patrones, reglas que activa, datos requeridos, fechas del calendario asociadas, términos para el RAG) y de datos del estudiante con su pregunta. Los temas `calendario` y `malla` no activan reglas: responden con datos de la base de conocimiento y fragmentos del RAG. |
| `extractor.py` | Expresiones regulares sobre texto normalizado (minúsculas, sin tildes) para PAPA, créditos, booleanos (Metodología aprobada, aval, reingresos) y fecha de referencia ("si hoy es 10 de octubre…"). Las negaciones tienen prioridad, se ignoran cifras normativas ("PAPA mínimo de 3.0") y se aceptan respuestas cortas ("sí", "2.9") cuando el agente está esperando un dato. |
| `agente.py` | Enrutamiento, gestión del diálogo (aclaraciones, seguimiento, cambio de tema), invocación del motor y del RAG, armado de la respuesta. |
| `redactor.py` | Redacción con el LLM o con plantilla y control de fechas. |

Criterios de enrutamiento:

- **Caso personal vs. pregunta general.** Una consulta se trata como caso personal si trae datos del
  estudiante o usa primera persona ("tengo", "mi", "puedo"…) y no es una pregunta general del tipo "¿cuál es
  el mínimo que exige…?", "¿qué materias / prerrequisitos…?" o "¿a qué porcentaje…?". Solo en los casos
  personales se piden datos y se usan los del perfil.
- **Conflictos entre temas.** "Cancelar el semestre" prevalece sobre "cancelar"; "reingreso" sobre
  "permanencia"; "calendario" solo se usa si no hay un tema más específico; y "malla" cede ante Trabajo de Grado
  o Práctica, que sí tienen reglas para evaluar el caso.
- **Diálogo.** Si el agente espera un dato y llega un mensaje con datos, del mismo tema o una respuesta corta
  ("sí", "2.9"), se interpreta como respuesta y se retoma la pregunta original. Si el mensaje es una pregunta
  nueva (contiene "?" o "¿", o empieza por "qué", "cuál", "cuándo", "cómo", "puedo"…), la aclaración se
  abandona **sin extraer los datos esperados**, de modo que un número o un "no" dentro de la nueva pregunta no
  contamina el perfil. El perfil persiste en la conversación, así que no se piden dos veces los mismos datos.
- **Datos de referencia.** Para cada tema se adjuntan las fechas pertinentes del calendario y, cuando el
  motor no emitió conclusiones, los parámetros normativos de la base de conocimiento. Para `malla` se adjunta el
  resumen de prerrequisitos de cada asignatura mencionada o, si no se nombró ninguna, la estructura de créditos
  del plan y las asignaturas con requisito de porcentaje.

---

## 6. Conexión con el LLM local (`asistente/llm/`)

- `ClienteOllama` usa la API HTTP de Ollama (`/api/tags` para verificar que el modelo esté descargado y
  `/api/chat` sin streaming). El estado se guarda en caché 30 segundos para no consultar el servidor en cada
  mensaje. Modelo por defecto: `qwen2.5:7b`, temperatura 0.1.
- **Latencia**: cada llamada pide a Ollama mantener el modelo en memoria (`keep_alive`, 30 min por defecto) y
  limita la generación a 450 tokens (`num_predict`; el prompt ya pide máximo 200 palabras). Al iniciar,
  `app.py` llama a `precalentar()`, que carga el modelo sin generar texto, para que la primera pregunta no
  pague la carga. `evaluar.py --llm` también precalienta antes de medir.
- **Prompt restringido** (`prompts.py`): el LLM recibe la sección EVIDENCIA con las conclusiones del sistema
  experto (marcadas como verificaciones que no puede contradecir), los datos del calendario y los fragmentos
  numerados. Debe citar `[n]` o `[R:ID]`, no usar conocimiento externo, no inventar fechas ni cifras y decir
  cuando la evidencia no alcanza. Los datos del calendario y de la malla llegan en la sección "DATOS DE
  REFERENCIA VERIFICADOS (BASE DE CONOCIMIENTO)".
- **Control de fechas**: después de generar, se extraen las fechas del texto del LLM; si alguna no aparece
  en la evidencia ni en la pregunta, se descarta la redacción y se muestra la plantilla verificada con una
  advertencia.
- **Degradación elegante**: si Ollama no responde o falta el modelo, la interfaz lo indica y las respuestas se
  generan con plantillas a partir de las mismas conclusiones y fuentes. El sistema nunca queda inutilizable.
- **Clasificación de respaldo**: cuando ninguna expresión regular reconoce el tema ni se nombra una
  asignatura, se pide al LLM una clasificación en JSON (`format: json`). El prompt describe cada uno de los
  12 temas y le indica devolver `"temas": []` si la consulta no corresponde claramente a ninguno (por ejemplo,
  evaluaciones supletorias), para no forzar temas ni activar reglas ajenas a la pregunta.

---

## 7. Interfaz en Streamlit (`app.py`)

- **Asistente**: chat con historial, preguntas de ejemplo y, a la derecha, el panel **Evidencia de la
  respuesta** con cuatro pestañas: *Conclusiones* (tipo, regla y norma), *Traza* (ciclos de inferencia,
  conjunto de conflicto y reglas pendientes), *Fuentes* (datos de la base de conocimiento y fragmentos con su
  cita) y *Datos* (hechos usados y faltantes). Bajo cada respuesta se indica la ruta tomada.
- **Panel lateral**: estado del LLM y del recuperador, número de reglas, **fecha de la consulta** (permite
  demostrar cómo cambian las respuestas a lo largo del semestre) y formulario **Perfil del estudiante**, que
  también se llena automáticamente desde el chat.
- **Catálogo de reglas**: tabla filtrable con la forma SI–ENTONCES, prioridad y fuente de cada regla.
- **Calendario 2026-2**: plazos abiertos en la fecha elegida, todas las fechas y las sesiones del CFA.

---

## 8. Contrato de integración con el módulo RAG

El orquestador depende solo de esta interfaz (`asistente/rag/interfaz.py`):

```python
@dataclass(frozen=True)
class Fragmento:
    texto: str
    documento: str            # nombre oficial del documento
    pagina: int | None = None
    articulo: str | None = None   # "Art. 44", "Art. 15 par. 1"…
    puntaje: float = 0.0

class Recuperador(Protocol):
    def buscar(self, consulta: str, k: int = 4) -> list[Fragmento]: ...
```

El pipeline vectorial (`asistente/rag/vectorial.py`, desarrollado por Juan José Arias) implementa este
contrato con `crear_recuperador(config)`: `crear_sistema()` lo detecta automáticamente, le pasa la
configuración si la fábrica la acepta y muestra en la interfaz la descripción del recuperador ("FAISS híbrido ·
multilingual-e5-small"). Se puede apuntar `ASISTENTE_RAG` a otro módulo; si no existe o falla, se usa el
recuperador léxico BM25 de respaldo (`rag/lexico.py`). El orquestador no tuvo que modificarse para la
integración.

Notas para el pipeline RAG:

- El cronograma de sesiones del CFA es un PDF escaneado: el pipeline lo indexa con OCR, y sus fechas además
  están en la base de conocimiento estructurada.
- `config.NOMBRES_DOCUMENTOS` contiene el nombre oficial de cada PDF para que las citas coincidan con las
  fuentes de las reglas.

---

## 9. Pruebas y evaluación

**Pruebas automatizadas** (`python -m pytest`): 78 pruebas de estos módulos que pasan (8 del motor, 23 de
reglas institucionales, 42 del orquestador y 5 del cliente de Ollama), dentro de las 97 del repositorio.

| Archivo | Qué verifica |
|---|---|
| `test_motor.py` | Encadenamiento, refracción, prioridad, mundo abierto, reglas pendientes, referencias entre hechos, validaciones |
| `test_reglas_institucionales.py` | Los cuatro ejemplos de la propuesta, umbrales límite (PAPA 2.7/2.69, 66 créditos), todas las ventanas de cancelación, sesiones del CFA y ausencia de marcadores sin resolver en todas las conclusiones |
| `test_orquestador.py` | Extracción de datos, enrutamiento, aclaración de varios turnos, seguimiento, cambio de tema, límite de aclaraciones, LLM simulado con control de fechas, degradación sin LLM, prerrequisitos y porcentajes de la malla, consistencia malla–normativa y abandono de aclaraciones sin contaminar el perfil |
| `test_ollama.py` | Cliente HTTP contra un servidor que imita la API de Ollama (modelo encontrado/faltante, chat con `keep_alive` y `num_predict`, JSON, precalentamiento, servidor caído) |

**Evaluación de casos** (`python -m evaluacion.evaluar`): 25 consultas representativas (5 con diálogo de
varios turnos) sobre permanencia, reingreso, trabajo de grado, práctica, cancelaciones, carga mínima,
homologación, reservas, sesiones del CFA, malla curricular y preguntas normativas generales. Los casos de malla
(C23–C25) indican además en `"evidencia"` qué textos deben aparecer en los datos de referencia (por ejemplo,
los prerrequisitos de Formulación y Evaluación de Proyectos o "17 de 82" para Teoría de la Decisión).

| Métrica | Plantillas + FAISS híbrido (25 casos) | Ollama `qwen2.5:7b` + FAISS híbrido (22 casos) |
|---|---|---|
| Tema detectado correctamente | 100 % | 100 % |
| Ruta correcta (RAG / reglas / híbrida) | 100 % | 100 % |
| Reglas esperadas activadas | 100 % | 100 % |
| Datos de referencia esperados | 100 % | — |
| Casos completamente correctos | 25/25 | 22/22 |
| Tiempo medio por caso | ≈ 15 ms | ≈ 17,8 s |

La corrida con Ollama es la que registró Juan José antes de añadir los casos de malla y las optimizaciones de
latencia; falta repetirla con los 25 casos (`python -m evaluacion.evaluar --llm`).

La tabla completa está en `evaluacion/resultados.md`. Los casos los redactamos nosotros a partir de la
normativa, por lo que miden que el sistema implementa lo diseñado, no su desempeño ante redacciones reales de
estudiantes; conviene ampliarlos con preguntas reales antes de la sustentación.

---

## 10. Limitaciones y trabajo futuro

- Con `qwen2.5:7b` cada respuesta tardaba en promedio 17,8 s. El precalentamiento, `keep_alive` y el tope de
  tokens reducen la espera, pero no se ha vuelto a medir. Si sigue siendo lenta en el equipo de la
  demostración, se puede usar `qwen2.5:3b` o la redacción por plantillas (`ASISTENTE_USAR_LLM=0`).
- El tema `malla` se responde con datos de la base de conocimiento y no con reglas `SI–ENTONCES`, por lo que no
  produce traza de inferencia. Una extensión natural son reglas del tipo "SI no aprobó el prerrequisito
  ENTONCES no puede inscribir la asignatura" usando las asignaturas aprobadas del perfil.
- El extractor de datos usa expresiones regulares: cubre las formulaciones habituales, pero frases muy
  distintas pueden no reconocerse. En ese caso el agente pregunta el dato o se puede ingresar en el perfil.
- La base de conocimiento cubre 2026-2; para otro periodo hay que actualizar `calendario_2026_2.json` (y
  `malla_asi.json` si cambia el plan de estudios).
- Las excepciones de 2026-2 (Res. 30 y 102 de 2026) se informan como notas porque su texto no está en el
  repositorio de documentos.
