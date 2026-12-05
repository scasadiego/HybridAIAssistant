"""Temas que reconoce el orquestador y datos del estudiante que puede solicitar."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from ..conocimiento import BaseConocimiento


@dataclass(frozen=True)
class Dato:
    nombre: str
    tipo: type
    etiqueta: str
    pregunta: str
    minimo: float = 0
    maximo: float = 400


DATOS: dict[str, Dato] = {d.nombre: d for d in (
    Dato("papa", float, "PAPA", "¿Cuál es tu PAPA (Promedio Aritmético Ponderado Acumulado)? Ej.: 3.4", 0, 5),
    Dato("reingresos_previos", int, "Reingresos previos", "¿Has tenido algún reingreso antes? (sí / no)", 0, 10),
    Dato("creditos_inscritos", int, "Créditos inscritos", "¿Cuántos créditos tienes inscritos este semestre?", 0, 40),
    Dato("creditos_a_cancelar", int, "Créditos a cancelar", "¿Cuántos créditos suma lo que quieres cancelar?", 0, 40),
    Dato("aval_consejo", bool, "Aval del Consejo de Facultad",
         "¿Ya tienes aval del Consejo de Facultad para cursar menos de la carga mínima? (sí / no)"),
    Dato("creditos_profesional_aprobados", int, "Créditos aprobados del componente profesional",
         "¿Cuántos créditos tienes aprobados del componente disciplinar o profesional? "
         "(aparecen en tu historia académica del SIA)", 0, 200),
    Dato("metodologia_aprobada", bool, "Metodología de la Investigación aprobada",
         "¿Ya aprobaste Metodología de la Investigación? (sí / no)"),
    Dato("creditos_homologados", int, "Créditos homologados/convalidados/validados",
         "¿Cuántos créditos en total te han reconocido o quieres reconocer por homologación, "
         "convalidación o validación?", 0, 200),
    Dato("reservas_cupo_usadas", int, "Reservas de cupo usadas", "¿Cuántas reservas de cupo has usado?", 0, 10),
    Dato("cupo_creditos_disponible", int, "Cupo de créditos disponible",
         "¿Cuántos créditos tienes disponibles en tu cupo para inscripción?", 0, 300),
    Dato("creditos_pendientes", int, "Créditos pendientes del plan",
         "¿Cuántos créditos del plan te faltan por aprobar?", 0, 200),
)}


@dataclass(frozen=True)
class Tema:
    id: str
    nombre: str
    patrones: tuple[str, ...]
    temas_reglas: tuple[str, ...] = ()
    requeridos: tuple[str, ...] = ()
    hechos_extra: dict = field(default_factory=dict)
    claves_calendario: tuple[str, ...] = ()
    terminos_rag: str = ""

    def coincide(self, texto_normalizado: str) -> bool:
        return any(re.search(p, texto_normalizado) for p in self.patrones)


TEMAS: tuple[Tema, ...] = (
    Tema("reingreso", "Reingreso",
         (r"reingres",),
         ("permanencia", "reingreso", "consejo"), ("papa", "reingresos_previos"),
         {"solicita_reingreso": True}, ("reingreso",), "reingreso PAPA 2.7 unica vez"),
    Tema("permanencia", "Permanencia académica",
         (r"\bpapa\b", r"promedio", r"perd\w* (de )?(la )?calidad", r"bajo rendimiento", r"permanencia",
          r"\bme (sacan|echan)\b", r"perder (el cupo|la carrera)"),
         ("permanencia", "reingreso", "consejo"), ("papa",), {}, ("cierre_periodo",),
         "perdida calidad de estudiante promedio aritmetico ponderado acumulado"),
    Tema("trabajo_grado", "Trabajo de Grado",
         (r"trabajo de grado", r"\btesis\b", r"opcion de grado", r"modalidad(es)? de grado", r"pasantia",
          r"\btg\b"),
         ("trabajo_grado",), ("creditos_profesional_aprobados", "metodologia_aprobada"), {},
         ("tema_tg", "tema_tg_2027_1"), "trabajo de grado modalidades inscripcion formato registro"),
    Tema("practica", "Práctica Profesional",
         (r"practica profesional", r"\bpracticas?\b(?! academica)"),
         ("practica",), ("creditos_profesional_aprobados",), {}, (),
         "practica profesional modalidades empresa"),
    Tema("cancelacion_periodo", "Cancelación del periodo",
         (r"cancel\w* (el |del |mi )?(semestre|periodo)",),
         ("cancelacion_periodo", "consejo"), (), {}, ("cancelacion_periodo",),
         "cancelacion del periodo academico fuerza mayor caso fortuito"),
    Tema("cancelacion", "Cancelación de asignaturas",
         (r"cancel\w*", r"retir\w* (una |la |unas |las )?(materia|asignatura)"),
         ("cancelacion", "consejo"), (), {}, ("cancelacion_libre", "cancelacion_justificada", "adicion_cancelacion"),
         "cancelacion de asignaturas"),
    Tema("carga_minima", "Carga mínima",
         (r"carga minima", r"menos de (10|diez) creditos", r"carga inferior", r"menos creditos",
          r"(pocos|menos) creditos inscrit"),
         ("carga_minima", "consejo"), ("creditos_inscritos", "aval_consejo"), {}, ("carga_minima_solicitud",),
         "carga minima diez creditos inscribir numero inferior"),
    Tema("homologacion", "Homologación y convalidación",
         (r"homolog", r"convalid", r"equivalencia"),
         ("homologacion",), ("creditos_homologados",), {}, ("homologacion",),
         "homologacion convalidacion equivalencia 50% creditos"),
    Tema("reserva_cupo", "Reserva de cupo",
         (r"reserva\w* (de )?cupo", r"reservar (el )?cupo", r"aplazar (el )?semestre"),
         ("reserva_cupo", "consejo"), ("reservas_cupo_usadas",), {}, ("reserva_cupo_adicional",),
         "reserva de cupo"),
    Tema("consejo", "Consejo de Facultad",
         (r"consejo de facultad", r"sesion(es)? del consejo", r"\bcfa\b", r"radicar", r"comite asesor"),
         ("consejo",), (), {"requiere_consejo": True}, (),
         "consejo de facultad solicitud"),
    Tema("calendario", "Calendario académico",
         (r"calendario", r"\bfechas?\b", r"\bcuando\b", r"plazo", r"hasta (que|cuando)", r"inicio de clases",
          r"fin\w* (de )?clases", r"\bvence", r"traslado", r"doble titulacion", r"validaci", r"movilidad",
          r"\bnotas\b", r"calificaciones", r"adicion", r"academica especial", r"\bpae\b"),
         (), (), {}, (), "calendario academico 2026 segundo periodo"),
    Tema("malla", "Malla curricular y prerrequisitos",
         (r"prerrequisit", r"correquisit", r"malla curricular", r"plan de estudios",
          r"(materias?|asignaturas?)\s+(tengo que|debo|hay que|necesito|se necesitan)\s+(pasar|aprobar|ver|cursar)",
          r"para\s+(poder\s+)?(ver|cursar)\s+(la\s+)?(materia|asignatura)",
          r"a\s+que\s+porcentaje\s+(puedo|se\s+puede)\s+(ver|cursar|inscribir)"),
         (), (), {}, (), "malla curricular prerrequisitos plan de estudios asignaturas"),
)

TEMAS_POR_ID = {t.id: t for t in TEMAS}

PALABRAS_CALENDARIO = {
    r"traslado": ("traslado",),
    r"doble titulacion": ("doble_titulacion",),
    r"validaci": ("validacion_solicitud", "validacion_pruebas"),
    r"movilidad": ("movilidad_interna",),
    r"inicio de clases|empiezan las clases|inician las clases": ("inicio_clases",),
    r"fin\w* (de )?clases|terminan las clases": ("fin_clases",),
    r"\bnotas\b|calificaciones": ("reporte_calificaciones", "cierre_periodo"),
    r"adicion": ("adicion_cancelacion",),
    r"academica especial|\bpae\b": ("practica_academica_especial",),
}


def referencias(tema: str, base: BaseConocimiento) -> list[str]:
    """Hechos normativos estáticos de la base de conocimiento que sirven como evidencia general."""
    e, p = base.estatuto, base.plan
    min_prof = math.ceil(p["porcentaje_profesional_tg"] * p["creditos_profesional"])
    datos = {
        "permanencia": [
            f"PAPA mínimo de permanencia en pregrado: {e['papa_minimo_pregrado']} (Acuerdo 008 de 2008, Art. 44 num. 3).",
            f"PAPA mínimo para solicitar reingreso: {e['papa_minimo_reingreso']}, por una única vez (Acuerdo 008 de 2008, Art. 46).",
        ],
        "reingreso": [
            f"El reingreso lo autoriza el Consejo de Facultad por una única vez si el PAPA es ≥ {e['papa_minimo_reingreso']} (Acuerdo 008, Art. 46).",
            "No se otorga reingreso a quien lo solicite después de tres años consecutivos de haber perdido la calidad (Art. 46 par. 3).",
        ],
        "trabajo_grado": [
            f"Trabajo de Grado en ASI: {p['creditos_trabajo_grado']} créditos; prerrequisitos: Metodología de la Investigación y "
            f"el 80 % de los créditos del componente profesional ({min_prof} de {p['creditos_profesional']}) (PEP ASI).",
            "Modalidades en ASI: trabajos investigativos, prácticas de extensión (incluida pasantía) y asignaturas de posgrado (PEP ASI).",
        ],
        "practica": [
            f"Práctica Profesional en ASI: {p['creditos_practica']} créditos; prerrequisito: 80 % de los créditos del componente "
            f"profesional ({min_prof} de {p['creditos_profesional']}) (PEP ASI, malla curricular).",
        ],
        "carga_minima": [
            f"Carga mínima en pregrado: {e['carga_minima_pregrado']} créditos; el Consejo de Facultad puede autorizar menos con solicitud justificada (Acuerdo 008, Art. 10).",
            base.notas_vigencia["art10_2026_2"],
        ],
        "cancelacion": [base.notas_vigencia["art15_2026_2"], base.notas_vigencia["art16_2026_2"]],
        "homologacion": [
            f"Homologaciones, convalidaciones y validaciones no pueden superar el 50 % del mínimo de créditos del plan "
            f"({math.floor(e['porcentaje_maximo_homologacion'] * p['creditos_totales'])} de {p['creditos_totales']}) (Acuerdo 008, Art. 38).",
        ],
        "reserva_cupo": [
            f"Cada estudiante puede tener hasta {e['reservas_cupo_automaticas']} reservas de cupo; reservas adicionales las autoriza el Consejo de Facultad (Acuerdo 008, Art. 20).",
        ],
        "malla": [
            f"Plan de estudios de ASI: {p['creditos_totales']} créditos totales "
            f"({p['creditos_fundamentacion']} de fundamentación, {p['creditos_profesional']} del componente "
            f"disciplinar o profesional y {p['creditos_libre_eleccion']} de libre elección) ({base.fuente_malla or base.fuente_plan}).",
            f"Asignaturas con requisito de porcentaje del componente profesional en la malla ASI: "
            f"Teoría de la Decisión y Aprendizaje (20 %, {math.ceil(0.2 * p['creditos_profesional'])} créditos), "
            f"Práctica Profesional (80 %, {min_prof} créditos) y Trabajo de Grado (80 %, {min_prof} créditos, más Metodología de la Investigación).",
        ],
    }
    return datos.get(tema, [])
