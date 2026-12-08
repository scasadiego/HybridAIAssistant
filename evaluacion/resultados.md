# Resultados de la evaluación

- Casos: 25 (5 con aclaración multiturno)
- Recuperador: FAISS híbrido · multilingual-e5-small (307 fragmentos)
- Redacción: LLM local (qwen2.5:7b)
- Enrutamiento correcto (tema): 100%
- Ruta correcta (RAG / reglas / híbrida): 100%
- Reglas esperadas activadas: 100%
- Datos de referencia esperados presentes: 100%
- Casos completamente correctos: 25/25
- Tiempo medio por caso: 14572 ms

| Caso | Consulta | Ruta | Reglas esperadas | Reglas disparadas | Resultado |
|---|---|---|---|---|---|
| C01 | Tengo un PAPA de 2.8, ¿pierdo la calidad de estudiante? → no | hibrido | PER-01, REI-01 | PER-01, REI-01, REI-05 | ✅ |
| C02 | Mi PAPA es 3.4, ¿estoy en riesgo de perder la calidad? | hibrido | PER-02 | PER-02 | ✅ |
| C03 | Quiero pedir reingreso → PAPA 2.75 y nunca he tenido reingreso | hibrido | REI-01, REI-04 | REI-00, PER-01, REI-01, REI-04 | ✅ |
| C04 | ¿Puedo solicitar reingreso? Mi PAPA es 2.5 y no he tenido reingresos previos | hibrido | REI-02 | REI-00, PER-01, REI-02 | ✅ |
| C05 | ¿Puedo inscribir trabajo de grado? → 50 créditos del componente profesional → sí | hibrido | TG-02 | TG-01, TG-02, TG-05, TG-07 | ✅ |
| C06 | Llevo 70 créditos del componente profesional y ya aprobé Metodología, ¿puedo inscribir trabajo de grado? | hibrido | TG-06, TG-09 | TG-01, TG-03, TG-05, TG-06, TG-09 | ✅ |
| C07 | Tengo 70 créditos del componente profesional pero no he aprobado metodología, ¿puedo hacer la tesis? | hibrido | TG-04, TG-08 | TG-01, TG-03, TG-04, TG-08 | ✅ |
| C08 | ¿Puedo inscribir la práctica profesional? tengo 60 créditos del componente profesional | hibrido | PRA-02 | PRA-01, PRA-02 | ✅ |
| C09 | ¿Hasta cuándo puedo cancelar una materia? | hibrido | CAN-03, CAN-04, CFA-01 | CAN-03, CAN-04, CFA-01 | ✅ |
| C10 | ¿Puedo cancelar una asignatura? | hibrido | CAN-02 | CAN-02 | ✅ |
| C11 | Tengo 12 créditos inscritos y quiero cancelar una materia de 4 créditos | hibrido | CAN-02, CAN-08 | CAN-06, CAN-02, CAN-08 | ✅ |
| C12 | ¿Ya no puedo cancelar materias? | hibrido | CAN-05 | CAN-03, CAN-05 | ✅ |
| C13 | Necesito cancelar el semestre por una enfermedad | hibrido | CPE-01, CFA-01 | CPE-01, CFA-01 | ✅ |
| C14 | Tengo 8 créditos inscritos y no tengo aval del consejo, ¿qué debo hacer? | hibrido | CAR-01, CAR-04, CFA-01 | CAR-01, CAR-04, CFA-01 | ✅ |
| C15 | Quiero inscribir menos de 10 créditos → 7 → no | hibrido | CAR-01, CAR-05 | CAR-01, CAR-05, CFA-01 | ✅ |
| C16 | Quiero homologar 90 créditos de otra universidad | hibrido | HOM-02, HOM-04 | HOM-01, HOM-02, HOM-04 | ✅ |
| C17 | Ya usé dos reservas de cupo, ¿puedo pedir otra? | hibrido | RES-02, CFA-01 | RES-02, RES-03, CFA-01 | ✅ |
| C18 | ¿Cuándo es la próxima sesión del consejo de facultad? | hibrido | CFA-01 | CFA-01 | ✅ |
| C19 | ¿Cuál es el plazo para solicitar traslado? | rag | — | — | ✅ |
| C20 | ¿Qué dice el estatuto sobre las evaluaciones supletorias? | rag | — | — | ✅ |
| C21 | ¿Qué PAPA mínimo exige el estatuto para no perder la calidad de estudiante? | rag | — | — | ✅ |
| C22 | ¿Qué plazos están abiertos? | rag | — | — | ✅ |
| C23 | ¿Qué materias tengo que pasar para poder ver Formulación y Evaluación de Proyectos? | rag | — | — | ✅ |
| C24 | ¿A qué porcentaje puedo ver Teoría de la Decisión y Aprendizaje? | rag | — | — | ✅ |
| C25 | Quiero inscribir menos de 10 créditos → ¿Qué prerrequisitos tiene Estadística 1? | rag | — | — | ✅ |
