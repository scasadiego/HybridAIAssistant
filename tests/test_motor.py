import pytest

from asistente.sistema_experto import Afirmar, Calculo, Cond, Conclusion, MotorInferencia, Ref, Regla


def regla(id, si, entonces=(), conclusion=None, prioridad=0, tema="t"):
    return Regla(id, tema, id, si=tuple(si), entonces=tuple(entonces), conclusion=conclusion, prioridad=prioridad)


def test_encadenamiento_hacia_adelante_deriva_hechos_intermedios():
    reglas = [
        regla("R2", [Cond("b", "==", True)], [Afirmar("c", True)], Conclusion("info", "c es {c}")),
        regla("R1", [Cond("a", ">", 5)], [Afirmar("b", True)]),
    ]
    r = MotorInferencia(reglas).inferir({"a": 7})
    assert r.reglas_disparadas == ["R1", "R2"]
    assert r.hecho("c") is True
    assert r.conclusiones[0].mensaje == "c es sí"
    assert r.memoria.origen("b") == "R1"


def test_refraccion_cada_regla_se_dispara_una_vez():
    reglas = [regla("R1", [Cond("a", ">=", 0)], [Afirmar("n", Calculo("a+1", lambda m: m["a"] + 1))])]
    r = MotorInferencia(reglas).inferir({"a": 1})
    assert r.reglas_disparadas == ["R1"]


def test_resolucion_de_conflicto_por_prioridad_y_orden():
    reglas = [
        regla("BAJA", [Cond("x", "==", 1)], prioridad=0),
        regla("ALTA", [Cond("x", "==", 1)], prioridad=5),
        regla("BAJA2", [Cond("x", "==", 1)], prioridad=0),
    ]
    r = MotorInferencia(reglas).inferir({"x": 1})
    assert r.reglas_disparadas == ["ALTA", "BAJA", "BAJA2"]
    assert r.traza[0].conjunto_conflicto == ["BAJA", "ALTA", "BAJA2"]


def test_mundo_abierto_y_reglas_pendientes():
    reglas = [
        regla("R1", [Cond("papa", "<", 3.0)], [Afirmar("perdida", True)]),
        regla("R2", [Cond("perdida", "==", True), Cond("reingresos", "<", 1)]),
    ]
    r = MotorInferencia(reglas).inferir({})
    assert r.traza == []
    pendientes = {p.regla_id: p.faltantes for p in r.pendientes}
    assert pendientes == {"R1": ["papa"], "R2": ["reingresos"]}


def test_condicion_con_referencia_a_otro_hecho():
    c = Cond("hoy", ">", Ref("limite"))
    r = MotorInferencia([regla("R", [c], [Afirmar("vencido", True)])]).inferir({"hoy": 10, "limite": 5})
    assert r.hecho("vencido") is True
    assert "limite [5]" in r.traza[0].condiciones[0]


def test_filtrado_por_tema():
    reglas = [regla("A", [Cond("x", "==", 1)], tema="uno"), regla("B", [Cond("x", "==", 1)], tema="dos")]
    assert MotorInferencia(reglas).inferir({"x": 1}, temas=["dos"]).reglas_disparadas == ["B"]


def test_validaciones_de_construccion():
    with pytest.raises(ValueError):
        regla("SIN", [])
    with pytest.raises(ValueError):
        MotorInferencia([regla("D", [Cond("x", "==", 1)]), regla("D", [Cond("x", "==", 2)])])
    with pytest.raises(ValueError):
        Conclusion("inexistente", "x")


def test_tipos_incompatibles_no_disparan():
    r = MotorInferencia([regla("R", [Cond("x", "<", 3)])]).inferir({"x": "texto"})
    assert r.traza == []
