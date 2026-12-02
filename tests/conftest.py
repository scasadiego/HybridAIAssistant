from datetime import date

import pytest

from asistente.conocimiento import cargar_base
from asistente.orquestador import AgenteOrquestador
from asistente.rag import Fragmento
from asistente.sistema_experto import MotorInferencia, construir_reglas

FECHA_PROPUESTA = date(2026, 12, 2)


class RecuperadorFalso:
    def __init__(self):
        self.consultas = []

    def buscar(self, consulta, k=4):
        self.consultas.append(consulta)
        return [Fragmento("ARTÍCULO 44. Pérdida de la calidad de estudiante...", "Acuerdo 008 de 2008", 11, "Art. 44", 1.0)]


class LLMFalso:
    def __init__(self, respuesta="Respuesta redactada [R:CAN-04].", disponible=True):
        self.respuesta = respuesta
        self._disponible = disponible
        self.llamadas = []

    def disponible(self):
        return self._disponible

    def estado(self):
        from asistente.llm import EstadoLLM
        return EstadoLLM(self._disponible, "modelo-falso", "")

    def chat(self, mensajes, **_):
        self.llamadas.append(mensajes)
        return self.respuesta

    def chat_json(self, mensajes):
        self.llamadas.append(mensajes)
        return {"temas": ["permanencia"], "caso_personal": False}


@pytest.fixture(scope="session")
def base():
    return cargar_base()


@pytest.fixture(scope="session")
def motor(base):
    return MotorInferencia(construir_reglas(base))


@pytest.fixture
def inferir(motor, base):
    def _inferir(hechos, temas, fecha=FECHA_PROPUESTA):
        return motor.inferir({"fecha_consulta": fecha, **hechos}, base.hechos(), temas)
    return _inferir


@pytest.fixture
def agente(base, motor):
    return AgenteOrquestador(base, motor, RecuperadorFalso(), llm=None, usar_llm=False)
