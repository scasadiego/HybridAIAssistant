"""Interfaz web (Streamlit) del agente híbrido de reglamentos y trámites de ASI."""

from __future__ import annotations

from datetime import date

import streamlit as st

from asistente import EstadoConversacion, Respuesta, crear_sistema
from asistente.orquestador import DATOS, TEMAS_POR_ID
from asistente.sistema_experto import formatear_valor

st.set_page_config(page_title="Asistente ASI", page_icon="🎓", layout="wide")

ETIQUETA_MODO = {
    "hibrido": "Híbrido (reglas + RAG)",
    "reglas": "Sistema experto",
    "rag": "Recuperación documental (RAG)",
    "aclaracion": "Solicitud de datos",
}
ETIQUETA_TIPO = {"alerta": "🔴 Alerta", "no_cumple": "🟠 No cumple", "cumple": "🟢 Cumple",
                 "tramite": "🔵 Trámite", "info": "⚪ Información"}
EJEMPLOS = [
    "Tengo un PAPA de 2.8, ¿pierdo la calidad de estudiante?",
    "¿Puedo inscribir trabajo de grado? Llevo 60 créditos del componente profesional y ya aprobé Metodología",
    "¿Hasta cuándo puedo cancelar una materia?",
    "Tengo 8 créditos inscritos y no tengo aval del consejo, ¿qué debo hacer?",
    "¿Qué dice el estatuto sobre las evaluaciones supletorias?",
]


@st.cache_resource(show_spinner="Cargando base de conocimiento, reglas, índice documental y modelo de lenguaje…")
def obtener_sistema():
    sistema = crear_sistema()
    if sistema.config.usar_llm:
        sistema.agente.llm.precalentar()  # la primera pregunta no espera la carga del modelo
    return sistema


def estado() -> EstadoConversacion:
    if "estado" not in st.session_state:
        st.session_state.estado = EstadoConversacion()
        st.session_state.mensajes = []
    return st.session_state.estado


def panel_lateral(sistema) -> tuple[str, date]:
    agente = sistema.agente
    with st.sidebar:
        st.title("🎓 Asistente ASI")
        st.caption("Reglamentos y trámites académicos · UNAL Sede Manizales")
        vista = st.radio("Vista", ["Asistente", "Catálogo de reglas", "Calendario 2026-2"], label_visibility="collapsed")

        st.subheader("Componentes")
        llm = agente.llm.estado() if agente.llm else None
        if llm and llm.disponible and sistema.config.usar_llm:
            st.success(f"LLM local: {llm.modelo}", icon="🧠")
        else:
            st.warning(f"LLM no disponible: {llm.detalle if llm else 'desactivado'}. Se redacta con plantillas.", icon="⚠️")
        st.info(f"Recuperador: {sistema.descripcion_recuperador}", icon="📚")
        st.caption(f"Motor de inferencia: {len(agente.motor.reglas)} reglas · encadenamiento hacia adelante")

        fecha = st.date_input("Fecha de la consulta", value=sistema.config.fecha_consulta(), format="DD/MM/YYYY",
                              help="Las reglas de plazos se evalúan contra esta fecha.")
        perfil_estudiante()
        if st.button("Nueva conversación", use_container_width=True):
            estado().reiniciar(conservar_perfil=True)
            st.session_state.mensajes = []
            st.rerun()
    return vista, fecha


def perfil_estudiante():
    perfil = estado().perfil
    with st.expander("Perfil del estudiante", expanded=bool(perfil)):
        st.caption("Datos usados por el sistema experto. También se capturan desde el chat.")
        with st.form("perfil"):
            valores = {}
            for nombre, dato in DATOS.items():
                actual = perfil.get(nombre)
                if dato.tipo is bool:
                    opciones = ["Sin informar", "Sí", "No"]
                    idx = 0 if actual is None else (1 if actual else 2)
                    sel = st.selectbox(dato.etiqueta, opciones, index=idx)
                    valores[nombre] = None if sel == "Sin informar" else sel == "Sí"
                elif dato.tipo is float:
                    valores[nombre] = st.number_input(dato.etiqueta, min_value=0.0, max_value=5.0, step=0.1,
                                                      value=actual, format="%.2f", placeholder="Sin informar")
                else:
                    valores[nombre] = st.number_input(dato.etiqueta, min_value=0, max_value=int(dato.maximo), step=1,
                                                      value=actual, placeholder="Sin informar")
            c1, c2 = st.columns(2)
            guardar = c1.form_submit_button("Guardar", use_container_width=True)
            borrar = c2.form_submit_button("Borrar", use_container_width=True)
        if guardar:
            perfil.clear()
            perfil.update({k: v for k, v in valores.items() if v is not None})
            st.rerun()
        if borrar:
            perfil.clear()
            st.rerun()


def mostrar_conclusiones(r: Respuesta):
    for c in r.conclusiones:
        st.markdown(f"**{ETIQUETA_TIPO[c.tipo]}** · `{c.regla_id}`  \n{c.mensaje}  \n*Fuente: {c.fuente}*")


def mostrar_traza(r: Respuesta):
    if not r.traza:
        st.caption("No se ejecutó el motor de reglas en esta respuesta.")
    for paso in r.traza:
        with st.container(border=True):
            st.markdown(f"**Ciclo {paso.ciclo} · {paso.regla_id}** — {paso.regla_nombre}")
            st.markdown("SI " + "  \n**Y** ".join(f"`{c}`" for c in paso.condiciones))
            if paso.afirmaciones:
                st.markdown("ENTONCES " + ", ".join(f"`{k} = {formatear_valor(v)}`" for k, v in paso.afirmaciones.items()))
            if paso.conclusion:
                st.markdown(f"Concluye: {ETIQUETA_TIPO[paso.conclusion.tipo]}")
            if len(paso.conjunto_conflicto) > 1:
                st.caption("Conjunto de conflicto: " + ", ".join(paso.conjunto_conflicto))
    if r.pendientes:
        st.markdown("**Reglas no evaluadas por falta de datos**")
        for p in r.pendientes:
            st.caption(f"{p.regla_id} ({p.nombre}): falta {', '.join(p.faltantes)}")


def mostrar_fuentes(r: Respuesta):
    if r.datos_referencia:
        st.markdown("**Base de conocimiento estructurada**")
        for d in r.datos_referencia:
            st.markdown(f"- {d}")
    if r.fragmentos:
        st.markdown("**Fragmentos recuperados**")
        for i, f in enumerate(r.fragmentos, start=1):
            with st.expander(f"[{i}] {f.cita()} · puntaje {f.puntaje}"):
                st.text(f.texto)
    if not (r.datos_referencia or r.fragmentos or r.conclusiones):
        st.caption("Sin fuentes para esta respuesta.")


def panel_evidencia(r: Respuesta | None):
    st.subheader("Evidencia de la respuesta")
    if r is None:
        st.caption("Aquí verás las reglas activadas, la traza de inferencia y las fuentes citadas.")
        return
    temas = ", ".join(TEMAS_POR_ID[t].nombre for t in r.temas) or "general"
    st.caption(f"Ruta: **{ETIQUETA_MODO[r.modo]}** · Temas: {temas} · Redacción: {r.redactor}")
    for a in r.advertencias:
        st.warning(a, icon="⚠️")
    t1, t2, t3, t4 = st.tabs(["Conclusiones", "Traza", "Fuentes", "Datos"])
    with t1:
        if r.conclusiones:
            mostrar_conclusiones(r)
        else:
            st.caption("Sin conclusiones del sistema experto.")
    with t2:
        mostrar_traza(r)
    with t3:
        mostrar_fuentes(r)
    with t4:
        usados = {k: formatear_valor(v) for k, v in r.datos_usados.items()}
        if usados:
            st.json(usados)
        else:
            st.caption("Sin datos del estudiante.")
        if r.datos_faltantes:
            st.caption("Faltantes: " + ", ".join(DATOS[f].etiqueta for f in r.datos_faltantes))


def vista_asistente(sistema, fecha: date):
    mensajes = st.session_state.mensajes
    chat, evidencia = st.columns([3, 2], gap="large")

    pendiente = st.chat_input("Escribe tu consulta sobre reglamentos, trámites o fechas…")
    pendiente = pendiente or st.session_state.pop("ejemplo", None)
    if not mensajes and not pendiente:
        with chat:
            st.markdown("### ¿En qué te puedo ayudar?")
            st.caption("Respondo con base en el Estatuto Estudiantil, el Acuerdo de Trabajo de Grado, el PEP de ASI, "
                       "el calendario 2026 y el cronograma del Consejo de Facultad. Prueba con un ejemplo:")
            for i, ejemplo in enumerate(EJEMPLOS):
                if st.button(ejemplo, key=f"ej{i}", use_container_width=True):
                    st.session_state.ejemplo = ejemplo
                    st.rerun()

    with chat:
        for m in mensajes:
            with st.chat_message(m["rol"]):
                st.markdown(m["texto"])
                if m.get("respuesta"):
                    st.caption(ETIQUETA_MODO[m["respuesta"].modo])
        if pendiente:
            with st.chat_message("user"):
                st.markdown(pendiente)
            mensajes.append({"rol": "user", "texto": pendiente})
            with st.chat_message("assistant"):
                with st.spinner("Analizando la consulta…"):
                    r = sistema.agente.responder(pendiente, estado(), fecha)
                st.markdown(r.texto)
                st.caption(ETIQUETA_MODO[r.modo])
            mensajes.append({"rol": "assistant", "texto": r.texto, "respuesta": r})

    ultima = next((m["respuesta"] for m in reversed(mensajes) if m.get("respuesta")), None)
    with evidencia:
        panel_evidencia(ultima)


def vista_catalogo(sistema):
    st.header("Catálogo de reglas del sistema experto")
    reglas = sistema.agente.motor.reglas
    temas = sorted({r.tema for r in reglas})
    filtro = st.multiselect("Filtrar por tema", temas, default=temas)
    filas = [{"ID": r.id, "Tema": r.tema, "Nombre": r.nombre, "Regla": r.como_texto(),
              "Conclusión": r.conclusion.tipo if r.conclusion else "(derivación)", "Prioridad": r.prioridad,
              "Fuente": r.fuente} for r in reglas if r.tema in filtro]
    st.caption(f"{len(filas)} de {len(reglas)} reglas")
    st.dataframe(filas, use_container_width=True, hide_index=True,
                 column_config={"Regla": st.column_config.TextColumn(width="large")})


def vista_calendario(sistema, fecha: date):
    base = sistema.agente.base
    st.header(f"Calendario académico {base.periodo} y sesiones del Consejo de Facultad")
    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        st.subheader(f"Plazos abiertos al {formatear_valor(fecha)}")
        abiertos = base.plazos_abiertos(fecha)
        if abiertos:
            st.dataframe([{"Trámite": d, "Desde": i, "Hasta": f} for d, i, f in abiertos], hide_index=True,
                         use_container_width=True)
        else:
            st.caption("Ningún plazo de solicitudes abierto en esta fecha.")
        st.subheader("Todas las fechas")
        st.dataframe([{"Actividad": base.descripciones[k], "Fecha": v} for k, v in sorted(base.fechas.items(), key=lambda x: x[1])],
                     hide_index=True, use_container_width=True)
        st.caption(f"Fuente: {base.fuente_calendario}")
    with c2:
        st.subheader("Sesiones del CFA")
        proxima = base.proxima_sesion(fecha)
        if proxima:
            st.success(f"Próxima sesión: {formatear_valor(proxima.sesion)} · documentos hasta las 8:00 a.m. del "
                       f"{formatear_valor(proxima.limite_documentos)}")
        st.dataframe([{"Límite documentos": s.limite_documentos, "Sesión CFA": s.sesion} for s in base.sesiones_cfa],
                     hide_index=True, use_container_width=True)
        st.caption(f"Fuente: {base.fuente_sesiones}")


def main():
    sistema = obtener_sistema()
    estado()
    vista, fecha = panel_lateral(sistema)
    if vista == "Asistente":
        vista_asistente(sistema, fecha)
    elif vista == "Catálogo de reglas":
        vista_catalogo(sistema)
    else:
        vista_calendario(sistema, fecha)


main()
