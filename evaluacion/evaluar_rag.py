"""
Evalúa y compara el recuperador RAG vectorial (FAISS + embeddings multilingües)
frente al recuperador léxico BM25 de respaldo.

Uso:  python -m evaluacion.evaluar_rag
Genera evaluacion/resultados_rag.md con las métricas comparativas.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from asistente import Configuracion
from asistente.config import NOMBRES_DOCUMENTOS
from asistente.rag.interfaz import Fragmento, Recuperador
from asistente.rag.lexico import RecuperadorLexico, normalizar
from asistente.rag.vectorial import crear_recuperador

DIRECTORIO = Path(__file__).parent


def _coincide_fragmento(frag: Fragmento, caso: dict) -> bool:
    if caso["doc_esperado"] not in frag.documento:
        return False
    texto_norm = normalizar(frag.texto)
    palabras = [normalizar(p) for p in caso.get("palabras_esperadas", [])]
    return not palabras or any(p in texto_norm for p in palabras)


def _coincide_cita(frag: Fragmento, caso: dict) -> bool:
    if caso["doc_esperado"] not in frag.documento:
        return False
    citas = caso.get("citas_esperadas", [])
    if not citas or not frag.articulo:
        return False
    return any(frag.articulo.startswith(c) for c in citas)


def evaluar_recuperador(nombre: str, recuperador: Recuperador, casos: list[dict], k: int = 4) -> dict:
    en_dominio = [c for c in casos if not c["fuera_dominio"]]
    fuera_dominio = [c for c in casos if c["fuera_dominio"]]

    hits_1 = 0
    recalls_k = 0
    mrr_sum = 0.0
    citas_aplicables = 0
    citas_ok = 0
    rechazos_ok = 0
    tiempos_ms: list[float] = []
    detalles: list[dict] = []

    for caso in en_dominio:
        t0 = time.perf_counter()
        frags = recuperador.buscar(caso["consulta"], k=k)
        dt_ms = (time.perf_counter() - t0) * 1000
        tiempos_ms.append(dt_ms)

        rango = next((i for i, f in enumerate(frags, start=1) if _coincide_fragmento(f, caso)), None)
        hit1 = rango == 1
        rec_k = rango is not None
        hits_1 += int(hit1)
        recalls_k += int(rec_k)
        mrr_sum += (1.0 / rango) if rango else 0.0

        cita_ok = None
        if caso.get("citas_esperadas"):
            citas_aplicables += 1
            cita_ok = any(_coincide_cita(f, caso) for f in frags)
            citas_ok += int(cita_ok)

        detalles.append({
            "id": caso["id"],
            "consulta": caso["consulta"],
            "doc_esperado": caso["doc_esperado"],
            "top1": frags[0].cita() if frags else "—",
            "rango": rango,
            "hit1": hit1,
            "recall_k": rec_k,
            "cita_ok": cita_ok,
            "ms": dt_ms,
        })

    for caso in fuera_dominio:
        t0 = time.perf_counter()
        frags = recuperador.buscar(caso["consulta"], k=k)
        tiempos_ms.append((time.perf_counter() - t0) * 1000)
        rechazado = len(frags) == 0
        rechazos_ok += int(rechazado)
        detalles.append({
            "id": caso["id"],
            "consulta": caso["consulta"],
            "doc_esperado": "(fuera de dominio)",
            "top1": "— (rechazado)" if rechazado else frags[0].cita(),
            "rango": None,
            "hit1": rechazado,
            "recall_k": rechazado,
            "cita_ok": None,
            "ms": tiempos_ms[-1],
        })

    n_dom = len(en_dominio) or 1
    n_ood = len(fuera_dominio) or 1
    return {
        "nombre": nombre,
        "fragmentos": len(getattr(recuperador, "fragmentos", [])),
        "hit1": hits_1 / n_dom,
        "recall_k": recalls_k / n_dom,
        "mrr": mrr_sum / n_dom,
        "cita_exacta": citas_ok / (citas_aplicables or 1),
        "rechazo_ood": rechazos_ok / n_ood,
        "rechazos_ok": rechazos_ok,
        "n_dom": len(en_dominio),
        "n_ood": len(fuera_dominio),
        "ms_medio": sum(tiempos_ms) / (len(tiempos_ms) or 1),
        "detalles": detalles,
    }


def generar_informe(res_bm25: dict, res_faiss: dict, k: int = 4) -> str:
    n_dom = res_faiss["n_dom"]
    n_ood = res_faiss["n_ood"]
    total = n_dom + n_ood
    lineas = [
        "# Resultados de evaluación del módulo RAG",
        "",
        f"Comparativa sobre {total} consultas ({n_dom} normativas distribuidas en los 6 documentos oficiales y {n_ood} fuera de dominio).",
        "",
        f"| Recuperador | Fragmentos | Hit@1 | Recall@{k} | MRR | Cita exacta@{k} | Rechazo fuera de dominio (n={n_ood}) | Latencia media |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in (res_bm25, res_faiss):
        lineas.append(
            f"| {r['nombre']} | {r['fragmentos']} | {r['hit1']:.1%} | {r['recall_k']:.1%} | "
            f"{r['mrr']:.3f} | {r['cita_exacta']:.1%} | {r['rechazos_ok']}/{r['n_ood']} ({r['rechazo_ood']:.1%}) | {r['ms_medio']:.1f} ms |"
        )

    lineas += [
        "",
        "## Detalle por consulta (FAISS híbrido estructural)",
        "",
        "| ID | Consulta | Esperado | Top-1 recuperado | Rango | Cita exacta | Estado |",
        "|---|---|---|---|---|---|---|",
    ]
    for d in res_faiss["detalles"]:
        rango_txt = str(d["rango"]) if d["rango"] is not None else "—"
        cita_txt = "—" if d["cita_ok"] is None else ("✅" if d["cita_ok"] else "❌")
        ok = "✅" if d["recall_k"] else "❌"
        lineas.append(
            f"| {d['id']} | {d['consulta']} | {d['doc_esperado']} | {d['top1']} | {rango_txt} | {cita_txt} | {ok} |"
        )
    return "\n".join(lineas) + "\n"


def main() -> None:
    config = Configuracion()
    casos = json.loads((DIRECTORIO / "casos_rag.json").read_text(encoding="utf-8"))

    bm25 = RecuperadorLexico.desde_pdfs(config.directorio_documentos, NOMBRES_DOCUMENTOS)
    faiss_rec = crear_recuperador(config)
    # Calentamiento breve del codificador para medir latencia en régimen estable
    faiss_rec.buscar("calentamiento", k=1)

    res_bm25 = evaluar_recuperador("BM25 léxico por página (base)", bm25, casos, k=4)
    res_faiss = evaluar_recuperador(faiss_rec.descripcion, faiss_rec, casos, k=4)

    informe = generar_informe(res_bm25, res_faiss, k=4)
    (DIRECTORIO / "resultados_rag.md").write_text(informe, encoding="utf-8")
    print(informe)


if __name__ == "__main__":
    main()
