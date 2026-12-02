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

SISTEMA_CLASIFICADOR = """Clasifica la consulta de un estudiante universitario en uno o varios temas. \
Temas válidos: {temas}. Usa "general" si ninguno aplica.
Responde únicamente con JSON: {{"temas": ["..."], "caso_personal": true|false}}.
"caso_personal" es true cuando el estudiante pregunta por su propia situación."""


def bloque_evidencia(conclusiones: list[dict], fragmentos: list[dict], hechos_calendario: list[str]) -> str:
    partes = []
    if conclusiones:
        partes.append("CONCLUSIONES DEL SISTEMA EXPERTO:")
        partes += [f"[R:{c['regla']}] ({c['tipo']}) {c['mensaje']} Fuente: {c['fuente']}" for c in conclusiones]
    if hechos_calendario:
        partes.append("\nDATOS DEL CALENDARIO 2026-2:")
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
