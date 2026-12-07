"""Cliente HTTP mínimo para un servidor Ollama local (API /api/chat y /api/tags)."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass

import requests


class ErrorLLM(RuntimeError):
    pass


@dataclass
class EstadoLLM:
    disponible: bool
    modelo: str
    detalle: str


class ClienteOllama:
    def __init__(self, url: str, modelo: str, temperatura: float = 0.1, timeout: float = 120,
                 cache_segundos: float = 30, keep_alive: str = "30m", max_tokens: int = 450):
        self.url = url.rstrip("/")
        self.modelo = modelo
        self.temperatura = temperatura
        self.timeout = timeout
        # Mantener el modelo en memoria evita recargarlo (varios segundos) entre preguntas de una demostración.
        self.keep_alive = keep_alive
        # Tope de tokens generados: el prompt pide máximo 200 palabras (≈ 300 tokens); el margen evita cortes.
        self.max_tokens = max_tokens
        self._cache_segundos = cache_segundos
        self._estado: EstadoLLM | None = None
        self._estado_en = 0.0

    def estado(self, forzar: bool = False) -> EstadoLLM:
        if not forzar and self._estado and time.monotonic() - self._estado_en < self._cache_segundos:
            return self._estado
        try:
            r = requests.get(f"{self.url}/api/tags", timeout=3)
            r.raise_for_status()
            modelos = [m["name"] for m in r.json().get("models", [])]
            encontrado = next((m for m in modelos if m == self.modelo or m.split(":")[0] == self.modelo), None)
            if encontrado:
                self._estado = EstadoLLM(True, encontrado, "Ollama conectado")
            else:
                self._estado = EstadoLLM(
                    False, self.modelo,
                    f"Ollama activo, pero falta el modelo. Ejecuta: ollama pull {self.modelo}",
                )
        except (requests.RequestException, ValueError) as e:
            self._estado = EstadoLLM(False, self.modelo, f"Ollama no responde en {self.url} ({type(e).__name__})")
        self._estado_en = time.monotonic()
        return self._estado

    def disponible(self) -> bool:
        return self.estado().disponible

    def chat(self, mensajes: list[dict], formato_json: bool = False, temperatura: float | None = None) -> str:
        cuerpo = {
            "model": self.estado().modelo,
            "messages": mensajes,
            "stream": False,
            "keep_alive": self.keep_alive,
            "options": {
                "temperature": self.temperatura if temperatura is None else temperatura,
                "num_predict": self.max_tokens,
            },
        }
        if formato_json:
            cuerpo["format"] = "json"
        try:
            r = requests.post(f"{self.url}/api/chat", json=cuerpo, timeout=self.timeout)
            r.raise_for_status()
            return r.json()["message"]["content"].strip()
        except (requests.RequestException, KeyError, ValueError) as e:
            self._estado = None
            raise ErrorLLM(f"Fallo al invocar Ollama: {e}") from e

    def precalentar(self) -> bool:
        """Carga el modelo en memoria sin generar texto, para que la primera pregunta no pague la carga."""
        if not self.disponible():
            return False
        cuerpo = {"model": self.estado().modelo, "messages": [], "keep_alive": self.keep_alive}
        try:
            requests.post(f"{self.url}/api/chat", json=cuerpo, timeout=self.timeout).raise_for_status()
            return True
        except requests.RequestException:
            return False

    def chat_json(self, mensajes: list[dict]) -> dict:
        texto = self.chat(mensajes, formato_json=True, temperatura=0)
        try:
            return json.loads(texto)
        except json.JSONDecodeError as e:
            raise ErrorLLM(f"Respuesta JSON inválida: {texto[:200]}") from e
