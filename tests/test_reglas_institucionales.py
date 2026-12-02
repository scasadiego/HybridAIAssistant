"""Casos de la sección 5 de la propuesta y demás reglas del catálogo."""

from datetime import date

import pytest


def tipos(resultado):
    return {c.regla_id: c.tipo for c in resultado.conclusiones}


def test_catalogo_cubre_todos_los_temas(motor):
    assert {"permanencia", "reingreso", "trabajo_grado", "practica", "cancelacion", "cancelacion_periodo",
            "carga_minima", "homologacion", "reserva_cupo", "consejo"} <= set(motor.temas())
    assert all(r.fuente for r in motor.reglas)


def test_propuesta_permanencia_papa_menor_a_3(inferir):
    r = inferir({"papa": 2.8, "reingresos_previos": 0}, ["permanencia", "reingreso", "consejo"])
    assert tipos(r)["PER-01"] == "alerta"
    assert r.hecho("perdida_calidad_estudiante") is True
    assert r.hecho("reingreso_viable") is True
    assert "REI-05" in r.reglas_disparadas
    assert "Art. 44" in r.conclusiones[0].fuente


@pytest.mark.parametrize("papa,viable,regla", [(2.7, True, "REI-01"), (2.69, False, "REI-02")])
def test_umbral_de_reingreso(inferir, papa, viable, regla):
    r = inferir({"papa": papa, "reingresos_previos": 0}, ["permanencia", "reingreso"])
    assert r.hecho("reingreso_viable") is viable
    assert regla in r.reglas_disparadas


def test_reingreso_solo_una_vez(inferir):
    r = inferir({"papa": 2.9, "reingresos_previos": 1}, ["permanencia", "reingreso"])
    assert r.hecho("reingreso_viable") is False and "REI-03" in r.reglas_disparadas


def test_ventana_de_reingreso_abierta(inferir):
    r = inferir({"papa": 2.9, "reingresos_previos": 0}, ["permanencia", "reingreso"], fecha=date(2026, 9, 1))
    assert "REI-04" in r.reglas_disparadas


def test_papa_igual_a_3_conserva_calidad(inferir):
    r = inferir({"papa": 3.0}, ["permanencia"])
    assert tipos(r) == {"PER-02": "cumple"}


def test_propuesta_trabajo_de_grado_calcula_creditos_faltantes(inferir):
    r = inferir({"creditos_profesional_aprobados": 50, "metodologia_aprobada": True}, ["trabajo_grado"])
    assert r.hecho("creditos_minimos_tg") == 66
    assert r.hecho("creditos_faltantes_tg") == 16
    assert r.hecho("puede_inscribir_tg") is False
    assert tipos(r)["TG-02"] == "no_cumple"


def test_trabajo_de_grado_cumple(inferir):
    r = inferir({"creditos_profesional_aprobados": 66, "metodologia_aprobada": True}, ["trabajo_grado"])
    assert r.hecho("puede_inscribir_tg") is True
    assert {"TG-06", "TG-09"} <= set(r.reglas_disparadas)


def test_trabajo_de_grado_sin_metodologia(inferir):
    r = inferir({"creditos_profesional_aprobados": 70, "metodologia_aprobada": False}, ["trabajo_grado"])
    assert r.hecho("puede_inscribir_tg") is False and "TG-04" in r.reglas_disparadas


def test_practica_profesional(inferir):
    assert inferir({"creditos_profesional_aprobados": 60}, ["practica"]).hecho("creditos_faltantes_practica") == 6
    assert inferir({"creditos_profesional_aprobados": 66}, ["practica"]).hecho("puede_inscribir_practica") is True


def test_propuesta_cancelacion_libre_vencida_y_justificada_vigente(inferir):
    r = inferir({}, ["cancelacion", "consejo"], fecha=date(2026, 10, 17))
    assert tipos(r)["CAN-03"] == "alerta"
    assert r.hecho("ventana_cancelacion") == "justificada"
    assert "CFA-01" in r.reglas_disparadas
    assert r.hecho("proxima_sesion_cfa") == date(2026, 10, 22)


@pytest.mark.parametrize("fecha,ventana", [
    (date(2026, 8, 30), "sin_perdida"),
    (date(2026, 10, 16), "libre_con_perdida"),
    (date(2026, 12, 11), "justificada"),
    (date(2026, 12, 12), "cerrada"),
])
def test_ventanas_de_cancelacion(inferir, fecha, ventana):
    assert inferir({}, ["cancelacion"], fecha=fecha).hecho("ventana_cancelacion") == ventana


def test_cancelacion_que_deja_carga_baja(inferir):
    r = inferir({"creditos_inscritos": 12, "creditos_a_cancelar": 3}, ["cancelacion"], fecha=date(2026, 10, 1))
    assert r.hecho("creditos_tras_cancelar") == 9 and "CAN-07" in r.reglas_disparadas
    r = inferir({"creditos_inscritos": 10, "creditos_a_cancelar": 4}, ["cancelacion"], fecha=date(2026, 10, 1))
    assert "CAN-08" in r.reglas_disparadas


def test_propuesta_carga_minima_sin_aval_muestra_sesion_cfa(inferir):
    r = inferir({"creditos_inscritos": 8, "aval_consejo": False}, ["carga_minima", "consejo"], fecha=date(2026, 8, 3))
    assert {"CAR-01", "CAR-04", "CFA-01"} <= set(r.reglas_disparadas)
    assert r.hecho("proxima_sesion_cfa") == date(2026, 8, 6)
    assert r.hecho("limite_documentos_cfa") == date(2026, 8, 5)
    assert "Resolución 30 de 2026" in r.conclusiones[0].mensaje


def test_carga_minima_con_aval_y_carga_normal(inferir):
    assert "CAR-02" in inferir({"creditos_inscritos": 7, "aval_consejo": True}, ["carga_minima"]).reglas_disparadas
    assert "CAR-03" in inferir({"creditos_inscritos": 12}, ["carga_minima"]).reglas_disparadas


def test_homologacion_tope_50_por_ciento(inferir):
    r = inferir({"creditos_homologados": 90}, ["homologacion"])
    assert r.hecho("limite_homologacion") == 83 and "HOM-02" in r.reglas_disparadas
    r = inferir({"creditos_homologados": 40}, ["homologacion"])
    assert r.hecho("creditos_homologables_restantes") == 43 and "HOM-04" in r.reglas_disparadas


def test_reserva_de_cupo(inferir):
    assert inferir({"reservas_cupo_usadas": 1}, ["reserva_cupo"]).hecho("reservas_restantes") == 1
    r = inferir({"reservas_cupo_usadas": 2}, ["reserva_cupo", "consejo"])
    assert {"RES-02", "RES-03", "CFA-01"} <= set(r.reglas_disparadas)


def test_sin_sesiones_publicadas(inferir):
    r = inferir({"requiere_consejo": True}, ["consejo"], fecha=date(2027, 2, 1))
    assert r.reglas_disparadas == ["CFA-02"]


def test_ninguna_conclusion_queda_con_marcadores_sin_resolver(inferir, motor):
    casos = [
        ({"papa": 2.8, "reingresos_previos": 0, "cupo_creditos_disponible": 5, "creditos_pendientes": 20}, None),
        ({"creditos_profesional_aprobados": 70, "metodologia_aprobada": True, "creditos_inscritos": 8,
          "aval_consejo": False, "creditos_a_cancelar": 3, "creditos_homologados": 10, "reservas_cupo_usadas": 2,
          "solicita_reingreso": True}, None),
    ]
    for fecha in (date(2026, 8, 25), date(2026, 9, 20), date(2026, 11, 20), date(2026, 12, 20)):
        for hechos, temas in casos:
            for c in inferir(hechos, temas, fecha=fecha).conclusiones:
                assert "?>" not in c.mensaje, (c.regla_id, c.mensaje)
