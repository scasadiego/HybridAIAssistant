"""Agente orquestador: decide la ruta (RAG, reglas o híbrida), pide datos faltantes y compone la respuesta."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date

from ..conocimiento import BaseConocimiento
from ..llm import ClienteOllama, ErrorLLM
from ..llm.prompts import SISTEMA_CLASIFICADOR
from ..rag import Fragmento, Recuperador
from ..sistema_experto import (
    ConclusionEmitida,
    MotorInferencia,
    PasoInferencia,
    ReglaPendiente,
    formatear_valor,
)
from .extractor import extraer, normalizar
from .redactor import Redactor
from .temas import DATOS, PALABRAS_CALENDARIO, TEMAS, TEMAS_POR_ID, referencias

log = logging.getLogger(__name__)

MARCAS_PERSONALES = re.compile(
    r"\b(tengo|tuve|llevo|mi|mis|estoy|cumplo|perdi|aprobe|he|me|puedo|podria|debo|quiero|necesito|voy)\b"
)
PREGUNTA_GENERAL = re.compile(
    r"\b(que|cual|cuales|cuanto|cuantos)\b.*\b(minimo|requisitos?|prerrequisitos?|exige|se necesita|dice|materias?|asignaturas?|porcentaje)\b"
    r"|\ba\s+que\s+porcentaje\b"
)
INICIO_NUEVA_PREGUNTA = re.compile(
    r"^\s*(que|cual|cuales|cuanto|cuantos|cuando|como|donde|por que|a que|puedo|podria|se puede|hay que|debo|necesito|quiero saber)\b"
)
MAX_ACLARACIONES = 2


def _es_nueva_pregunta(mensaje: str, texto_normalizado: str) -> bool:
    return "?" in mensaje or "¿" in mensaje or bool(INICIO_NUEVA_PREGUNTA.search(texto_normalizado))


@dataclass
class Pendiente:
    temas: list[str]
    faltantes: list[str]
    pregunta: str
    intentos: int = 1


@dataclass
class EstadoConversacion:
    perfil: dict = field(default_factory=dict)
    pendiente: Pendiente | None = None
    historial: list[dict] = field(default_factory=list)

    def reiniciar(self, conservar_perfil: bool = True) -> None:
        self.pendiente = None
        self.historial.clear()
        if not conservar_perfil:
            self.perfil.clear()


@dataclass
class Respuesta:
    texto: str
    modo: str
    temas: list[str]
    caso_personal: bool = False
    conclusiones: list[ConclusionEmitida] = field(default_factory=list)
    traza: list[PasoInferencia] = field(default_factory=list)
    pendientes: list[ReglaPendiente] = field(default_factory=list)
    fragmentos: list[Fragmento] = field(default_factory=list)
    datos_referencia: list[str] = field(default_factory=list)
    datos_usados: dict = field(default_factory=dict)
    datos_faltantes: list[str] = field(default_factory=list)
    redactor: str = "plantilla"
    advertencias: list[str] = field(default_factory=list)
    fecha_consulta: date | None = None


class AgenteOrquestador:
    def __init__(
        self,
        base: BaseConocimiento,
        motor: MotorInferencia,
        recuperador: Recuperador | None = None,
        llm: ClienteOllama | None = None,
        usar_llm: bool = True,
        k: int = 4,
    ):
        self.base = base
        self.motor = motor
        self.recuperador = recuperador
        self.llm = llm
        self.usar_llm = usar_llm
        self.redactor = Redactor(llm, usar_llm)
        self.k = k

    def clasificar(self, mensaje: str, datos: dict | None = None) -> tuple[list[str], bool]:
        """Detecta temas por patrones; si no hay coincidencias, revisa malla o intenta con el LLM."""
        texto = normalizar(mensaje)
        temas = [t.id for t in TEMAS if t.coincide(texto)]
        if "cancelacion_periodo" in temas and "cancelacion" in temas:
            temas.remove("cancelacion")
        if "reingreso" in temas and "permanencia" in temas:
            temas.remove("permanencia")
        if len(temas) > 1 and "calendario" in temas:
            temas.remove("calendario")
        if len(temas) > 1 and "malla" in temas and any(t in temas for t in ("trabajo_grado", "practica")):
            temas.remove("malla")
        if not temas and not datos:
            if self.base.buscar_asignaturas(mensaje):
                temas = ["malla"]
            else:
                temas = self._clasificar_llm(mensaje)
        if not temas and datos:
            temas = self._temas_por_datos(datos)
        personal = bool(datos) or (bool(MARCAS_PERSONALES.search(texto)) and not PREGUNTA_GENERAL.search(texto))
        return temas, personal

    def _temas_por_datos(self, datos: dict) -> list[str]:
        return [t.id for t in TEMAS if t.requeridos and any(d in datos for d in t.requeridos)][:1]

    def _clasificar_llm(self, mensaje: str) -> list[str]:
        if not (self.usar_llm and self.llm and self.llm.disponible()):
            return []
        try:
            r = self.llm.chat_json([
                {"role": "system", "content": SISTEMA_CLASIFICADOR.format(temas=", ".join(TEMAS_POR_ID))},
                {"role": "user", "content": mensaje},
            ])
            return [t for t in r.get("temas", []) if t in TEMAS_POR_ID]
        except ErrorLLM as e:
            log.warning("Clasificación con LLM fallida: %s", e)
            return []

    def faltantes(self, temas: list[str], perfil: dict) -> list[str]:
        vistos = []
        for t in temas:
            for d in TEMAS_POR_ID[t].requeridos:
                if d not in perfil and d not in vistos:
                    vistos.append(d)
        return vistos

    def responder(self, mensaje: str, estado: EstadoConversacion, fecha: date | None = None) -> Respuesta:
        fecha = fecha or date.today()
        texto_norm = normalizar(mensaje)
        esperados = (
            estado.pendiente.faltantes
            if estado.pendiente and not _es_nueva_pregunta(mensaje, texto_norm)
            else None
        )
        datos = extraer(mensaje, esperados, anio=fecha.year)
        fecha = datos.pop("fecha_consulta", fecha)
        estado.perfil.update(datos)
        estado.historial.append({"rol": "user", "texto": mensaje})

        temas, personal = self.clasificar(mensaje, datos)
        pregunta = mensaje
        intentos = 0
        if estado.pendiente:
            mismo_tema = bool(temas) and set(temas) <= set(estado.pendiente.temas)
            respuesta_corta = not temas and not _es_nueva_pregunta(mensaje, texto_norm)
            continua = bool(datos) or mismo_tema or respuesta_corta
            if continua:
                temas, personal = estado.pendiente.temas, True
                pregunta = estado.pendiente.pregunta
                intentos = estado.pendiente.intentos
            estado.pendiente = None

        faltantes = self.faltantes(temas, estado.perfil) if personal else []
        if faltantes and intentos < MAX_ACLARACIONES:
            estado.pendiente = Pendiente(temas, faltantes, pregunta, intentos + 1)
            return self._registrar(estado, self._aclaracion(temas, faltantes, fecha))

        respuesta = self._resolver(pregunta, temas, personal, estado, fecha, faltantes)
        if personal and intentos < MAX_ACLARACIONES:
            self._preguntar_seguimiento(respuesta, estado, pregunta, intentos)
        return self._registrar(estado, respuesta)

    def _preguntar_seguimiento(self, r: Respuesta, estado: EstadoConversacion, pregunta: str, intentos: int) -> None:
        """Pide los datos que bloquean reglas ya parcialmente satisfechas (razonamiento dirigido por metas)."""
        seguimiento: list[str] = []
        for p in r.pendientes:
            if p.condiciones_cumplidas:
                seguimiento += [f for f in p.faltantes
                                if f in DATOS and f not in estado.perfil and f not in seguimiento]
        if not seguimiento:
            return
        r.texto += "\n\n**Para completar la evaluación:**\n" + "\n".join(f"- {DATOS[f].pregunta}" for f in seguimiento)
        r.datos_faltantes = list(dict.fromkeys(r.datos_faltantes + seguimiento))
        estado.pendiente = Pendiente(r.temas, seguimiento, pregunta, intentos + 1)

    def _resolver(self, pregunta: str, temas: list[str], personal: bool, estado: EstadoConversacion,
                  fecha: date, faltantes: list[str]) -> Respuesta:
        temas_reglas = sorted({r for t in temas for r in TEMAS_POR_ID[t].temas_reglas})
        hechos = {"fecha_consulta": fecha}
        for t in temas:
            hechos.update(TEMAS_POR_ID[t].hechos_extra)
        if personal:
            hechos.update(estado.perfil)

        resultado = self.motor.inferir(hechos, self.base.hechos(), temas_reglas) if temas_reglas else None
        conclusiones = resultado.conclusiones if resultado else []
        datos_ref = self._datos_referencia(pregunta, temas, fecha, bool(conclusiones))
        fragmentos = self._recuperar(pregunta, temas, conclusiones)

        modo = ("hibrido" if fragmentos else "reglas") if conclusiones else "rag"

        redaccion = self.redactor.redactar(pregunta, conclusiones, fragmentos, datos_ref, estado.historial[:-1])
        advertencias = list(redaccion.advertencias)
        if faltantes:
            advertencias.append("Faltaron datos para evaluar todas las reglas: "
                                + ", ".join(DATOS[f].etiqueta for f in faltantes) + ".")
        return Respuesta(
            texto=redaccion.texto,
            modo=modo,
            temas=temas,
            caso_personal=personal,
            conclusiones=conclusiones,
            traza=resultado.traza if resultado else [],
            pendientes=resultado.pendientes if resultado else [],
            fragmentos=fragmentos,
            datos_referencia=datos_ref,
            datos_usados={k: v for k, v in hechos.items()},
            datos_faltantes=faltantes,
            redactor=redaccion.redactor,
            advertencias=advertencias,
            fecha_consulta=fecha,
        )

    def _aclaracion(self, temas: list[str], faltantes: list[str], fecha: date) -> Respuesta:
        nombres = ", ".join(TEMAS_POR_ID[t].nombre.lower() for t in temas)
        lineas = [f"Para evaluar tu caso de {nombres} con las reglas institucionales necesito estos datos:"]
        lineas += [f"- {DATOS[f].pregunta}" for f in faltantes]
        lineas.append("\nPuedes responder en un solo mensaje (por ejemplo: «PAPA 3.2, 70 créditos del componente "
                      "profesional, sí aprobé Metodología») o completarlos en el panel «Perfil del estudiante».")
        return Respuesta(texto="\n".join(lineas), modo="aclaracion", temas=temas, caso_personal=True,
                         datos_faltantes=faltantes, fecha_consulta=fecha)

    def _datos_referencia(self, pregunta: str, temas: list[str], fecha: date, hay_conclusiones: bool) -> list[str]:
        claves: list[str] = []
        for t in temas:
            claves += [c for prefijo in TEMAS_POR_ID[t].claves_calendario
                       for c in self.base.fechas if c.startswith(prefijo)]
        texto = normalizar(pregunta)
        for patron, prefijos in PALABRAS_CALENDARIO.items():
            if re.search(patron, texto):
                claves += [c for p in prefijos for c in self.base.fechas if c.startswith(p)]

        datos = [f"{self.base.descripciones[c]}: {formatear_valor(self.base.fechas[c])}"
                 for c in dict.fromkeys(claves)]
        if "calendario" in temas and not datos:
            datos = [f"{d} — abierto desde el {formatear_valor(i)} hasta el {formatear_valor(f)}"
                     for d, i, f in self.base.plazos_abiertos(fecha)]
            if not datos:
                datos = ["No hay plazos de solicitudes estudiantiles abiertos en la fecha de la consulta."]
        if "malla" in temas:
            encontradas = self.base.buscar_asignaturas(pregunta)
            for asig in encontradas:
                datos += self.base.resumen_prerrequisitos(asig)
            if not encontradas:
                datos += referencias("malla", self.base)
        if not hay_conclusiones:
            for t in temas:
                if t == "malla":
                    continue
                datos += referencias(t, self.base)
        if datos and "calendario" in temas:
            datos.insert(0, f"Fecha de la consulta: {formatear_valor(fecha)} (periodo {self.base.periodo}).")
        return datos

    def _recuperar(self, pregunta: str, temas: list[str], conclusiones: list[ConclusionEmitida]) -> list[Fragmento]:
        if not self.recuperador:
            return []
        extra = " ".join(TEMAS_POR_ID[t].terminos_rag for t in temas)
        try:
            return self.recuperador.buscar(f"{pregunta} {extra}".strip(), k=self.k)
        except Exception:
            log.exception("Fallo en la recuperación")
            return []

    @staticmethod
    def _registrar(estado: EstadoConversacion, respuesta: Respuesta) -> Respuesta:
        estado.historial.append({"rol": "assistant", "texto": respuesta.texto})
        return respuesta
