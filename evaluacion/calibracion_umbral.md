# Calibración independiente del umbral fuera de dominio

Conjunto independiente (`evaluacion/calibracion_umbral.json`): **30 consultas del dominio** y **30 consultas ajenas** (disjuntas de `casos_rag.json` y `casos.json`).

| Grupo | n | Mín | P10 | Mediana | P90 | Máx |
|---|---|---|---|---|---|---|
| En dominio | 30 | 0.8441 | 0.8551 | 0.8847 | 0.9034 | 0.9160 |
| Fuera de dominio | 30 | 0.7466 | 0.7616 | 0.7977 | 0.8218 | 0.8351 |

- **Brecha entre mínimo en dominio y máximo fuera de dominio:** `+0.0090`
- **Rango óptimo de barrido:** `[0.836, 0.844]` (exactitud balanceada: `100.0%`)
- **Punto medio recomendado:** `0.8400`
- **Umbral configurado actualmente (`ASISTENTE_UMBRAL_RAG`):** `0.8400`
- **Matriz de confusión con el umbral actual (0.8400):** TP=30/30, FN=0, TN=30/30, FP=0

## Casos límite más cercanos al umbral

### Menores puntajes en dominio (5 más bajos)
| ID | Consulta | Puntaje control |
|---|---|---|
| D04 | ¿me pueden sacar de la carrera por promedio bajo? | 0.8441 |
| D24 | ¿qué dice el reglamento sobre el fraude académico o sanciones disciplinarias? | 0.8478 |
| D07 | ¿cómo reclamo una nota con el profesor? | 0.8529 |
| D10 | ¿puedo ver materias de maestría como opción de grado? | 0.8553 |
| D13 | ¿qué pasa si me quedo sin cupo de créditos? | 0.8630 |

### Mayores puntajes fuera de dominio (5 más altos)
| ID | Consulta | Puntaje control |
|---|---|---|
| F08 | ¿cuál es el mejor celular calidad precio en 2026? | 0.8351 |
| F15 | ¿cuánto cuesta el pasaje de cable aéreo en Manizales? | 0.8307 |
| F07 | explícame cómo funciona el cambio climático | 0.8260 |
| F16 | ¿qué es el descenso de gradiente estocástico en redes neuronales? | 0.8214 |
| F14 | ¿cómo implementar quicksort en Python? | 0.8207 |
