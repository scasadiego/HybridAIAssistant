"""Catálogo de reglas institucionales del programa ASI (Sede Manizales, periodo 2026-2)."""

from __future__ import annotations

import math

from ..conocimiento import BaseConocimiento
from .reglas import Afirmar, Calculo, Cond, Conclusion, Ref, Regla

ACU_008 = "Acuerdo 008 de 2008 (CSU) – Estatuto Estudiantil"
ACU_026 = "Acuerdo 026 de 2012 (CA) – Trabajo de Grado"
ACU_004 = "Acuerdo 004 de 2026 (Consejo de Sede Manizales) – Calendario 2026"
ACU_230 = "Acuerdo 230 de 2016 (CSU), citado en Solicitudes estudiantiles de pregrado (VRA, 24/03/2026)"
PEP = "PEP – Administración de Sistemas Informáticos"
CFA = "Cronograma de sesiones del Consejo de Facultad de Administración 2026-2 (Mz.FAD.1.004-269-26)"
TRAMITES = "Solicitudes estudiantiles de pregrado (VRA, actualizado 24/03/2026)"

HOY = "fecha_consulta"


def _en_ventana(inicio: str, fin: str) -> tuple[Cond, Cond]:
    return Cond(HOY, ">=", Ref(f"cal_{inicio}")), Cond(HOY, "<=", Ref(f"cal_{fin}"))


def reglas_permanencia() -> list[Regla]:
    return [
        Regla(
            "PER-01", "permanencia", "PAPA inferior al mínimo de permanencia",
            si=(Cond("papa", "<", Ref("est_papa_minimo_pregrado")),),
            entonces=(Afirmar("perdida_calidad_estudiante", True), Afirmar("causal_perdida", "PAPA")),
            conclusion=Conclusion(
                "alerta",
                "Tu PAPA de {papa} es inferior a {est_papa_minimo_pregrado}: se configura la causal de "
                "pérdida de la calidad de estudiante del numeral 3 del Art. 44. La pérdida se aplica en el "
                "cierre del periodo ({cal_cierre_periodo_inicio} a {cal_cierre_periodo_fin}).",
            ),
            fuente=f"{ACU_008}, Art. 44 num. 3; {ACU_004}, Art. 1",
            prioridad=10,
        ),
        Regla(
            "PER-02", "permanencia", "PAPA suficiente para la permanencia",
            si=(Cond("papa", ">=", Ref("est_papa_minimo_pregrado")),),
            entonces=(Afirmar("conserva_calidad_por_papa", True),),
            conclusion=Conclusion(
                "cumple",
                "Tu PAPA de {papa} es igual o superior a {est_papa_minimo_pregrado}: no se configura la "
                "causal de pérdida por rendimiento académico.",
            ),
            fuente=f"{ACU_008}, Art. 44 num. 3",
            prioridad=10,
        ),
        Regla(
            "PER-03", "permanencia", "Cupo de créditos insuficiente",
            si=(Cond("cupo_creditos_disponible", "<", Ref("creditos_pendientes")),),
            entonces=(Afirmar("perdida_calidad_estudiante", True), Afirmar("causal_perdida", "cupo")),
            conclusion=Conclusion(
                "alerta",
                "Tu cupo disponible ({cupo_creditos_disponible} créditos) no alcanza para los "
                "{creditos_pendientes} créditos pendientes del plan: se configura la causal del numeral 4 "
                "del Art. 44.",
            ),
            fuente=f"{ACU_008}, Art. 11 y Art. 44 num. 4",
            prioridad=10,
        ),
    ]


def reglas_reingreso() -> list[Regla]:
    return [
        Regla(
            "REI-00", "reingreso", "El estudiante declara haber perdido la calidad",
            si=(Cond("solicita_reingreso", "==", True),),
            entonces=(Afirmar("perdida_calidad_estudiante", True),),
            fuente=f"{ACU_008}, Art. 46",
            prioridad=20,
        ),
        Regla(
            "REI-01", "reingreso", "Reingreso viable",
            si=(
                Cond("perdida_calidad_estudiante", "==", True),
                Cond("papa", ">=", Ref("est_papa_minimo_reingreso")),
                Cond("reingresos_previos", "<", Ref("est_reingresos_maximos")),
            ),
            entonces=(Afirmar("reingreso_viable", True),),
            conclusion=Conclusion(
                "info",
                "Con PAPA de {papa} (≥ {est_papa_minimo_reingreso}) y sin reingresos previos, puedes "
                "solicitar reingreso ante el Consejo de Facultad, que se otorga por una única vez.",
            ),
            fuente=f"{ACU_008}, Art. 46",
            prioridad=5,
        ),
        Regla(
            "REI-02", "reingreso", "PAPA insuficiente para reingreso",
            si=(
                Cond("perdida_calidad_estudiante", "==", True),
                Cond("papa", "<", Ref("est_papa_minimo_reingreso")),
            ),
            entonces=(Afirmar("reingreso_viable", False),),
            conclusion=Conclusion(
                "alerta",
                "Con PAPA de {papa} no cumples el mínimo de {est_papa_minimo_reingreso} exigido para que "
                "el Consejo de Facultad autorice el reingreso.",
            ),
            fuente=f"{ACU_008}, Art. 46",
            prioridad=5,
        ),
        Regla(
            "REI-03", "reingreso", "Reingreso ya utilizado",
            si=(
                Cond("perdida_calidad_estudiante", "==", True),
                Cond("reingresos_previos", ">=", Ref("est_reingresos_maximos")),
            ),
            entonces=(Afirmar("reingreso_viable", False),),
            conclusion=Conclusion(
                "alerta",
                "Ya registras {reingresos_previos} reingreso(s); el Estatuto solo permite el reingreso "
                "por una única vez.",
            ),
            fuente=f"{ACU_008}, Art. 46",
            prioridad=5,
        ),
        Regla(
            "REI-04", "reingreso", "Ventana de reingreso abierta",
            si=(Cond("reingreso_viable", "==", True), *_en_ventana("reingreso_inicio", "reingreso_fin")),
            conclusion=Conclusion(
                "tramite",
                "La solicitud de reingreso para 2027-1 está abierta hasta el {cal_reingreso_fin}. Se "
                "radica por el SIA, opción \"Reingreso\", con un documento donde manifiestes conocer la norma.",
            ),
            fuente=f"{ACU_004}, Art. 3; {TRAMITES}",
        ),
        Regla(
            "REI-05", "reingreso", "Ventana de reingreso vencida",
            si=(Cond("reingreso_viable", "==", True), Cond(HOY, ">", Ref("cal_reingreso_fin"))),
            conclusion=Conclusion(
                "info",
                "La ventana de reingreso para 2027-1 cerró el {cal_reingreso_fin}; deberás presentarla en "
                "la ventana que fije el próximo calendario. No se otorga reingreso a quien lo pida después "
                "de tres años consecutivos de haber perdido la calidad de estudiante.",
            ),
            fuente=f"{ACU_004}, Art. 3; {ACU_008}, Art. 46 par. 3",
        ),
        Regla(
            "REI-06", "reingreso", "Reingreso por falta de cupo",
            si=(Cond("reingreso_viable", "==", True), Cond("causal_perdida", "==", "cupo")),
            conclusion=Conclusion(
                "info",
                "Como la causal fue la falta de cupo, el reingreso te otorga como máximo "
                "{est_creditos_adicionales_reingreso_por_cupo} créditos adicionales.",
            ),
            fuente=f"{ACU_008}, Art. 46 par. 1",
        ),
    ]


def reglas_trabajo_grado(base: BaseConocimiento) -> list[Regla]:
    pct = base.plan["porcentaje_profesional_tg"]
    minimo = Calculo(
        f"techo({pct:.0%} × plan_creditos_profesional)",
        lambda m: math.ceil(pct * m["plan_creditos_profesional"]),
    )
    return [
        Regla(
            "TG-01", "trabajo_grado", "Mínimo de créditos profesionales para Trabajo de Grado",
            si=(Cond("creditos_profesional_aprobados", ">=", 0),),
            entonces=(Afirmar("creditos_minimos_tg", minimo),),
            fuente=f"{PEP}, malla curricular (nota C)",
            prioridad=30,
        ),
        Regla(
            "TG-02", "trabajo_grado", "Créditos profesionales insuficientes",
            si=(Cond("creditos_profesional_aprobados", "<", Ref("creditos_minimos_tg")),),
            entonces=(
                Afirmar("cumple_creditos_tg", False),
                Afirmar("creditos_faltantes_tg", Calculo(
                    "creditos_minimos_tg − creditos_profesional_aprobados",
                    lambda m: m["creditos_minimos_tg"] - m["creditos_profesional_aprobados"],
                )),
            ),
            conclusion=Conclusion(
                "no_cumple",
                "Tienes {creditos_profesional_aprobados} créditos aprobados del componente profesional y "
                "necesitas {creditos_minimos_tg} (80 % de {plan_creditos_profesional}). Te faltan "
                "{creditos_faltantes_tg} créditos para poder inscribir Trabajo de Grado.",
            ),
            fuente=f"{PEP}, malla curricular (nota C)",
            prioridad=20,
        ),
        Regla(
            "TG-03", "trabajo_grado", "Créditos profesionales suficientes",
            si=(Cond("creditos_profesional_aprobados", ">=", Ref("creditos_minimos_tg")),),
            entonces=(Afirmar("cumple_creditos_tg", True),),
            conclusion=Conclusion(
                "cumple",
                "Tienes {creditos_profesional_aprobados} créditos aprobados del componente profesional; "
                "cumples el mínimo de {creditos_minimos_tg} (80 %).",
            ),
            fuente=f"{PEP}, malla curricular (nota C)",
            prioridad=20,
        ),
        Regla(
            "TG-04", "trabajo_grado", "Falta Metodología de la Investigación",
            si=(Cond("metodologia_aprobada", "==", False),),
            entonces=(Afirmar("cumple_metodologia", False),),
            conclusion=Conclusion(
                "no_cumple",
                "Debes aprobar Metodología de la Investigación, prerrequisito de Trabajo de Grado.",
            ),
            fuente=f"{PEP}, malla curricular (nota C)",
            prioridad=20,
        ),
        Regla(
            "TG-05", "trabajo_grado", "Metodología de la Investigación aprobada",
            si=(Cond("metodologia_aprobada", "==", True),),
            entonces=(Afirmar("cumple_metodologia", True),),
            fuente=f"{PEP}, malla curricular (nota C)",
            prioridad=20,
        ),
        Regla(
            "TG-06", "trabajo_grado", "Cumple prerrequisitos de Trabajo de Grado",
            si=(Cond("cumple_creditos_tg", "==", True), Cond("cumple_metodologia", "==", True)),
            entonces=(Afirmar("puede_inscribir_tg", True),),
            conclusion=Conclusion(
                "cumple",
                "Cumples los prerrequisitos para inscribir Trabajo de Grado ({plan_creditos_trabajo_grado} "
                "créditos). Debes diligenciar el formato de registro ante el Comité Asesor (modalidad, "
                "objetivo y director propuesto, firmado por ambos) y obtener la aprobación del tema en el "
                "periodo anterior a la inscripción.",
            ),
            fuente=f"{PEP}; {ACU_026}, Art. 8; {TRAMITES}",
            prioridad=10,
        ),
        Regla(
            "TG-07", "trabajo_grado", "No puede inscribir por créditos",
            si=(Cond("cumple_creditos_tg", "==", False),),
            entonces=(Afirmar("puede_inscribir_tg", False),),
            fuente=f"{PEP}, malla curricular (nota C)",
            prioridad=10,
        ),
        Regla(
            "TG-08", "trabajo_grado", "No puede inscribir por Metodología",
            si=(Cond("cumple_metodologia", "==", False),),
            entonces=(Afirmar("puede_inscribir_tg", False),),
            fuente=f"{PEP}, malla curricular (nota C)",
            prioridad=10,
        ),
        Regla(
            "TG-09", "trabajo_grado", "Aprobación de tema para 2027-1 abierta",
            si=(Cond("puede_inscribir_tg", "==", True), Cond(HOY, ">=", Ref("cal_tema_tg_2027_1_inicio"))),
            conclusion=Conclusion(
                "tramite",
                "Desde el {cal_tema_tg_2027_1_inicio} está abierta la aprobación de tema y modalidad de "
                "Trabajo de Grado para inscribirlo en 2027-1.",
            ),
            fuente=f"{ACU_004}, Art. 3",
        ),
        Regla(
            "TG-10", "trabajo_grado", "Plazo de tema para 2026-2 (otras modalidades)",
            si=(Cond("puede_inscribir_tg", "==", True), Cond(HOY, "<=", Ref("cal_tema_tg_otras_fin"))),
            conclusion=Conclusion(
                "tramite",
                "Para inscribir en 2026-2 el tema debe aprobarse hasta el {cal_tema_tg_pasantia_fin} "
                "(pasantía) o hasta el {cal_tema_tg_otras_fin} (otras modalidades).",
            ),
            fuente=f"{ACU_004}, Art. 3",
        ),
    ]


def reglas_practica(base: BaseConocimiento) -> list[Regla]:
    pct = base.plan["porcentaje_profesional_practica"]
    return [
        Regla(
            "PRA-01", "practica", "Mínimo de créditos profesionales para Práctica",
            si=(Cond("creditos_profesional_aprobados", ">=", 0),),
            entonces=(Afirmar("creditos_minimos_practica", Calculo(
                f"techo({pct:.0%} × plan_creditos_profesional)",
                lambda m: math.ceil(pct * m["plan_creditos_profesional"]),
            )),),
            fuente=f"{PEP}, malla curricular (nota B)",
            prioridad=30,
        ),
        Regla(
            "PRA-02", "practica", "Créditos insuficientes para Práctica",
            si=(Cond("creditos_profesional_aprobados", "<", Ref("creditos_minimos_practica")),),
            entonces=(
                Afirmar("puede_inscribir_practica", False),
                Afirmar("creditos_faltantes_practica", Calculo(
                    "creditos_minimos_practica − creditos_profesional_aprobados",
                    lambda m: m["creditos_minimos_practica"] - m["creditos_profesional_aprobados"],
                )),
            ),
            conclusion=Conclusion(
                "no_cumple",
                "Para inscribir la Práctica Profesional ({plan_creditos_practica} créditos) necesitas "
                "{creditos_minimos_practica} créditos aprobados del componente profesional; tienes "
                "{creditos_profesional_aprobados}, te faltan {creditos_faltantes_practica}.",
            ),
            fuente=f"{PEP}, malla curricular (nota B)",
            prioridad=20,
        ),
        Regla(
            "PRA-03", "practica", "Cumple requisito de Práctica",
            si=(Cond("creditos_profesional_aprobados", ">=", Ref("creditos_minimos_practica")),),
            entonces=(Afirmar("puede_inscribir_practica", True),),
            conclusion=Conclusion(
                "cumple",
                "Cumples el requisito de {creditos_minimos_practica} créditos del componente profesional "
                "para inscribir la Práctica Profesional. Si trabajas en una empresa, puedes hacerla allí "
                "con actividades distintas a tus labores habituales, presentando certificación laboral.",
            ),
            fuente=f"{PEP}, malla curricular (nota B) y sección D.2",
            prioridad=20,
        ),
    ]


def reglas_cancelacion() -> list[Regla]:
    return [
        Regla(
            "CAN-01", "cancelacion", "Cancelación en las dos primeras semanas",
            si=_en_ventana("adicion_cancelacion_inicio", "adicion_cancelacion_fin"),
            entonces=(Afirmar("ventana_cancelacion", "sin_perdida"),),
            conclusion=Conclusion(
                "tramite",
                "Estás en el periodo de adiciones y cancelaciones (hasta el {cal_adicion_cancelacion_fin}): "
                "puedes cancelar por el SIA y, por regla general, los créditos se reintegran a tu cupo. "
                "Nota de vigencia: {vig_art16_2026_2}",
            ),
            fuente=f"{ACU_004}, Art. 1; {ACU_008}, Art. 16 par.",
        ),
        Regla(
            "CAN-02", "cancelacion", "Cancelación libre con pérdida de créditos vigente",
            si=_en_ventana("cancelacion_libre_inicio", "cancelacion_libre_fin"),
            entonces=(Afirmar("ventana_cancelacion", "libre_con_perdida"),),
            conclusion=Conclusion(
                "tramite",
                "Puedes cancelar libremente, sin soportes y con pérdida de créditos, hasta el "
                "{cal_cancelacion_libre_fin}, a través del enlace de Registro y Matrícula. "
                "Nota de vigencia: {vig_art15_2026_2}",
            ),
            fuente=f"{ACU_004}, Art. 3; {ACU_008}, Art. 15; {TRAMITES}",
        ),
        Regla(
            "CAN-03", "cancelacion", "Vencimiento de la cancelación libre",
            si=(Cond(HOY, ">", Ref("cal_cancelacion_libre_fin")),),
            entonces=(Afirmar("cancelacion_libre_vencida", True),),
            conclusion=Conclusion(
                "alerta",
                "Venció el plazo de cancelación libre con pérdida de créditos (terminó el "
                "{cal_cancelacion_libre_fin}).",
            ),
            fuente=f"{ACU_004}, Art. 3",
            prioridad=5,
        ),
        Regla(
            "CAN-04", "cancelacion", "Cancelación justificada aún disponible",
            si=(
                Cond("cancelacion_libre_vencida", "==", True),
                Cond(HOY, "<=", Ref("cal_cancelacion_justificada_fin")),
            ),
            entonces=(Afirmar("ventana_cancelacion", "justificada"), Afirmar("requiere_consejo", True)),
            conclusion=Conclusion(
                "tramite",
                "Aún puedes solicitar la cancelación justificada ante el Consejo de Facultad hasta el "
                "{cal_cancelacion_justificada_fin}, por el SIA (\"Cancelación de asignaturas posterior a "
                "la mitad del periodo académico\"), adjuntando soportes y antes de que se registre la nota "
                "definitiva.",
            ),
            fuente=f"{ACU_004}, Art. 3; {ACU_008}, Art. 15 par. 1; {TRAMITES}",
        ),
        Regla(
            "CAN-05", "cancelacion", "Todos los plazos de cancelación vencidos",
            si=(Cond(HOY, ">", Ref("cal_cancelacion_justificada_fin")),),
            entonces=(Afirmar("ventana_cancelacion", "cerrada"),),
            conclusion=Conclusion(
                "alerta",
                "Terminó también el plazo de cancelación justificada ({cal_cancelacion_justificada_fin}); "
                "ya no es posible cancelar asignaturas en 2026-2.",
            ),
            fuente=f"{ACU_004}, Art. 3",
        ),
        Regla(
            "CAN-06", "cancelacion", "Créditos que quedarían tras cancelar",
            si=(Cond("creditos_inscritos", ">=", 0), Cond("creditos_a_cancelar", ">", 0)),
            entonces=(Afirmar("creditos_tras_cancelar", Calculo(
                "creditos_inscritos − creditos_a_cancelar",
                lambda m: m["creditos_inscritos"] - m["creditos_a_cancelar"],
            )),),
            fuente=f"{ACU_008}, Art. 15 par. 2",
            prioridad=15,
        ),
        Regla(
            "CAN-07", "cancelacion", "La cancelación deja la carga por debajo del mínimo",
            si=(
                Cond("creditos_tras_cancelar", "<", Ref("est_carga_minima_pregrado")),
                Cond("creditos_tras_cancelar", ">=", Ref("est_carga_minima_excepcional")),
            ),
            conclusion=Conclusion(
                "alerta",
                "Quedarías con {creditos_tras_cancelar} créditos, menos de los {est_carga_minima_pregrado} "
                "que exige el Art. 10; el Consejo de Facultad puede autorizarlo excepcionalmente si "
                "mantienes al menos {est_carga_minima_excepcional}. Nota de vigencia: {vig_art10_2026_2}",
            ),
            fuente=f"{ACU_008}, Art. 15 par. 2; {ACU_230}",
        ),
        Regla(
            "CAN-08", "cancelacion", "La cancelación deja menos del mínimo excepcional",
            si=(Cond("creditos_tras_cancelar", "<", Ref("est_carga_minima_excepcional")),),
            conclusion=Conclusion(
                "alerta",
                "Quedarías con {creditos_tras_cancelar} créditos, por debajo incluso del mínimo excepcional "
                "de {est_carga_minima_excepcional} que el Consejo de Facultad puede autorizar. Nota de "
                "vigencia: {vig_art10_2026_2}",
            ),
            fuente=f"{ACU_008}, Art. 15 par. 2; {ACU_230}",
        ),
    ]


def reglas_cancelacion_periodo() -> list[Regla]:
    return [
        Regla(
            "CPE-01", "cancelacion_periodo", "Cancelación del periodo vigente",
            si=_en_ventana("cancelacion_periodo_inicio", "cancelacion_periodo_fin"),
            entonces=(Afirmar("requiere_consejo", True),),
            conclusion=Conclusion(
                "tramite",
                "Puedes solicitar la cancelación del periodo académico hasta el {cal_cancelacion_periodo_fin}, "
                "solo por fuerza mayor o caso fortuito documentado, por el SIA (\"Cancelación periodo "
                "académico\"). La decide el Consejo de Facultad; si se aprueba, conservas la calidad de "
                "estudiante y se reintegran los créditos.",
            ),
            fuente=f"{ACU_004}, Art. 3; {ACU_008}, Art. 18; {TRAMITES}",
        ),
        Regla(
            "CPE-02", "cancelacion_periodo", "Cancelación del periodo vencida",
            si=(Cond(HOY, ">", Ref("cal_cancelacion_periodo_fin")),),
            conclusion=Conclusion(
                "alerta",
                "El plazo para solicitar la cancelación del periodo 2026-2 terminó el "
                "{cal_cancelacion_periodo_fin}.",
            ),
            fuente=f"{ACU_004}, Art. 3",
        ),
    ]


def reglas_carga_minima() -> list[Regla]:
    return [
        Regla(
            "CAR-01", "carga_minima", "Carga inferior a la mínima sin aval",
            si=(
                Cond("creditos_inscritos", "<", Ref("est_carga_minima_pregrado")),
                Cond("aval_consejo", "==", False),
            ),
            entonces=(Afirmar("requiere_solicitud_carga_minima", True), Afirmar("requiere_consejo", True)),
            conclusion=Conclusion(
                "alerta",
                "Tienes {creditos_inscritos} créditos inscritos, menos de los {est_carga_minima_pregrado} "
                "que exige el Art. 10, y no cuentas con aval del Consejo de Facultad: según el Estatuto "
                "requieres solicitud formal justificada por el SIA (\"Autorización para cursar menos de la "
                "carga mínima\") con soportes. Nota de vigencia: {vig_art10_2026_2} Confirma con la "
                "Secretaría de Facultad si esa excepción cubre tu caso.",
            ),
            fuente=f"{ACU_008}, Art. 10 y par.; {TRAMITES}",
            prioridad=10,
        ),
        Regla(
            "CAR-02", "carga_minima", "Carga inferior avalada",
            si=(
                Cond("creditos_inscritos", "<", Ref("est_carga_minima_pregrado")),
                Cond("aval_consejo", "==", True),
            ),
            conclusion=Conclusion(
                "cumple",
                "Tu carga de {creditos_inscritos} créditos es inferior a la mínima, pero está avalada por "
                "el Consejo de Facultad (parágrafo del Art. 10).",
            ),
            fuente=f"{ACU_008}, Art. 10 par.",
            prioridad=10,
        ),
        Regla(
            "CAR-03", "carga_minima", "Carga igual o superior a la mínima",
            si=(Cond("creditos_inscritos", ">=", Ref("est_carga_minima_pregrado")),),
            conclusion=Conclusion(
                "cumple",
                "Tus {creditos_inscritos} créditos inscritos cumplen la carga mínima de "
                "{est_carga_minima_pregrado}.",
            ),
            fuente=f"{ACU_008}, Art. 10",
            prioridad=10,
        ),
        Regla(
            "CAR-04", "carga_minima", "Solicitud de carga mínima dentro del plazo",
            si=(
                Cond("requiere_solicitud_carga_minima", "==", True),
                Cond(HOY, "<=", Ref("cal_carga_minima_solicitud_fin")),
            ),
            conclusion=Conclusion(
                "tramite",
                "El plazo para solicitar cursar menos de la carga mínima en 2026-2 va hasta el "
                "{cal_carga_minima_solicitud_fin}.",
            ),
            fuente=f"{ACU_004}, Art. 3",
        ),
        Regla(
            "CAR-05", "carga_minima", "Solicitud de carga mínima fuera del plazo ordinario",
            si=(
                Cond("requiere_solicitud_carga_minima", "==", True),
                Cond(HOY, ">", Ref("cal_carga_minima_solicitud_fin")),
            ),
            conclusion=Conclusion(
                "alerta",
                "El plazo ordinario para pedir carga inferior a la mínima venció el "
                "{cal_carga_minima_solicitud_fin}. Después de inscripciones, el Consejo de Facultad solo "
                "puede estudiarla con carácter de excepción si es consecuencia de una cancelación "
                "autorizada y mantienes al menos {est_carga_minima_excepcional} créditos.",
            ),
            fuente=f"{ACU_004}, Art. 3; {ACU_230}",
        ),
    ]


def reglas_homologacion() -> list[Regla]:
    return [
        Regla(
            "HOM-01", "homologacion", "Tope de homologaciones, convalidaciones y validaciones",
            si=(Cond("creditos_homologados", ">=", 0),),
            entonces=(Afirmar("limite_homologacion", Calculo(
                "piso(est_porcentaje_maximo_homologacion × plan_creditos_totales)",
                lambda m: math.floor(m["est_porcentaje_maximo_homologacion"] * m["plan_creditos_totales"]),
            )),),
            fuente=f"{ACU_008}, Art. 38; {PEP}",
            prioridad=20,
        ),
        Regla(
            "HOM-02", "homologacion", "Supera el tope del 50 %",
            si=(Cond("creditos_homologados", ">", Ref("limite_homologacion")),),
            conclusion=Conclusion(
                "no_cumple",
                "Los {creditos_homologados} créditos superan el tope de {limite_homologacion} (50 % de los "
                "{plan_creditos_totales} del plan) para homologaciones, convalidaciones y validaciones.",
            ),
            fuente=f"{ACU_008}, Art. 38",
            prioridad=10,
        ),
        Regla(
            "HOM-03", "homologacion", "Dentro del tope del 50 %",
            si=(Cond("creditos_homologados", "<=", Ref("limite_homologacion")),),
            entonces=(Afirmar("creditos_homologables_restantes", Calculo(
                "limite_homologacion − creditos_homologados",
                lambda m: m["limite_homologacion"] - m["creditos_homologados"],
            )),),
            conclusion=Conclusion(
                "cumple",
                "Los {creditos_homologados} créditos están dentro del tope de {limite_homologacion}; aún "
                "podrías reconocer hasta {creditos_homologables_restantes} créditos más.",
            ),
            fuente=f"{ACU_008}, Art. 38",
            prioridad=10,
        ),
        Regla(
            "HOM-04", "homologacion", "Ventana de homologación abierta",
            si=_en_ventana("homologacion_inicio", "homologacion_fin"),
            conclusion=Conclusion(
                "tramite",
                "Las solicitudes de homologación, convalidación y equivalencia de 2026-2 se reciben hasta "
                "el {cal_homologacion_fin} por el SIA (\"Homologación y convalidación de asignaturas\"). "
                "Si son de otra institución, adjunta certificado de notas y contenidos.",
            ),
            fuente=f"{ACU_004}, Art. 3; {TRAMITES}",
        ),
    ]


def reglas_reserva_cupo() -> list[Regla]:
    return [
        Regla(
            "RES-01", "reserva_cupo", "Reservas automáticas disponibles",
            si=(Cond("reservas_cupo_usadas", "<", Ref("est_reservas_cupo_automaticas")),),
            entonces=(Afirmar("reservas_restantes", Calculo(
                "est_reservas_cupo_automaticas − reservas_cupo_usadas",
                lambda m: m["est_reservas_cupo_automaticas"] - m["reservas_cupo_usadas"],
            )),),
            conclusion=Conclusion(
                "cumple",
                "Te quedan {reservas_restantes} reserva(s) de cupo automática(s): basta con no renovar la "
                "matrícula. Durante la reserva no tienes la calidad de estudiante y al terminar te "
                "reintegras automáticamente si cumples los requisitos de renovación.",
            ),
            fuente=f"{ACU_008}, Art. 19 y 20",
            prioridad=10,
        ),
        Regla(
            "RES-02", "reserva_cupo", "Reservas automáticas agotadas",
            si=(Cond("reservas_cupo_usadas", ">=", Ref("est_reservas_cupo_automaticas")),),
            entonces=(Afirmar("requiere_consejo", True),),
            conclusion=Conclusion(
                "alerta",
                "Ya usaste las {est_reservas_cupo_automaticas} reservas automáticas: una reserva adicional "
                "requiere solicitud justificada ante el Consejo de Facultad por el SIA (\"Reserva de cupo "
                "adicional\") con soportes.",
            ),
            fuente=f"{ACU_008}, Art. 20 par.; {TRAMITES}",
            prioridad=10,
        ),
        Regla(
            "RES-03", "reserva_cupo", "Plazo de reserva adicional 2026-2 vencido",
            si=(
                Cond("reservas_cupo_usadas", ">=", Ref("est_reservas_cupo_automaticas")),
                Cond(HOY, ">", Ref("cal_reserva_cupo_adicional_fin")),
            ),
            conclusion=Conclusion(
                "info",
                "El plazo para la reserva adicional de 2026-2 venció el {cal_reserva_cupo_adicional_fin}; "
                "la solicitud aplicaría para el siguiente periodo según su calendario.",
            ),
            fuente=f"{ACU_004}, Art. 3",
        ),
    ]


def reglas_consejo(base: BaseConocimiento) -> list[Regla]:
    def proxima(m, campo):
        s = base.proxima_sesion(m[HOY])
        return getattr(s, campo) if s else None

    return [
        Regla(
            "CFA-01", "consejo", "Próxima sesión del Consejo de Facultad",
            si=(Cond("requiere_consejo", "==", True), Cond(HOY, "<=", Ref("cfa_ultimo_limite"))),
            entonces=(
                Afirmar("proxima_sesion_cfa", Calculo("primera sesión con límite ≥ fecha_consulta",
                                                      lambda m: proxima(m, "sesion"))),
                Afirmar("limite_documentos_cfa", Calculo("límite de recepción de esa sesión",
                                                         lambda m: proxima(m, "limite_documentos"))),
            ),
            conclusion=Conclusion(
                "tramite",
                "Próxima sesión del Consejo de Facultad: jueves {proxima_sesion_cfa}, 10:00 a.m. Los "
                "documentos deben llegar al correo de la Secretaría de Facultad hasta las 8:00 a.m. del "
                "{limite_documentos_cfa}.",
            ),
            fuente=CFA,
            prioridad=-10,
        ),
        Regla(
            "CFA-02", "consejo", "Sin sesiones publicadas",
            si=(Cond("requiere_consejo", "==", True), Cond(HOY, ">", Ref("cfa_ultimo_limite"))),
            conclusion=Conclusion(
                "info",
                "No hay más sesiones del Consejo de Facultad publicadas en el cronograma vigente; consulta "
                "a la Secretaría de Facultad.",
            ),
            fuente=CFA,
            prioridad=-10,
        ),
    ]


def construir_reglas(base: BaseConocimiento) -> list[Regla]:
    return [
        *reglas_permanencia(),
        *reglas_reingreso(),
        *reglas_trabajo_grado(base),
        *reglas_practica(base),
        *reglas_cancelacion(),
        *reglas_cancelacion_periodo(),
        *reglas_carga_minima(),
        *reglas_homologacion(),
        *reglas_reserva_cupo(),
        *reglas_consejo(base),
    ]
