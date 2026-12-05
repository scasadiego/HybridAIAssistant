"""
Calibra el umbral fuera de dominio del recuperador RAG sobre un conjunto independiente
de 60 consultas (30 dentro del dominio y 30 ajenas), disjunto de evaluacion/casos_rag.json.

Uso:  python -m evaluacion.calibrar_umbral
Genera evaluacion/calibracion_umbral.md con las estadísticas y matriz de confusión.
"""

from __future__ import annotations

import json
from pathlib import Path

from asistente import Configuracion
from asistente.rag.vectorial import crear_recuperador

DIRECTORIO = Path(__file__).parent


def _percentil(valores_ordenados: list[float], p: float) -> float:
    if not valores_ordenados:
        return 0.0
    pos = (len(valores_ordenados) - 1) * p
    lo = int(pos)
    hi = min(lo + 1, len(valores_ordenados) - 1)
    frac = pos - lo
    return valores_ordenados[lo] * (1 - frac) + valores_ordenados[hi] * frac


def calibrar(casos: list[dict], recuperador) -> dict:
    puntajes_dom: list[tuple[dict, float]] = []
    puntajes_ood: list[tuple[dict, float]] = []

    for caso in casos:
        puntaje = recuperador.puntaje_control_dominio(caso["consulta"])
        if caso["en_dominio"]:
            puntajes_dom.append((caso, puntaje))
        else:
            puntajes_ood.append((caso, puntaje))

    vals_dom = sorted(p for _, p in puntajes_dom)
    vals_ood = sorted(p for _, p in puntajes_ood)

    mejor_score = -1.0
    candidatos_optimos: list[float] = []
    n_dom = len(vals_dom) or 1
    n_ood = len(vals_ood) or 1

    paso = 0.001
    u = 0.750
    while u <= 0.9001:
        tpr = sum(1 for p in vals_dom if p >= u) / n_dom
        tnr = sum(1 for p in vals_ood if p < u) / n_ood
        bal_acc = (tpr + tnr) / 2.0
        if bal_acc > mejor_score + 1e-9:
            mejor_score = bal_acc
            candidatos_optimos = [round(u, 4)]
        elif abs(bal_acc - mejor_score) <= 1e-9:
            candidatos_optimos.append(round(u, 4))
        u += paso

    umbral_optimo = round((candidatos_optimos[0] + candidatos_optimos[-1]) / 2.0, 4)

    umbral_actual = recuperador.umbral_semantico
    tp = sum(1 for _, p in puntajes_dom if p >= umbral_actual)
    fn = len(puntajes_dom) - tp
    tn = sum(1 for _, p in puntajes_ood if p < umbral_actual)
    fp = len(puntajes_ood) - tn

    return {
        "n_dom": len(puntajes_dom),
        "n_ood": len(puntajes_ood),
        "dom_stats": {
            "min": vals_dom[0],
            "p10": _percentil(vals_dom, 0.10),
            "mediana": _percentil(vals_dom, 0.50),
            "p90": _percentil(vals_dom, 0.90),
            "max": vals_dom[-1],
        },
        "ood_stats": {
            "min": vals_ood[0],
            "p10": _percentil(vals_ood, 0.10),
            "mediana": _percentil(vals_ood, 0.50),
            "p90": _percentil(vals_ood, 0.90),
            "max": vals_ood[-1],
        },
        "margen_separacion": vals_dom[0] - vals_ood[-1],
        "rango_optimo": (candidatos_optimos[0], candidatos_optimos[-1]),
        "umbral_optimo": umbral_optimo,
        "mejor_exactitud_balanceada": mejor_score,
        "umbral_actual": umbral_actual,
        "matriz_actual": {"tp": tp, "fn": fn, "tn": tn, "fp": fp},
        "puntajes_dom": puntajes_dom,
        "puntajes_ood": puntajes_ood,
    }


def generar_informe(res: dict) -> str:
    ds, os_ = res["dom_stats"], res["ood_stats"]
    m = res["matriz_actual"]
    lineas = [
        "# Calibración independiente del umbral fuera de dominio",
        "",
        f"Conjunto independiente (`evaluacion/calibracion_umbral.json`): **{res['n_dom']} consultas del dominio** y **{res['n_ood']} consultas ajenas** (disjuntas de `casos_rag.json` y `casos.json`).",
        "",
        "| Grupo | n | Mín | P10 | Mediana | P90 | Máx |",
        "|---|---|---|---|---|---|---|",
        f"| En dominio | {res['n_dom']} | {ds['min']:.4f} | {ds['p10']:.4f} | {ds['mediana']:.4f} | {ds['p90']:.4f} | {ds['max']:.4f} |",
        f"| Fuera de dominio | {res['n_ood']} | {os_['min']:.4f} | {os_['p10']:.4f} | {os_['mediana']:.4f} | {os_['p90']:.4f} | {os_['max']:.4f} |",
        "",
        f"- **Brecha entre mínimo en dominio y máximo fuera de dominio:** `{res['margen_separacion']:+.4f}`",
        f"- **Rango óptimo de barrido:** `[{res['rango_optimo'][0]:.3f}, {res['rango_optimo'][1]:.3f}]` (exactitud balanceada: `{res['mejor_exactitud_balanceada']:.1%}`)",
        f"- **Punto medio recomendado:** `{res['umbral_optimo']:.4f}`",
        f"- **Umbral configurado actualmente (`ASISTENTE_UMBRAL_RAG`):** `{res['umbral_actual']:.4f}`",
        f"- **Matriz de confusión con el umbral actual ({res['umbral_actual']:.4f}):** TP={m['tp']}/{res['n_dom']}, FN={m['fn']}, TN={m['tn']}/{res['n_ood']}, FP={m['fp']}",
        "",
        "## Casos límite más cercanos al umbral",
        "",
        "### Menores puntajes en dominio (5 más bajos)",
        "| ID | Consulta | Puntaje control |",
        "|---|---|---|",
    ]
    for caso, p in sorted(res["puntajes_dom"], key=lambda x: x[1])[:5]:
        lineas.append(f"| {caso['id']} | {caso['consulta']} | {p:.4f} |")

    lineas += [
        "",
        "### Mayores puntajes fuera de dominio (5 más altos)",
        "| ID | Consulta | Puntaje control |",
        "|---|---|---|",
    ]
    for caso, p in sorted(res["puntajes_ood"], key=lambda x: -x[1])[:5]:
        lineas.append(f"| {caso['id']} | {caso['consulta']} | {p:.4f} |")

    errores_dom = [(c, p) for c, p in res["puntajes_dom"] if p < res["umbral_actual"]]
    errores_ood = [(c, p) for c, p in res["puntajes_ood"] if p >= res["umbral_actual"]]
    if errores_dom or errores_ood:
        lineas += ["", "### Errores con el umbral actual"]
        for c, p in errores_dom:
            lineas.append(f"- Falso negativo (`{c['id']}` = {p:.4f}): {c['consulta']}")
        for c, p in errores_ood:
            lineas.append(f"- Falso positivo (`{c['id']}` = {p:.4f}): {c['consulta']}")

    return "\n".join(lineas) + "\n"


def main() -> None:
    config = Configuracion()
    casos = json.loads((DIRECTORIO / "calibracion_umbral.json").read_text(encoding="utf-8"))
    rec = crear_recuperador(config)
    res = calibrar(casos, rec)
    texto = generar_informe(res)
    (DIRECTORIO / "calibracion_umbral.md").write_text(texto, encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()
