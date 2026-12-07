"""
Evalúa el orquestador y el sistema experto sobre casos de prueba representativos.

Uso:  python -m evaluacion.evaluar [--llm] [--salida RUTA]
Genera evaluacion/resultados.md (o RUTA) con la tabla de resultados.
Un caso puede listar en "evidencia" textos que deben aparecer en los datos de referencia (p. ej. la malla).
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import date
from pathlib import Path

from asistente import Configuracion, EstadoConversacion, crear_sistema

DIRECTORIO = Path(__file__).parent


def evaluar(usar_llm: bool) -> list[dict]:
    config = Configuracion(usar_llm=usar_llm)
    sistema = crear_sistema(config)
    casos = json.loads((DIRECTORIO / "casos.json").read_text(encoding="utf-8"))
    if usar_llm:
        sistema.agente.llm.precalentar()  # la carga del modelo no se cuenta como tiempo de respuesta
    filas = []
    for caso in casos:
        estado = EstadoConversacion()
        fecha = date.fromisoformat(caso["fecha"])
        inicio = time.perf_counter()
        for mensaje in caso["mensajes"]:
            r = sistema.agente.responder(mensaje, estado, fecha)
        segundos = time.perf_counter() - inicio
        disparadas = [p.regla_id for p in r.traza]
        evidencia = " ".join(r.datos_referencia)
        filas.append({
            "id": caso["id"],
            "consulta": " → ".join(caso["mensajes"]),
            "turnos": len(caso["mensajes"]),
            "tema_ok": r.temas == caso["temas"],
            "modo_ok": r.modo == caso["modo"],
            "reglas_ok": set(caso["reglas"]) <= set(disparadas),
            "evidencia_ok": all(t in evidencia for t in caso.get("evidencia", [])),
            "modo": r.modo,
            "disparadas": disparadas,
            "esperadas": caso["reglas"],
            "redactor": r.redactor,
            "segundos": segundos,
        })
    return filas, sistema.descripcion_recuperador


def informe(filas: list[dict], recuperador: str) -> str:
    n = len(filas)
    tasa = lambda clave: sum(f[clave] for f in filas) / n
    correcto = lambda f: f["tema_ok"] and f["modo_ok"] and f["reglas_ok"] and f["evidencia_ok"]
    exito = sum(correcto(f) for f in filas)
    lineas = [
        "# Resultados de la evaluación",
        "",
        f"- Casos: {n} ({sum(f['turnos'] > 1 for f in filas)} con aclaración multiturno)",
        f"- Recuperador: {recuperador}",
        f"- Redacción: {filas[0]['redactor']}",
        f"- Enrutamiento correcto (tema): {tasa('tema_ok'):.0%}",
        f"- Ruta correcta (RAG / reglas / híbrida): {tasa('modo_ok'):.0%}",
        f"- Reglas esperadas activadas: {tasa('reglas_ok'):.0%}",
        f"- Datos de referencia esperados presentes: {tasa('evidencia_ok'):.0%}",
        f"- Casos completamente correctos: {exito}/{n}",
        f"- Tiempo medio por caso: {sum(f['segundos'] for f in filas) / n * 1000:.0f} ms",
        "",
        "| Caso | Consulta | Ruta | Reglas esperadas | Reglas disparadas | Resultado |",
        "|---|---|---|---|---|---|",
    ]
    for f in filas:
        ok = "✅" if correcto(f) else "❌"
        lineas.append(f"| {f['id']} | {f['consulta']} | {f['modo']} | {', '.join(f['esperadas']) or '—'} | "
                      f"{', '.join(f['disparadas']) or '—'} | {ok} |")
    return "\n".join(lineas) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--llm", action="store_true", help="Redactar con el LLM local si está disponible")
    parser.add_argument("--salida", type=Path, default=DIRECTORIO / "resultados.md", help="Archivo de resultados")
    args = parser.parse_args()
    filas, recuperador = evaluar(args.llm)
    texto = informe(filas, recuperador)
    args.salida.write_text(texto, encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()
