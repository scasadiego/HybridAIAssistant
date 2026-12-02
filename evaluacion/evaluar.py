"""
Evalúa el orquestador y el sistema experto sobre casos de prueba representativos.

Uso:  python -m evaluacion.evaluar [--llm]
Genera evaluacion/resultados.md con la tabla de resultados.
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
    filas = []
    for caso in casos:
        estado = EstadoConversacion()
        fecha = date.fromisoformat(caso["fecha"])
        inicio = time.perf_counter()
        for mensaje in caso["mensajes"]:
            r = sistema.agente.responder(mensaje, estado, fecha)
        segundos = time.perf_counter() - inicio
        disparadas = [p.regla_id for p in r.traza]
        filas.append({
            "id": caso["id"],
            "consulta": " → ".join(caso["mensajes"]),
            "turnos": len(caso["mensajes"]),
            "tema_ok": r.temas == caso["temas"],
            "modo_ok": r.modo == caso["modo"],
            "reglas_ok": set(caso["reglas"]) <= set(disparadas),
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
    exito = sum(f["tema_ok"] and f["modo_ok"] and f["reglas_ok"] for f in filas)
    lineas = [
        "# Resultados de la evaluación",
        "",
        f"- Casos: {n} ({sum(f['turnos'] > 1 for f in filas)} con aclaración multiturno)",
        f"- Recuperador: {recuperador}",
        f"- Redacción: {filas[0]['redactor']}",
        f"- Enrutamiento correcto (tema): {tasa('tema_ok'):.0%}",
        f"- Ruta correcta (RAG / reglas / híbrida): {tasa('modo_ok'):.0%}",
        f"- Reglas esperadas activadas: {tasa('reglas_ok'):.0%}",
        f"- Casos completamente correctos: {exito}/{n}",
        f"- Tiempo medio por caso: {sum(f['segundos'] for f in filas) / n * 1000:.0f} ms",
        "",
        "| Caso | Consulta | Ruta | Reglas esperadas | Reglas disparadas | Resultado |",
        "|---|---|---|---|---|---|",
    ]
    for f in filas:
        ok = "✅" if f["tema_ok"] and f["modo_ok"] and f["reglas_ok"] else "❌"
        lineas.append(f"| {f['id']} | {f['consulta']} | {f['modo']} | {', '.join(f['esperadas']) or '—'} | "
                      f"{', '.join(f['disparadas']) or '—'} | {ok} |")
    return "\n".join(lineas) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--llm", action="store_true", help="Redactar con el LLM local si está disponible")
    args = parser.parse_args()
    filas, recuperador = evaluar(args.llm)
    texto = informe(filas, recuperador)
    (DIRECTORIO / "resultados.md").write_text(texto, encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()
