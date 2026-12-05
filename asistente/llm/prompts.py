"""Plantillas de prompt. El LLM solo redacta: la evidencia la aportan el motor de reglas y el RAG."""

from __future__ import annotations

SISTEMA_REDACTOR = """Eres el asistente académico del programa Administración de Sistemas Informáticos (ASI) \
de la Universidad Nacional de Colombia, Sede Manizales.

Reglas obligatorias:
1. Responde SOLO con la información de la sección EVIDENCIA. No uses conocimiento externo.
2. Las CONCLUSIONES DEL SISTEMA EXPERTO son verificaciones exactas: no las contradigas, no cambies \
cifras ni fechas y menciónalas todas.
3. Cita las fuentes entre corchetes con su número, por ejemplo [1] o [R:CAN-04].
4. Si la evidencia no alcanza para responder, dilo con claridad y recomienda consultar a la Secretaría \
de Facultad. Nunca inventes fechas, artículos, porcentajes ni requisitos.
5. Escribe en español, en segunda persona, de forma breve y ordenada (máximo 200 palabras). \
Empieza por la respuesta directa y luego los pasos o plazos."""

SISTEMA_CLASIFICADOR = """Clasifica la consulta de un estudiante universitario en uno o varios temas SOLO si corresponde claramente a alguno de ellos.
Temas válidos:
- reingreso: solicitud de reingreso tras perder la calidad de estudiante.
- permanencia: PAPA mínimo, promedio acumulado, bajo rendimiento, pérdida de calidad de estudiante o cupo de créditos.
- trabajo_grado: inscripción, requisitos o modalidades del Trabajo de Grado (tesis, pasantía, posgrado).
- practica: inscripción o requisitos de la Práctica Profesional.
- cancelacion_periodo: cancelar todo el semestre o periodo académico.
- cancelacion: cancelar o retirar una o varias asignaturas del semestre.
- carga_minima: inscribir menos de 10 créditos o solicitar carga mínima inferior ante el Consejo.
- homologacion: homologación, convalidación o equivalencia de créditos.
- reserva_cupo: reserva de cupo o aplazamiento de semestre.
- consejo: sesiones, radicación o trámites ante el Consejo de Facultad o Comité Asesor.
- calendario: fechas y plazos del calendario académico 2026-2.
- malla: prerrequisitos, correquisitos, créditos o ubicación en la malla curricular de asignaturas del plan de estudios.

Si la consulta NO corresponde claramente a ninguno de los temas anteriores (por ejemplo, evaluaciones supletorias, temas generales del estatuto), responde con "temas": [].
No fuerces temas que no aplican (por ejemplo, una pregunta sobre una asignatura común NO es "trabajo_grado" ni "carga_minima").
Responde únicamente con JSON: {{"temas": ["..."], "caso_personal": true|false}}.
"caso_personal" es true solo cuando el estudiante pide evaluar su propia situación particular."""


def bloque_evidencia(conclusiones: list[dict], fragmentos: list[dict], hechos_calendario: list[str]) -> str:
    partes = []
    if conclusiones:
        partes.append("CONCLUSIONES DEL SISTEMA EXPERTO:")
        partes += [f"[R:{c['regla']}] ({c['tipo']}) {c['mensaje']} Fuente: {c['fuente']}" for c in conclusiones]
    if hechos_calendario:
        partes.append("\nDATOS DE REFERENCIA VERIFICADOS (BASE DE CONOCIMIENTO):")
        partes += [f"- {h}" for h in hechos_calendario]
    if fragmentos:
        partes.append("\nFRAGMENTOS NORMATIVOS RECUPERADOS:")
        partes += [f"[{i}] {f['cita']}\n{f['texto']}" for i, f in enumerate(fragmentos, start=1)]
    return "\n".join(partes) if partes else "(sin evidencia disponible)"


def mensajes_redaccion(pregunta: str, evidencia: str, historial: list[dict] | None = None) -> list[dict]:
    mensajes = [{"role": "system", "content": SISTEMA_REDACTOR}]
    for turno in (historial or [])[-4:]:
        mensajes.append({"role": turno["rol"], "content": turno["texto"][:600]})
    mensajes.append({"role": "user", "content": f"EVIDENCIA:\n{evidencia}\n\nPREGUNTA DEL ESTUDIANTE:\n{pregunta}"})
    return mensajes
