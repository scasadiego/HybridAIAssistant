"""Segmentación estructural de documentos normativos respetando artículos, parágrafos y secciones."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .extraccion import DocumentoExtraido
from .interfaz import Fragmento

PATRON_ARTICULO = re.compile(r"(?m)^[ \t]*(?:ART[IÍ]CULO|Art[ií]culo)\s+(\d+)\s*[°º.\-:]")
PATRON_PARAGRAFO = re.compile(
    r"(?m)^[ \t]*(?:PAR[ÁA]GRAFO|Par[áa]grafo)(?:\s+(TRANSITORIO|[ÚU]NICO|\d+))?\s*[°º.\-:]?"
)
PATRON_CAPITULO = re.compile(
    r"(?m)^[ \t]*(?:CAP[IÍ]TULO|T[IÍ]TULO)\s+[IVXLC\d]+[^\n]*$"
)
PATRON_NOTA_VIGENCIA = re.compile(
    r"(?m)^[ \t]*Notas?\s+de\s+vigencia\b[^\n]*",
    re.IGNORECASE,
)
PATRON_TRAMITE = re.compile(r"(?m)^TRÁMITE:\s*(.+)$")
PATRON_SECCION_PEP = re.compile(
    r"(?m)^[ \t]*([A-Z](?:\.\d+)+\.?|[A-Z]\.)\s+(?!.*\s\d{1,3}$)[A-ZÁÉÍÓÚÜÑ][^\n]{3,90}$"
)
PATRON_SECCION_NUM = re.compile(
    r"(?m)^[ \t]*(\d+\.\d+(?:\.\d+)?)\s+(?!.*\s\d{1,3}$)[A-ZÁÉÍÓÚÜÑ][^\n]{3,80}$"
)
_CIERRES_NO_CAPITULO = ("PUBLÍQUESE", "PUBLIQUESE", "COMUNÍQUESE", "COMUNIQUESE", "CÚMPLASE", "CUMPLASE", "DADO EN")


@dataclass(frozen=True)
class _MapaPaginas:
    texto: str
    rangos: list[tuple[int, int, int]]  # (inicio_char, fin_char, num_pagina)

    def pagina_en(self, pos: int) -> int | None:
        for inicio, fin, num in self.rangos:
            if inicio <= pos < fin:
                return num
        for inicio, fin, num in self.rangos:
            if pos <= fin:
                return num
        return self.rangos[-1][2] if self.rangos else None


def _unir_paginas(doc: DocumentoExtraido) -> _MapaPaginas:
    partes: list[str] = []
    rangos: list[tuple[int, int, int]] = []
    cursor = 0
    for pg in doc.paginas:
        limpio = pg.texto.strip()
        if not limpio:
            continue
        if partes:
            partes.append("\n\n")
            cursor += 2
        inicio = cursor
        partes.append(limpio)
        cursor += len(limpio)
        rangos.append((inicio, cursor, pg.numero))
    return _MapaPaginas("".join(partes), rangos)


def _es_documento_articulado(texto: str) -> list[re.Match[str]]:
    matches = list(PATRON_ARTICULO.finditer(texto))
    if len(matches) < 3:
        return []
    numeros = [int(m.group(1)) for m in matches]
    unicos_ratio = len(set(numeros)) / len(numeros)
    empieza_en_1 = 1 in numeros[:3]
    aparicion_temprana = matches[0].start() < max(len(texto) * 0.45, 2500)
    if empieza_en_1 and unicos_ratio >= 0.7 and aparicion_temprana:
        return matches
    return []


def _trocear_con_solapamiento(
    texto: str, max_chars: int = 1100, solapamiento: int = 150, prefijo: str = ""
) -> list[str]:
    texto = texto.strip()
    if not texto:
        return []
    limite = max_chars - (len(prefijo) + 1 if prefijo else 0)
    limite = max(limite, 300)
    if len(texto) <= limite:
        return [f"{prefijo}\n{texto}".strip() if prefijo else texto]

    trozos: list[str] = []
    inicio = 0
    n = len(texto)
    while inicio < n:
        fin = min(inicio + limite, n)
        if fin < n:
            corte = texto.rfind("\n\n", inicio + limite // 2, fin)
            if corte == -1:
                corte = texto.rfind("\n", inicio + limite // 2, fin)
            if corte == -1:
                corte = texto.rfind(". ", inicio + limite // 2, fin)
                if corte != -1:
                    corte += 1
            if corte == -1:
                corte = texto.rfind(" ", inicio + limite // 2, fin)
            if corte > inicio:
                fin = corte

        bloque = texto[inicio:fin].strip()
        if bloque:
            if prefijo and not bloque.startswith(prefijo):
                trozos.append(f"{prefijo}\n{bloque}")
            else:
                trozos.append(bloque)
        if fin >= n:
            break
        nuevo_inicio = max(fin - solapamiento, inicio + 1)
        salto = texto.find("\n", nuevo_inicio, fin)
        if salto != -1 and salto + 1 < fin:
            nuevo_inicio = salto + 1
        inicio = nuevo_inicio
    return trozos


def _resumen_articulo(texto_art: str, num: str) -> str:
    primera = next((l.strip() for l in texto_art.splitlines() if l.strip()), "")
    primera = re.sub(r"\s+", " ", primera)
    if len(primera) > 95:
        primera = primera[:92].rstrip() + "..."
    return f"[Art. {num}: {primera}]"


def _es_encabezado_jerarquico(linea: str) -> bool:
    if PATRON_CAPITULO.match(linea):
        return True
    if not (linea.isupper() and 4 <= len(linea) <= 100 and not linea.endswith(".")):
        return False
    return not any(linea.startswith(cierre) for cierre in _CIERRES_NO_CAPITULO)


def _separar_capitulo_final(bloque: str, es_ultimo: bool = False) -> tuple[str, str]:
    """Si un bloque termina con encabezados CAPÍTULO/TÍTULO del siguiente bloque, los separa."""
    if es_ultimo:
        return bloque.strip(), ""
    lineas = bloque.splitlines()
    cola: list[str] = []
    while lineas:
        ultima = lineas[-1].strip()
        if not ultima:
            lineas.pop()
            continue
        if _es_encabezado_jerarquico(ultima):
            cola.insert(0, lineas.pop())
        else:
            break
    return "\n".join(lineas).strip(), "\n".join(cola).strip()


def _actualizar_jerarquia(encabezado: str, capitulo_actual: str, seccion_actual: str) -> tuple[str, str]:
    for linea in encabezado.splitlines():
        limpia = linea.strip()
        if not limpia:
            continue
        if PATRON_CAPITULO.match(limpia):
            capitulo_actual = limpia
            seccion_actual = ""
        else:
            seccion_actual = limpia
    return capitulo_actual, seccion_actual


def _contexto_jerarquico(capitulo_actual: str, seccion_actual: str) -> str:
    partes = [p for p in (capitulo_actual, seccion_actual) if p]
    return f"[{' · '.join(partes)}]" if partes else ""


def _emitir_cuerpo_articulo(
    doc: DocumentoExtraido,
    mapa: _MapaPaginas,
    inicio: int,
    cuerpo_base: str,
    cuerpo_con_ctx: str,
    num: str,
    etiqueta: str,
    max_chars: int,
    solapamiento: int,
    min_chars: int,
    fragmentos: list[Fragmento],
) -> None:
    pagina_inicio = mapa.pagina_en(inicio)
    if len(cuerpo_con_ctx) <= max_chars:
        if len(cuerpo_con_ctx) >= min_chars:
            fragmentos.append(Fragmento(cuerpo_con_ctx, doc.documento, pagina_inicio, etiqueta))
        return

    pars = list(PATRON_PARAGRAFO.finditer(cuerpo_con_ctx))
    if pars:
        ctx = _resumen_articulo(cuerpo_base, num)
        parte_base = cuerpo_con_ctx[: pars[0].start()].strip()
        if len(parte_base) >= min_chars:
            for sub_i, trozo in enumerate(_trocear_con_solapamiento(parte_base, max_chars, solapamiento)):
                contenido = trozo if sub_i == 0 or trozo.startswith(ctx) else f"{ctx}\n{trozo}"
                if len(contenido) >= min_chars:
                    fragmentos.append(Fragmento(contenido, doc.documento, pagina_inicio, etiqueta))

        for p_idx, pm in enumerate(pars):
            p_ini = pm.start()
            p_fin = pars[p_idx + 1].start() if p_idx + 1 < len(pars) else len(cuerpo_con_ctx)
            texto_par = cuerpo_con_ctx[p_ini:p_fin].strip()
            if len(texto_par) < min_chars:
                continue
            suf = pm.group(1)
            if suf:
                etiq_par = f"Art. {num}, Par. {suf.title() if not suf.isdigit() else suf}"
            else:
                etiq_par = f"Art. {num}, Par."
            pag_par = mapa.pagina_en(inicio + max(0, p_ini - (len(cuerpo_con_ctx) - len(cuerpo_base))))
            for trozo in _trocear_con_solapamiento(texto_par, max_chars, solapamiento, prefijo=ctx):
                if len(trozo) >= min_chars:
                    fragmentos.append(Fragmento(trozo, doc.documento, pag_par, etiq_par))
    else:
        ctx = _resumen_articulo(cuerpo_base, num)
        for sub_i, trozo in enumerate(_trocear_con_solapamiento(cuerpo_con_ctx, max_chars, solapamiento)):
            contenido = trozo if sub_i == 0 or trozo.startswith(ctx) else f"{ctx}\n{trozo}"
            if len(contenido) >= min_chars:
                fragmentos.append(Fragmento(contenido, doc.documento, pagina_inicio, etiqueta))


def _segmentar_articulado(
    doc: DocumentoExtraido,
    mapa: _MapaPaginas,
    matches: list[re.Match[str]],
    max_chars: int,
    solapamiento: int,
    min_chars: int,
) -> list[Fragmento]:
    texto = mapa.texto
    fragmentos: list[Fragmento] = []

    preambulo = texto[: matches[0].start()].strip()
    preambulo_cuerpo, cap_inicial = _separar_capitulo_final(preambulo)
    if len(preambulo_cuerpo) >= min_chars:
        pag_pre = mapa.pagina_en(0)
        for trozo in _trocear_con_solapamiento(preambulo_cuerpo, max_chars, solapamiento):
            if len(trozo) >= min_chars:
                fragmentos.append(Fragmento(trozo, doc.documento, pag_pre, "Preámbulo"))

    capitulo_actual, seccion_actual = _actualizar_jerarquia(cap_inicial, "", "")
    for idx, match in enumerate(matches):
        inicio = match.start()
        fin = matches[idx + 1].start() if idx + 1 < len(matches) else len(texto)
        num = match.group(1)
        bloque_bruto = texto[inicio:fin].strip()
        es_ultimo = idx == len(matches) - 1
        cuerpo, siguiente_cap = _separar_capitulo_final(bloque_bruto, es_ultimo=es_ultimo)
        if not cuerpo:
            cuerpo = bloque_bruto
            siguiente_cap = ""

        contexto = _contexto_jerarquico(capitulo_actual, seccion_actual)
        cuerpo_con_ctx = f"{contexto}\n{cuerpo}".strip() if contexto else cuerpo
        etiqueta = f"Art. {num}"

        m_vig = PATRON_NOTA_VIGENCIA.search(cuerpo_con_ctx) if len(cuerpo_con_ctx) > max_chars else None
        if m_vig:
            parte_normativa = cuerpo_con_ctx[: m_vig.start()].strip()
            parte_vigencia = cuerpo_con_ctx[m_vig.start() :].strip()
            if len(parte_normativa) >= min_chars:
                _emitir_cuerpo_articulo(
                    doc,
                    mapa,
                    inicio,
                    cuerpo,
                    parte_normativa,
                    num,
                    etiqueta,
                    max_chars,
                    solapamiento,
                    min_chars,
                    fragmentos,
                )
            if len(parte_vigencia) >= min_chars:
                ctx_vig = _resumen_articulo(cuerpo, num)
                pag_vig = mapa.pagina_en(inicio + max(0, m_vig.start() - (len(cuerpo_con_ctx) - len(cuerpo))))
                for trozo in _trocear_con_solapamiento(parte_vigencia, max_chars, solapamiento, prefijo=ctx_vig):
                    if len(trozo) >= min_chars:
                        fragmentos.append(Fragmento(trozo, doc.documento, pag_vig, f"Art. {num}, Nota de vigencia"))
        else:
            _emitir_cuerpo_articulo(
                doc,
                mapa,
                inicio,
                cuerpo,
                cuerpo_con_ctx,
                num,
                etiqueta,
                max_chars,
                solapamiento,
                min_chars,
                fragmentos,
            )

        capitulo_actual, seccion_actual = _actualizar_jerarquia(siguiente_cap, capitulo_actual, seccion_actual)

    return fragmentos


def _etiqueta_tramite(titulo: str) -> str:
    limpio = re.sub(r"\s+", " ", titulo).strip()
    limpio = re.sub(r"\bde el 50%", "del 50%", limpio, flags=re.IGNORECASE)
    if len(limpio) > 100:
        corte = limpio.rfind(" ", 0, 99)
        limpio = limpio[: corte if corte > 50 else 99].rstrip(" ,;.") + "…"
    return f"Trámite: {limpio}"


def _encontrar_secciones(texto: str) -> list[tuple[int, str]]:
    tramites = [(m.start(), _etiqueta_tramite(m.group(1))) for m in PATRON_TRAMITE.finditer(texto)]
    if tramites:
        return tramites

    hallazgos: list[tuple[int, str]] = []
    for m in PATRON_SECCION_PEP.finditer(texto):
        codigo = m.group(1).strip().rstrip(".")
        hallazgos.append((m.start(), f"Secc. {codigo}"))
    if not hallazgos:
        for m in PATRON_SECCION_NUM.finditer(texto):
            hallazgos.append((m.start(), f"Secc. {m.group(1)}"))
    hallazgos.sort(key=lambda x: x[0])
    # Evitar encabezados casi adyacentes (menos de 40 caracteres entre sí, ej. título padre + subtítulo)
    filtrados: list[tuple[int, str]] = []
    for pos, etiq in hallazgos:
        if filtrados and pos - filtrados[-1][0] < 45:
            continue
        filtrados.append((pos, etiq))
    return filtrados


def _segmentar_secciones(
    doc: DocumentoExtraido,
    mapa: _MapaPaginas,
    max_chars: int,
    solapamiento: int,
    min_chars: int,
) -> list[Fragmento]:
    texto = mapa.texto
    if not texto:
        return []
    secciones = _encontrar_secciones(texto)
    etiqueta_defecto = "Sesiones CFA 2026-2" if "cfa" in doc.archivo.lower() else None

    bloques: list[tuple[int, str, str | None]] = []
    if not secciones:
        bloques.append((0, texto, etiqueta_defecto))
    else:
        if secciones[0][0] >= min_chars:
            bloques.append((0, texto[: secciones[0][0]].strip(), etiqueta_defecto))
        for idx, (pos, etiq) in enumerate(secciones):
            fin = secciones[idx + 1][0] if idx + 1 < len(secciones) else len(texto)
            contenido = texto[pos:fin].strip()
            if contenido:
                bloques.append((pos, contenido, etiq))

    fragmentos: list[Fragmento] = []
    for pos, bloque, etiq in bloques:
        if len(bloque) < min_chars:
            continue
        primera = next((l.strip() for l in bloque.splitlines() if l.strip()), "")
        prefijo = f"[{etiq}: {primera[:80]}]" if etiq and len(bloque) > max_chars else ""
        for sub_i, trozo in enumerate(_trocear_con_solapamiento(bloque, max_chars, solapamiento)):
            contenido = trozo if (sub_i == 0 or not prefijo) else f"{prefijo}\n{trozo}"
            if len(contenido) < min_chars:
                continue
            pos_rel = bloque.find(trozo[:40])
            pos_real = pos + (pos_rel if pos_rel >= 0 else 0)
            fragmentos.append(Fragmento(contenido, doc.documento, mapa.pagina_en(pos_real), etiq))
    return fragmentos


def segmentar_documento(
    doc: DocumentoExtraido,
    max_chars: int = 1100,
    solapamiento: int = 150,
    min_chars: int = 45,
) -> list[Fragmento]:
    """Divide un documento extraído en fragmentos respetando su estructura normativa."""
    mapa = _unir_paginas(doc)
    if not mapa.texto:
        return []
    matches = _es_documento_articulado(mapa.texto)
    if matches:
        return _segmentar_articulado(doc, mapa, matches, max_chars, solapamiento, min_chars)
    return _segmentar_secciones(doc, mapa, max_chars, solapamiento, min_chars)


def segmentar_documentos(
    docs: list[DocumentoExtraido],
    max_chars: int = 1100,
    solapamiento: int = 150,
    min_chars: int = 45,
) -> list[Fragmento]:
    """Segmenta una colección de documentos extraídos manteniendo su orden."""
    salida: list[Fragmento] = []
    for doc in docs:
        salida.extend(segmentar_documento(doc, max_chars=max_chars, solapamiento=solapamiento, min_chars=min_chars))
    return salida
