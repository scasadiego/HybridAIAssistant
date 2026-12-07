from datetime import date

import pytest

from asistente.orquestador import AgenteOrquestador, EstadoConversacion, extraer
from asistente.orquestador.redactor import Redactor, fechas_mencionadas
from asistente.sistema_experto import ConclusionEmitida

from .conftest import FECHA_PROPUESTA, LLMFalso, RecuperadorFalso


@pytest.mark.parametrize("mensaje,esperado", [
    ("Tengo un PAPA de 2.8", {"papa": 2.8}),
    ("mi promedio es 3,45", {"papa": 3.45}),
    ("¿Cuál es el PAPA mínimo de 3.0?", {}),
    ("tengo 8 créditos inscritos y quiero cancelar una de 3 créditos", {"creditos_inscritos": 8, "creditos_a_cancelar": 3}),
    ("llevo 70 créditos del componente profesional y ya aprobé metodología",
     {"creditos_profesional_aprobados": 70, "metodologia_aprobada": True}),
    ("no he aprobado metodología", {"metodologia_aprobada": False}),
    ("nunca he tenido un reingreso", {"reingresos_previos": 0}),
    ("ya tuve un reingreso", {"reingresos_previos": 1}),
    ("sin aval del consejo", {"aval_consejo": False}),
    ("he usado dos reservas de cupo", {"reservas_cupo_usadas": 2}),
    ("quiero homologar 30 créditos", {"creditos_homologados": 30}),
    ("hoy es 10 de octubre", {"fecha_consulta": date(2026, 10, 10)}),
    ("mi PAPA es 7.5", {}),
])
def test_extractor(mensaje, esperado):
    assert extraer(mensaje) == esperado


def test_respuestas_cortas_cuando_se_espera_un_dato():
    assert extraer("2.9", ["papa"]) == {"papa": 2.9}
    assert extraer("sí", ["metodologia_aprobada"]) == {"metodologia_aprobada": True}
    assert extraer("no", ["reingresos_previos"]) == {"reingresos_previos": 0}
    assert extraer("58 y sí", ["creditos_profesional_aprobados", "metodologia_aprobada"]) == {
        "creditos_profesional_aprobados": 58, "metodologia_aprobada": True}


@pytest.mark.parametrize("mensaje,temas", [
    ("¿Hasta cuándo puedo cancelar una materia?", ["cancelacion"]),
    ("Quiero cancelar el semestre", ["cancelacion_periodo"]),
    ("¿Puedo inscribir trabajo de grado?", ["trabajo_grado"]),
    ("Tengo un PAPA de 2.8, ¿pierdo la calidad?", ["permanencia"]),
    ("Quiero pedir reingreso, mi PAPA es 2.8", ["reingreso"]),
    ("¿Cuándo es el plazo de traslado?", ["calendario"]),
    ("¿Qué dice el estatuto sobre las evaluaciones supletorias?", []),
])
def test_enrutamiento_por_tema(agente, mensaje, temas):
    assert agente.clasificar(mensaje)[0] == temas


def test_pregunta_general_no_se_trata_como_caso_personal(agente):
    assert agente.clasificar("¿Cuál es el PAPA mínimo que exige el estatuto?")[1] is False
    assert agente.clasificar("Tengo 8 créditos inscritos")[1] is True


def test_flujo_de_aclaracion_multiturno(agente):
    estado = EstadoConversacion()
    r1 = agente.responder("¿Puedo inscribir trabajo de grado?", estado, FECHA_PROPUESTA)
    assert r1.modo == "aclaracion"
    assert r1.datos_faltantes == ["creditos_profesional_aprobados", "metodologia_aprobada"]

    r2 = agente.responder("58 créditos del componente profesional", estado, FECHA_PROPUESTA)
    assert r2.modo == "aclaracion" and r2.datos_faltantes == ["metodologia_aprobada"]

    r3 = agente.responder("sí", estado, FECHA_PROPUESTA)
    assert r3.modo == "hibrido"
    assert "TG-02" in [c.regla_id for c in r3.conclusiones]
    assert "faltan 8 créditos" in r3.texto
    assert estado.pendiente is None


def test_pregunta_de_seguimiento_para_regla_parcialmente_satisfecha(agente):
    estado = EstadoConversacion()
    r1 = agente.responder("Tengo un PAPA de 2.8, ¿pierdo la calidad de estudiante?", estado, FECHA_PROPUESTA)
    assert r1.modo == "hibrido" and [c.regla_id for c in r1.conclusiones] == ["PER-01"]
    assert "Para completar la evaluación" in r1.texto and r1.datos_faltantes == ["reingresos_previos"]

    r2 = agente.responder("no", estado, FECHA_PROPUESTA)
    assert "REI-01" in [c.regla_id for c in r2.conclusiones]
    assert estado.pendiente is None


def test_sin_seguimiento_si_la_regla_no_avanzo(agente):
    estado = EstadoConversacion()
    r = agente.responder("¿Hasta cuándo puedo cancelar una materia?", estado, FECHA_PROPUESTA)
    assert "Para completar" not in r.texto and estado.pendiente is None


def test_perfil_persiste_entre_preguntas(agente):
    estado = EstadoConversacion()
    agente.responder("Tengo un PAPA de 2.8, ¿pierdo la calidad?", estado, FECHA_PROPUESTA)
    r = agente.responder("¿y puedo pedir reingreso? nunca he tenido uno", estado, FECHA_PROPUESTA)
    assert r.modo != "aclaracion"
    assert estado.perfil["papa"] == 2.8


def test_nueva_pregunta_abandona_la_aclaracion(agente):
    estado = EstadoConversacion()
    agente.responder("¿Puedo inscribir trabajo de grado?", estado, FECHA_PROPUESTA)
    r = agente.responder("¿Hasta cuándo puedo cancelar una materia?", estado, FECHA_PROPUESTA)
    assert r.temas == ["cancelacion"] and r.modo == "hibrido"


def test_limite_de_aclaraciones(agente):
    estado = EstadoConversacion()
    agente.responder("¿Puedo inscribir trabajo de grado?", estado, FECHA_PROPUESTA)
    agente.responder("no sé", estado, FECHA_PROPUESTA)
    r = agente.responder("no recuerdo", estado, FECHA_PROPUESTA)
    assert r.modo != "aclaracion"
    assert r.advertencias


def test_fecha_indicada_en_el_mensaje_prevalece(agente):
    r = agente.responder("Si hoy es 10 de octubre, ¿puedo cancelar una materia?", EstadoConversacion(), FECHA_PROPUESTA)
    assert r.fecha_consulta == date(2026, 10, 10)
    assert "CAN-02" in [c.regla_id for c in r.conclusiones]


def test_pregunta_normativa_va_por_rag(agente):
    r = agente.responder("¿Qué dice el estatuto sobre las evaluaciones supletorias?", EstadoConversacion(), FECHA_PROPUESTA)
    assert r.modo == "rag" and r.fragmentos and not r.traza


def test_sin_recuperador_la_ruta_es_reglas(base, motor):
    agente = AgenteOrquestador(base, motor, None, None, usar_llm=False)
    r = agente.responder("¿Hasta cuándo puedo cancelar?", EstadoConversacion(), FECHA_PROPUESTA)
    assert r.modo == "reglas"


def test_redaccion_con_llm_y_control_de_fechas(base, motor):
    llm = LLMFalso("Puedes pedir cancelación justificada hasta el 11 de diciembre de 2026 [R:CAN-04].")
    agente = AgenteOrquestador(base, motor, RecuperadorFalso(), llm, usar_llm=True)
    r = agente.responder("¿Hasta cuándo puedo cancelar?", EstadoConversacion(), FECHA_PROPUESTA)
    assert r.redactor.startswith("LLM local") and r.texto == llm.respuesta
    assert "CONCLUSIONES DEL SISTEMA EXPERTO" in llm.llamadas[-1][-1]["content"]

    llm.respuesta = "Tienes plazo hasta el 20 de diciembre."
    r = agente.responder("¿Hasta cuándo puedo cancelar?", EstadoConversacion(), FECHA_PROPUESTA)
    assert r.redactor == "plantilla (control de fechas)" and "20/12" in r.advertencias[0]


def test_llm_no_disponible_usa_plantilla(base, motor):
    agente = AgenteOrquestador(base, motor, RecuperadorFalso(), LLMFalso(disponible=False), usar_llm=True)
    r = agente.responder("¿Hasta cuándo puedo cancelar?", EstadoConversacion(), FECHA_PROPUESTA)
    assert r.redactor == "plantilla" and "**Resultado de la verificación**" in r.texto


def test_clasificacion_con_llm_cuando_no_hay_patrones(base, motor):
    agente = AgenteOrquestador(base, motor, RecuperadorFalso(), LLMFalso(), usar_llm=True)
    assert agente.clasificar("me va muy mal en la u")[0] == ["permanencia"]


def test_plantilla_ordena_por_severidad():
    conclusiones = [ConclusionEmitida("X", "t", "info", "informativo", "f"),
                    ConclusionEmitida("Y", "t", "alerta", "grave", "f")]
    texto = Redactor.plantilla(conclusiones, [], [])
    assert texto.index("grave") < texto.index("informativo")


def test_fechas_mencionadas():
    assert fechas_mencionadas("hasta el 11 de diciembre y el 3/12") == {(11, 12), (3, 12)}


@pytest.mark.parametrize("mensaje", [
    "que materias tengo que pasar para poder ver formulacion de proyectos",
    "que materias tengo que pasar para poder ver la materia formulacion y evaluacion de proyectos",
])
def test_prerrequisitos_formulacion_de_proyectos(agente, mensaje):
    estado = EstadoConversacion()
    r = agente.responder(mensaje, estado, FECHA_PROPUESTA)
    assert r.temas == ["malla"]
    assert r.modo == "rag"
    assert r.caso_personal is False
    assert estado.pendiente is None
    evidencia = " ".join(r.datos_referencia)
    assert "Administración Financiera" in evidencia
    assert "Contabilidad y Costos" in evidencia


def test_porcentaje_metodologia_de_la_investigacion(agente):
    estado = EstadoConversacion()
    r = agente.responder("a que porcentaje puedo ver metodologia de la investigacion", estado, FECHA_PROPUESTA)
    assert r.temas == ["malla"]
    assert r.modo == "rag"
    assert r.caso_personal is False
    assert estado.pendiente is None
    evidencia = " ".join(r.datos_referencia)
    assert "Estadística I" in evidencia
    assert "no exige un porcentaje mínimo de créditos" in evidencia


def test_porcentaje_teoria_de_la_decision(agente):
    r = agente.responder("¿Qué prerrequisitos tiene Teoría de la Decisión y Aprendizaje?", EstadoConversacion(), FECHA_PROPUESTA)
    assert r.temas == ["malla"]
    evidencia = " ".join(r.datos_referencia)
    assert "20 %" in evidencia
    assert "17 de 82" in evidencia


def test_nueva_pregunta_general_abandona_aclaracion_sin_contaminar_perfil(agente):
    estado = EstadoConversacion()
    r1 = agente.responder("Quiero inscribir menos de 10 créditos", estado, FECHA_PROPUESTA)
    assert r1.modo == "aclaracion" and r1.temas == ["carga_minima"]

    r2 = agente.responder("¿Qué dice el estatuto sobre las evaluaciones supletorias?", estado, FECHA_PROPUESTA)
    assert r2.modo == "rag" and r2.temas == []
    assert estado.pendiente is None
    assert estado.perfil == {}

    # Incluso una pregunta nueva con un número o "no" no debe capturarse como respuesta corta de aclaración.
    r3 = agente.responder("Quiero inscribir menos de 10 créditos", estado, FECHA_PROPUESTA)
    assert r3.modo == "aclaracion"
    r4 = agente.responder("¿Qué prerrequisitos tiene Estadística 1?", estado, FECHA_PROPUESTA)
    assert r4.temas == ["malla"] and r4.modo == "rag"
    assert estado.pendiente is None
    assert "creditos_inscritos" not in estado.perfil


def test_malla_consistente_con_normativa():
    """La malla no repite parámetros del plan: los porcentajes de TG y Práctica deben coincidir con normativa.json."""
    import json
    from asistente.conocimiento import cargar_base
    from asistente.conocimiento.base import DIRECTORIO

    base = cargar_base()
    malla = json.loads((DIRECTORIO / "malla_asi.json").read_text(encoding="utf-8"))
    assert "creditos_profesional" not in malla  # fuente única: normativa.json
    por_nombre = {a.nombre: a for a in base.asignaturas}
    assert por_nombre["Trabajo de Grado"].porcentaje_profesional == base.plan["porcentaje_profesional_tg"]
    assert por_nombre["Práctica Profesional"].porcentaje_profesional == base.plan["porcentaje_profesional_practica"]
    texto = base.requisitos_porcentaje()
    for asig in base.asignaturas:
        assert (f"{asig.nombre} (" in texto) == (asig.porcentaje_profesional is not None)
