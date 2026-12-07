"""Prueba el cliente HTTP contra un servidor que imita la API de Ollama."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from asistente.llm import ClienteOllama, ErrorLLM


class _Ollama(BaseHTTPRequestHandler):
    recibido = []

    def log_message(self, *args):
        pass

    def _json(self, cuerpo, codigo=200):
        datos = json.dumps(cuerpo).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def do_GET(self):
        self._json({"models": [{"name": "qwen2.5:7b"}]})

    def do_POST(self):
        cuerpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _Ollama.recibido.append(cuerpo)
        contenido = '{"temas": ["cancelacion"]}' if cuerpo.get("format") == "json" else "  Hola  "
        self._json({"message": {"role": "assistant", "content": contenido}})


@pytest.fixture(scope="module")
def servidor():
    httpd = HTTPServer(("127.0.0.1", 0), _Ollama)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def test_estado_y_chat(servidor):
    cliente = ClienteOllama(servidor, "qwen2.5")
    estado = cliente.estado()
    assert estado.disponible and estado.modelo == "qwen2.5:7b"
    assert cliente.chat([{"role": "user", "content": "hola"}]) == "Hola"
    enviado = _Ollama.recibido[-1]
    assert enviado["model"] == "qwen2.5:7b" and enviado["stream"] is False
    assert enviado["options"]["temperature"] == 0.1
    assert enviado["options"]["num_predict"] == 450 and enviado["keep_alive"] == "30m"


def test_precalentar_carga_el_modelo_sin_generar(servidor):
    cliente = ClienteOllama(servidor, "qwen2.5:7b", keep_alive="1h")
    assert cliente.precalentar() is True
    enviado = _Ollama.recibido[-1]
    assert enviado["messages"] == [] and enviado["keep_alive"] == "1h"


def test_chat_json(servidor):
    assert ClienteOllama(servidor, "qwen2.5:7b").chat_json([]) == {"temas": ["cancelacion"]}
    assert _Ollama.recibido[-1]["format"] == "json"


def test_modelo_no_descargado(servidor):
    estado = ClienteOllama(servidor, "llama3.1").estado()
    assert not estado.disponible and "ollama pull llama3.1" in estado.detalle


def test_servidor_caido():
    cliente = ClienteOllama("http://127.0.0.1:9", "qwen2.5:7b", timeout=1)
    assert not cliente.disponible()
    with pytest.raises(ErrorLLM):
        cliente.chat([{"role": "user", "content": "hola"}])
    assert cliente.precalentar() is False
