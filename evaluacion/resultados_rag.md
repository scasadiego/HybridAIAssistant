# Resultados de evaluación del módulo RAG

Comparativa sobre 28 consultas (18 normativas distribuidas en los 6 documentos oficiales y 10 fuera de dominio).

| Recuperador | Fragmentos | Hit@1 | Recall@4 | MRR | Cita exacta@4 | Rechazo fuera de dominio (n=10) | Latencia media |
|---|---|---|---|---|---|---|---|
| BM25 léxico por página (base) | 266 | 72.2% | 77.8% | 0.736 | 38.9% | 2/10 (20.0%) | 0.3 ms |
| FAISS híbrido · multilingual-e5-small (307 fragmentos) | 307 | 72.2% | 100.0% | 0.829 | 100.0% | 10/10 (100.0%) | 18.3 ms |

## Detalle por consulta (FAISS híbrido estructural)

| ID | Consulta | Esperado | Top-1 recuperado | Rango | Cita exacta | Estado |
|---|---|---|---|---|---|---|
| R01 | ¿Qué dice el estatuto sobre las evaluaciones supletorias y cuándo se presentan? | Acuerdo 008 | Acuerdo 008 de 2008 (CSU) – Estatuto Estudiantil, Art. 28, pág. 8 | 1 | ✅ | ✅ |
| R02 | ¿Cuáles son las causales de pérdida de la calidad de estudiante por PAPA? | Acuerdo 008 | Acuerdo 008 de 2008 (CSU) – Estatuto Estudiantil, Art. 44, pág. 11 | 1 | ✅ | ✅ |
| R03 | ¿Cuántas veces se puede solicitar el reingreso después de perder la calidad de estudiante? | Acuerdo 008 | Solicitudes estudiantiles de pregrado (VRA, 24/03/2026), Trámite: Reingreso, pág. 3 | 2 | ✅ | ✅ |
| R04 | ¿Cuál es la carga académica mínima de créditos por semestre en pregrado? | Acuerdo 008 | Solicitudes estudiantiles de pregrado (VRA, 24/03/2026), Trámite: Autorización para cursar menos de la carga mínima, pág. 1 | 3 | ✅ | ✅ |
| R05 | ¿Cuántos créditos se pueden homologar o convalidar como máximo en el plan de estudios? | Acuerdo 008 | Acuerdo 008 de 2008 (CSU) – Estatuto Estudiantil, Art. 38, pág. 10 | 1 | ✅ | ✅ |
| R06 | ¿Cuántas reservas de cupo automáticas permite el estatuto estudiantil? | Acuerdo 008 | Acuerdo 008 de 2008 (CSU) – Estatuto Estudiantil, Art. 20, pág. 7 | 1 | ✅ | ✅ |
| R07 | ¿Cómo funciona la cancelación de asignaturas y el reintegro de créditos? | Acuerdo 008 | Solicitudes estudiantiles de pregrado (VRA, 24/03/2026), Trámite: Cancelación asignaturas antes de finalizar la segunda semana del periodo académico, pág. 1 | 3 | ✅ | ✅ |
| R08 | ¿Qué modalidades de Trabajo de Grado existen para pregrado en la universidad? | Acuerdo 026 | Solicitudes estudiantiles de pregrado (VRA, 24/03/2026), Trámite: Registro Trabajo de Grado, pág. 3 | 2 | ✅ | ✅ |
| R09 | ¿Cuál es el rango de créditos de la asignatura Trabajo de Grado según el Acuerdo 026? | Acuerdo 026 | Acuerdo 026 de 2012 (CA) – Trabajo de Grado, Art. 4, pág. 2 | 1 | ✅ | ✅ |
| R10 | ¿En qué consiste la modalidad de asignaturas de posgrado como Trabajo de Grado? | Acuerdo 026 | Acuerdo 026 de 2012 (CA) – Trabajo de Grado, Art. 18, pág. 3 | 1 | ✅ | ✅ |
| R11 | ¿Cuántos créditos totales y por componente tiene Administración de Sistemas Informáticos en el PEP? | PEP | PEP – Administración de Sistemas Informáticos, Secc. C.2.2, pág. 15 | 4 | ✅ | ✅ |
| R12 | ¿Cuáles son los prerrequisitos de Práctica Profesional y Trabajo de Grado en el plan ASI? | PEP | PEP – Administración de Sistemas Informáticos, Secc. C.2.4, pág. 19 | 1 | ✅ | ✅ |
| R13 | ¿Cuál es la misión, objetivos o perfil del egresado de Administración de Sistemas Informáticos? | PEP | PEP – Administración de Sistemas Informáticos, Secc. B.2, pág. 10 | 1 | ✅ | ✅ |
| R14 | ¿Hasta qué fecha hay plazo para solicitar traslado o doble titulación en 2026? | Acuerdo 004 | Acuerdo 004 de 2026 (Consejo de Sede Manizales) – Calendario 2026, Art. 3, pág. 3 | 1 | ✅ | ✅ |
| R15 | ¿Cuándo inician y finalizan las clases del segundo periodo académico de 2026 en Manizales? | Acuerdo 004 | Acuerdo 004 de 2026 (Consejo de Sede Manizales) – Calendario 2026, Art. 3, pág. 3 | 1 | ✅ | ✅ |
| R16 | ¿Qué documentación se requiere para tramitar una cancelación de periodo académico o fuerza mayor? | Solicitudes estudiantiles | Solicitudes estudiantiles de pregrado (VRA, 24/03/2026), Trámite: Cancelación de período académico, pág. 1 | 1 | ✅ | ✅ |
| R17 | ¿Ante quién se radican los trámites de homologación o convalidación de asignaturas? | Solicitudes estudiantiles | Solicitudes estudiantiles de pregrado (VRA, 24/03/2026), Trámite: Homologación y convalidación de asignaturas, pág. 2 | 1 | ✅ | ✅ |
| R18 | ¿Qué fechas tienen las sesiones del Consejo de Facultad de Administración en el segundo semestre de 2026? | CFA | Cronograma de sesiones del CFA 2026-2, Sesiones CFA 2026-2, pág. 1 | 1 | ✅ | ✅ |
| R19 | ¿Cómo preparar una bandeja paisa tradicional con chicharrón y frijoles? | (fuera de dominio) | — (rechazado) | — | — | ✅ |
| R20 | ¿Quién ganó la copa mundial de fútbol en 2022 y cuál fue el marcador? | (fuera de dominio) | — (rechazado) | — | — | ✅ |
| R21 | Dame una receta fácil de arroz con pollo y ensalada fresca | (fuera de dominio) | — (rechazado) | — | — | ✅ |
| R22 | ¿Cuál es la distancia de la Tierra a Marte en kilómetros? | (fuera de dominio) | — (rechazado) | — | — | ✅ |
| R23 | Según el artículo 20, ¿cómo se prepara un sancocho trifásico? | (fuera de dominio) | — (rechazado) | — | — | ✅ |
| R24 | Acuerdo 004 historia de la independencia de Colombia | (fuera de dominio) | — (rechazado) | — | — | ✅ |
| R25 | ¿Qué series de ciencia ficción son buenas para ver este fin de semana? | (fuera de dominio) | — (rechazado) | — | — | ✅ |
| R26 | ¿Cómo configurar un servidor DNS local en Ubuntu? | (fuera de dominio) | — (rechazado) | — | — | ✅ |
| R27 | ¿Cuántos planetas tiene el sistema solar y cuáles son rocosos? | (fuera de dominio) | — (rechazado) | — | — | ✅ |
| R28 | Explícame las reglas básicas del ajedrez y el enroque | (fuera de dominio) | — (rechazado) | — | — | ✅ |
